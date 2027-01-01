#!/usr/bin/env python3
"""Dofus auto turn-swap (Hyprland), template-matching variant.

Watches the on-screen "current actor" popup, hashes the name region with phash,
matches against per-character reference hashes captured via `learn`, then
focuses the matching window:
    animations off -> focus by title + bring_to_top -> animations on
Dofus clients form one Hyprland group; focusing a member by title raises its
tab within the group, the same way the F-key walk does.

Workflow:
    dofus-swap calibrate                    # slurp tight box around name pill
    dofus-swap learn Iop             # while Iop popup visible
    dofus-swap learn Cra                  # repeat per char...
    dofus-swap run                          # detector
"""

import argparse, io, json, os, re, shutil, signal, subprocess, sys, time
from pathlib import Path
import imagehash
from PIL import Image

STATE_HOME = Path(os.environ.get("XDG_STATE_HOME") or (Path.home() / ".local/state"))
STATE_DIR = STATE_HOME / "dofus-hypr"
# Region, learned hashes and fight markers; written only by this script.
CFG = Path(os.environ.get("DOFUS_SWAP_CONFIG") or (STATE_DIR / "swap.json"))
# Read once when CFG does not exist yet, so learned hashes carry over.
LEGACY_CFG = Path.home() / ".config/dofus-swap.json"
# The team store: the roster comes from the selected team, re-read live.
TEAM_FILE = Path(os.environ.get("DOFUS_TEAM_FILE") or (STATE_DIR / "team.json"))
# Commands to run when a fight starts and ends, written by the Home Manager
# module: {"start": "…", "end": "…"}.
HOOKS = Path(
    os.environ.get("DOFUS_FIGHT_HOOKS")
    or Path(os.environ.get("XDG_CONFIG_HOME") or (Path.home() / ".config"))
    / "dofus-hypr/fight-hooks.json"
)
# Debug grabs and captured samples.
OUT = Path("/tmp/dofus-swap")
POLL = 0.5
IDLE_POLL = 1.5  # slower tick when no Dofus window is focused
DOFUS_CLASS = "Dofus.x64"
TITLE_RE = re.compile(r"^Dofus\s+(.+)$")
RESCAN_S = 5.0
DEBOUNCE_S = 0.4
HASH_MAX = 10  # max phash hamming distance to accept match
HASH_MARGIN = 12  # best must beat the runner-up by this many bits to swap
MIN_BRIGHTNESS = 5.0  # below this avg, treat as popup-not-visible
STABLE_GAP_S = 0.15  # re-grab delay when learning; frame must be steady
STABLE_MAX = 4  # two learn grabs must be within this hamming distance
FIGHT_HASH_MAX = 12  # max phash hamming distance for a fight-marker match
FIGHT_CONFIRM = 2  # consecutive matching ticks required before acting
MARK_TRIES = 15  # grab pairs `mark` tries before giving up on a steady frame


def log(text):
    print(f"[{time.strftime('%H:%M:%S')}] {text}", flush=True)


def shot(region):
    geom = f"{region['left']},{region['top']} {region['width']}x{region['height']}"
    # PPM instead of grim's default PNG: Pillow reads it just as well and
    # skips PNG compression, which matters at this poll rate.
    p = subprocess.run(
        ["grim", "-t", "ppm", "-g", geom, "-"], capture_output=True, check=True
    )
    return Image.open(io.BytesIO(p.stdout))


def avg_brightness(img):
    g = img.convert("L")
    px = g.tobytes()
    return sum(px) / len(px)


def phash(img):
    return imagehash.phash(img.convert("RGB"), hash_size=16)


def hyprctl_json(*args):
    out = subprocess.run(
        ["hyprctl", "-j", *args], capture_output=True, text=True
    ).stdout
    return json.loads(out)


def hyprctl_quiet(*args):
    subprocess.run(["hyprctl", "-q", *args], check=False)


def active_is_dofus():
    try:
        return hyprctl_json("activewindow").get("class") == DOFUS_CLASS
    except Exception:
        return False


