"""LaTeX documents of a project: one folder each, readable and compilable without the application.

A document keeps its sources in its folder, with the figures it shows in `figures`. What the
application adds is in `.t4`: description, build, last PDF and former versions.
"""

from __future__ import annotations

import fcntl
import hashlib
import io
import json
import re
import shutil
import time
import zipfile
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Final, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from t4science import fonts
from t4science.data import documents
from t4science.errors import BusyError, InvalidInputError, NotFoundError, T4Error
from t4science.figures.explanation import Result
from t4science.figures.store import NAME, Figure, FigureStore
from t4science.figures.templates import Template
from t4science.files import write_atomic
from t4science.i18n import Language
from t4science.latex import compiler, draft, markup, pictures, synctex
from t4science.latex.draft import FOLDER, Illustration, Kind
from t4science.latex.log import Problem, read_bibliography, read_log
from t4science.latex.styles import (
    PICTURES,
    DocumentStyle,
    checked_files,
    checked_name,
    is_text,
    main_of,
    read_files,
)
from t4science.latex.synctex import Place
from t4science.latex.toolchain import NAMES, Choice, Engine, Setup, Toolchain
from t4science.project import Project, slug

PLACE: Final = "documents"
STATE: Final = ".t4"
VALUES: Final = f"{FOLDER}/values.tex"
MAX_TEXT: Final = 2_000_000
MAX_VERSIONS: Final = 80
VERSION_SECONDS: Final = 600  # what the user types is kept as a version at this pace
ROUNDS: Final = 3
DRAWINGS: Final = 4  # figures drawn at the same time
SHOWN: Final = re.compile(
    rf"(?<![\w/]){FOLDER}/(?P<name>{NAME.pattern})(?:_(?P<width>column|full))?(?:\.pdf)?(?=\s*\}})"
)
QUOTED: Final = re.compile(rf"\\figvalue\s*\{{\s*({NAME.pattern})\s*\}}")
COMMENT: Final = re.compile(r"(?<!\\)%.*")
Author = Literal["user", "tools"]


class Description(BaseModel):
    """What is known of a document, besides its sources."""

    model_config = ConfigDict(extra="ignore")

    title: str = Field(default="", max_length=300)
    kind: Kind = "report"
    main: str = "main.tex"
    engine: Engine | Literal[""] = ""  # "" chooses the one that the packages need
    figure_style: str = ""  # "" shows each figure as in the project
    language: Language = "en"
    created: float = 0
    by_tools: bool = False  # the user has written nothing in it
    drawn: dict[str, str] = Field(default_factory=dict)  # files made from figures, and their mark


class Compiled(BaseModel):
    """Result of the last compilation."""

    model_config = ConfigDict(extra="ignore")

    ok: bool
    at: float
    mark: str
    engine: str = ""
    problems: list[dict[str, Any]] = Field(default_factory=list)
    pages: list[tuple[float, float]] = Field(default_factory=list)
    pdf_at: float = 0  # a failed compilation leaves the former PDF
    column_mm: float | None = None
    text_mm: float | None = None

    def problem_list(self) -> list[Problem]:
        return [Problem(**p) for p in self.problems]


@dataclass(frozen=True)
class Document:
    name: str
    description: Description
    files: list[tuple[str, int]]
    figures: list[str]  # those of the project that it shows
    updated: float
    compiled: Compiled | None = None


def mark_of(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:12]


def without_comments(text: str) -> str:
    return COMMENT.sub("", text)


