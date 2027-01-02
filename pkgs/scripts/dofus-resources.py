#!/usr/bin/env python3
"""Items the open Ganymède guide asks for, times the size of your team.

    dofus-resources                 the whole guide, one line per item
    dofus-resources --step          only the step you are on, per quest
    dofus-resources --guide 131     another downloaded guide, by id or name
    dofus-resources --count 4       not the selected team's size
    dofus-resources --pick          a list to search (what the Dofus menu opens)

In the list: enter copies the item's name for the market search, ctrl-o opens
it on DofusDB, ctrl-s switches between guide and step, ctrl-r reads again.

Reads the guides and progress Ganymède keeps on disk; asks no server and
writes nothing. --lang, or DOFUS_LANG, sets the language of this tool; item names
follow the guide. Guides name what to gather in "setup" quest blocks. Later
blocks repeat those items as reminders, so a repeat is not added again.
"""

import argparse
import json
import os
import re
import shlex
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path

from dofus_terminal import _, add_language, normalize, use_language

CONFIG = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
GANYMEDE = CONFIG / "com.ganymede.ganymede-app"
STATE = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state")
TEAM = STATE / "dofus-hypr/team.json"

NUMBER = r"\d{1,3}(?:[ .\u00a0\u202f]\d{3})+(?!\d)|\d+"
# "4 ", "x4 ", "Droppez 4 x ": the number right before an item.
QUANTITY = re.compile(rf"(?<!\d)({NUMBER})\s*[x×]?\s*$", re.IGNORECASE)
# "(18 pour tout le guide)", "(18 for the whole guide)" right after one.
TOTAL = re.compile(rf"^\s*\(\s*({NUMBER})\b[^)]*\b(?:guide|gu[ií]a)\b[^)]*\)", re.IGNORECASE)
ALTERNATIVE = re.compile(r"\b(?:ou|or|o)\b", re.IGNORECASE)
LINE_TAGS = {"p", "li", "br", "div"}
VOID_TAGS = {"br", "img", "input", "hr"}

FRENCH = {
    "no guides in": "aucun guide dans",
    "several guides match": "plusieurs guides correspondent",
    "no such guide; downloaded": "guide introuvable ; téléchargés",
    "no guide opened yet; name one with --guide": "aucun guide ouvert ; indiquez-en un avec --guide",
    "or": "ou",
    "each": "par perso",
    "step": "étape",
    "guide": "guide",
    "whole guide": "guide entier",
    "No items here.": "Aucun objet ici.",
    "This guide has no list up front; try --step.": "Ce guide n'a pas de liste au début ; essayez --step.",
    "Other": "Autre",
    "enter copy name · ctrl-o DofusDB · ctrl-s guide/step · ctrl-r reload": (
        "entrée copier le nom · ctrl-o DofusDB · ctrl-s guide/étape · ctrl-r relire"
    ),
}


def number(text):
    return int(re.sub(r"\D", "", text))


def read_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


class Step(HTMLParser):
    """The items of one guide step, in order, each with its quest block."""

    def __init__(self, text):
        super().__init__()
        self.items = []
        self.stack = []  # (tag, what it is) of every open element
        self.quests = []  # (name, status) of the open quest blocks
        self.text = ""  # the line so far, since the last item on it
        self.last = None  # the last item on this line
        self.feed(text)
        self.close()
        self.end_line()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        kind = None
        if tag in LINE_TAGS:
            self.end_line()
        if attrs.get("data-type") == "quest-block":
            kind = "quest"
            self.quests.append((attrs.get("questname") or "", attrs.get("status")))
        elif attrs.get("data-type") == "custom-tag":
            kind = "tag"
            if attrs.get("type") == "item":
                self.item(attrs)
        if tag not in VOID_TAGS:
            self.stack.append((tag, kind))

    def handle_endtag(self, tag):
        if tag in LINE_TAGS:
            self.end_line()
        if all(open_tag != tag for open_tag, _kind in self.stack):
            return
        while self.stack:
            open_tag, kind = self.stack.pop()
            if kind == "quest":
                self.quests.pop()
            if open_tag == tag:
                return

    def handle_data(self, data):
        # A tag's own text is its name, which may hold digits.
        if all(kind != "tag" for _, kind in self.stack):
            self.text += data

    def item(self, attrs):
        before, after = self.text, self.last
        self.note_total()
        found = QUANTITY.search(before)
        quest, status = self.quests[-1] if self.quests else ("", None)
        self.last = {
            "id": attrs.get("dofusdbid") or "",
            "name": attrs.get("name") or "?",
            "quantity": number(found[1]) if found else None,
            "total": None,
            "either": after is not None and bool(ALTERNATIVE.search(before)),
            "quest": quest,
            "setup": status == "setup",
            "listed": any(tag == "li" for tag, _kind in self.stack),
        }
        self.items.append(self.last)
        self.text = ""

    def note_total(self):
        found = self.last and TOTAL.search(self.text)
        if found:
            self.last["total"] = number(found[1])

    def end_line(self):
        self.note_total()
        self.text, self.last = "", None