def focus_title(title):
    hyprctl_quiet("eval", "hl.config({ animations = { enabled = false } })")
    subprocess.run(
        [
            "hyprctl",
            "-q",
            "eval",
            f"""
            hl.dispatch(hl.dsp.focus({{ window = [[title:^({title})$]] }}))
            hl.dispatch(hl.dsp.window.bring_to_top())
            """,
        ],
        check=False,
    )
    hyprctl_quiet("eval", "hl.config({ animations = { enabled = true } })")


def ganymede_visible():
    """Is the Ganymède guide open and on screen (not in the dofus stash)?
    Read from `hyprctl clients`, because `hyprctl eval` prints only "ok" and
    cannot return `set_hidden`'s result."""
    try:
        for c in hyprctl_json("clients"):
            if (
                "ganymede" in c.get("class", "").lower()
                and c.get("title") == "Ganymède"
            ):
                return not c.get("workspace", {}).get("name", "").startswith("special:")
    except Exception as e:
        print(f"ganymede lookup failed: {e}", file=sys.stderr)
    return False


def ganymede_set_hidden(want):
    """Hide/show Ganymède via the Lua module's idempotent `set_hidden`.
    Best-effort: a failure is logged, never fatal."""
    hyprctl_quiet(
        "eval",
        "require('dofus.ganymede').set_hidden(%s)"
        % ("true" if want else "false"),
    )


def run_hook(kind):
    """Start the user's command for a fight start or end, without waiting:
    detection goes on while it runs, and its failure is only logged."""
    try:
        command = json.loads(HOOKS.read_text()).get(kind)
    except FileNotFoundError:
        return
    except Exception as e:
        print(f"fight hooks: {e}", file=sys.stderr)
        return
    if command:
        # A hook must not outlive a stuck connection for a whole fight.
        subprocess.Popen(["timeout", "10", "sh", "-c", command], stdin=subprocess.DEVNULL)


def discover(filter_names=None):
    out = {}
    for c in hyprctl_json("clients"):
        if c.get("class") != DOFUS_CLASS:
            continue
        m = TITLE_RE.match(c.get("title", ""))
        if not m:
            continue
        short = m.group(1).strip().lower()
        if filter_names and short not in filter_names:
            continue
        out[short] = c["title"]
    return out


def cancelled():
    """Leave on the user's no. Its own status, so callers don't report a failure."""
    print("Cancelled, nothing changed.")
    sys.exit(3)


def pick_region():
    raw = subprocess.run(["slurp"], capture_output=True, text=True).stdout.strip()
    if not raw:
        cancelled()
    pos, dim = raw.split()
    x, y = map(int, pos.split(","))
    w, h = map(int, dim.split("x"))
    return {"left": x, "top": y, "width": w, "height": h}


def load_roster():
    """Lowercased names of the active team from the shared SoT store, in order.

    Returns None if the file is missing/unreadable, in which case callers fall
    back to matching against every learned reference (no roster filter).
    """
    try:
        data = json.loads(TEAM_FILE.read_text())
        return [n.lower() for n in data["teams"][data["selected"]]]
    except Exception:
        return None


def load_cfg():
    for path in (CFG, LEGACY_CFG):
        if path.exists():
            return json.loads(path.read_text())
    return {}


def save_cfg(data):
    CFG.parent.mkdir(parents=True, exist_ok=True)
    CFG.write_text(json.dumps(data, indent=2))


def confirm(question):
    """Ask before replacing turn-swap calibration: on the terminal, or in a
    dialog when started from a bar or a key. Anything but a yes is a no."""
    if sys.stdin.isatty():
        try:
            return input(f"{question} [y/N] ").strip().lower() in ("y", "yes")
        except EOFError:
            return False
    try:
        return (
            subprocess.run(
                [
                    "zenity",
                    "--question",
                    "--default-cancel",
                    "--title=Dofus turn swap",
                    f"--text={question}",
                ],
                stdin=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            ).returncode
            == 0
        )
    except FileNotFoundError:
        return False


def require_yes(args, question):
    if not args.yes and not confirm(question):
        cancelled()


def fight_refs(cfg):
    """{kind: (region, hash)} for both markers, or {} when hiding is switched
    off or a marker is missing: a start without an end would hide the guide
    with no way to bring it back."""
    if cfg.get("fight_off"):
        return {}
    out = {}
    for kind, marker in cfg.get("fight", {}).items():
        try:
            out[kind] = (marker["region"], imagehash.hex_to_hash(marker["hash"]))
        except Exception:
            pass
    return out if {"start", "end"} <= out.keys() else {}