class DocumentStore:
    """Reads, writes and compiles the documents of a project."""

    def __init__(
        self, project: Project, figures: FigureStore, setup: Callable[[], Setup] = Setup
    ) -> None:
        self._project = project
        self._figures = figures
        self._setup = setup  # read each time: the user can change the settings meanwhile

    @property
    def folder(self) -> Path:
        return self._project.app_dir / PLACE

    def _dir(self, name: str) -> Path:
        directory = self.folder / name
        if not NAME.fullmatch(name) or not directory.is_dir():
            raise NotFoundError("Document not found: {name}", name=name)
        return directory

    def _describe(self, directory: Path) -> Description:
        file = directory / STATE / "document.json"
        try:
            return Description.model_validate_json(file.read_text(encoding="utf-8"))
        except (OSError, ValidationError):  # a folder put there by hand
            files = read_files(directory)
            return Description(title=directory.name, main=main_of(files) or "main.tex")

    def _save(self, directory: Path, description: Description) -> None:
        (directory / STATE).mkdir(exist_ok=True)
        write_atomic(directory / STATE / "document.json", description.model_dump_json(indent=1))

    def _update(self, directory: Path, **changes: Any) -> None:
        """Change some fields only: a compilation and the editor can both do it."""
        with _lock(directory, "description.lock"):
            self._save(directory, self._describe(directory).model_copy(update=changes))

    # --- list ---------------------------------------------------------------

    def names(self) -> list[str]:
        """The latest changed first."""
        if not self.folder.is_dir():
            return []
        found = [
            p
            for p in self.folder.iterdir()
            if p.is_dir() and NAME.fullmatch(p.name) and any(p.glob("*.tex"))
        ]
        return [p.name for p in sorted(found, key=_updated, reverse=True)]

    def get(self, name: str) -> Document:
        directory = self._dir(name)
        description = self._describe(directory)
        files = [
            (path.relative_to(directory).as_posix(), path.stat().st_size)
            for path in _files(directory)
            if path.relative_to(directory).as_posix() not in description.drawn
        ]
        shown = {figure for figure, _ in _shown(self._sources(directory).values())}
        return Document(
            name,
            description,
            files,
            [n for n in self._figures.names() if n in shown],
            _updated(directory),
            self.compiled(name),
        )

    def compiled(self, name: str) -> Compiled | None:
        file = self._dir(name) / STATE / "result.json"
        try:
            return Compiled.model_validate_json(file.read_text(encoding="utf-8"))
        except (OSError, ValidationError):
            return None

    # --- creation -----------------------------------------------------------

    def _new(self, title: str, name: str = "") -> tuple[str, Path]:
        self.folder.mkdir(parents=True, exist_ok=True)
        taken = {p.name for p in self.folder.iterdir()}
        if name in taken:
            raise InvalidInputError("There is already a document {name}.", name=name)
        if name and not NAME.fullmatch(name):
            raise InvalidInputError(
                "Invalid document name: use lowercase letters without accents, digits and hyphens."
            )
        name = name or slug(title, taken, "document")
        directory = self.folder / name
        directory.mkdir()
        return name, directory

    def create(
        self,
        title: str,
        style: DocumentStyle,
        files: Mapping[str, bytes],
        figures: Sequence[str] = (),
        *,
        author: str = "",
        language: Language = "en",
        name: str = "",
    ) -> str:
        """New document with the look of a style, which shows and explains these figures."""
        title = " ".join(title.split())
        if not title:
            raise InvalidInputError("Give a title to this document.")
        shown = [self._figures.get(name) for name in dict.fromkeys(figures)]
        main = main_of(files)
        if not main:
            raise InvalidInputError("This style holds no LaTeX document.")
        texts = [c.decode("utf-8", "replace") for n, c in files.items() if is_text(n)]
        source = draft.write(
            files[main].decode("utf-8", "replace"),
            style.kind,
            [_illustration(figure) for figure in shown],
            title=title,
            author=" ".join(author.split()),
            language=language,
            texts=texts,
        )
        name, directory = self._new(title, name)
        _write_all(directory, {**files, main: source.encode()})
        self._save(
            directory,
            Description(
                title=title,
                kind=style.kind,
                main=main,
                figure_style=style.figure_style,
                language=language,
                created=time.time(),
                by_tools=True,
            ),
        )
        return name

    def bring(self, files: Iterable[tuple[str, bytes]], title: str = "") -> str:
        """Copy a document written elsewhere: its files, or an archive such as those of Overleaf."""
        content = checked_files(_unpacked(files))
        main = main_of(content)
        if not main:
            raise InvalidInputError("There is no LaTeX document (\\documentclass) in these files.")
        source = content[main].decode("utf-8", "replace")
        found = re.search(r"\\title\s*(?:\[[^\]]*\])?\s*\{([^{}\\]+)\}", source)
        title = title.strip() or (" ".join(found.group(1).split()) if found else "") or "Document"
        name, directory = self._new(title)
        _write_all(directory, content)
        kind: Kind = "slides" if re.search(r"^[^%\n]*\{beamer\}", source, re.M) else "article"
        language: Language = "fr" if re.search(r"french\]?\{babel\}", source) else "en"
        self._save(
            directory,
            Description(
                title=title[:300], kind=kind, main=main, language=language, created=time.time()
            ),
        )
        return name

    def look(self, name: str) -> dict[str, bytes]:
        """Files that a style can be made of: all but the figures of the project."""
        directory = self._dir(name)
        description = self._describe(directory)
        files = read_files(directory)
        kept = {n: c for n, c in files.items() if n not in description.drawn}
        if description.main != main_of(kept) and description.main in kept:
            kept["main.tex"] = kept.pop(description.main)
        return kept

    def remove(self, name: str) -> None:
        shutil.rmtree(self._dir(name))

    def change(self, name: str, changes: Mapping[str, Any]) -> None:
        """Title, engine, language or style of the figures."""
        directory = self._dir(name)
        with _lock(directory, "description.lock"):
            merged = self._describe(directory).model_dump() | dict(changes)
            try:
                description = Description.model_validate(merged)
            except ValidationError as error:
                raise InvalidInputError("This setting is not valid.") from error
            if description.figure_style and (
                description.figure_style not in self._project.templates()
            ):
                raise NotFoundError("This style does not exist.")
            self._save(directory, description)

    # --- sources ------------------------------------------------------------

    def _path(self, directory: Path, file: str) -> Path:
        path = directory / checked_name(file)
        if not path.resolve().is_relative_to(directory.resolve()):
            raise InvalidInputError("This file is outside the document.")
        return path

    def _sources(self, directory: Path) -> dict[str, str]:
        return {
            path.relative_to(directory).as_posix(): path.read_text("utf-8", "replace")
            for path in _files(directory)
            if is_text(path.relative_to(directory).as_posix()) and path.stat().st_size <= MAX_TEXT
        }

    def read(self, name: str, file: str) -> str:
        path = self._path(self._dir(name), file)
        if not path.is_file():
            raise NotFoundError("File not found: {path}", path=file)
        if not is_text(file) or path.stat().st_size > MAX_TEXT:
            raise InvalidInputError("This file is not a text: {path}", path=file)
        return path.read_text("utf-8", "replace")

    def file(self, name: str, file: str) -> Path:
        path = self._path(self._dir(name), file)
        if not path.is_file():
            raise NotFoundError("File not found: {path}", path=file)
        return path

    def write(
        self, name: str, file: str, text: str, *, by: Author, known: str | None = None
    ) -> str:
        """Save a source and give its mark.

        `known` is the mark of the text that was changed: another version written since is not
        replaced.
        """
        directory = self._dir(name)
        path = self._path(directory, file)
        if not is_text(file) or len(text) > MAX_TEXT:
            raise InvalidInputError("This file is not a text: {path}", path=file)
        with _lock(directory, "sources.lock"):
            description = self._describe(directory)
            if checked_name(file) in description.drawn:
                raise InvalidInputError("This file is written from the figures of the project.")
            if path.is_file():
                former = path.read_text("utf-8", "replace")
                if known is not None and mark_of(former) != known:
                    raise BusyError("This file has changed since you opened it.")
                if former == text:
                    return mark_of(text)
                _archive(directory, file, former, by)
            path.parent.mkdir(parents=True, exist_ok=True)
            write_atomic(path, text)
            if by == "user" and description.by_tools:
                self._update(directory, by_tools=False)
        return mark_of(text)

    def replace(self, name: str, file: str, old: str, new: str) -> None:
        """Replace a passage, which must be there once."""
        text = self.read(name, file)
        count = text.count(old) if old else 0
        if count != 1:
            raise InvalidInputError(
                "The passage to replace must be in the file exactly once. Found: {count}.",
                count=count,
            )
        self.write(name, file, text.replace(old, new), by="tools", known=mark_of(text))

    def passage(self, name: str, figure: str) -> str:
        """LaTeX that shows this figure of the project in this document, with its caption."""
        description = self._describe(self._dir(name))
        return draft.figure(
            self.read(name, description.main),
            description.kind,
            _illustration(self._figures.get(figure)),
            description.language,
        )

    def add(self, name: str, files: Iterable[tuple[str, bytes]]) -> list[str]:
        """Add pictures, styles or other files. One of the same name is replaced."""
        directory = self._dir(name)
        content = checked_files(_unpacked(files))
        for file in content:
            self._path(directory, file)
        with _lock(directory, "sources.lock"):
            for file in content:
                if is_text(file) and (directory / file).is_file():
                    _archive(directory, file, _text(directory / file), "tools")
            _write_all(directory, content)
            drawn = self._describe(directory).drawn
            kept = {f: m for f, m in drawn.items() if f not in content}
            self._update(directory, by_tools=False, drawn=kept)
        return list(content)

    def add_pictures(self, name: str, files: Iterable[tuple[str, bytes]]) -> list[str]:
        """Add pictures or PDF files to show. None is replaced. Gives the names they receive."""
        directory = self._dir(name)
        ready = [(given, *pictures.readable(given, content)) for given, content in files]
        names = []
        with _lock(directory, "sources.lock"):
            folder = directory / pictures.FOLDER
            known = {n: c for n, c in read_files(directory).items() if folder.name in n}
            for given, suffix, content in ready:
                file = pictures.named(given, suffix, content, known)
                self._path(directory, file)
                known[file] = content
                names.append(file)
            checked_files(known.items())
            _write_all(directory, {file: known[file] for file in names})
        return names

    def pictures(self, name: str) -> dict[str, int]:
        """Pictures of a document that are not figures of the project, with their pages."""
        directory = self._dir(name)
        drawn = self._describe(directory).drawn
        return {
            file: pictures.page_count(path)
            for path in _files(directory)
            if path.suffix.lower() in PICTURES
            and (file := path.relative_to(directory).as_posix()) not in drawn
        }

    def thumbnail(self, name: str, file: str, width: int) -> bytes:
        path = self.file(name, file)
        if path.suffix.lower() == ".eps":
            inner = Path("eps", file).with_name(f"{path.stem}{compiler.CONVERTED}")
            made = sorted((self._dir(name) / STATE / "build").glob(f"*/{inner}"))
            if not made:
                raise NotFoundError("File not found: {path}", path=file)
            path = made[0]
        return pictures.thumbnail(path, width)

    def remove_file(self, name: str, file: str) -> None:
        directory = self._dir(name)
        path = self.file(name, file)
        if checked_name(file) == self._describe(directory).main:
            raise InvalidInputError("The document cannot do without its main file.")
        if is_text(file):
            _archive(directory, file, path.read_text("utf-8", "replace"), "tools")
        path.unlink()

    def versions(self, name: str) -> list[dict[str, Any]]:
        """Former texts of the sources, the latest first."""
        found = []
        for path in sorted((self._dir(name) / STATE / "versions").glob("*.json"), reverse=True):
            try:
                saved = json.loads(path.read_text(encoding="utf-8"))
                found.append({"id": path.stem, "file": saved["file"], "at": saved["at"]})
            except (OSError, ValueError, KeyError, TypeError):
                continue
        return found

    def restore(self, name: str, version: str) -> str:
        """Put a former text back. The current one becomes a version. Gives the name of the file."""
        directory = self._dir(name)
        path = directory / STATE / "versions" / f"{version}.json"
        if not version.isdigit() or not path.is_file():
            raise NotFoundError("This version does not exist.")
        saved = json.loads(path.read_text(encoding="utf-8"))
        self.write(name, str(saved["file"]), str(saved["text"]), by="tools")
        return str(saved["file"])

    def archive(self, name: str) -> bytes:
        """The sources and the figures in a zip file, ready for Overleaf or a submission."""
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as bundle:
            for file, content in read_files(self._dir(name)).items():
                bundle.writestr(file, content)
        return buffer.getvalue()

    # --- compilation --------------------------------------------------------

    def pdf(self, name: str) -> Path:
        directory = self._dir(name)
        path = directory / STATE / "pdf" / f"{_stem(self._describe(directory).main)}.pdf"
        if not path.is_file():
            raise NotFoundError("This document has no PDF yet.")
        return path

    def compile(self, name: str) -> Compiled:
        """Compile the sources with the current figures, unless nothing has changed."""
        directory = self._dir(name)
        setup = self._setup()
        tools = Toolchain(setup)
        with _lock(directory):
            for round_ in range(ROUNDS):
                known = self.compiled(name)
                problems = self._bring_figures(directory, known)
                description = self._describe(directory)
                sources = self._sources(directory)
                choice = tools.engine_for(sources, description.main, description.engine)
                program = tools.find(choice.engine)
                identity = f"{program} {choice.missing} {fonts.mark()}"
                mark = _inputs(directory, identity)
                if known is not None and known.mark == mark and known.ok:
                    return known
                result = self._run(directory, description, sources, choice, setup, mark, problems)
                last = round_ == ROUNDS - 1
                # a source written meanwhile can be the cause of the errors, or have fixed them
                if not (last or result.ok) and _inputs(directory, identity) != mark:
                    continue
                write_atomic(directory / STATE / "result.json", result.model_dump_json(indent=1))
                measured = (result.column_mm, result.text_mm)
                before = (known.column_mm, known.text_mm) if known else (None, None)
                # the figures have the width of the page, known once it is made
                if measured == before or measured == (None, None) or last:
                    return result
                if not self._would_draw(directory, result):
                    return result
            return result

    def _run(
        self,
        directory: Path,
        description: Description,
        sources: Mapping[str, str],
        choice: Choice,
        setup: Setup,
        mark: str,
        problems: list[Problem],
    ) -> Compiled:
        if description.main not in sources:
            raise InvalidInputError("The main file is missing: {path}", path=description.main)
        # the files that an engine leaves for its next run do not suit the others
        build = directory / STATE / "build" / choice.engine
        build.mkdir(parents=True, exist_ok=True)
        for path in _files(directory):  # \include writes beside each file it reads
            (build / path.parent.relative_to(directory)).mkdir(parents=True, exist_ok=True)
        stem = _stem(description.main)
        outcome = compiler.compile_document(
            directory, build, description.main, choice.engine, setup
        )
        log = _text(build / f"{stem}.log")
        found = [
            *problems,
            *read_log(log, sources, description.main),
            *read_bibliography(_text(build / f"{stem}.blg"), sources),
        ]
        if choice.missing:
            values = {"name": choice.missing, "used": NAMES[choice.engine]}
            found.append(Problem("engine", "warning", values=values))
        if outcome.unsorted:
            found.append(Problem("biber", "warning"))
        if outcome.offline:
            found.insert(0, Problem("offline"))
        if outcome.seconds:
            found.insert(0, Problem("late", values={"count": outcome.seconds}))
        found = [_drawing(p) for p in found]
        absent = {p.values["name"] for p in problems if p.code == "figure"}
        found = [  # LaTeX says again that the file of such a figure is missing
            p for p in found if p.code != "file" or Path(p.values["name"]).stem not in absent
        ]
        produced = build / f"{stem}.pdf"
        kept = directory / STATE / "pdf"
        pages: list[tuple[float, float]] = []
        now = time.time()
        made = produced.is_file() and not produced.is_symlink()
        former = self.compiled(directory.name)
        if made:
            kept.mkdir(exist_ok=True)
            try:
                pages = documents.pdf_sizes(produced)
            except InvalidInputError:
                made = False
            else:
                for suffix in (".pdf", ".synctex.gz"):
                    if (build / f"{stem}{suffix}").is_file():
                        shutil.copyfile(build / f"{stem}{suffix}", kept / f".{stem}{suffix}")
                        (kept / f".{stem}{suffix}").replace(kept / f"{stem}{suffix}")
        if not made and not any(p.level == "error" for p in found):
            found.insert(0, Problem("empty"))
        measured = compiler.widths(log)
        return Compiled(
            ok=made and not any(p.level == "error" for p in found),
            at=now,
            mark=mark,
            engine=choice.engine,
            problems=[vars(p) for p in found],
            pages=pages if made or former is None else former.pages,
            pdf_at=now if made else (former.pdf_at if former else 0),
            column_mm=measured.get("column_mm", former.column_mm if former else None),
            text_mm=measured.get("text_mm", former.text_mm if former else None),
        )

    def source_at(self, name: str, page: int, x: float, y: float) -> tuple[str, int] | None:
        """Source of what is printed at this place of a page, in points."""
        produced = self.pdf(name)
        return synctex.source_of(_sync(produced), compiler.DOCUMENT, page, x, y)

    def place_of(self, name: str, file: str, line: int) -> Place | None:
        """Where a line of a source is printed."""
        produced = self.pdf(name)
        return synctex.place_of(_sync(produced), compiler.DOCUMENT, checked_name(file), line)

    # --- figures ------------------------------------------------------------

    def _style(
        self, figure: Figure, width: str, wanted: str, compiled: Compiled | None
    ) -> Template | None:
        """Style of the copy of a figure, or None if the figure can be used as it is."""
        templates = self._project.templates()
        own = templates.get(figure.template) or templates["article"]
        style = templates.get(wanted, own)
        key = width or (figure.width if style is own else "full")
        inches = (style.widths_in.column if key == "column" else None) or style.widths_in.full
        room = compiled and (compiled.column_mm if width == "column" else compiled.text_mm)
        fits = not room or inches * 25.4 <= room + 0.5
        if room and not fits:
            inches = max(0.8, round(room / 25.4, 3))
        as_it_is = style is own and fits and key == figure.width and not figure.template_changed
        if as_it_is:
            return None
        changes: dict[str, Any] = {"widths_in": {"full": inches}}
        if style is not own and own.kind == "own":
            # the colours and the fonts that the user chose, at the size of this document
            changes["look"] = own.look.model_dump()
        return Template.model_validate(style.model_dump() | changes)

    def _plans(
        self, directory: Path, compiled: Compiled | None
    ) -> Iterator[tuple[str, Figure, Template | None, str]]:
        """Files of figures that the document needs: name, figure, style and mark of each."""
        wanted = self._describe(directory).figure_style
        known = set(self._figures.names())
        for name, width in sorted(_shown(self._sources(directory).values())):
            if name not in known:
                continue
            figure = self._figures.get(name)
            if figure.rendered_at is None:
                continue
            style = self._style(figure, width, wanted, compiled)
            drawing = style.drawing() if style else "as it is"
            mark = mark_of(f"{figure.rendered_at} {figure.style.as_json()} {drawing}")
            file = f"{FOLDER}/{name}{f'_{width}' if width else ''}.pdf"
            yield file, figure, style, mark

    def _would_draw(self, directory: Path, compiled: Compiled) -> bool:
        drawn = self._describe(directory).drawn
        return any(drawn.get(f) != m for f, _, _, m in self._plans(directory, compiled))

    def _bring_figures(self, directory: Path, compiled: Compiled | None) -> list[Problem]:
        """Write the figures and the values that the document uses, when they have changed."""
        description = self._describe(directory)
        drawn = dict(description.drawn)
        problems: list[Problem] = []
        todo: list[tuple[str, Figure, Template | None, str]] = []
        for plan in self._plans(directory, compiled):
            file, _, _, mark = plan
            target = directory / file
            if target.exists() and file not in drawn:
                continue  # a file of the user
            if drawn.get(file) != mark or not target.is_file():
                todo.append(plan)

        def draw(plan: tuple[str, Figure, Template | None, str]) -> Problem | None:
            file, figure, style, _ = plan
            target = directory / file
            target.parent.mkdir(parents=True, exist_ok=True)
            if style is not None and self._figures.draw_as(figure.name, style, target).ok:
                return None
            shutil.copyfile(self._figures.export(figure.name, "figure.pdf"), target)
            values = {"name": figure.name}
            return Problem("drawing", "warning", values=values) if style is not None else None

        with ThreadPoolExecutor(DRAWINGS) as pool:
            for plan, problem in zip(todo, pool.map(draw, todo), strict=True):
                drawn[plan[0]] = plan[3]
                if problem is not None:
                    problems.append(problem)
        sources = self._sources(directory)
        problems += self._missing(directory, sources)
        text = markup.values(self._results(sources), description.language)
        if not (directory / VALUES).is_file() or _text(directory / VALUES) != text:
            (directory / FOLDER).mkdir(exist_ok=True)
            write_atomic(directory / VALUES, text)
        drawn[VALUES] = ""
        if drawn != description.drawn:
            self._update(directory, drawn=drawn)
        return problems

    def _missing(self, directory: Path, sources: Mapping[str, str]) -> list[Problem]:
        found = []
        known = set(self._figures.drawn())
        for file, text in sources.items():
            for number, line in enumerate(text.splitlines(), 1):
                for match in SHOWN.finditer(without_comments(line)):
                    here = list((directory / FOLDER).glob(f"{Path(match.group(0)).stem}.*"))
                    if match["name"] not in known | {"values"} and not here:
                        values = {"name": match["name"]}
                        found.append(Problem("figure", "error", file, number, values))
        return found

    def _results(self, sources: Mapping[str, str]) -> dict[str, list[Result]]:
        quoted = {name for text in sources.values() for name in QUOTED.findall(text)}
        return {n: self._figures.get(n).results for n in self._figures.names() if n in quoted}


