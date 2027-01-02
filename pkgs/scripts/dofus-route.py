#!/usr/bin/env python3
"""Gathering routes: where a resource grows, and the next place to go.

    dofus-route [--lang fr|en|de|es|pt]

Choose resources once, then press enter for each hop: the places are listed
nearest first, and the one you pick is copied as /travel and becomes your
position. Places you were at move to the end and show how often (x2), so enter
twice always leads to the nearest place visited least. The route survives
closing the window; visits are forgotten after six hours without a hop.

    (enter)      next place
    r [name]     choose resources: tab marks several, or "r iron, tin"
    a [name]     add resources to the chosen ones
    [x,y]        where you are now
    + [name] [n] save a resource at your position, n of it
    - [name]     remove it there; without a name, all of the route's
    z            undo the last hop
    n            forget the visits
    maj          fetch DofusDB's positions again
    ?  q         help, quit

Positions come from DofusDB, fetched once per resource and kept. What you save
or remove is stored apart from them, in $XDG_DATA_HOME/dofus-hypr/places.json,
and always wins.

Overrides (tests): DOFUS_DB_API, DOFUS_HUNT_COPY, DOFUS_HUNT_FZF.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import time
import urllib.parse
import urllib.request
from collections import Counter
from pathlib import Path

from dofus_terminal import (
    LANGS,
    POSITION,
    TTY,
    _,
    add_language,
    dim,
    localized,
    normalize,
    travel,
    use_language,
    warn,
)

try:
    import readline  # noqa: F401  line editing and history in input()
except ImportError:
    pass

API = os.environ.get("DOFUS_DB_API", "https://api.dofusdb.fr")
FZF = os.environ.get("DOFUS_HUNT_FZF", shutil.which("fzf") or "")
PAGE = 50  # the most DofusDB returns at once
SESSION = 6 * 3600  # seconds without a hop until visits are forgotten
TWELVE = 1  # worldMap of the World of Twelve; Incarnam and others have their own


def base(variable, fallback):
    return Path(os.environ.get(variable) or Path.home() / fallback) / "dofus-hypr"


PLACES = base("XDG_DATA_HOME", ".local/share") / "places.json"
ROUTE = base("XDG_STATE_HOME", ".local/state") / "route.json"
CACHE = base("XDG_CACHE_HOME", ".cache") / "harvest.json"

FRENCH = {
    "copied": "copié",
    "not copied": "non copié",
    "enter next · r choose · a add · [x,y] position · + - save/remove · z undo · ? help · q quit": (
        "entrée suivant · r choisir · a ajouter · [x,y] position · + - noter/retirer · z annuler · ? aide · q quitter"
    ),
    "tab marks several, enter takes them": "tab en marque plusieurs, entrée valide",
    "position?": "position ?",
    "choose resources first: r": "choisissez d'abord des ressources : r",
    "no known place for these": "aucun lieu connu pour ces ressources",
    "visits forgotten": "visites oubliées",
    "round": "tour",
    "not known": "inconnu",
    "nothing to undo": "rien à annuler",
    "back at": "retour en",
    "set your position first, e.g. [22,-23]": "indiquez d'abord votre position, ex. [22,-23]",
    "which resource? e.g. + iron 3": "quelle ressource ? ex. + fer 3",
    "saved": "enregistré",
    "removed": "retiré",
    "not known here": "inconnu ici",
    "place(s)": "lieu(x)",
    "DofusDB positions updated": "positions DofusDB mises à jour",
    "fetching positions from DofusDB…": "récupération des positions sur DofusDB…",
    "unreachable; only what is stored here": "injoignable ; seulement ce qui est enregistré ici",
    "inside": "intérieur",
    "resources": "ressources",
    "next": "suivant",
    "unknown command; ? for help": "commande inconnue ; ? pour l'aide",
    "cannot read": "illisible :",
    "HELP": """\
  entrée       lieu suivant, le plus proche d'abord
  r [nom]      choisir les ressources : tab en marque plusieurs, ou « r fer, or »
  a [nom]      ajouter des ressources à celles choisies
  [x,y]        votre position actuelle
  + [nom] [n]  enregistrer une ressource ici, en quantité n
  - [nom]      la retirer d'ici ; sans nom, toutes celles du tour
  z            annuler le dernier déplacement
  n            oublier les visites
  maj          récupérer à nouveau les positions de DofusDB
  q            quitter""",
}
ENGLISH_HELP = """\
  enter        next place, nearest first
  r [name]     choose resources: tab marks several, or "r iron, tin"
  a [name]     add resources to the chosen ones
  [x,y]        where you are now
  + [name] [n] save a resource here, n of it
  - [name]     remove it here; without a name, all of the route's
  z            undo the last hop
  n            forget the visits
  maj          fetch DofusDB's positions again
  q            quit"""


def load(path, empty):
    """The stored object; a damaged file stops the program, so it is not overwritten."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return empty
    except (OSError, ValueError) as err:
        raise SystemExit(f"dofus-route: {_('cannot read')} {path}: {err}") from err
    return {**empty, **data}


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(".tmp")
    partial.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    partial.replace(path)


