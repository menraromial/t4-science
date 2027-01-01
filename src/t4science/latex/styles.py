"""Styles of documents: a small LaTeX document whose look a new one takes.

Those of the application are in the folder `styles`. Those of the user are in the folder of their
settings, one folder each, and are never copied elsewhere than in their documents.
"""

from __future__ import annotations

import json
import re
import shutil
import tempfile
from collections.abc import Iterable, Mapping
from functools import cache
from pathlib import Path, PurePosixPath
from threading import Lock
from typing import Any, Final

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from t4science.errors import InvalidInputError, NotFoundError
from t4science.files import write_atomic
from t4science.latex.draft import END, FOLDER, START, Kind
from t4science.project import slug

SHIPPED_DIR: Final = Path(__file__).resolve().parent / "styles"
OWN_PREFIX: Final = "my-"
DESCRIPTION: Final = "style.json"
PREVIEW: Final = "preview.png"
MAIN: Final = "main.tex"
MAX_STYLES: Final = 100
MAX_FILES: Final = 200
MAX_BYTES: Final = 40_000_000
TEXTS: Final = {
    *(".tex", ".sty", ".cls", ".bib", ".bst", ".bbx", ".cbx", ".lbx", ".def", ".cfg", ".clo"),
    *(".ltx", ".txt", ".md", ".tikz", ".csv", ".dat", ".lua"),
}
PICTURES: Final = {".png", ".jpg", ".jpeg", ".pdf", ".eps"}
OTHERS: Final = {".ttf", ".otf"}
SPECIAL: Final = {"latexmkrc", ".latexmkrc"}
CLASS: Final = re.compile(r"^[^%\n]*\\documentclass", re.M)


class DocumentStyle(BaseModel):
    """What is known of a style, besides its files."""

    model_config = ConfigDict(extra="ignore")

    name: str = Field(min_length=1, max_length=80)
    kind: Kind = "report"
    figure_style: str = Field(default="", max_length=80)  # "" keeps the one of each figure
    notes: str = Field(default="", max_length=4000)  # for the agent, in the words of the user


def checked_name(name: str) -> str:
    """Name of a file of a document, relative to its folder."""
    path = PurePosixPath(name.replace("\\", "/"))
    parts = path.parts
    usable = (
        0 < len(name) <= 200
        and not path.is_absolute()
        and len(parts) <= 6
        and all(re.fullmatch(r"[\w][\w .+@()'-]*", p) and p[-1] not in " ." for p in parts)
    )
    if str(path) in SPECIAL:
        return str(path)
    if not usable or path.suffix.lower() not in TEXTS | PICTURES | OTHERS:
        raise InvalidInputError("This file cannot be part of a document: {name}", name=name)
    return str(path)


def is_text(name: str) -> bool:
    return PurePosixPath(name).suffix.lower() in TEXTS or name in SPECIAL


def main_of(files: Mapping[str, bytes]) -> str:
    """File to compile: the one that names a class, main.tex if there are several."""
    found = [n for n, content in files.items() if n.endswith(".tex") and _is_main(content)]
    found.sort(key=lambda n: (n != MAIN, n.count("/"), n))
    return found[0] if found else ""


def _is_main(content: bytes) -> bool:
    return CLASS.search(content.decode("utf-8", "replace")) is not None


def skeleton(files: Mapping[str, bytes], kind: Kind) -> dict[str, bytes]:
    """Files of a style made from those of a document: its look without its content.

    Without a document among them, one is written that loads the preamble or the package given.
    """
    kept = dict(files)
    main = main_of(files)
    if main:
        source = files[main].decode("utf-8", "replace")
        before, found, rest = source.partition(START)
        body = ""
        if "%% T4 " in rest:
            body = rest.partition(END)[0]
        if found:
            source = f"{before}{START}{body or '\n'}{END}\n"
        del kept[main]
    else:
        loaded = []
        for name in sorted(files):
            stem, _, suffix = name.rpartition(".")
            if suffix == "tex":
                loaded.append(f"\\input{{{stem}}}")
            elif suffix == "sty":
                loaded.append(f"\\usepackage{{{stem}}}")
        classes = [n.removesuffix(".cls") for n in sorted(files) if n.endswith(".cls")]
        if not loaded and not classes:
            raise InvalidInputError("Give at least one .tex, .sty or .cls file.")
        usual = (
            r"\documentclass[11pt,aspectratio=169]{beamer}"
            if kind == "slides"
            else r"\documentclass[11pt,a4paper]{article}"
        )
        head = f"\\documentclass{{{classes[0]}}}" if classes else usual
        lines = [head, *loaded, r"\title{Title}", r"\author{Author}", r"\date{\today}"]
        source = "\n".join([*lines, "", START, END, ""])
    if f"{FOLDER}/values" not in source:
        source = source.replace(
            START,
            f"\\input{{{FOLDER}/values}}   % numbers computed by the figures\n{START}",
            1,
        )
    if "\\includegraphics" not in source and "graphicx" not in source and "beamer" not in source:
        source = source.replace(START, f"\\usepackage{{graphicx}}\n{START}", 1)
    kept[MAIN] = source.encode()
    return kept


