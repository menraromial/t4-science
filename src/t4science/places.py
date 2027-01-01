"""Folder where the application puts the projects that have none of their own."""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Final

PROJECTS: Final = "T4 Science"


def documents_folder() -> Path:
    """Folder of the documents of the user, whose name depends on the language of the system."""
    given = os.environ.get("XDG_DOCUMENTS_DIR")
    if given:
        return Path(given)
    config = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    try:
        text = (config / "user-dirs.dirs").read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        text = ""
    found = re.search(r'^XDG_DOCUMENTS_DIR="(.+)"', text, re.MULTILINE)
    if found:
        path = Path(re.sub(r"^\$HOME", str(Path.home()), found[1]))
        if path.is_absolute():
            return path
    usual = Path.home() / "Documents"
    return usual if usual.is_dir() else Path.home()


def projects_folder(chosen: str) -> Path:
    """Folder chosen by the user, or one among their documents."""
    return Path(chosen).expanduser() if chosen else documents_folder() / PROJECTS