def key(item):
    return item["id"] or item["name"]


def step_needs(step):
    """What one step asks for, as written. Items only mentioned are left out."""
    needs = []
    for item in Step(step.get("web_text") or "").items:
        if item["quantity"] is None and item["setup"] and item["listed"]:
            item["quantity"] = 1
        if item["quantity"]:
            needs.append(item)
    return needs


def guide_needs(guide):
    """One entry per item over the whole guide, from its setup blocks."""
    totals, stated, listed_in = {}, {}, {}
    for index, step in enumerate(guide.get("steps") or []):
        seen_before = set(totals)
        for item in step_needs(step):
            if not item["setup"]:
                continue
            # A quest's first list counts; later ones only add unseen items.
            first = listed_in.setdefault(item["quest"], index)
            if first != index and key(item) in seen_before:
                continue
            if item["total"]:
                stated[key(item)] = item["total"]
            entry = totals.setdefault(key(item), {**item, "quantity": 0})
            entry["quantity"] += item["quantity"]
            entry["either"] = entry["either"] and item["either"]
    for name, total in stated.items():
        totals[name]["quantity"] = total  # the author's own sum
    return list(totals.values())


def profile():
    conf = read_json(GANYMEDE / "conf.json")
    for p in conf.get("profiles") or []:
        if p.get("id") == conf.get("profileInUse"):
            return p
    return {}


def guides():
    found = {}
    for path in sorted((GANYMEDE / "guides").rglob("*.json")):
        guide = read_json(path)
        if isinstance(guide, dict) and "steps" in guide:
            found.setdefault(guide.get("id"), guide)
    return found


def pick_guide(wanted):
    """The named guide, else the one last used in Ganymède's current profile."""
    found = guides()
    if not found:
        sys.exit(f"dofus-resources: {_('no guides in')} {GANYMEDE / 'guides'}")
    if wanted:
        if wanted.isdigit() and int(wanted) in found:
            return found[int(wanted)]
        matches = [g for g in found.values() if normalize(wanted) in normalize(g["name"])]
        if len(matches) == 1:
            return matches[0]
        names = "".join(f"\n  {g['id']}  {g['name']}" for g in matches or found.values())
        why = _("several guides match") if matches else _("no such guide; downloaded")
        sys.exit(f"dofus-resources: {why}:{names}")

    current = profile()
    # Written by Ganymède versions after 1.21.0; before, the newest progress is it.
    focused = read_json(GANYMEDE / "last_focused_guides.json").get(current.get("id"))
    if focused in found:
        return found[focused]
    used = [p for p in current.get("progresses") or [] if p.get("id") in found]
    if not used:
        sys.exit(f"dofus-resources: {_('no guide opened yet; name one with --guide')}")
    return found[max(used, key=lambda p: (p.get("updatedAt") or "")[:19])["id"]]


def current_step(guide):
    for progress in profile().get("progresses") or []:
        if progress.get("id") == guide["id"]:
            last = max(len(guide["steps"]) - 1, 0)
            return min(progress.get("currentStep") or 0, last)
    return 0


def team_size():
    team = read_json(TEAM)
    return len(team.get("teams", {}).get(team.get("selected"), [])) or 1


def rows(needs, count):
    """Tab separated: total, each, item, quest, DofusDB id."""
    for item in needs:
        name = (f"{_('or')} " if item["either"] else "") + item["name"]
        yield "\t".join(
            (str(item["quantity"] * count), str(item["quantity"]), name, item["quest"], item["id"])
        )


