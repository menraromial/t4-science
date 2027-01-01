"""Figures of a project: one folder per figure, with script, settings, versions and exports."""

from __future__ import annotations

import fcntl
import json
import re
import shutil
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

from pydantic import ValidationError

from t4science.errors import InvalidInputError, NotFoundError
from t4science.figures import explanation as explanations
from t4science.figures.explanation import Explanation, Result, Saved
from t4science.figures.live import Key, LiveError, LiveFigures, Request
from t4science.figures.report import Report, RunResult
from t4science.figures.sandbox import run_script
from t4science.figures.style import Style
from t4science.figures.templates import GENERAL, Template
from t4science.files import write_atomic
from t4science.project import Project

NAME: Final = re.compile(r"[a-z0-9][a-z0-9-]{0,59}")
RESERVED: Final = {"kit", "conversations", "documents"}
EXPORTS: Final = ("figure.pdf", "figure.svg", "figure.png")
PREVIEW: Final = ("preview.svg", "elements.json", "report.json")
MAX_SCRIPT_CHARS: Final = 200_000


@dataclass(frozen=True)
class Figure:
    """State of a figure on disk."""

    name: str
    script: str
    template: str
    template_name: str
    template_changed: bool  # since the drawing
    width: str
    decimal_comma: bool
    versions: int
    rendered_at: float | None
    stale: bool
    report: Report | None
    data: list[str]
    results: list[Result]
    explanation: Saved | None
    explanation_stale: bool
    style: Style
    explanation_restyled: bool


@dataclass(frozen=True)
class Preview:
    """Drawing shown in the interface, and description of its elements."""

    svg: str
    description: dict[str, Any]


