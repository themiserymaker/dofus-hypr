"""dofus-route and dofus-hunt against a made-up DofusDB.

    python tests/route_test.py pkgs/scripts
"""
import contextlib
import http.server
import importlib.util
import io
import json
import os
import sys
import tempfile
import threading
import urllib.parse
from pathlib import Path

root = Path(tempfile.mkdtemp())
scripts = Path(sys.argv[1])
sys.path.insert(0, str(scripts))
sys.dont_write_bytecode = True

ITEMS = {312: ("Fer", "Iron"), 445: ("Manganèse", "Manganese"), 421: ("Ortie", "Nettles")}
AREAS = {2: "Montagne des Craqueleurs", 54: "Massif de Cania", 536: "Incarnam"}


def harvest(x, y, area, counts, world=1, outdoor=False):
    return {
        "resources": list(counts),
        "details": {str(k): v for k, v in counts.items()},
        "pos": {"posX": x, "posY": y, "subAreaId": area, "worldMap": world, "outdoor": outdoor},
    }


MAPS = [
    harvest(0, -8, 2, {312: 1, 445: 1}),
    harvest(0, -8, 2, {312: 4}),  # another floor of the same mine
    harvest(3, -8, 2, {445: 2}),
    harvest(-15, -32, 54, {312: 2}, outdoor=True),
    harvest(1, 1, 536, {312: 1}, world=2),
    *(harvest(n, 90, 54, {421: 1}) for n in range(70)),  # more than one page
]
requests, online = [], True


class DofusDB(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        url = urllib.parse.urlparse(self.path)
        query = urllib.parse.parse_qs(url.query)
        requests.append(url.path)
        if not online:
            return self.send_error(503)
        if url.path == "/treasure-hunt":
            pois = [{"name": {"fr": "Cairn", "en": "Cairn stones"}}]
            return self.answer([{"posX": 5, "posY": -1, "pois": pois}])
        if url.path == "/skills":
            found = [
                {"item": {"id": i, "name": {"id": "1", "fr": fr, "en": en}}}
                for i, (fr, en) in ITEMS.items()
            ]
        elif url.path == "/recoltables2":
            wanted = int(query["resources[$in][]"][0])
            found = [m for m in MAPS if wanted in m["resources"]]
        else:
            found = [{"id": int(i), "name": {"fr": AREAS[int(i)]}} for i in query["id[$in][]"]]
        limit, skip = min(int(query["$limit"][0]), 50), int(query["$skip"][0])
        self.answer(found[skip : skip + limit], len(found))

    def answer(self, data, total=None):
        body = json.dumps({"total": total or len(data), "data": data}).encode()
        self.send_response(200)
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_args):
        pass


server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), DofusDB)
threading.Thread(target=server.serve_forever, daemon=True).start()
address = f"http://127.0.0.1:{server.server_port}"

clipboard = root / "clipboard"
copy = root / "copy"
copy.write_text(f'#!{sys.executable}\nimport sys\nopen({str(clipboard)!r}, "w").write(sys.argv[1])\n')
copy.chmod(0o755)
os.environ.pop("DOFUS_LANG", None)
os.environ.update(
    DOFUS_DB_API=address,
    DOFUS_HUNT_API=f"{address}/treasure-hunt",
    DOFUS_HUNT_COPY=str(copy),
    # No fzf: enter takes the nearest place, r takes comma separated names.
    DOFUS_HUNT_FZF="",
    XDG_DATA_HOME=str(root / "data"),
    XDG_STATE_HOME=str(root / "state"),
    XDG_CACHE_HOME=str(root / "cache"),
)


def module(name):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), scripts / f"{name}.py")
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


route, hunt = module("dofus-route"), module("dofus-hunt")
route.FZF = hunt.FZF = ""


def session(tool, *lines, args=()):
    """Everything one run prints, prompts included, for these typed lines."""
    sys.argv = ["tool", *args]
    out, typed = io.StringIO(), iter(lines)

    def ask(prompt=""):
        out.write(prompt)
        try:
            return next(typed)
        except StopIteration:
            raise EOFError from None

    tool.input = ask
    with contextlib.redirect_stdout(out):
        tool.main()
    return out.getvalue()


def copied():
    return clipboard.read_text()


out = session(route, "", "r fer, manganese", "[0,-5]", "")
assert "choisissez d'abord" in out, out
assert "Fer, Manganèse: 4 lieu(x)" in out, "floors of a mine are one place: " + out
assert copied() == "/travel 0,-8", copied()
assert "Fer 5, Manganèse 1  Montagne des Craqueleurs (intérieur)" in out, out

