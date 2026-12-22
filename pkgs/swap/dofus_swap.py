#!/usr/bin/env python3
"""Dofus auto turn-swap (Hyprland), template-matching variant.

Watches the on-screen "current actor" popup, hashes the name region with phash,
matches against per-character reference hashes captured via `learn`, then
focuses the matching window:
    animations off -> focus by title + bring_to_top -> animations on
Dofus clients form one Hyprland group; focusing a member by title raises its
tab within the group, the same way the F-key walk does.

Workflow:
    ./dofus_swap.py calibrate                    # slurp tight box around name pill
    ./dofus_swap.py learn Iop             # while Iop popup visible
    ./dofus_swap.py learn Cra                  # repeat per char...
    ./dofus_swap.py run                          # detector
"""

import argparse, io, json, os, re, subprocess, sys, time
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


def pick_region():
    raw = subprocess.run(["slurp"], capture_output=True, text=True).stdout.strip()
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


def require_region(cfg):
    if "region" not in cfg:
        sys.exit(f"No region. Run: {sys.argv[0]} calibrate")
    return cfg["region"]


def cmd_calibrate(args):
    print("Drag rectangle TIGHTLY around just the name pill (e.g. just 'Iop').")
    cfg = load_cfg()
    old = cfg.get("region")
    cfg["region"] = pick_region()
    save_cfg(cfg)
    print(f"Saved region={cfg['region']}")
    if old and old != cfg["region"] and cfg.get("hashes"):
        print(
            f"WARNING: region changed (was {old}). Existing hashes "
            f"({list(cfg['hashes'])}) are now stale — re-run "
            f"`{sys.argv[0]} learn <Name>` for every character."
        )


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


def cmd_run(args):
    cfg = load_cfg()
    region = require_region(cfg)
    if not cfg.get("hashes"):
        sys.exit(f"No learned hashes. Run: {sys.argv[0]} learn <Name> per character.")

    # Reference hashes, re-read each rescan so a `learn` while the detector is
    # running takes effect without a restart (they used to be frozen at startup,
    # so a re-learned character kept missing until the loop was restarted).
    def load_refs():
        raw = load_cfg().get("hashes", {})
        return {n: imagehash.hex_to_hash(v) for n, v in raw.items()}

    refs = load_refs()

    # Explicit --characters overrides the SoT; otherwise the roster is the
    # active team from team.json, re-read each rescan so live edits apply.
    override = set(n.lower() for n in args.characters) if args.characters else None

    def current_roster():
        if override is not None:
            return override
        names = load_roster()
        return set(names) if names else None

    roster = current_roster()
    windows = discover(roster)
    if not windows:
        print(
            f"No Dofus windows yet — waiting (rescan every {RESCAN_S:.0f}s).",
            flush=True,
        )
    else:
        active = [n for n in refs if n in windows]
        print(
            f"Refs={list(refs)}  Windows={list(windows)}  Active={active}", flush=True
        )

    last = None
    last_swap = 0.0
    next_rescan = 0.0
    debug_dir = Path("/tmp/dofus-swap")
    if args.debug:
        debug_dir.mkdir(exist_ok=True)

    # Fight detection: one global state machine (all 8 clients are the same
    # fight), edge-triggered one-shot actions, never a toggle. `fight_refs`
    # is re-read every RESCAN_S alongside the roster/hashes, so a `mark` made
    # while this loop runs applies live.
    def load_fight_refs():
        raw = load_cfg().get("fight", {})
        out = {}
        for kind, marker in raw.items():
            try:
                out[kind] = (marker["region"], imagehash.hex_to_hash(marker["hash"]))
            except Exception:
                pass
        # Both or nothing: a start without an end would hide the guide with
        # no way to bring it back.
        return out if {"start", "end"} <= out.keys() else {}

    fight_refs = load_fight_refs() if not args.no_fight else {}
    in_fight = False
    auto_hidden = False
    fight_streak = {"start": 0, "end": 0}

    while True:
        try:
            now = time.time()
            if now >= next_rescan:
                roster = current_roster()  # pick up live team edits from the UI
                windows = discover(roster)
                refs = load_refs()  # pick up characters (re-)learned since startup
                if not args.no_fight:
                    fight_refs = load_fight_refs()  # pick up a live `mark`
                next_rescan = now + RESCAN_S

            if not active_is_dofus():
                if args.debug:
                    print(f"[{time.strftime('%H:%M:%S')}] idle (no Dofus focused)")
                time.sleep(IDLE_POLL)
                continue

            # Checked every tick a Dofus window is focused, ahead of the
            # pill's own brightness/early-continue checks below, so a dark
            # or empty pill region never skips fight detection.
            if fight_refs:
                for kind, (marker_region, ref_hash) in fight_refs.items():
                    d = phash(shot(marker_region)) - ref_hash
                    matched = d <= FIGHT_HASH_MAX
                    fight_streak[kind] = fight_streak[kind] + 1 if matched else 0
                    if args.debug:
                        print(
                            f"[{time.strftime('%H:%M:%S')}] fight {kind} d={d} streak={fight_streak[kind]}"
                        )
                    confirmed = fight_streak[kind] >= FIGHT_CONFIRM
                    if kind == "start" and confirmed and not in_fight:
                        in_fight = True
                        # Only a guide this run hid is shown again at the end.
                        auto_hidden = ganymede_visible()
                        if auto_hidden:
                            ganymede_set_hidden(True)
                        print(
                            f"[{time.strftime('%H:%M:%S')}] fight start -> hide (auto_hidden={auto_hidden})"
                        )
                    elif kind == "end" and confirmed and in_fight:
                        in_fight = False
                        if auto_hidden:
                            ganymede_set_hidden(False)
                            auto_hidden = False
                        print(f"[{time.strftime('%H:%M:%S')}] fight end -> show")

            img = shot(region)
            bright = avg_brightness(img)

            if args.debug:
                img.save(debug_dir / "last.png")

            if bright < MIN_BRIGHTNESS:
                if args.debug:
                    print(f"[{time.strftime('%H:%M:%S')}] dark avg={bright:.1f}")
                time.sleep(POLL)
                continue

            h = phash(img)
            scored = sorted(((n, h - r) for n, r in refs.items()), key=lambda kv: kv[1])
            best_name, best_d = scored[0]
            second_d = scored[1][1] if len(scored) > 1 else 999  # runner-up gap
            if args.debug:
                top = ", ".join(f"{n}={d}" for n, d in scored[:3])
                print(
                    f"[{time.strftime('%H:%M:%S')}] avg={bright:5.1f} {top}", flush=True
                )

            if (
                best_d <= HASH_MAX
                and (second_d - best_d) >= HASH_MARGIN
                and best_name in windows
                and (now - last_swap) >= DEBOUNCE_S
            ):
                print(f"[{time.strftime('%H:%M:%S')}] -> {best_name} (d={best_d})")
                if not args.dry_run:
                    focus_title(windows[best_name])
                last_swap = now

            time.sleep(POLL)
        except KeyboardInterrupt:
            return
        except Exception as e:
            print(f"err: {e}", file=sys.stderr)
            time.sleep(1)