def _illustration(figure: Figure) -> Illustration:
    saved = figure.explanation
    usable = saved is not None and not figure.explanation_stale
    return Illustration(
        figure.name,
        saved.explanation if saved is not None and usable else None,
        figure.width == "column",
        figure.kind == "diagram",
    )


def _shown(sources: Iterable[str]) -> set[tuple[str, str]]:
    """Figures that the sources include, with the width they ask for."""
    return {
        (match["name"], match["width"] or "")
        for text in sources
        for match in SHOWN.finditer(without_comments(text))
        if match["name"] != "values"
    }


def _sync(produced: Path) -> Path:
    return produced.with_suffix(".synctex.gz")


def _drawing(problem: Problem) -> Problem:
    """LaTeX looks for the PDF made from an EPS file, whose name says nothing to the user."""
    name = str(problem.values.get("name", ""))
    if problem.code != "file" or not name.endswith(compiler.CONVERTED):
        return problem
    return replace(problem, code="eps", values={"name": name.replace(compiler.CONVERTED, ".eps")})


def _stem(main: str) -> str:
    return Path(main).stem


def _files(directory: Path) -> list[Path]:
    """Files of a document, without those of the application."""
    return [
        path
        for path in sorted(directory.rglob("*"))
        if path.is_file()
        and not path.is_symlink()
        and (path.relative_to(directory).parts[0][0] != "." or path.name == ".latexmkrc")
    ]


