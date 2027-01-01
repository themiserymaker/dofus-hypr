"""dofus-swap's fight handling and its questions, against scripted frames.

    python tests/swap_test.py pkgs/swap/dofus_swap.py
"""
import importlib.util
import json
import random
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

from PIL import Image

spec = importlib.util.spec_from_file_location("swap", sys.argv[1])
swap = importlib.util.module_from_spec(spec)
spec.loader.exec_module(swap)

state = Path(tempfile.mkdtemp())
swap.CFG = state / "swap.json"
swap.LEGACY_CFG = state / "none.json"
swap.OUT = state
swap.STABLE_GAP_S = 0


def picture(seed):
    rng = random.Random(seed)
    img = Image.new("L", (16, 16))
    img.putdata([rng.randrange(256) for _ in range(256)])
    return img.resize((128, 128))


START, END, SCENE = picture(1), picture(2), picture(3)
BOX = {"start": {"left": 0}, "end": {"left": 1}}
CFG = {
    "fight": {
        "start": {"region": BOX["start"], "hash": str(swap.phash(START))},
        "end": {"region": BOX["end"], "hash": str(swap.phash(END))},
    }
}

screen = None  # which marker shows
guide = {"visible": True}
swap.shot = lambda region: {("start", 0): START, ("end", 1): END}.get((screen, region["left"]), SCENE)
swap.ganymede_visible = lambda: guide["visible"]
swap.ganymede_set_hidden = lambda want: guide.update(visible=not want)

ran = []
run_hook, swap.run_hook = swap.run_hook, ran.append


def show(watch, what, ticks=swap.FIGHT_CONFIRM):
    global screen
    screen = what
    for _ in range(ticks):
        watch.tick()


def watcher(cfg=CFG, visible=True):
    guide["visible"] = visible
    w = swap.FightWatch()
    w.reload(cfg)
    return w


w = watcher()
show(w, None)
assert guide["visible"], "nothing happens off the markers"
show(w, "start", 1)
assert guide["visible"], "one matching frame is not enough"
show(w, "start", 1)
assert not guide["visible"], "the start marker hides the guide"
show(w, None)
assert not guide["visible"], "it stays hidden through the fight"
show(w, "end")
assert guide["visible"], "the end marker shows it"

assert ran == ["start", "end"], "each hook ran once"

# The end screen was closed unseen and the guide opened by hand.
show(w, "start")
show(w, None)
guide["visible"] = True
show(w, "start", 5)
assert not guide["visible"], "the next fight still hides it"
guide["visible"] = True
show(w, "start", 5)
assert guide["visible"], "opening it while the marker shows is respected"
show(w, "end")

w = watcher(visible=False)
show(w, "start")
show(w, "end")
assert not guide["visible"], "a guide hidden by hand stays hidden"

for cfg in ({**CFG, "fight_off": True}, {"fight": {}}):
    w = watcher()
    show(w, "start")
    w.reload(cfg)
    assert guide["visible"], "switching off or clearing mid-fight shows it"
    show(w, "start")
    assert guide["visible"], "and nothing hides it after"

ran.clear()
w = watcher()
w.release()
show(w, "end")
assert ran == [], "no end without a start"
show(w, "start")
w.release()
assert ran == ["start", "end"], "stopping mid-fight runs the end hook"

swap.HOOKS = state / "hooks.json"
run_hook("start")  # no file, nothing to run
swap.HOOKS.write_text(json.dumps({"start": f"echo hi > {state}/ran", "end": None}))
run_hook("end")
run_hook("start")
for _ in range(50):
    if (state / "ran").exists() and (state / "ran").read_text():
        break
    time.sleep(0.1)
assert (state / "ran").read_text() == "hi\n"

assert not swap.fight_refs({"fight": {"start": CFG["fight"]["start"]}}), "both markers or none"

# Turn calibration is only replaced after a yes.
old = {"region": {"left": 9}, "hashes": {"iop": "ab" * 32}, **CFG}
swap.CFG.write_text(json.dumps(old))
swap.pick_region = lambda: {"left": 7}
screen = None
for command, args in (
    (swap.cmd_calibrate, SimpleNamespace(yes=False)),
    (swap.cmd_learn, SimpleNamespace(yes=False, name="Iop")),
):
    swap.confirm = lambda question: False
    try:
        command(args)
        raise AssertionError("went ahead without a yes")
    except SystemExit as e:
        assert e.code == 3
    assert json.loads(swap.CFG.read_text()) == old, "a no changes nothing"

swap.confirm = lambda question: True
swap.cmd_learn(SimpleNamespace(yes=False, name="Iop"))
assert swap.load_cfg()["hashes"]["iop"] == str(swap.phash(SCENE))
swap.cmd_calibrate(SimpleNamespace(yes=False))
new = swap.load_cfg()
assert new["region"] == {"left": 7} and new["hashes"] == {}, "stale hashes go"
assert new["fight"] == CFG["fight"], "the fight markers stay"
assert "iop" in json.loads((state / "swap.json.bak").read_text())["hashes"]

swap.confirm = lambda question: (_ for _ in ()).throw(AssertionError("asked for nothing"))
swap.cmd_learn(SimpleNamespace(yes=False, name="Iop"))

swap.cmd_fight(SimpleNamespace(state="toggle"))
assert swap.load_cfg()["fight_off"] and not swap.fight_refs(swap.load_cfg())
swap.cmd_fight(SimpleNamespace(state="toggle"))
assert swap.fight_refs(swap.load_cfg())
print("swap: ok")