class FigureStore:
    """Reads, writes and runs the figures of a project."""

    def __init__(self, project: Project, live: LiveFigures | None = None) -> None:
        self._project = project
        self._live = live

    def _dir(self, name: str) -> Path:
        if not NAME.fullmatch(name) or name in RESERVED:
            raise InvalidInputError(
                "Invalid figure name: use lowercase letters without accents, digits and hyphens."
            )
        return self._project.app_dir / name

    def _existing(self, name: str) -> Path:
        directory = self._dir(name)
        if not (directory / "figure.py").is_file():
            raise NotFoundError("Figure not found: {name}", name=name)
        return directory

    def names(self) -> list[str]:
        """Names of the figures, the latest modified first."""
        scripts = [
            p
            for p in self._project.app_dir.glob("*/figure.py")
            if NAME.fullmatch(p.parent.name) and p.parent.name not in RESERVED
        ]
        scripts.sort(key=lambda p: p.stat().st_mtime, reverse=True)
        return [p.parent.name for p in scripts]

    def drawn(self) -> list[str]:
        """Names of the figures that have an image. An agent also writes scripts without one."""
        directory = self._project.app_dir
        return [n for n in self.names() if (directory / n / "out" / "figure.pdf").is_file()]

    def get(self, name: str) -> Figure:
        directory = self._existing(name)
        settings = _read_json(directory / "figure.json", {})
        pdf = directory / "out" / "figure.pdf"
        rendered_at = pdf.stat().st_mtime if pdf.exists() else None
        script = (directory / "figure.py").read_text(encoding="utf-8")
        explanation, explanation_stale = explanations.load(directory, script)
        style = _read_style(directory)
        report = _read_report(directory / "out")
        template_id = str(settings.get("template", "sigmetrics"))
        template = self._project.templates().get(template_id)
        return Figure(
            name=name,
            script=script,
            template=template_id,
            template_name=template.name if template else template_id,
            template_changed=template is not None
            and report is not None
            and report.drawn_with not in {"", template.drawing()},
            width=settings.get("width", "full"),
            decimal_comma=bool(settings.get("decimal_comma", False)),
            versions=len(_versions(directory)),
            rendered_at=rendered_at,
            stale=rendered_at is not None
            and (directory / "figure.py").stat().st_mtime > rendered_at,
            report=report,
            data=_read_data(directory / "out"),
            results=_read_results(directory / "out"),
            explanation=explanation,
            explanation_stale=explanation_stale,
            style=style,
            explanation_restyled=explanation is not None
            and explanation.appearance != style.appearance(),
        )

    def explain(self, name: str, explanation: Explanation) -> None:
        """Save the explanation of the displayed figure."""
        figure = self.get(name)
        if figure.rendered_at is None or figure.stale:
            raise InvalidInputError("The current script has not produced a figure to explain.")
        available = explanations.describe_results(
            figure.results, figure.script, self._project.mode()
        )
        explanations.check_formulas(explanation)
        explanations.check_markers(explanation, figure.results, available)
        explanations.save(
            self._existing(name),
            figure.script,
            explanation,
            figure.results,
            figure.style.appearance(),
        )

    def export(self, name: str, filename: str) -> Path:
        """Path of an exported file, redrawn if the style has changed since."""
        if filename not in EXPORTS:
            raise NotFoundError("File not found: {path}", path=filename)
        directory = self._existing(name)
        path = directory / "out" / filename
        if path.is_file() and _is_newer(directory / "style.json", path):
            self.refresh(name)
        if not path.is_file():
            raise NotFoundError("This figure has not been produced yet.")
        return path

    def write_script(self, name: str, source: str) -> None:
        """Replace the script. The former one becomes a version."""
        if len(source) > MAX_SCRIPT_CHARS:
            raise InvalidInputError("This script is too long.")
        directory = self._dir(name)
        script = directory / "figure.py"
        if not script.exists():
            self._create(directory)
        if script.exists():
            if script.read_text(encoding="utf-8") == source:
                return
            _archive(directory)
        write_atomic(script, source)

    def _create(self, directory: Path) -> None:
        """Prepare a figure, with the style of the project or of the latest modified figure."""
        latest = next(iter(self.names()), None)
        directory.mkdir(exist_ok=True)
        wanted = self._project.preferences()
        settings = {"template": GENERAL, "width": "full"}
        if self._project.has_format(wanted.template, wanted.width):
            settings = {"template": wanted.template, "width": wanted.width}
        elif latest is not None:
            source = self._project.app_dir / latest / "figure.json"
            if source.is_file():
                shutil.copyfile(source, directory / "figure.json")
            return
        write_atomic(directory / "figure.json", json.dumps(settings))

    def current_template(self, name: str = "") -> Template | None:
        """Style of this figure, or the one that a new figure would take."""
        templates = self._project.templates()
        if not name:
            wanted = self._project.preferences()
            if self._project.has_format(wanted.template, wanted.width):
                return templates[wanted.template]
            name = next(iter(self.names()), "")
        if not name:
            return templates.get(GENERAL)
        settings = _read_json(self._existing(name) / "figure.json", {})
        return templates.get(str(settings.get("template", "sigmetrics")))

    def restore_previous(self, name: str) -> None:
        """Go back to the previous version of the script."""
        directory = self._existing(name)
        versions = _versions(directory)
        if not versions:
            raise InvalidInputError("There is no previous version.")
        versions[-1].replace(directory / "figure.py")

    def set_format(self, name: str, template: str, width: str, *, decimal_comma: bool) -> None:
        """Choose the figure style and the width."""
        if not self._project.has_format(template, width):
            raise InvalidInputError("This style does not exist in this width.")
        settings = {"template": template, "width": width, "decimal_comma": decimal_comma}
        write_atomic(self._dir(name) / "figure.json", json.dumps(settings))

    # --- style --------------------------------------------------------------

    def preview(self, name: str) -> Preview | None:
        """Latest drawing, or None if the figure has to be drawn again to be edited."""
        out = self._existing(name) / "out"
        description = _read_json(out / "elements.json", None)
        try:
            svg = (out / "preview.svg").read_text(encoding="utf-8")
        except FileNotFoundError:
            return None
        return Preview(svg, description) if isinstance(description, dict) else None

    def set_style(self, name: str, style: Style) -> RunResult:
        """Redraw the preview with this style, which is saved only if it can be drawn."""
        directory = self._existing(name)
        result = self._render_live(directory, style, full=False)
        if result.ok:
            write_atomic(
                directory / "style.json", json.dumps(style.as_json(), ensure_ascii=False, indent=1)
            )
        return result

    def refresh(self, name: str) -> RunResult:
        """Write the exports again with the saved style."""
        directory = self._existing(name)
        if self._live is None:
            return self.run(name)
        return self._render_live(directory, _read_style(directory), full=True)

    def _render_live(self, directory: Path, style: Style, *, full: bool) -> RunResult:
        if self._live is None:
            raise RuntimeError("This figure store cannot draw style edits.")
        script = (directory / "figure.py").read_text(encoding="utf-8")
        settings = directory / "figure.json"
        context = settings.read_text("utf-8") if settings.exists() else ""
        template = self.current_template(directory.name)
        drawing = template.drawing() if template else ""
        key: Key = (directory, script, f"{context}{self._project.folders()}{drawing}")

        def collect(produced: Path) -> None:
            with _lock(directory):
                for name in (*EXPORTS, *PREVIEW, "data.json", "results.json"):
                    source = produced / name
                    if source.is_file() and not source.is_symlink():
                        source.replace(directory / "out" / name)

        try:
            self._live.render(
                Request(self._project, directory, key, style.as_json(), full, collect)
            )
        except LiveError as error:
            return RunResult(ok=False, output=str(error))
        return RunResult(
            ok=True,
            report=_read_report(directory / "out"),
            data=_read_data(directory / "out"),
            results=_read_results(directory / "out"),
            script=script,
        )

    def run(self, name: str) -> RunResult:
        """Run the script. If it fails, the previous exports stay in place."""
        directory = self._existing(name)
        with (
            _lock(directory),
            tempfile.TemporaryDirectory(prefix=".run-", dir=directory) as temporary,
        ):
            staging = Path(temporary, "out")
            staging.mkdir()
            script = (directory / "figure.py").read_text(encoding="utf-8")
            completed = run_script(self._project, directory, staging)
            if completed.code != 0:
                return RunResult(ok=False, output=completed.output)
            if not all((staging / f).is_file() for f in EXPORTS):
                missing = "The script ended without calling t4.export(fig)."
                return RunResult(ok=False, output=f"{completed.output}\n{missing}")
            _replace_dir(staging, directory / "out")
        return RunResult(
            ok=True,
            report=_read_report(directory / "out"),
            output=completed.output,
            data=_read_data(directory / "out"),
            results=_read_results(directory / "out"),
            script=script,
        )

    def draw_as(self, name: str, style: Template, target: Path) -> RunResult:
        """Draw a copy of a figure with another style. The figure itself does not change."""
        directory = self._existing(name)
        settings = _read_json(directory / "figure.json", {})
        copied = settings | {"width": "full", "drawn_as": style.as_json()}
        with tempfile.TemporaryDirectory(prefix=".copy-", dir=self._project.app_dir) as temporary:
            place, staging = Path(temporary, "figure"), Path(temporary, "out")
            place.mkdir()
            staging.mkdir()
            for file in ("figure.py", "style.json"):
                if (directory / file).is_file():
                    shutil.copyfile(directory / file, place / file)
            (place / "figure.json").write_text(json.dumps(copied), encoding="utf-8")
            completed = run_script(self._project, place, staging)
            produced = staging / "figure.pdf"
            if completed.code != 0 or not produced.is_file() or produced.is_symlink():
                return RunResult(ok=False, output=completed.output)
            target.parent.mkdir(parents=True, exist_ok=True)
            produced.replace(target)
            return RunResult(ok=True, report=_read_report(staging))


