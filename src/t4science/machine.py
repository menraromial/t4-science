"""What depends on the machine of the user: where its programs are, and how to add one."""

from __future__ import annotations

import os
import platform
import shutil
from pathlib import Path
from typing import Final

from t4science.errors import InvalidInputError

# packages of each family of distributions, with the command that installs them
INSTALLERS: Final = {
    "debian": "sudo apt install",
    "fedora": "sudo dnf install",
    "arch": "sudo pacman -S",
    "suse": "sudo zypper install",
}
LATEX: Final = {
    "debian": "latexmk biber texlive-latex-extra texlive-plain-generic texlive-bibtex-extra "
    "texlive-fonts-extra texlive-science texlive-publishers texlive-luatex texlive-xetex "
    "texlive-lang-french",
    "fedora": "latexmk biber texlive-scheme-medium texlive-collection-latexextra "
    "texlive-collection-fontsextra texlive-collection-publishers "
    "texlive-collection-langfrench",
    "arch": "biber texlive-basic texlive-binextra texlive-latexextra texlive-fontsextra "
    "texlive-mathscience texlive-publishers texlive-luatex texlive-xetex texlive-langfrench",
    "suse": "texlive-latexmk texlive-biber texlive-scheme-medium",
}


def family() -> str:
    """Family of this distribution, or "" when it is unknown."""
    try:
        system = platform.freedesktop_os_release()
    except OSError:
        return ""
    names = [system.get("ID", ""), *system.get("ID_LIKE", "").split()]
    known = {"ubuntu": "debian", "rhel": "fedora", "opensuse": "suse"}
    return next((f for n in names if (f := known.get(n, n)) in INSTALLERS), "")


def latex_command() -> str:
    """Command that installs LaTeX here, or "" when it is unknown."""
    found = family()
    return f"{INSTALLERS[found]} {LATEX[found]}" if found else ""


def find(name: str, folders: list[Path]) -> Path | None:
    """Program in these folders, in their order."""
    found = shutil.which(name, path=os.pathsep.join(map(str, folders)) or os.devnull)
    return Path(found) if found else None


def bubblewrap() -> str:
    """Program that makes the sandboxes."""
    found = shutil.which("bwrap")
    if found is not None:
        return found
    installer = INSTALLERS.get(family())
    if installer is None:
        raise InvalidInputError(
            "bubblewrap is missing. Install it with the package manager of your system."
        )
    raise InvalidInputError(
        "bubblewrap is missing. Install it with: {command}", command=f"{installer} bubblewrap"
    )
