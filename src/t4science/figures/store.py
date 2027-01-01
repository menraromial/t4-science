"""Les figures d'un projet : un dossier par figure, avec script, réglages, versions et exports."""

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
from t4science.figures.templates import is_valid_format
from t4science.project import Project, write_atomic

NAME: Final = re.compile(r"[a-z0-9][a-z0-9-]{0,59}")
RESERVED: Final = {"kit"}
EXPORTS: Final = ("figure.pdf", "figure.svg", "figure.png")
PREVIEW: Final = ("apercu.svg", "elements.json", "rapport.json")
MAX_SCRIPT_CHARS: Final = 200_000


@dataclass(frozen=True)
class Figure:
    """État d'une figure sur le disque."""

    name: str
    script: str
    template: str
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
    """Dessin affiché dans l'interface, et description de ses éléments."""

    svg: str
    description: dict[str, Any]


class FigureStore:
    """Lecture, écriture et exécution des figures d'un projet."""

    def __init__(self, project: Project, live: LiveFigures | None = None) -> None:
        self._project = project
        self._live = live

    def _dir(self, name: str) -> Path:
        if not NAME.fullmatch(name) or name in RESERVED:
            raise InvalidInputError(
                "Nom de figure invalide : lettres minuscules sans accent, chiffres et tirets."
            )
        return self._project.app_dir / name

    def _existing(self, name: str) -> Path:
        directory = self._dir(name)
        if not (directory / "figure.py").is_file():
            raise NotFoundError(f"Figure introuvable : {name}")
        return directory

    def names(self) -> list[str]:
        """Noms des figures, la plus récemment modifiée en tête."""
        scripts = [
            p
            for p in self._project.app_dir.glob("*/figure.py")
            if NAME.fullmatch(p.parent.name) and p.parent.name not in RESERVED
        ]
        scripts.sort(key=lambda p: p.stat().st_mtime, reverse=True)
        return [p.parent.name for p in scripts]

    def get(self, name: str) -> Figure:
        directory = self._existing(name)
        settings = _read_json(directory / "figure.json", {})
        pdf = directory / "out" / "figure.pdf"
        rendered_at = pdf.stat().st_mtime if pdf.exists() else None
        script = (directory / "figure.py").read_text(encoding="utf-8")
        explanation, explanation_stale = explanations.load(directory, script)
        style = _read_style(directory)
        return Figure(
            name=name,
            script=script,
            template=settings.get("gabarit", "sigmetrics"),
            width=settings.get("largeur", "pleine"),
            decimal_comma=bool(settings.get("virgule", False)),
            versions=len(_versions(directory)),
            rendered_at=rendered_at,
            stale=rendered_at is not None
            and (directory / "figure.py").stat().st_mtime > rendered_at,
            report=_read_report(directory / "out"),
            data=_read_data(directory / "out"),
            results=_read_results(directory / "out"),
            explanation=explanation,
            explanation_stale=explanation_stale,
            style=style,
            explanation_restyled=explanation is not None
            and explanation.apparence != style.appearance(),
        )

    def explain(self, name: str, explanation: Explanation) -> None:
        """Enregistre l'explication de la figure affichée."""
        figure = self.get(name)
        if figure.rendered_at is None or figure.stale:
            raise InvalidInputError("Le script actuel n'a pas produit de figure à expliquer.")
        available = explanations.describe_results(
            figure.results, figure.script, self._project.mode()
        )
        explanations.check_markers(explanation, figure.results, available)
        explanations.save(
            self._existing(name),
            figure.script,
            explanation,
            figure.results,
            figure.style.appearance(),
        )

    def export(self, name: str, filename: str) -> Path:
        """Chemin d'un fichier exporté, redessiné si le style a changé depuis."""
        if filename not in EXPORTS:
            raise NotFoundError(filename)
        directory = self._existing(name)
        path = directory / "out" / filename
        if path.is_file() and _is_newer(directory / "style.json", path):
            self.refresh(name)
        if not path.is_file():
            raise NotFoundError("Cette figure n'a pas encore été produite.")
        return path

    def write_script(self, name: str, source: str) -> None:
        """Remplace le script ; l'ancien devient une version."""
        if len(source) > MAX_SCRIPT_CHARS:
            raise InvalidInputError("Script trop long.")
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
        """Prépare une figure, avec le gabarit de la dernière figure modifiée."""
        latest = next(iter(self.names()), None)
        directory.mkdir(exist_ok=True)
        if latest is not None:
            settings = self._project.app_dir / latest / "figure.json"
            if settings.is_file():
                shutil.copyfile(settings, directory / "figure.json")

    def restore_previous(self, name: str) -> None:
        """Revient à la version précédente du script."""
        directory = self._existing(name)
        versions = _versions(directory)
        if not versions:
            raise InvalidInputError("Il n'y a pas de version précédente.")
        versions[-1].replace(directory / "figure.py")

    def set_format(self, name: str, template: str, width: str, *, decimal_comma: bool) -> None:
        """Choisit le gabarit de publication et la largeur."""
        if not is_valid_format(template, width):
            raise InvalidInputError("Ce gabarit n'existe pas dans cette largeur.")
        settings = {"gabarit": template, "largeur": width, "virgule": decimal_comma}
        write_atomic(self._dir(name) / "figure.json", json.dumps(settings))

    # --- style --------------------------------------------------------------

    def preview(self, name: str) -> Preview | None:
        """Dernier dessin, ou None s'il date d'avant les retouches à la souris."""
        out = self._existing(name) / "out"
        description = _read_json(out / "elements.json", None)
        try:
            svg = (out / "apercu.svg").read_text(encoding="utf-8")
        except FileNotFoundError:
            return None
        return Preview(svg, description) if isinstance(description, dict) else None

    def set_style(self, name: str, style: Style) -> RunResult:
        """Redessine l'aperçu avec ce style, qui n'est enregistré que s'il se dessine."""
        directory = self._existing(name)
        result = self._render_live(directory, style, full=False)
        if result.ok:
            write_atomic(
                directory / "style.json", json.dumps(style.as_json(), ensure_ascii=False, indent=1)
            )
        return result

    def refresh(self, name: str) -> RunResult:
        """Réécrit les exports avec le style enregistré."""
        directory = self._existing(name)
        if self._live is None:
            return self.run(name)
        return self._render_live(directory, _read_style(directory), full=True)

    def _render_live(self, directory: Path, style: Style, *, full: bool) -> RunResult:
        if self._live is None:
            raise RuntimeError("Ce magasin de figures n'a pas d'atelier de retouche.")
        script = (directory / "figure.py").read_text(encoding="utf-8")
        settings = directory / "figure.json"
        key: Key = (directory, script, settings.read_text("utf-8") if settings.exists() else "")

        def collect(produced: Path) -> None:
            with _lock(directory):
                for name in (*EXPORTS, *PREVIEW, "donnees.json", "resultats.json"):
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
        """Exécute le script. En cas d'échec, les exports précédents restent en place."""
        directory = self._existing(name)
        with (
            _lock(directory),
            tempfile.TemporaryDirectory(prefix=".rendu-", dir=directory) as temporary,
        ):
            staging = Path(temporary, "out")
            staging.mkdir()
            script = (directory / "figure.py").read_text(encoding="utf-8")
            completed = run_script(self._project, directory, staging)
            if completed.code != 0:
                return RunResult(ok=False, output=completed.output)
            if not all((staging / f).is_file() for f in EXPORTS):
                missing = "Le script s'est terminé sans appeler t4.exporter(fig)."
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
    """Une seule exécution à la fois par figure, entre l'application et l'agent."""
    with (directory / ".verrou").open("w") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        yield


def _read_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def _read_report(out: Path) -> Report | None:
    raw = _read_json(out / "rapport.json", None)
    try:
        return Report.model_validate(raw) if raw is not None else None
    except ValidationError:
        return None


def _read_data(out: Path) -> list[str]:
    raw = _read_json(out / "donnees.json", [])
    return [str(item) for item in raw] if isinstance(raw, list) else []


def _read_results(out: Path) -> list[Result]:
    return explanations.parse_results(_read_json(out / "resultats.json", []))


def _read_style(directory: Path) -> Style:
    try:
        return Style.model_validate(_read_json(directory / "style.json", {}))
    except ValidationError:
        return Style()


def _is_newer(path: Path, reference: Path) -> bool:
    return path.exists() and path.stat().st_mtime > reference.stat().st_mtime