# Closed and opened again: the next place is counted from the last one.
before = len(requests)
out = session(route, "")
assert "[0,-8] Fer, Manganèse 1/4" in out and copied() == "/travel 3,-8", out
assert len(requests) == before, "known positions are not fetched again"

out = session(route, "z", "")
assert "retour en [0,-8]" in out and copied() == "/travel 3,-8", out

# This world first, then the others, then the places visited least again.
session(route, "")
assert copied() == "/travel -15,-32", copied()
session(route, "")
assert copied() == "/travel 1,1", "Incarnam comes last although its numbers are nearer"
out = session(route, "")
assert " 0/4 tour 2" in out and " 1/4 tour 2" in out, out
assert copied() != "/travel 1,1", "the place you stand on is not the next one"

# Visits belong to the place: they outlast a change of resources.
route.ROUTE.unlink()
session(route, "r fer", "[0,-5]", "", "[0,-5]", "")
assert copied() == "/travel -15,-32", "a visited place goes behind: " + copied()
out = session(route, "a manganese, fer, zzz")
assert "inconnu: zzz" in out and "Fer, Manganèse: 4 lieu(x)" in out and " 2/4 " in out, out
state = json.loads(route.ROUTE.read_text())
state["last"] -= route.SESSION + 1
route.ROUTE.write_text(json.dumps(state))
assert " 0/4 " in session(route), "a new session starts without visits"
session(route, "[0,-5]", "")
assert "visites oubliées" in (out := session(route, "n")) and out.rstrip().endswith("0/4 ›"), out

# Your own places win over DofusDB's and are kept apart from them.
session(route, "r fer", "[0,-9]")
state = json.loads(route.ROUTE.read_text())
state["world"] = 1
route.ROUTE.write_text(json.dumps(state))
out = session(route, "+ fer 7", "", "[0,-8]", "- fer", "- fer", "n", "maj", "[0,-7]", "", "")
assert "enregistré: Fer 7 [0,-9]" in out and "retiré: Fer [0,-8]" in out, out
assert out.count("inconnu ici") == 1, "a removed place is gone: " + out
assert "mises à jour" in out and "0,-8" not in copied(), "and stays gone after an update"
assert json.loads(route.PLACES.read_text()) == {
    "saved": {"312": {"1:0,-9": 7}}, "removed": {"312": ["1:0,-8"]},
}
out = session(route, "[0,-8]", "+ fer 2", "- fer", "+ iron")
assert json.loads(route.PLACES.read_text())["removed"] == {}, "saving there again brings it back"

out = session(route, "r ortie")
assert "Ortie: 70 lieu(x)" in out, "every page is read: " + out

# Without a name, the number is how much there is of the chosen resource.
session(route, "[8,8]", "+ 4")
assert json.loads(route.PLACES.read_text())["saved"]["421"] == {"1:8,8": 4}
session(route, "- ")

# A name DofusDB lacks is your own resource.
out = session(route, "+ Mon coin 2", "r mon coin", "")
assert "Mon coin: 1 lieu(x)" in out, out

# Offline on a fresh machine: your places still work, and join up later.
for path in (route.CACHE, route.PLACES, route.ROUTE):
    path.unlink()
online = False
out = session(route, "[4,4]", "+ fer 3", "r fer", "")
assert "injoignable" in out and copied() == "/travel 4,4", out
online = True
session(route, "r fer")
assert json.loads(route.PLACES.read_text())["saved"] == {"312": {"1:4,4": 3}}

# A damaged file is reported, never overwritten.
route.PLACES.write_text("{")
try:
    session(route)
    raise AssertionError("a damaged places file was accepted")
except SystemExit as err:
    assert "places.json" in str(err)
assert route.PLACES.read_text() == "{"
route.PLACES.unlink()

out = session(route, "?", args=("--lang", "en"))
assert "where you are now" in out and "[4,4] Iron" in out, out
assert "votre position actuelle" in session(route, "?")

# The hunt: French by default, its keys unchanged.
out = session(hunt, "r", "droite cairn")
out += session(hunt, "[1,-1]", "zzz", "r cairn", "droite cairn")
assert "collez d'abord" in out and "✓ Cairn\n" in out and copied() == "/travel 5,-1", out
assert "commencez par une direction" in out and "copié" in out, out
assert hunt.DIRECTIONS["d"] == hunt.DIRECTIONS["bas"], "d stays down"
out = session(hunt, "[1,-1]", "r cairn", args=("--lang", "en"))
assert "✓ Cairn stones" in out and "copied" in out, out
os.environ["DOFUS_LANG"] = "en"
assert "new start" in session(hunt), "DOFUS_LANG sets the language"
print("route: ok")