def fetch(service, *query):
    """Every record of a DofusDB query, page by page."""
    records = []
    while True:
        pairs = [*query, ("$limit", PAGE), ("$skip", len(records))]
        url = f"{API}/{service}?{urllib.parse.urlencode(pairs)}"
        req = urllib.request.Request(url, headers={"User-Agent": "dofus-route"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            page = json.load(resp)
        records += page["data"]
        if not page["data"] or len(records) >= page["total"]:
            return records


def spot(world, x, y):
    return f"{world}:{x},{y}"


class Atlas:
    """Where resources are: DofusDB's maps with your own changes on top.

    A resource is known by its DofusDB item id, or by its name when it is one
    of your own that DofusDB does not list.
    """

    def __init__(self, lang):
        self.lang = lang
        self.cache = load(CACHE, {"names": {}, "areas": {}, "maps": {}})
        self.own = load(PLACES, {"saved": {}, "removed": {}})

    def load_names(self):
        if self.cache["names"]:
            return
        print(dim(_("fetching positions from DofusDB…")))
        names = {}
        for skill in fetch("skills", ("gatheredRessourceItem[$gt]", 0)):
            item = skill.get("item")
            if item:
                names[str(item["id"])] = {k: item["name"][k] for k in LANGS if k in item["name"]}
        self.cache["names"] = names
        save(CACHE, self.cache)
        self.adopt_own_names()

    def adopt_own_names(self):
        """Names saved while DofusDB was out of reach become its resources."""
        by_name = {
            normalize(name): ident
            for ident, names in self.cache["names"].items()
            for name in names.values()
        }
        for name in [r for r in self.own["saved"] if r not in self.cache["names"]]:
            ident = by_name.get(normalize(name))
            if ident:
                places = self.own["saved"].pop(name)
                self.own["saved"][ident] = {**places, **self.own["saved"].get(ident, {})}
                save(PLACES, self.own)

    def load_maps(self, resource):
        if resource in self.cache["maps"] or resource not in self.cache["names"]:
            return
        print(dim(_("fetching positions from DofusDB…")))
        spots = {}
        for record in fetch("recoltables2", ("resources[$in][]", resource)):
            pos = record.get("pos")
            count = (record.get("details") or {}).get(resource, 0)
            if not pos or not count:
                continue
            # Floors of one mine share coordinates: one place to travel to.
            place = spots.setdefault(
                spot(pos["worldMap"], pos["posX"], pos["posY"]),
                {"count": 0, "area": str(pos["subAreaId"]), "inside": not pos["outdoor"]},
            )
            place["count"] += count
        unknown = sorted({p["area"] for p in spots.values()} - set(self.cache["areas"]), key=int)
        for start in range(0, len(unknown), PAGE):
            ids = [("id[$in][]", area) for area in unknown[start : start + PAGE]]
            for area in fetch("subareas", *ids):
                self.cache["areas"][str(area["id"])] = {
                    k: area["name"][k] for k in LANGS if k in area["name"]
                }
        self.cache["maps"][resource] = spots
        save(CACHE, self.cache)

    def name(self, resource):
        names = self.cache["names"].get(resource)
        return localized(names, self.lang) if names else resource

    def all(self):
        """Every resource with a name to choose it by, yours included."""
        known = {*self.cache["names"], *self.own["saved"]}
        return sorted(known, key=lambda r: normalize(self.name(r)))

    def exact(self, text):
        """The resource with this name in any language, or None."""
        wanted = normalize(text)
        for resource in self.all():
            names = self.cache["names"].get(resource, {"own": resource})
            if wanted in map(normalize, names.values()):
                return resource
        return None

    def spots(self, resources):
        """{spot: {"counts": {resource: n}, "area", "inside"}} for the resources."""
        merged = {}
        for resource in resources:
            found = dict(self.cache["maps"].get(resource, {}))
            for where in self.own["removed"].get(resource, []):
                found.pop(where, None)
            for where, count in self.own["saved"].get(resource, {}).items():
                found[where] = {**found.get(where, {}), "count": count}
            for where, place in found.items():
                entry = merged.setdefault(where, {"counts": {}, "area": "", "inside": False})
                entry["counts"][resource] = place["count"]
                entry["area"] = entry["area"] or place.get("area", "")
                entry["inside"] = entry["inside"] or place.get("inside", False)
        return merged

    def area(self, place):
        names = self.cache["areas"].get(place["area"])
        return localized(names, self.lang) if names else ""

    def add(self, resource, where, count):
        self.own["saved"].setdefault(resource, {})[where] = count
        self.forget_removal(resource, where)
        save(PLACES, self.own)

    def forget_removal(self, resource, where):
        gone = [w for w in self.own["removed"].get(resource, []) if w != where]
        self.own["removed"].pop(resource, None)
        if gone:
            self.own["removed"][resource] = gone

    def remove(self, resource, where):
        """True when the resource was known there."""
        if where not in self.spots([resource]):
            return False
        mine = self.own["saved"].get(resource, {})
        mine.pop(where, None)
        if not mine:
            self.own["saved"].pop(resource, None)
        if where in self.cache["maps"].get(resource, {}):
            self.forget_removal(resource, where)
            self.own["removed"].setdefault(resource, []).append(where)
        save(PLACES, self.own)
        return True

    def refresh(self, resources):
        """Fetch names and these resources anew; the old copy stays on failure."""
        old = self.cache
        self.cache = {"names": {}, "areas": {}, "maps": {}}
        try:
            self.load_names()
            for resource in resources:
                self.load_maps(resource)
        except (OSError, ValueError, KeyError):
            self.cache = old
            save(CACHE, old)
            raise


def parse_spot(where):
    world, _sep, xy = where.partition(":")
    x, _sep, y = xy.partition(",")
    return int(world), int(x), int(y)


def fzf(lines, label, query="", *options):
    """The chosen lines' first fields, and what was typed."""
    proc = subprocess.run(
        [
            FZF,
            "--delimiter=\t",
            "--with-nth=2..",
            "--no-sort",  # nearest stays first while filtering
            "--layout=reverse",
            "--height=~70%",
            "--print-query",
            f"--query={query}",
            f"--prompt={label}> ",
            *options,
        ],
        check=False,
        input="\n".join(lines),
        stdout=subprocess.PIPE,
        text=True,
    )
    if proc.returncode not in (0, 1):  # 1: nothing matched
        return [], ""
    typed, *chosen = proc.stdout.splitlines() or [""]
    return [line.split("\t")[0] for line in chosen], typed.strip()


class Route:
    """The chosen resources, where you are, and the hops made this round."""

    def __init__(self, atlas):
        self.atlas = atlas
        self.state = load(
            ROUTE,
            {"resources": [], "world": TWELVE, "position": None, "hops": [], "last": 0},
        )
        if time.time() - self.state["last"] > SESSION:
            self.state["hops"] = []

    def save(self):
        save(ROUTE, self.state)

    @property
    def position(self):
        return self.state["position"]

    def here(self):
        return spot(self.state["world"], *self.position) if self.position else None

    def move(self, x, y):
        self.state["position"] = [x, y]
        self.save()

    def choose(self, resources):
        self.state["resources"] = resources
        self.save()

    def forget(self):
        self.state["hops"] = []
        self.save()

    def distance(self, where):
        world, x, y = parse_spot(where)
        if not self.position:
            return None
        if world != self.state["world"]:
            return None
        return abs(x - self.position[0]) + abs(y - self.position[1])

    def visits(self):
        """How often each place was visited this session."""
        return Counter(hop["to"] for hop in self.state["hops"])

    def places(self):
        """(spot, place, visits), the next one to go to first: the least visited,
        then this world's, then the nearest. Where you stand comes last of its kind."""
        visits, here = self.visits(), self.here()

        def order(item):
            where, place = item
            world, x, y = parse_spot(where)
            return (
                visits[where],
                where == here,
                world != self.state["world"],
                self.distance(where) or 0,
                -sum(place["counts"].values()),
                world,
                x,
                y,
            )

        found = self.atlas.spots(self.state["resources"]).items()
        return [(w, p, visits[w]) for w, p in sorted(found, key=order)]

    def progress(self):
        """(places done in this round, all places, number of the round)."""
        counts = [visits for _where, _place, visits in self.places()]
        full = min(counts, default=0)
        return sum(n > full for n in counts), len(counts), full + 1

    def describe(self, place):
        counts = ", ".join(f"{self.atlas.name(r)} {n}" for r, n in place["counts"].items())
        area = self.atlas.area(place)
        if place["inside"]:
            area = f"{area} ({_('inside')})".strip()
        return f"{counts}  {area}".rstrip()

    def go(self, where, place):
        world, x, y = parse_spot(where)
        self.state["hops"].append(
            {"to": where, "world": self.state["world"], "position": self.position}
        )
        self.state.update(world=world, last=time.time())
        self.move(x, y)
        travel(x, y, self.describe(place))

    def undo(self):
        if not self.state["hops"]:
            return False
        hop = self.state["hops"].pop()
        self.state.update(world=hop["world"], position=hop["position"])
        self.save()
        return True


def pick_next(route):
    if not route.state["resources"]:
        warn(_("choose resources first: r"))
        return
    found = route.places()
    if not found:
        warn(_("no known place for these"))
        return
    places = {where: place for where, place, _visits in found}
    if FZF:
        lines = []
        for where, place, visits in found:
            _world, x, y = parse_spot(where)
            far = route.distance(where)
            seen = f"x{visits}" if visits else ""
            lines.append(
                f"{where}\t{seen:<3}{'-' if far is None else far:>3}"
                f"  {f'[{x},{y}]':<9}  {route.describe(place)}"
            )
        chosen, _typed = fzf(lines, _("next"), "", "--no-multi")
        where = chosen[0] if chosen else None
    else:
        where = found[0][0]
    if where:
        route.go(where, places[where])


def pick_resources(atlas, query):
    """Resources named with commas between them, or marked in fzf."""
    names = [name.strip() for name in query.split(",") if name.strip()]
    known = [atlas.exact(name) for name in names]
    if "," in query or not FZF:
        for name, resource in zip(names, known):
            if not resource:
                warn(f"{_('not known')}: {name}")
        return [r for r in known if r]
    lines = [f"{r}\t{atlas.name(r)}" for r in atlas.all()]
    hint = f"--header={_('tab marks several, enter takes them')}"
    chosen, _typed = fzf(lines, _("resources"), query, "--multi", hint)
    return chosen


def choose(route, rest, keep):
    """Set the route's resources, or with `keep` add to them."""
    atlas = route.atlas
    prepare(atlas)
    chosen = pick_resources(atlas, rest)
    if not chosen:
        return
    prepare(atlas, chosen)
    route.choose(list(dict.fromkeys([*(route.state["resources"] if keep else []), *chosen])))
    names = ", ".join(map(atlas.name, route.state["resources"]))
    print(f"  {names}: {len(route.places())} {_('place(s)')}")


def resolve(atlas, text):
    """The resource meant by text; a name nobody knows becomes your own."""
    known = atlas.exact(text)
    if known or not FZF:
        return known or text
    lines = [f"{r}\t{atlas.name(r)}" for r in atlas.all()]
    chosen, typed = fzf(lines, "+", text, "--no-multi")
    return chosen[0] if chosen else typed or None


def add_here(route, rest):
    if not route.position:
        warn(_("set your position first, e.g. [22,-23]"))
        return
    match = re.match(r"^(.*?)\s*(?:(?<!\S)(\d+))?$", rest)
    text, count = match[1], int(match[2] or 1)
    mine = route.state["resources"]
    if count < 1 or not (text or mine):
        warn(_("which resource? e.g. + iron 3"))
        return
    if text:
        resource = resolve(route.atlas, text)
    elif len(mine) == 1 or not FZF:
        resource = mine[0]
    else:
        lines = [f"{r}\t{route.atlas.name(r)}" for r in mine]
        chosen, _typed = fzf(lines, "+", "", "--no-multi")
        resource = chosen[0] if chosen else None
    if resource:
        route.atlas.add(resource, route.here(), count)
        x, y = route.position
        print(f"  {_('saved')}: {route.atlas.name(resource)} {count} [{x},{y}]")


def remove_here(route, text):
    if not route.position:
        warn(_("set your position first, e.g. [22,-23]"))
        return
    wanted = [route.atlas.exact(text) or text] if text else route.state["resources"]
    gone = [route.atlas.name(r) for r in wanted if route.atlas.remove(r, route.here())]
    if gone:
        x, y = route.position
        print(f"  {_('removed')}: {', '.join(gone)} [{x},{y}]")
    else:
        warn(_("not known here"))


def prepare(atlas, resources=()):
    """Fetch what is missing; without a network, go on with what there is."""
    try:
        atlas.load_names()
        for resource in resources:
            atlas.load_maps(resource)
    except (OSError, ValueError, KeyError) as err:
        warn(f"DofusDB {_('unreachable; only what is stored here')} ({err})")


def prompt(route):
    where = f"[{route.position[0]},{route.position[1]}]" if route.position else f"[{_('position?')}]"
    names = ", ".join(map(route.atlas.name, route.state["resources"]))
    if names:
        done, total, number = route.progress()
        names = f" {names} {done}/{total}" + (f" {_('round')} {number}" if number > 1 else "")
    # \001 \002: readline must not count the colour codes as width.
    return f"\001\033[35m\002{where}\001\033[0m\002{names} › " if TTY else f"{where}{names} › "


def command(route, line):
    """Run one line; False to quit."""
    atlas = route.atlas
    match = POSITION.match(line)
    head, _sep, rest = line.partition(" ")
    head, rest = head.lower(), rest.strip()
    if line[:1] in "+-" and line and not match:
        head, rest = line[0], line[1:].strip()

    if not line:
        pick_next(route)
    elif match:
        route.move(int(match[1]), int(match[2]))
    elif head in ("q", "quit", "exit"):
        return False
    elif head == "?":
        print(ENGLISH_HELP if _("HELP") == "HELP" else _("HELP"))
    elif head in ("r", "a"):
        choose(route, rest, keep=head == "a")
    elif head == "+":
        add_here(route, rest)
    elif head == "-":
        remove_here(route, rest)
    elif head == "z":
        if route.undo():
            x, y = route.position or ("?", "?")
            print(f"  {_('back at')} [{x},{y}]")
        else:
            warn(_("nothing to undo"))
    elif head == "n":
        route.forget()
        print(f"  {_('visits forgotten')}")
    elif head == "maj":
        try:
            atlas.refresh(route.state["resources"])
            print(f"  {_('DofusDB positions updated')}")
        except (OSError, ValueError, KeyError) as err:
            warn(f"DofusDB: {err}")
    else:
        warn(_("unknown command; ? for help"))
    return True


def main():
    parser = argparse.ArgumentParser(
        prog="dofus-route",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    add_language(parser)
    args = parser.parse_args()
    use_language(args.lang, {"fr": FRENCH})

    atlas = Atlas(args.lang)
    route = Route(atlas)
    prepare(atlas, route.state["resources"])
    print(dim(_("enter next · r choose · a add · [x,y] position · + - save/remove · z undo · ? help · q quit")))
    while True:
        try:
            line = input("\n" + prompt(route)).strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return
        if not command(route, line):
            return


if __name__ == "__main__":
    main()
