"""dofus-roster's rendering against a fake hyprctl and state directory.

    python tests/roster_test.py pkgs/roster/dofus_roster.py
"""
import importlib.util
import json
import sys
import tempfile
from pathlib import Path

spec = importlib.util.spec_from_file_location("roster", sys.argv[1])
roster = importlib.util.module_from_spec(spec)
spec.loader.exec_module(roster)

state = Path(tempfile.mkdtemp())
roster.TEAM = state / "team.json"
roster.SWAP = state / "swap.json"
roster.TEAM.write_text(json.dumps({"title_prefix": "Dofus ", "selected": "a", "teams": {"a": ["One", "Two", "Three"]}}))
roster.SWAP.write_text(json.dumps({"hashes": {"two": "ff"}}))

clients = [
    {"class": "Dofus.x64", "title": "Dofus Three", "address": "0x3"},
    {"class": "Dofus.x64", "title": "Dofus One", "address": "0x1"},
    {"class": "Dofus.x64", "title": "Dofus Two", "address": "0x2"},
    {"class": "kitty", "title": "zsh", "address": "0x9"},
]
active = {"address": "0x2", "class": "Dofus.x64", "title": "Dofus Two"}
roster.hyprctl = lambda what: clients if what == "clients" else active
roster.detector_running = lambda: True

r = roster.Roster()
out = r.render()
assert out["text"] == "▶ One  <b><u>Two•</u></b>  Three", out["text"]
assert "Two: learned" in out["tooltip"] and "One: not learned" in out["tooltip"]

# Focus on another app keeps the last client marked.
active = {"address": "0x9", "class": "kitty"}
assert "<b><u>Two•</u></b>" in r.render()["text"]

clients = []
assert r.render() == {"text": ""}
print("roster: ok")
