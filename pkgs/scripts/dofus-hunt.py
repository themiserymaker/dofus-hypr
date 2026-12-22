#!/usr/bin/env python3
"""Dofus treasure hunt solver over the DofusDB API.

    dofus-hunt [X Y] [--lang fr|en|de|es|pt]

A REPL: paste the step's start ([22,-23]), then type a direction (u/d/l/r)
with optional clue text. fzf picks among the clues DofusDB knows in that
direction; the match's /travel is copied and becomes the new position.

Overrides (tests): DOFUS_HUNT_API, DOFUS_HUNT_COPY, DOFUS_HUNT_FZF.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import unicodedata
import urllib.error
import urllib.request

try:
    import readline  # noqa: F401  line editing and history in input()
except ImportError:
    pass

API = os.environ.get("DOFUS_HUNT_API", "https://api.dofusdb.fr/treasure-hunt")
COPY = os.environ.get("DOFUS_HUNT_COPY", "wl-copy")
FZF = os.environ.get("DOFUS_HUNT_FZF", shutil.which("fzf") or "")
LANGS = ("fr", "en", "de", "es", "pt")

# Direction word -> (API code, arrow shown in the prompt).
DIRECTIONS = {}
for code, arrow, words in (
    (0, "→", ("r", "right", "e", "east")),
    (2, "↓", ("d", "down", "s", "south")),
    (4, "←", ("l", "left", "w", "west")),
    (6, "↑", ("u", "up", "n", "north")),
):
    for word in words:
        DIRECTIONS[word] = (code, arrow)

# "[22,-23]", "22 -23", "pos 22,-23", "Start [22,-23]" all set the position.
POSITION = re.compile(
    r"^(?:pos|start)?\s*\[?\s*(-?\d+)\s*[, ]\s*(-?\d+)\s*\]?$", re.IGNORECASE
)

TTY = sys.stdout.isatty()


def paint(code, text):
    return f"\033[{code}m{text}\033[0m" if TTY else text


def dim(text):
    return paint("2", text)


def green(text):
    return paint("32", text)


def accent(text):
    return paint("35", text)


def warn(text):
    print(paint("33", f"  ! {text}"))


def normalize(text):
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return " ".join(text.lower().split())


def copy_to_clipboard(text):
    """Copy via wl-copy; True on success."""
    try:
        # wl-copy forks a server that keeps serving the clipboard; detach its stdio so we don't block on it
        subprocess.run(
            [COPY, text],
            check=True,
            timeout=5,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return True
    except (OSError, subprocess.SubprocessError):
        return False


def fetch_maps(x, y, code):
    """Maps in that direction from (x, y), nearest first."""
    url = f"{API}?x={x}&y={y}&direction={code}&$limit=50"
    req = urllib.request.Request(url, headers={"User-Agent": "dofus-hunt"})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            maps = json.load(resp)["data"]
    except urllib.error.HTTPError as err:
        if err.code == 404:  # the API answers 404 when no maps exist in that direction
            return []
        raise
    return sorted(maps, key=lambda m: abs(m["posX"] - x) + abs(m["posY"] - y))


def poi_name(poi, lang):
    return poi["name"].get(lang) or poi["name"].get("fr", "?")


def find_clue(maps, clue):
    """First map with a POI matching the clue in any language, as (map, poi)."""
    query = normalize(clue)
    for m in maps:
        for poi in m["pois"]:
            if any(query in normalize(poi["name"].get(lang, "")) for lang in LANGS):
                return m, poi
    return None, None


def pick_clue(maps, lang, query, arrow):
    """Pick a clue with fzf, nearest map per name. Returns (map, poi) or (None, None)."""
    by_name, lines = {}, []
    for m in maps:
        for poi in m["pois"]:
            name = poi_name(poi, lang)
            if name not in by_name:
                by_name[name] = (m, poi)
                lines.append(f"{name}\t[{m['posX']},{m['posY']}]")
    # --select-1 skips the UI when the typed text already narrows to one clue
    proc = subprocess.run(
        [
            FZF,
            "--no-multi",
            "--select-1",
            "--exit-0",
            "--delimiter=\t",
            "--tiebreak=begin",
            "--height=~60%",
            f"--query={query}",
            f"--prompt={arrow} ",
        ],
        check=False,
        input="\n".join(lines),
        stdout=subprocess.PIPE,
        text=True,
    )
    if proc.returncode != 0:
        return None, None
    return by_name[proc.stdout.split("\t")[0]]


def report(found, poi, lang):
    """Print and copy the /travel for a found map; returns its (x, y)."""
    x, y = found["posX"], found["posY"]
    travel = f"/travel {x},{y}"
    copied = copy_to_clipboard(travel)
    print(f"  {green('✓')} {poi_name(poi, lang)}")
    print(
        f"    {accent(travel)}  {dim('copied') if copied else paint('33', 'not copied')}"
    )
    return x, y


def list_clues(maps, lang):
    for m in maps:
        where = f"[{m['posX']},{m['posY']}]"
        names = ", ".join(poi_name(p, lang) for p in m["pois"])
        print(f"  {dim(where)} {names}")


def step(x, y, word, clue, lang):
    """Resolve one direction + clue from (x, y); returns the new position or None."""
    code, arrow = DIRECTIONS[word]
    maps = fetch_maps(x, y, code)
    if not maps:
        warn("no clues that way")
        return None
    if FZF:
        found, poi = pick_clue(maps, lang, clue, arrow)
        return report(found, poi, lang) if found else None
    if not clue:
        list_clues(maps, lang)
        return None
    found, poi = find_clue(maps, clue)
    if not found:
        warn("no match in range")
        return None
    return report(found, poi, lang)


def prompt(pos, word):
    where = f"[{pos[0]},{pos[1]}]" if pos else "[start?]"
    arrow = DIRECTIONS[word][1] if word else "·"
    return f"{accent(where)} {arrow} " if TTY else f"{where} {arrow} "


def repl(pos, lang):
    """Read clues line by line, moving the current position after each match."""
    print(dim("u d l r [clue] · [x,y] new start · q quit"))
    word = None
    while True:
        try:
            line = input("\n" + prompt(pos, word)).strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return
        if not line:
            continue
        if line.lower() in ("q", "quit", "exit"):
            return

        match = POSITION.match(line)
        if match:
            pos = int(match[1]), int(match[2])
            continue

        head, _, rest = line.partition(" ")
        if head.lower() in DIRECTIONS:
            word, clue = head.lower(), rest.strip()
        else:
            clue = line
        if not pos:
            warn("paste the start first, e.g. [22,-23]")
            continue
        if not word:
            warn("start with a direction: u d l r")
            continue

        try:
            pos = step(*pos, word, clue, lang) or pos
        except OSError as err:
            warn(f"DofusDB: {err}")


def main():
    parser = argparse.ArgumentParser(
        prog="dofus-hunt",
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("x", type=int, nargs="?")
    parser.add_argument("y", type=int, nargs="?")
    parser.add_argument("--lang", choices=LANGS, default="en")
    args = parser.parse_args()
    repl((args.x, args.y) if args.y is not None else None, args.lang)


if __name__ == "__main__":
    main()
