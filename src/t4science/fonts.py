"""Fonts of this machine that a figure can use."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import time
from collections.abc import Mapping
from functools import lru_cache
from pathlib import Path
from typing import Final

from t4science.files import write_atomic

FILES: Final = (".ttf", ".otf", ".ttc")
INDEX: Final = "fonts.json"
KIT: Final = "Liberation Sans"  # of the figures whose style names none
SYSTEM: Final = Path("/usr")  # always visible in the sandbox
FRESH_SECONDS: Final = 20  # a font installed meanwhile is found without a restart
MAX_SINGLE_FILES: Final = 400
# a font that cannot write numbers is of no use on an axis
COMMAND: Final = (
    *("fc-list", ":charset=30 41 61"),
    *("--format", "%{family[0]}|%{file}\n"),
)
# fonts of signs and pictures, which claim to hold letters and digits
SIGNS: Final = frozenset(
    (
        *("bookshelf symbol 7", "cmex10", "cmsy10", "d050000l", "esint10", "marlett"),
        *("mt extra", "msam10", "msbm10", "opensymbol", "standard symbols ps", "stmary10"),
        *("symbol", "wasy10", "webdings", "wingdings", "wingdings 2", "wingdings 3"),
        "zapf dingbats",
    )
)
# those that conferences and journals ask for, and free ones with the same widths
USUAL: Final = (
    *("Liberation Sans", "Arial", "Helvetica", "Liberation Serif", "Times New Roman"),
    *("Linux Libertine O", "Libertinus Serif", "Latin Modern Roman", "STIX Two Text"),
    *("Source Sans 3", "DejaVu Sans"),
)


def installed() -> Mapping[str, tuple[str, ...]]:
    """Files of each font family, in the order of their names."""
    return _read(int(time.monotonic() // FRESH_SECONDS))


@lru_cache(maxsize=1)
def _read(_period: int) -> dict[str, tuple[str, ...]]:
    try:
        listed = subprocess.run(COMMAND, capture_output=True, text=True, timeout=10, check=True)
    except (OSError, subprocess.SubprocessError):
        return {}
    found: dict[str, set[str]] = {}
    for line in listed.stdout.splitlines():
        family, _, file = line.partition("|")
        if file.lower().endswith(FILES) and family.lower() not in SIGNS:
            found.setdefault(family, set()).add(str(Path(file).resolve()))
    return {name: tuple(sorted(found[name])) for name in sorted(found, key=str.lower)}


def mark() -> str:
    """Changes when a font is added or removed."""
    return hashlib.sha256("\n".join(installed()).encode()).hexdigest()[:12]


def find(text: str) -> list[str]:
    """Families whose name holds these words."""
    words = text.lower().split()
    return [name for name in installed() if all(word in name.lower() for word in words)]


def like(name: str) -> str:
    """Installed font that stands in for this one, or for a kind such as "serif"."""
    return _like(name, int(time.monotonic() // FRESH_SECONDS))


@lru_cache(maxsize=256)
def _like(name: str, _period: int) -> str:
    try:
        answer = subprocess.run(
            ["fc-match", "--format", "%{family[0]}", name.replace(",", " ").replace(":", " ")],
            capture_output=True,
            text=True,
            timeout=10,
            check=True,
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    return answer.stdout if answer.stdout in installed() else ""


def equivalent(name: str) -> str:
    """Font made to replace this one, such as Arimo for Arial, or "" when none is known."""
    found = like(name)
    return "" if found == like("no such font") else found


def kit() -> str:
    """Font of the figures whose style names none, among those of this machine."""
    return KIT if KIT in installed() else like(KIT) or KIT


def folders() -> list[str]:
    """Folders and files to show to a script, besides those of the system."""
    data = os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share"
    places = [p.resolve() for p in (Path(data) / "fonts", Path.home() / ".fonts") if p.is_dir()]
    outside = [
        Path(file)
        for files in installed().values()
        for file in files
        if not Path(file).is_relative_to(SYSTEM)
    ]
    used = [p for p in places if any(file.is_relative_to(p) for file in outside)]
    single = sorted({f for f in outside if not any(f.is_relative_to(p) for p in used)})
    return [str(p) for p in (*used, *single[:MAX_SINGLE_FILES])]


def write_index(folder: Path) -> None:
    """Write where the kit finds each font: fontconfig does not see them all in the sandbox."""
    file = folder / INDEX
    text = json.dumps({"": [kit()], **installed()}, ensure_ascii=False, indent=0)
    try:
        if file.read_text(encoding="utf-8") == text:
            return
    except FileNotFoundError:
        pass
    write_atomic(file, text)