def require_region(cfg):
    if "region" not in cfg:
        sys.exit(f"No region. Run: {sys.argv[0]} calibrate")
    return cfg["region"]


def cmd_calibrate(args):
    learned = load_cfg().get("hashes", {})
    if learned:
        require_yes(
            args,
            f"Pick a new name region? The {len(learned)} learned characters "
            "must all be learned again.",
        )
    print("Drag rectangle TIGHTLY around just the name pill (e.g. just 'Iop').")
    region = pick_region()
    cfg = load_cfg()
    if region != cfg.get("region") and cfg.get("hashes"):
        # Hashes of other pixels match nothing; keep them only as a backup.
        backup = CFG.with_suffix(".json.bak")
        CFG.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(CFG if CFG.exists() else LEGACY_CFG, backup)
        cfg["hashes"] = {}
        print(f"Cleared the learned hashes; the old calibration is in {backup}")
    cfg["region"] = region
    save_cfg(cfg)
    print(f"Saved region={region}")


def cmd_learn(args):
    cfg = load_cfg()
    region = require_region(cfg)
    img = shot(region)
    bright = avg_brightness(img)
    if bright < MIN_BRIGHTNESS:
        sys.exit(f"Region looks dark (avg={bright:.1f}). Popup visible? Aborting.")
    # Reject mid-animation frames: a second grab must match the first, else the
    # popup is still fading/sliding and the hash would be junk (this is what let
    # bad references slip in before).
    time.sleep(STABLE_GAP_S)
    h0, h1 = phash(img), phash(shot(region))
    if (h0 - h1) > STABLE_MAX:
        sys.exit(f"Frame not steady (Δ={h0 - h1}). Capture at popup peak; retry.")
    h = str(h0)
    # Asked after the grab: the popup may be gone by the time it is answered.
    if args.name.lower() in cfg.get("hashes", {}):
        require_yes(args, f"{args.name} is already learned. Replace it?")
        cfg = load_cfg()
    cfg.setdefault("hashes", {})[args.name.lower()] = h
    save_cfg(cfg)
    out = Path("/tmp/dofus-swap")
    out.mkdir(exist_ok=True)
    img.save(out / f"learn_{args.name.lower()}.png")
    print(f"Learned {args.name!r} -> hash={h} (avg={bright:.1f})")
    print(f"Sample saved: {out}/learn_{args.name.lower()}.png")


def cmd_mark(args):
    """Capture a fight-start/end screen marker: slurp a tight box around it
    while it is visible, then grab it twice STABLE_GAP_S apart (same
    steady-frame check as `learn`) and store the region + reference hash."""
    kind = args.kind
    print(f"Drag rectangle TIGHTLY around the {kind} marker while it is visible.")
    region = pick_region()
    # The marker may still be animating in when the drag ends ("Fight Over"
    # slides in), so keep grabbing until two frames agree instead of failing
    # on the first pair.
    deltas = []
    for _ in range(MARK_TRIES):
        h0 = phash(shot(region))
        time.sleep(STABLE_GAP_S)
        h1 = phash(shot(region))
        deltas.append(h0 - h1)
        if deltas[-1] <= STABLE_MAX:
            break
    else:
        sys.exit(
            f"Frame never steady (Δ per try: {deltas}). Box only the marker, not the scene behind it; retry."
        )
    cfg = load_cfg()
    cfg.setdefault("fight", {})[kind] = {"region": region, "hash": str(h0)}
    save_cfg(cfg)
    out = Path("/tmp/dofus-swap")
    out.mkdir(exist_ok=True)
    img = shot(region)
    img.save(out / f"mark_{kind}.png")
    print(f"Saved fight {kind} marker: region={region} hash={h0}")
    print(f"Sample saved: {out}/mark_{kind}.png")
    other = "end" if kind == "start" else "start"
    if other not in cfg["fight"]:
        print(f"Now mark the fight {other}: nothing is hidden until both are set.")
    elif cfg.get("fight_off"):
        print("Both markers set, but hiding in fights is switched off.")
    else:
        print("Both markers set.")


