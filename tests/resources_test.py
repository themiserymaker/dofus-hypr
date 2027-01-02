"""dofus-resources against a made-up Ganymède directory.

    python tests/resources_test.py pkgs/scripts/dofus-resources.py
"""
import contextlib
import importlib.util
import io
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(sys.argv[1]).parent))
sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location("resources", sys.argv[1])
res = importlib.util.module_from_spec(spec)
spec.loader.exec_module(res)

root = Path(tempfile.mkdtemp())
res.GANYMEDE = root / "ganymede"
res.TEAM = root / "team.json"
(res.GANYMEDE / "guides/folder").mkdir(parents=True)


def tag(ident, name, kind="item"):
    return (
        f'<span data-type="custom-tag" class="tag-{kind}" type="{kind}" name="{name}" dofusdbid="{ident}">'
        f'<img src="x.png" alt="{kind}"><span>{name}</span></span>'
    )


def line(text):
    return (
        '<li data-checked="false" data-type="taskItem"><label><input type="checkbox"><span></span></label>'
        f"<div><p>{text}</p></div></li>"
    )


def block(quest, status, *lines):
    return (
        f'<div data-type="quest-block" questname="{quest}" status="{status}"><p>{tag(9, quest, "quest")} :</p>'
        f'<ul data-type="taskList">{"".join(map(line, lines))}</ul></div><p></p>'
    )


WHEAT, NETTLE, WOOL = tag(289, "Blé"), tag(421, "Ortie"), tag(16511, "Laine Céleste")
NOTE = " (14 pour tout le guide)"
steps = [
    "<p>Bienvenue, 3 astuces.</p>",
    block("Un", "setup", f"4 {WHEAT}{NOTE}", f"4 {NETTLE}")
    + block("Deux", "setup", f"10 {WHEAT}{NOTE}", f"5 {NETTLE}", f"2 {WOOL}", tag(7, "Clef (20)")),
    # A reminder repeats items, under another quest even, and adds a new one.
    block("Un", "setup", f"Droppez 2 {WOOL}", f"Droppez 4 {NETTLE}", f"x3 {tag(8, 'Fer')}"),
    block("Un", "in_progress", f"Achetez 1 {tag(6765, 'Lailait')}", f"Ouvrez {tag(5, 'Recette')}"),
    block("Trois", "setup", f"10 000 {tag(1, 'Rose')}", f"1 {tag(2, 'Jus')} ou 20 {tag(3, 'Kama de glace')}"),
]
guide = {"id": 2, "name": "[GP1] Élan", "steps": [{"web_text": s} for s in steps]}
other = {"id": 3, "name": "[GP2] Autre", "steps": [{"web_text": "<p>1 map à droite</p>"}]}
(res.GANYMEDE / "guides/folder/2.json").write_text(json.dumps(guide))
(res.GANYMEDE / "guides/3.json").write_text(json.dumps(other))
(res.GANYMEDE / "guides/4.json").write_text("")
conf = {
    "profileInUse": "p",
    "profiles": [
        {
            "id": "p",
            "progresses": [
                {"id": 3, "currentStep": 0, "updatedAt": "2026-12-01T10:00:00.000Z"},
                {"id": 2, "currentStep": 3, "updatedAt": "2027-01-01T10:00:00+00:00"},
            ],
        }
    ],
}
(res.GANYMEDE / "conf.json").write_text(json.dumps(conf))
res.TEAM.write_text(json.dumps({"selected": "a", "teams": {"a": list("12345678"), "b": ["x"]}}))


def run(*argv, lang="en"):
    sys.argv = ["dofus-resources", "--lang", lang, *argv]
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        res.main()
    return out.getvalue()


def refused(*argv):
    try:
        run(*argv)
    except SystemExit as err:
        return str(err)
    raise AssertionError(f"{argv} was accepted")


needs = {i["name"]: i["quantity"] for i in res.guide_needs(guide)}
assert needs == {
    "Blé": 14, "Ortie": 9, "Laine Céleste": 2, "Clef (20)": 1, "Fer": 3,
    "Rose": 10000, "Jus": 1, "Kama de glace": 20,
}, needs

out = run()
assert out.startswith("[GP1] Élan · whole guide · x8\n"), out
assert "   112  Blé  (14 each)" in out and "    72  Ortie  (9 each)" in out, out
assert " 80000  Rose" in out and "   160  or Kama de glace" in out, out

out = run("--step")
assert "step 4 · x8" in out and "\nUn\n     8  Lailait  (1 each)" in out, out
assert "Recette" not in out, "an item without an amount is only a mention"

assert "no list up front" in run("--guide", "autre")
assert "x3" in run("--guide", "elan", "--count", "3"), "names match without accents"
assert "several guides match" in refused("--guide", "gp")
assert "no such guide" in refused("--guide", "zzz")

feed = run("--feed").splitlines()
assert feed[2] == "Blé\t289\t   112  Blé  (14 each)", feed[2]
assert any(row.startswith("Kama de glace\t3\t") for row in feed), "the copied name has no 'or'"

out = run("--step", lang="fr")
assert "étape 4 · x8" in out and "Lailait  (1 par perso)" in out, out
feed = run("--feed", lang="fr").splitlines()
assert any(row.startswith("Kama de glace\t3\t") and "ou Kama" in row for row in feed), "nor a French 'ou'"

# Newer Ganymède versions say which guide is open.
(res.GANYMEDE / "last_focused_guides.json").write_text(json.dumps({"p": 3}))
assert run().startswith("[GP2] Autre")

res.TEAM.unlink()
assert "x1" in run("--guide", "2"), "no team counts as one character"
print("resources: ok")