USAGE = """\
Dofus auto turn-swap detector (Hyprland, phash-based).

Watches the on-screen current-actor popup and focuses the matching Dofus window.

WORKFLOW (one-time per machine / resolution / popup design):
  1. ./dofus_swap.py calibrate
       Drag tight box around the name pill (just "Iop"-style text).
  2. ./dofus_swap.py learn <Name>      # while that char's popup is visible
       Repeat for every character on the roster. Hashes accumulate.
  3. ./dofus_swap.py learned           # verify which chars are stored
  4. ./dofus_swap.py inspect           # while popup visible: should show d≈0
  5. ./dofus_swap.py run [--characters N1 N2 ...] [--debug] [--dry-run] [--no-fight]
       Detector loop. Filter by roster. Survives Dofus restarts.

FIGHT DETECTION (optional, hides/shows Ganymède for the length of a fight):
  ./dofus_swap.py mark start    # slurp around the green "CHOOSE CHALLENGES" button
  ./dofus_swap.py mark end      # slurp around the purple "Fight Over" banner
  ./dofus_swap.py unmark start|end|all
       Also bound to SUPER+d f s/e/c. One-shot edge-triggered: a fight start
       hides Ganymède only if it was visible, and a fight end shows it back
       only if THIS run hid it. --no-fight disables the check.

OTHER:
  ./dofus_swap.py list                 # show Dofus windows seen by hyprctl

NOTES:
  * Re-running calibrate with a different region INVALIDATES all learned
    hashes (different pixels = different phash). Re-learn every char.
  * Same applies if game resolution / scaling changes.
  * Config lives at $XDG_STATE_HOME/dofus-hypr/swap.json
  * Debug grabs go to /tmp/dofus-swap/
"""


def main():
    # Line-buffer so `run --debug` piped to a log streams live (block buffering
    # otherwise hides ticks until an 8KB buffer fills).
    sys.stdout.reconfigure(line_buffering=True)
    ap = argparse.ArgumentParser(
        description="Dofus auto turn-swap (template match).",
        epilog=USAGE,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser(
        "calibrate",
        help="Pick popup name region with slurp (invalidates learned hashes).",
    )
    pl = sub.add_parser(
        "learn",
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
    }[args.cmd](args)


if __name__ == "__main__":
    main()
