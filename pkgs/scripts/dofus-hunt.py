#!/usr/bin/env python3
"""Dofus treasure hunt solver over the DofusDB API.

    dofus-hunt [X Y] [--lang fr|en|de|es|pt]

A REPL: paste the step's start ([22,-23]), then type a direction (u/d/l/r)
with optional clue text, or press an arrow, before or after typing the clue.
--lang, or DOFUS_LANG, sets the language of the clues;
French by default. fzf picks among the clues DofusDB knows in that
direction; the match's /travel is copied and becomes the new position.

Overrides (tests): DOFUS_HUNT_API, DOFUS_HUNT_COPY, DOFUS_HUNT_FZF.
"""

import argparse
import json
import os
import shutil
import subprocess
import urllib.error
import urllib.request

from dofus_terminal import (
    LANGS,
    POSITION,
    TTY,
    _,
    accent,
    add_language,
    dim,
    localized,
    normalize,
    travel,
    use_language,
    warn,
)

try:
    import readline  # line editing and history in input()
except ImportError:
    readline = None

API = os.environ.get("DOFUS_HUNT_API", "https://api.dofusdb.fr/treasure-hunt")
FZF = os.environ.get("DOFUS_HUNT_FZF", shutil.which("fzf") or "")

# Direction word -> (API code, arrow shown in the prompt). "d" is down in every
# language: "droite" has to be written out, or typed as "r".
DIRECTIONS = {}
for code, arrow, words in (
    (0, "→", ("r", "right", "droite", "e", "east")),
    (2, "↓", ("d", "down", "bas", "b", "s", "south")),
    (4, "←", ("l", "left", "gauche", "g", "w", "west")),
    (6, "↑", ("u", "up", "haut", "h", "n", "north")),
):
    for word in words:
        DIRECTIONS[word] = (code, arrow)
FRENCH = {
    "copied": "copié",
    "not copied": "non copié",
    "no clues that way": "aucun indice par là",
    "no match in range": "aucun indice correspondant à portée",
    "paste the start first, e.g. [22,-23]": "collez d'abord le départ, ex. [22,-23]",
    "start with a direction: u d l r": "commencez par une direction : flèche ou h b g r",
    "arrow or u d l r [clue] · [x,y] new start · q quit": "flèche ou h b g r [indice] · [x,y] départ · q quitter",
    "start?": "départ ?",
}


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
            name = localized(poi["name"], lang)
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
    travel(x, y, localized(poi["name"], lang))
    return x, y


def list_clues(maps, lang):
    for m in maps:
        where = f"[{m['posX']},{m['posY']}]"
        names = ", ".join(localized(p["name"], lang) for p in m["pois"])
        print(f"  {dim(where)} {names}")


def step(x, y, word, clue, lang):
    """Resolve one direction + clue from (x, y); returns the new position or None."""
    code, arrow = DIRECTIONS[word]
    maps = fetch_maps(x, y, code)
    if not maps:
        warn(_("no clues that way"))
        return None
    if FZF:
        found, poi = pick_clue(maps, lang, clue, arrow)
        return report(found, poi, lang) if found else None
    if not clue:
        list_clues(maps, lang)
        return None
    found, poi = find_clue(maps, clue)
    if not found:
        warn(_("no match in range"))
        return None
    return report(found, poi, lang)


def prompt(pos, word):
    where = f"[{pos[0]},{pos[1]}]" if pos else f"[{_('start?')}]"
    arrow = DIRECTIONS[word][1] if word else "·"
    return f"{accent(where)} {arrow} " if TTY else f"{where} {arrow} "


def bind_arrows():
    """An arrow puts its direction before the typed clue and enters the line.

    That gives up the arrows for history and for moving within the line: ctrl-p,
    ctrl-b and ctrl-f still do that.
    """
    if not readline:
        return
    for end, word in (("A", "u"), ("B", "d"), ("C", "r"), ("D", "l")):
        for start in ("[", "O"):  # the terminal's two cursor key modes
            readline.parse_and_bind(f'"\\e{start}{end}": "\\C-a{word} \\C-m"')


def repl(pos, lang):
    """Read clues line by line, moving the current position after each match."""
    print(dim(_("arrow or u d l r [clue] · [x,y] new start · q quit")))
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

        head, _sep, rest = line.partition(" ")
        if head.lower() in DIRECTIONS:
            word, clue = head.lower(), rest.strip()
        else:
            clue = line
        if not pos:
            warn(_("paste the start first, e.g. [22,-23]"))
            continue
        if not word:
            warn(_("start with a direction: u d l r"))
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
    add_language(parser)
    args = parser.parse_args()
    use_language(args.lang, {"fr": FRENCH})
    bind_arrows()
    repl((args.x, args.y) if args.y is not None else None, args.lang)


if __name__ == "__main__":
    main()
