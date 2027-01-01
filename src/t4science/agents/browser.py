"""The web page that a command opens to sign in.

Commands open a page with a program of the desktop, such as `xdg-open`. During a sign-in they find
a small script in its place, which writes the address in a file. The application opens the page
itself, and can show its address. The same script works in the sandbox, where no browser exists.
"""

from __future__ import annotations

import os
import re
import shlex
import tempfile
import webbrowser
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from typing import Final

ADDRESS: Final = re.compile(r"https?://[!-~]{4,8000}")
OPENERS: Final = (
    "xdg-open",
    "gio",
    "open",
    "sensible-browser",
    "x-www-browser",
    "www-browser",
    "wslview",
)
# a command that knows the desktop would call its own opener, outside the PATH
DESKTOP: Final = {
    "XDG_CURRENT_DESKTOP",
    "XDG_SESSION_DESKTOP",
    "DESKTOP_SESSION",
    "GNOME_DESKTOP_SESSION_ID",
    "KDE_FULL_SESSION",
}


class Opener:
    """Folder of the scripts that stand for a browser."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self._seen = folder / "opened"
        self._seen.touch()
        script = (
            '#!/bin/sh\nfor word; do case "$word" in\n'
            f"http://*|https://*) printf '%s\\n' \"$word\" >> {shlex.quote(str(self._seen))} ;;\n"
            "esac; done\n"
        )
        for name in OPENERS:
            path = folder / name
            path.write_text(script, encoding="utf-8")
            path.chmod(0o700)

    def environment(self, base: Mapping[str, str]) -> dict[str, str]:
        kept = {k: v for k, v in base.items() if k not in DESKTOP}
        return kept | {
            "PATH": f"{self.folder}:{base.get('PATH', os.defpath)}",
            "BROWSER": str(self.folder / OPENERS[0]),
            "TERM": "dumb",
            "NO_COLOR": "1",
        }

    def opened(self) -> str:
        """First address that the command wanted to open, or nothing yet."""
        text = self._seen.read_text(encoding="utf-8", errors="replace")
        first, end, _ = text.partition("\n")
        return first if end and ADDRESS.fullmatch(first) else ""


@contextmanager
def opener(work_dir: Path) -> Iterator[Opener]:
    work_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="sign-in-", dir=work_dir) as folder:
        yield Opener(Path(folder))


def open_page(address: str) -> None:
    """Open a page in the browser of the user. Without a desktop, the interface shows a link."""
    if os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY") or os.name != "posix":
        webbrowser.open(address)
