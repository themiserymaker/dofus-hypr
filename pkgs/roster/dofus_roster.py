"""Waybar module for the Dofus team.

    dofus-roster              stream waybar JSON lines
    dofus-roster calibrate    pick the turn popup's name region (asks first)
    dofus-roster learn        record the focused character's turn hash
    dofus-roster toggle       start or stop the turn detector

The module shows the clients in team order, the focused one highlighted and
every character whose turn hash is learned marked with a dot. It follows
Hyprland's event socket and rereads the state every few seconds.
"""

import html
import json
import os
import socket
import subprocess
import sys
import threading
from pathlib import Path

DOFUS_CLASS = "Dofus.x64"
STATE = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "dofus-hypr"
TEAM = STATE / "team.json"
SWAP = STATE / "swap.json"
LOG = STATE / "swap.log"
DETECTOR = r"dofus_swap\.py run"
REFRESH_S = 3.0
EVENTS = ("activewindowv2", "openwindow", "closewindow", "windowtitlev2", "movewindowv2")


def read_json(path):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return {}


def hyprctl(*args):
    out = subprocess.run(["hyprctl", "-j", *args], capture_output=True, text=True).stdout
    try:
        return json.loads(out)
    except ValueError:
        return {}


def notify(title, body="", urgency="normal"):
    subprocess.run(["notify-send", "-a", "Dofus", "-u", urgency, title, body], check=False)


def detector_running():
    return subprocess.run(["pgrep", "-f", DETECTOR], capture_output=True).returncode == 0


def prefix():
    return read_json(TEAM).get("title_prefix", "Dofus ")


def focused_name():
    w = hyprctl("activewindow")
    if w.get("class") != DOFUS_CLASS:
        return None
    title = w.get("title", "")
    return title[len(prefix()):] if title.startswith(prefix()) else None


class Roster:
    def __init__(self):
        self.last_focus = None
        self.last_line = None

    def members(self):
        """(name, address) of every client: team members in order, then the rest."""
        team = read_json(TEAM)
        order = team.get("teams", {}).get(team.get("selected", ""), [])
        pre = team.get("title_prefix", "Dofus ")
        clients = {}
        for c in hyprctl("clients"):
            if c.get("class") == DOFUS_CLASS:
                title = c.get("title", "")
                name = title[len(pre):] if title.startswith(pre) else title or "?"
                clients[name] = c["address"]
        ordered = [(n, clients.pop(n)) for n in order if n in clients]
        return ordered + sorted(clients.items())

    def render(self):
        members = self.members()
        if not members:
            return {"text": ""}
        active = hyprctl("activewindow").get("address")
        if any(a == active for _, a in members):
            self.last_focus = active
        focus = self.last_focus if any(a == self.last_focus for _, a in members) else members[0][1]
        learned = set(read_json(SWAP).get("hashes", {}))
        running = detector_running()

        parts, lines = [], []
        for name, address in members:
            dot = "•" if name.lower() in learned else ""
            label = html.escape(name) + dot
            if address == focus:
                label = f"<b><u>{label}</u></b>"
            parts.append(label)
            lines.append(f"{name}: {'learned' if dot else 'not learned'}")
        lines += [
            "",
            f"Turn swap {'on' if running else 'off'}",
            "Left click: pick the name region (asks first)",
            "Right click: learn the focused character",
            "Middle click: turn swap on/off",
        ]
        return {
            "text": ("▶ " if running else "") + "  ".join(parts),
            "tooltip": "\n".join(lines),
            "class": "running" if running else "stopped",
        }

    def emit(self):
        line = json.dumps(self.render(), ensure_ascii=False)
        if line != self.last_line:
            print(line, flush=True)
            self.last_line = line


def events(changed):
    """Set `changed` on every Hyprland event that can move the roster."""
    sock = Path(os.environ["XDG_RUNTIME_DIR"]) / "hypr" / os.environ["HYPRLAND_INSTANCE_SIGNATURE"] / ".socket2.sock"
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
        s.connect(str(sock))
        buf = b""
        while chunk := s.recv(4096):
            buf += chunk
            *lines, buf = buf.split(b"\n")
            if any(line.split(b">>")[0].decode(errors="ignore") in EVENTS for line in lines):
                changed.set()


def stream():
    roster = Roster()
    changed = threading.Event()
    threading.Thread(target=events, args=(changed,), daemon=True).start()
    while True:
        roster.emit()
        changed.wait(REFRESH_S)
        changed.clear()


def detached(cmd):
    """Run a dofus-swap command in its own session (slurp needs one), logging."""
    STATE.mkdir(parents=True, exist_ok=True)
    with open(LOG, "a") as log:
        subprocess.Popen(cmd, stdout=log, stderr=log, stdin=subprocess.DEVNULL, start_new_session=True)


def main(argv):
    cmd = argv[1] if len(argv) > 1 else "stream"
    if cmd == "stream":
        stream()
    elif cmd == "calibrate":
        detached(["sh", "-c", 'dofus-swap calibrate && notify-send -a Dofus "Name region saved" "Learn every character again"'])
    elif cmd == "learn":
        name = focused_name()
        if not name:
            notify("Nothing to learn", "Focus a named Dofus client while its turn popup shows")
            return
        detached(["sh", "-c", f'dofus-swap learn "$1" && notify-send -a Dofus "Learned $1" || [ $? = 3 ] || notify-send -a Dofus -u critical "Learning failed" "$1: see swap.log"', "_", name])
    elif cmd == "toggle":
        if detector_running():
            subprocess.run(["pkill", "-f", DETECTOR], check=False)
            notify("Turn swap off")
        else:
            detached(["dofus-swap", "run"])
            notify("Turn swap on")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv)