def _updated(directory: Path) -> float:
    return max((p.stat().st_mtime for p in _files(directory)), default=directory.stat().st_mtime)


def _inputs(directory: Path, engine: str) -> str:
    """Mark that changes with any file of the document."""
    seen = hashlib.sha256(engine.encode())
    for path in _files(directory):
        state = path.stat()
        seen.update(f"{path.relative_to(directory)} {state.st_size} {state.st_mtime_ns}\n".encode())
    return seen.hexdigest()[:16]


def _text(path: Path) -> str:
    try:
        return path.read_text("utf-8", "replace")
    except OSError:
        return ""


def _write_all(directory: Path, files: Mapping[str, bytes]) -> None:
    for name, content in files.items():
        (directory / name).parent.mkdir(parents=True, exist_ok=True)
        (directory / name).write_bytes(content)


def _archive(directory: Path, file: str, text: str, by: Author) -> None:
    """Keep a text before it is replaced. Small steps of the user are grouped."""
    folder = directory / STATE / "versions"
    folder.mkdir(parents=True, exist_ok=True)
    known = sorted(folder.glob("*.json"))
    if by == "user" and known and time.time() - known[-1].stat().st_mtime < VERSION_SECONDS:
        try:
            if json.loads(known[-1].read_text(encoding="utf-8"))["file"] == file:
                return
        except (OSError, ValueError, KeyError, TypeError):
            pass
    number = int(known[-1].stem) + 1 if known else 1
    saved = {"file": file, "at": time.time(), "text": text}
    write_atomic(folder / f"{number:05d}.json", json.dumps(saved, ensure_ascii=False))
    for old in known[: max(0, len(known) + 1 - MAX_VERSIONS)]:
        old.unlink()