def cmd_unmark(args):
    cfg = load_cfg()
    fight = cfg.setdefault("fight", {})
    if args.kind == "all":
        cfg["fight"] = {}
        print("Cleared both fight markers.")
    else:
        fight.pop(args.kind, None)
        print(f"Cleared fight {args.kind} marker.")
    save_cfg(cfg)


def cmd_fight(args):
    """Switch hiding on or off without losing the markers."""
    cfg = load_cfg()
    on = args.state == "on" or (args.state == "toggle" and bool(cfg.get("fight_off")))
    cfg["fight_off"] = not on
    save_cfg(cfg)
    missing = [k for k in ("start", "end") if k not in cfg.get("fight", {})]
    note = f" (still to mark: {', '.join(missing)})" if on and missing else ""
    print(f"Hide Ganymède in fights: {'on' if on else 'off'}{note}")


def cmd_check(args):
    """Compare the screen with both fight markers, as the detector would."""
    cfg = load_cfg()
    for kind in ("start", "end"):
        marker = cfg.get("fight", {}).get(kind)
        if not marker:
            print(f"Fight {kind}: not marked")
            continue
        d = phash(shot(marker["region"])) - imagehash.hex_to_hash(marker["hash"])
        seen = "on screen" if d <= FIGHT_HASH_MAX else "not on screen"
        print(f"Fight {kind}: {seen} (distance {d}, limit {FIGHT_HASH_MAX})")
    print(f"Hide Ganymède in fights: {'off' if cfg.get('fight_off') else 'on'}")


def cmd_learned(args):
    cfg = load_cfg()
    print(json.dumps(cfg.get("hashes", {}), indent=2))


def cmd_list(args):
    print(json.dumps(discover(), indent=2))


def cmd_inspect(args):
    cfg = load_cfg()
    region = require_region(cfg)
    out = Path("/tmp/dofus-swap")
    out.mkdir(exist_ok=True)
    img = shot(region)
    img.save(out / "inspect.png")
    bright = avg_brightness(img)
    h = phash(img)
    refs = cfg.get("hashes", {})
    distances = {n: h - imagehash.hex_to_hash(v) for n, v in refs.items()}
    print(f"region={region}  size={img.size}  avg_brightness={bright:.1f}/255")
    print(f"phash={h}")
    if distances:
        for n, d in sorted(distances.items(), key=lambda kv: kv[1]):
            print(f"  d={d:3d}  {n}")
    print(f"saved: {out}/inspect.png")

    for kind in ("start", "end"):
        marker = cfg.get("fight", {}).get(kind)
        if not marker:
            continue
        mimg = shot(marker["region"])
        mimg.save(out / f"inspect_fight_{kind}.png")
        d = phash(mimg) - imagehash.hex_to_hash(marker["hash"])
        print(f"fight {kind}: d={d}  saved: {out}/inspect_fight_{kind}.png")


class FightWatch:
    """Hides Ganymède when the start marker appears and shows it again at the
    end marker. All clients are in the same fight, so there is one state."""

    def __init__(self, debug=False):
        self.refs = {}
        self.streak = {"start": 0, "end": 0}
        self.in_fight = False
        # Only a guide this run hid is shown again.
        self.auto_hidden = False
        self.debug = debug

    def reload(self, cfg):
        """Take up markers changed while running. Without them (cleared or
        switched off mid-fight) no end would be seen, so show the guide now."""
        self.refs = fight_refs(cfg)
        if not self.refs:
            self.streak = {"start": 0, "end": 0}
            self.release()

    def release(self):
        if self.in_fight:
            run_hook("end")
        self.in_fight = False
        if self.auto_hidden:
            ganymede_set_hidden(False)
            self.auto_hidden = False

    def tick(self):
        for kind, (region, ref) in self.refs.items():
            d = phash(shot(region)) - ref
            self.streak[kind] = self.streak[kind] + 1 if d <= FIGHT_HASH_MAX else 0
            if self.debug:
                log(f"fight {kind} d={d} streak={self.streak[kind]}")
            # Act once per appearance of a marker, on its confirming tick.
            if self.streak[kind] != FIGHT_CONFIRM:
                continue
            if kind == "start":
                # Also when a fight is still open: its end screen was closed
                # too fast to be seen, and this is the next one.
                self.in_fight = True
                run_hook("start")
                if ganymede_visible():
                    ganymede_set_hidden(True)
                    self.auto_hidden = True
                log(f"fight start -> hide (auto_hidden={self.auto_hidden})")
            elif self.in_fight:
                self.release()
                log("fight end -> show")