def read_files(folder: Path) -> dict[str, bytes]:
    """Files of a style or of a document, without what the application makes."""
    found = {}
    for path in sorted(folder.rglob("*")):
        name = path.relative_to(folder).as_posix()
        if path.is_symlink() or not path.is_file() or name in {DESCRIPTION, PREVIEW}:
            continue
        if name.startswith(".") and name not in SPECIAL:
            continue
        found[name] = path.read_bytes()
    return found


def read_style(folder: Path) -> DocumentStyle | None:
    try:
        return DocumentStyle.model_validate_json((folder / DESCRIPTION).read_text(encoding="utf-8"))
    except (OSError, ValidationError):
        return None


@cache
def shipped() -> dict[str, DocumentStyle]:
    order = (
        *("report", "report-colour", "slides", "slides-colour", "talk", "course"),
        *("acm", "sigmetrics", "ieee"),
    )
    names = [*order, *sorted(p.name for p in SHIPPED_DIR.iterdir() if p.name not in order)]
    found = ((name, read_style(SHIPPED_DIR / name)) for name in names)
    return {name: style for name, style in found if style is not None}


def checked_files(files: Iterable[tuple[str, bytes]]) -> dict[str, bytes]:
    """Files given by the user, with safe names and of a reasonable size."""
    found = {checked_name(name): content for name, content in files}
    if len(found) > MAX_FILES or sum(map(len, found.values())) > MAX_BYTES:
        raise InvalidInputError("There are too many files, or they are too large (40 MB at most).")
    return found


class DocumentStyles:
    """Styles of the application and of the user."""

    def __init__(self, directory: Path) -> None:
        self._folder = directory / "document-styles"
        self._lock = Lock()

    def own(self) -> dict[str, DocumentStyle]:
        folders = sorted(self._folder.glob(f"{OWN_PREFIX}*")) if self._folder.is_dir() else []
        found = ((p.name, read_style(p)) for p in folders)
        return {name: style for name, style in found if style is not None}

    def all(self) -> dict[str, DocumentStyle]:
        """Those of the user first."""
        return {**self.own(), **shipped()}

    def folder(self, identifier: str) -> Path:
        if identifier in shipped():
            return SHIPPED_DIR / identifier
        if identifier not in self.own():
            raise NotFoundError("This style does not exist.")
        return self._folder / identifier

    def get(self, identifier: str) -> DocumentStyle:
        found = read_style(self.folder(identifier))
        if found is None:
            raise NotFoundError("This style does not exist.")
        return found

    def files(self, identifier: str) -> dict[str, bytes]:
        return read_files(self.folder(identifier))

    def _checked(self, identifier: str, style: DocumentStyle) -> DocumentStyle:
        name = " ".join(style.name.split())
        if not name:
            raise InvalidInputError("Give a name to this style.")
        others = {(s.kind, s.name.lower()) for i, s in self.all().items() if i != identifier}
        if (style.kind, name.lower()) in others:
            raise InvalidInputError("Another style has this name: {name}", name=name)
        return style.model_copy(update={"name": name})

    def save(self, style: DocumentStyle, files: Mapping[str, bytes], identifier: str = "") -> str:
        """Add a style, or replace the one that has this identifier."""
        with self._lock:
            own = self.own()
            if identifier and identifier not in own:
                raise NotFoundError("This style does not exist.")
            if not identifier and len(own) >= MAX_STYLES:
                raise InvalidInputError("There are too many styles.")
            style = self._checked(identifier, style)
            content = skeleton(files, style.kind)
            if not identifier:
                taken = {i.removeprefix(OWN_PREFIX) for i in own}
                identifier = f"{OWN_PREFIX}{slug(style.name, taken, 'style')}"
            self._folder.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(prefix=".new-", dir=self._folder) as temporary:
                made = Path(temporary, "style")
                for name, data in content.items():
                    (made / name).parent.mkdir(parents=True, exist_ok=True)
                    (made / name).write_bytes(data)
                write_atomic(made / DESCRIPTION, _dump(style))
                target = self._folder / identifier
                if target.exists():
                    target.rename(Path(temporary, "former"))
                made.rename(target)
        return identifier

    def change(self, identifier: str, changes: Mapping[str, Any]) -> None:
        """Change what is known of a style, not its files."""
        with self._lock:
            if identifier not in self.own():
                raise NotFoundError("This style does not exist.")
            style = DocumentStyle.model_validate(self.get(identifier).model_dump() | dict(changes))
            write_atomic(
                self._folder / identifier / DESCRIPTION, _dump(self._checked(identifier, style))
            )

    def remove(self, identifier: str) -> None:
        """Delete a style. The documents made with it have their own copy of its files."""
        with self._lock:
            if identifier not in self.own():
                raise NotFoundError("This style does not exist.")
            shutil.rmtree(self._folder / identifier)


def _dump(style: DocumentStyle) -> str:
    return json.dumps(style.model_dump(), ensure_ascii=False, indent=1) + "\n"
