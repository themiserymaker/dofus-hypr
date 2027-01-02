"""What the terminal helpers share: language, colours, clipboard, positions."""

import os
import re
import subprocess
import sys
import unicodedata

COPY = os.environ.get("DOFUS_HUNT_COPY", "wl-copy")
LANGS = ("fr", "en", "de", "es", "pt")

# "[22,-23]", "22 -23", "pos 22,-23", "Start [22,-23]" all set the position.
POSITION = re.compile(
    r"^(?:pos|start)?\s*\[?\s*(-?\d+)\s*[, ]\s*(-?\d+)\s*\]?$", re.IGNORECASE
)

TTY = sys.stdout.isatty()
_strings = {}


def add_language(parser):
    """--lang, from DOFUS_LANG when not given, else French."""
    default = os.environ.get("DOFUS_LANG")
    parser.add_argument("--lang", choices=LANGS, default=default if default in LANGS else "fr")


def use_language(lang, catalogs):
    """Translate through catalogs[lang], English text -> translation.

    Game names exist in every language of LANGS; the helpers' own text only in
    those with a catalog, and stays English for the rest.
    """
    _strings.clear()
    _strings.update(catalogs.get(lang, {}))


def _(text):
    return _strings.get(text, text)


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


def localized(names, lang):
    return names.get(lang) or names.get("fr") or "?"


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


def travel(x, y, label):
    """Copy the /travel for a map and say so."""
    command = f"/travel {x},{y}"
    copied = copy_to_clipboard(command)
    print(f"  {green('✓')} {label}")
    print(f"    {accent(command)}  {dim(_('copied')) if copied else paint('33', _('not copied'))}")