def cmd_run(args):
    cfg = load_cfg()
    can_swap = "region" in cfg and cfg.get("hashes")
    if not can_swap and (args.no_fight or not fight_refs(cfg)):
        require_region(cfg)
        sys.exit(f"No learned hashes. Run: {sys.argv[0]} learn <Name> per character.")
    if not can_swap:
        print("Turn swap not calibrated: only watching the fight markers.")

    # Explicit --characters overrides the SoT; otherwise the roster is the
    # active team from team.json, re-read each rescan so live edits apply.
    override = set(n.lower() for n in args.characters) if args.characters else None

    def current_roster():
        if override is not None:
            return override
        names = load_roster()
        return set(names) if names else None

    windows = discover(current_roster())
    if not windows:
        print(
            f"No Dofus windows yet — waiting (rescan every {RESCAN_S:.0f}s).",
            flush=True,
        )
    else:
        print(f"Refs={list(cfg.get('hashes', {}))}  Windows={list(windows)}", flush=True)

    if args.debug:
        OUT.mkdir(exist_ok=True)

    # The menu stops the detector with SIGTERM; leave the loop normally so a
    # guide hidden for the current fight comes back.
    def stop(*_):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, stop)
    fight = FightWatch(args.debug)
    try:
        watch(args, current_roster, fight)
    except KeyboardInterrupt:
        pass
    finally:
        fight.release()


def watch(args, current_roster, fight):
    region, refs, windows = None, {}, {}
    last_swap = 0.0
    next_rescan = 0.0
    while True:
        try:
            now = time.time()
            if now >= next_rescan:
                # Everything is re-read, so team edits, `learn`, `calibrate`
                # and `mark` take effect without a restart.
                windows = discover(current_roster())
                cfg = load_cfg()
                region = cfg.get("region")
                refs = {
                    n: imagehash.hex_to_hash(v)
                    for n, v in cfg.get("hashes", {}).items()
                }
                if not args.no_fight:
                    fight.reload(cfg)
                next_rescan = now + RESCAN_S

            if not active_is_dofus():
                if args.debug:
                    log("idle (no Dofus focused)")
                time.sleep(IDLE_POLL)
                continue

            # Ahead of the pill's own checks below, so a dark or empty pill
            # region never skips fight detection.
            fight.tick()

            if not region or not refs:
                time.sleep(POLL)
                continue

            img = shot(region)
            bright = avg_brightness(img)

            if args.debug:
                img.save(OUT / "last.png")

            if bright < MIN_BRIGHTNESS:
                if args.debug:
                    log(f"dark avg={bright:.1f}")
                time.sleep(POLL)
                continue

            h = phash(img)
            scored = sorted(((n, h - r) for n, r in refs.items()), key=lambda kv: kv[1])
            best_name, best_d = scored[0]
            second_d = scored[1][1] if len(scored) > 1 else 999  # runner-up gap
            if args.debug:
                top = ", ".join(f"{n}={d}" for n, d in scored[:3])
                log(f"avg={bright:5.1f} {top}")

            if (
                best_d <= HASH_MAX
                and (second_d - best_d) >= HASH_MARGIN
                and best_name in windows
                and (now - last_swap) >= DEBOUNCE_S
            ):
                log(f"-> {best_name} (d={best_d})")
                if not args.dry_run:
                    focus_title(windows[best_name])
                last_swap = now

            time.sleep(POLL)
        except Exception as e:
            print(f"err: {e}", file=sys.stderr)
            time.sleep(1)