def _versions(directory: Path) -> list[Path]:
    return sorted((directory / "versions").glob("[0-9]*.py"))


def _archive(directory: Path) -> None:
    versions = _versions(directory)
    number = int(versions[-1].stem) + 1 if versions else 1
    (directory / "versions").mkdir(exist_ok=True)
    shutil.copy2(directory / "figure.py", directory / "versions" / f"{number:04d}.py")


def _replace_dir(source: Path, target: Path) -> None:
    for stale in target.iterdir():
        if stale.is_file():
            stale.unlink()
    for produced in source.iterdir():
        if produced.is_file() and not produced.is_symlink():
            produced.replace(target / produced.name)


@contextmanager
def _lock(directory: Path) -> Iterator[None]:
    """One run at a time per figure, between the application and the agent."""
    with (directory / ".lock").open("w") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        yield


def _read_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def _read_report(out: Path) -> Report | None:
    raw = _read_json(out / "report.json", None)
    try:
        return Report.model_validate(raw) if raw is not None else None
    except ValidationError:
        return None


def _read_data(out: Path) -> list[str]:
    raw = _read_json(out / "data.json", [])
    return [str(item) for item in raw] if isinstance(raw, list) else []


def _read_results(out: Path) -> list[Result]:
    return explanations.parse_results(_read_json(out / "results.json", []))


def _read_style(directory: Path) -> Style:
    try:
        return Style.model_validate(_read_json(directory / "style.json", {}))
    except ValidationError:
        return Style()


def _is_newer(path: Path, reference: Path) -> bool:
    return path.exists() and path.stat().st_mtime > reference.stat().st_mtime
