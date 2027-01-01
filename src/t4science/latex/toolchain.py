"""LaTeX programs of this machine: which ones there are, and which one a document can use."""

from __future__ import annotations

import os
import re
import subprocess
from collections.abc import Mapping
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Final, Literal, get_args

from t4science import machine
from t4science.errors import InvalidInputError

Engine = Literal["pdflatex", "lualatex", "xelatex", "tectonic"]
ENGINES: Final[tuple[Engine, ...]] = get_args(Engine)
NAMES: Final[dict[Engine, str]] = {
    "pdflatex": "pdfLaTeX",
    "lualatex": "LuaLaTeX",
    "xelatex": "XeLaTeX",
    "tectonic": "Tectonic",
}
# where TeX is often put. An application opened from the desktop does not have the PATH of a shell.
PLACES: Final = (
    *(("~/texlive", "*/bin/*"), ("~/.TinyTeX", "bin/*"), ("/usr/local/texlive", "*/bin/*")),
    *(("/opt/texlive", "*/bin/*"), ("/opt/texlive", "bin/*"), ("~/.local", "bin")),
    *(("~", "bin"), ("~/.cargo", "bin"), ("/usr/local", "bin"), ("/usr", "bin")),
)
MAGIC: Final = re.compile(r"^%\s*!\s*TEX\s+(?:TS-)?program\s*=\s*(\w+)", re.IGNORECASE | re.M)
# what only the engines that read the fonts of the machine understand
MODERN: Final = re.compile(
    r"^[^%\n]*(?:\{(?:fontspec|unicode-math)\}|\\set(?:main|sans|mono)font)", re.M
)
LUA: Final = re.compile(r"^[^%\n]*(?:\{luacode\}|\\directlua)", re.M)


@dataclass(frozen=True)
class Setup:
    """What the user has chosen for LaTeX. Empty: what the machine has."""

    engine: Engine | Literal[""] = ""
    folder: str = ""  # where their TeX is, when it is in no usual place
    own: str = ""  # Tectonic, once downloaded by the application


@dataclass(frozen=True)
class Choice:
    """Engine of a compilation, and the one that the document named but the machine lacks."""

    engine: Engine
    missing: str = ""


class Toolchain:
    """Programs that can be used with a setup."""

    def __init__(self, setup: Setup) -> None:
        self._setup = setup
        given = Path(setup.folder).expanduser() if setup.folder else None
        self._given = [given, given / "bin", *_latest(given, "bin/*")] if given else []
        self._folders = [*self._given, *_usual()]

    def find(self, name: str) -> Path | None:
        found = machine.find(name, self._folders)
        if found is None and name == "tectonic" and self._setup.own:
            own = Path(self._setup.own)
            return own if own.is_file() else None
        return found

    def engines(self) -> dict[Engine, Path]:
        """Engines of this machine."""
        return {name: path for name in ENGINES if (path := self.find(name)) is not None}

    def folder_holds(self) -> bool:
        """Whether the folder given by the user has an engine."""
        return any(machine.find(name, self._given) for name in ENGINES)

    def engine_for(self, sources: Mapping[str, str], main: str, wanted: str = "") -> Choice:
        """Engine of a document: the one it names, else the preferred one if it suits it."""
        here = self.engines()
        if not here:
            raise InvalidInputError(
                "No LaTeX compiler was found on this machine. Install one, or download Tectonic "
                "in the LaTeX settings."
            )
        magic = MAGIC.search(sources.get(main, ""))
        named = wanted or (magic.group(1).lower() if magic else "")
        for engine in here:
            if engine == named:
                return Choice(engine)
        suited = suited_to(sources)
        missing = NAMES[known] if (known := _engine(named)) else ""
        if self._setup.engine in suited and self._setup.engine in here:
            return Choice(self._setup.engine, missing)
        for engine in suited:
            if engine in here:
                return Choice(engine, missing)
        raise InvalidInputError(
            "This document needs {names}, which this machine does not have.",
            names=" / ".join(NAMES[e] for e in suited),
        )


def suited_to(sources: Mapping[str, str]) -> tuple[Engine, ...]:
    """Engines that understand these sources, the best one first."""
    if any(LUA.search(text) for text in sources.values()):
        return ("lualatex",)
    if any(MODERN.search(text) for text in sources.values()):
        return ("lualatex", "xelatex", "tectonic")
    return ("pdflatex", "lualatex", "xelatex", "tectonic")


def _engine(name: str) -> Engine | None:
    return next((e for e in ENGINES if e == name), None)


def _latest(place: Path, pattern: str) -> list[Path]:
    """Folders of a pattern, the most recent TeX Live first."""
    return sorted((p for p in place.glob(pattern) if p.is_dir()), reverse=True)


def _usual() -> list[Path]:
    path = [Path(p) for p in os.environ.get("PATH", "").split(os.pathsep) if p]
    found = [p for base, end in PLACES for p in _latest(Path(base).expanduser(), end)]
    return list(dict.fromkeys([*path, *found]))


def detail(program: Path) -> str:
    """Version of an engine, such as "TeX Live 2025"."""
    return _detail(program, program.stat().st_mtime)


@lru_cache(maxsize=32)
def _detail(program: Path, _changed: float) -> str:
    try:
        answer = subprocess.run(
            [str(program), "--version"], capture_output=True, text=True, timeout=20, check=False
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    first = next(iter(answer.stdout.splitlines()), "")
    distribution = re.search(r"\((.+)\)\s*$", first)
    number = re.search(r"\d+(?:\.\d+)+", first)
    return distribution.group(1) if distribution else number.group(0) if number else ""