USAGE = """\
Dofus auto turn-swap detector (Hyprland, phash-based).

Watches the on-screen current-actor popup and focuses the matching Dofus window.

WORKFLOW (one-time per machine / resolution / popup design):
  1. dofus-swap calibrate
       Drag tight box around the name pill (just "Iop"-style text).
  2. dofus-swap learn <Name>      # while that char's popup is visible
       Repeat for every character on the roster. Hashes accumulate.
  3. dofus-swap learned           # verify which chars are stored
  4. dofus-swap inspect           # while popup visible: should show d≈0
  5. dofus-swap run [--characters N1 N2 ...] [--debug] [--dry-run] [--no-fight]
       Detector loop. Filter by roster. Survives Dofus restarts.

FIGHT DETECTION (optional, hides/shows Ganymède for the length of a fight):
  dofus-swap mark start    # slurp around the green "CHOOSE CHALLENGES" button
  dofus-swap mark end      # slurp around the purple "Fight Over" banner
  dofus-swap unmark start|end|all
  dofus-swap check         # is a marker on screen right now?
  dofus-swap fight on|off|toggle   # switch hiding, keep the markers
       Also bound to SUPER+d f s/e/c/i/t. One-shot edge-triggered: a fight
       start hides Ganymède only if it was visible, and a fight end (or
       stopping the detector) shows it back only if THIS run hid it.
       Works without steps 1 and 2. --no-fight disables it for one run.

OTHER:
  dofus-swap list                 # show Dofus windows seen by hyprctl

NOTES:
  * Re-running calibrate with a different region CLEARS all learned hashes
    (different pixels = different phash). Re-learn every char. It asks first,
    as does re-learning a character; --yes skips the question. The previous
    calibration is kept as swap.json.bak.
  * Same applies if game resolution / scaling changes.
  * Config lives at $XDG_STATE_HOME/dofus-hypr/swap.json
  * Debug grabs go to /tmp/dofus-swap/
"""


def main():
    # Line-buffer so `run --debug` piped to a log streams live (block buffering
    # otherwise hides ticks until an 8KB buffer fills).
    sys.stdout.reconfigure(line_buffering=True)
    ap = argparse.ArgumentParser(
        prog="dofus-swap",
        description="Dofus auto turn-swap (template match).",
        epilog=USAGE,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = ap.add_subparsers(dest="cmd", required=True)
    yes = argparse.ArgumentParser(add_help=False)
    yes.add_argument("--yes", action="store_true", help="Replace without asking.")
    sub.add_parser(
        "calibrate",
        parents=[yes],
        help="Pick popup name region with slurp (clears learned hashes; asks first).",
    )
    pl = sub.add_parser(
        "learn",
        parents=[yes],
        help="Capture reference hash for one character (popup must be visible).",
    )
    pl.add_argument("name", help="Character name, e.g. Iop.")
    sub.add_parser("learned", help="Print stored hashes.")
    sub.add_parser("list", help="Show detected Dofus windows.")
    sub.add_parser(
        "inspect", help="One-shot capture; print phash + distance to each learned char."
    )
    pr = sub.add_parser("run", help="Detector loop. Use Ctrl-C to stop.")
    pr.add_argument(
        "--characters",
        nargs="+",
        default=None,
        help="Override roster filter (default: active team from team.json).",
    )
    pr.add_argument(
        "--debug",
        action="store_true",
        help="Verbose ticks; dump last grab to /tmp/dofus-swap/.",
    )
    pr.add_argument(
        "--dry-run", action="store_true", help="Detect only, do not focus windows."
    )
    pr.add_argument(
        "--no-fight",
        action="store_true",
        help="Disable fight-start/end Ganymède detection.",
    )
    pm = sub.add_parser(
        "mark", help="Capture a fight-start/end screen marker (marker must be visible)."
    )
    pm.add_argument("kind", choices=["start", "end"])
    pu = sub.add_parser("unmark", help="Clear a fight marker.")
    pu.add_argument("kind", choices=["start", "end", "all"])
    pf = sub.add_parser("fight", help="Switch hiding Ganymède in fights.")
    pf.add_argument("state", choices=["on", "off", "toggle"])
    sub.add_parser("check", help="Compare the screen with the fight markers.")
    args = ap.parse_args()
    {
        "calibrate": cmd_calibrate,
        "learn": cmd_learn,
        "learned": cmd_learned,
        "list": cmd_list,
        "inspect": cmd_inspect,
        "run": cmd_run,
        "mark": cmd_mark,
        "unmark": cmd_unmark,
        "fight": cmd_fight,
        "check": cmd_check,
    }[args.cmd](args)


if __name__ == "__main__":
    main()