def _unpacked(files: Iterable[tuple[str, bytes]]) -> Iterator[tuple[str, bytes]]:
    """Files, and those inside the zip archives. Anything that is not a source is left out."""
    for name, content in files:
        if not name.lower().endswith(".zip"):
            yield name, content
            continue
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as bundle:
                members = [m for m in bundle.infolist() if not m.is_dir()]
                if sum(m.file_size for m in members) > 200_000_000:
                    raise InvalidInputError("This archive is too large.")
                shared = _shared_folder([m.filename for m in members])
                for member in members:
                    inner = member.filename.removeprefix(shared)
                    if _is_source(inner):
                        yield inner, bundle.read(member)
        except (zipfile.BadZipFile, NotImplementedError, RuntimeError) as error:
            raise InvalidInputError("This archive cannot be read: {name}", name=name) from error


def _shared_folder(names: list[str]) -> str:
    """Folder that holds every file, such as the one GitHub adds."""
    first = {n.partition("/")[0] for n in names if not n.startswith("__MACOSX")}
    folder = next(iter(first)) if len(first) == 1 else ""
    return f"{folder}/" if folder and all("/" in n for n in names) else ""


def _is_source(name: str) -> bool:
    try:
        return bool(checked_name(name))
    except T4Error:
        return False


@contextmanager
def _lock(directory: Path, name: str = "build.lock") -> Iterator[None]:
    """One at a time, between the application and the agent."""
    (directory / STATE).mkdir(exist_ok=True)
    with (directory / STATE / name).open("w") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        yield