def table(args):
    """(header, rows) for the command line's guide, step and count."""
    guide = pick_guide(args.guide)
    count = args.count or team_size()
    if args.step:
        index = current_step(guide)
        where = f"{_('step')} {index + 1}"
        needs = step_needs(guide["steps"][index]) if guide["steps"] else []
    else:
        where = _("whole guide")
        needs = guide_needs(guide)
    header = f"{guide['name']} · {where} · x{count}"
    if not needs:
        why = "No items here." if args.step else "This guide has no list up front; try --step."
        header += f"\n{_(why)}"
    return header, list(rows(needs, count))


def show(args):
    header, lines = table(args)
    print(header)
    last_quest = None
    for line in lines:
        total, each, name, quest, _id = line.split("\t")
        if args.step and quest != last_quest:
            print(f"\n{quest or _('Other')}")
            last_quest = quest
        print(f"{total:>6}  {name}  ({each} {_('each')})")


def feed(args):
    """Rows for the picker: header lines first, then aligned columns."""
    header, lines = table(args)
    title, _sep, hint = header.partition("\n")
    print(f"\t\t{title}")
    print(f"\t\t{hint or _('enter copy name · ctrl-o DofusDB · ctrl-s guide/step · ctrl-r reload')}")
    for line in lines:
        total, each, name, quest, ident = line.split("\t")
        plain = name.removeprefix(f"{_('or')} ")
        tail = f"  {quest}" if args.step else ""
        print(f"{plain}\t{ident}\t{total:>6}  {name}  ({each} {_('each')}){tail}")


def picker(args):
    me = [sys.executable, os.path.abspath(__file__), "--feed", "--lang", args.lang]
    if args.guide:
        me += ["--guide", args.guide]
    if args.count:
        me += ["--count", str(args.count)]
    whole, step = shlex.join(me), shlex.join([*me, "--step"])
    first, other = (step, whole) if args.step else (whole, step)
    guide_prompt, step_prompt = f"{_('guide')}> ", f"{_('step')}> "
    # The prompt is the switch's memory: fzf keeps no variables of its own.
    here, there = (step_prompt, guide_prompt) if args.step else (guide_prompt, step_prompt)
    now = f'[ "$FZF_PROMPT" = {shlex.quote(here)} ]'
    switch = (
        f"{now} && echo {shlex.quote(f'change-prompt({there})+reload:{other}')}"
        f" || echo {shlex.quote(f'change-prompt({here})+reload:{first}')}"
    )
    reload = f"if {now}; then {first}; else {other}; fi"
    # Run once here, so a missing guide is an error and not an empty list.
    listing = subprocess.run([*me, *(["--step"] if args.step else [])], capture_output=True, text=True)
    if listing.returncode:
        sys.exit(listing.stderr.strip())
    subprocess.run(
        [
            "fzf",
            "--with-shell=sh -c",  # the login shell may be fish
            "--no-multi",
            "--no-sort",
            "--layout=reverse",
            "--delimiter=\t",
            "--with-nth=3",
            "--header-lines=2",
            f"--prompt={here}",
            "--bind=enter:execute-silent(wl-copy -- {1} >/dev/null 2>&1)",
            f"--bind=ctrl-o:execute-silent(xdg-open https://dofusdb.fr/{args.lang}/database/object/{{2}} >/dev/null 2>&1)",
            f"--bind=ctrl-s:transform:{switch}",
            f"--bind=ctrl-r:reload:{reload}",
        ],
        input=listing.stdout,
        text=True,
        check=False,
    )


def positive(text):
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return value


def main():
    parser = argparse.ArgumentParser(
        prog="dofus-resources",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--step", action="store_true")
    parser.add_argument("--guide")
    parser.add_argument("--count", type=positive)
    parser.add_argument("--pick", action="store_true")
    parser.add_argument("--feed", action="store_true", help=argparse.SUPPRESS)
    add_language(parser)
    args = parser.parse_args()
    use_language(args.lang, {"fr": FRENCH})
    (picker if args.pick else feed if args.feed else show)(args)


if __name__ == "__main__":
    main()
