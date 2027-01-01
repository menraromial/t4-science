"""Models: the figures and diagrams of the gallery, and the diagrams that the user has kept."""

from __future__ import annotations

import ast
import json
import shutil
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from threading import Lock
from typing import Final

from t4science.errors import InvalidInputError, NotFoundError
from t4science.files import write_atomic
from t4science.project import slug

GALLERY_DIR: Final = Path(__file__).resolve().parent / "gallery"
START: Final = "diagram-start"  # the smallest one, first in the list
OWN_PREFIX: Final = "my-"
MAX_MODELS: Final = 200


@cache
def gallery() -> dict[str, str]:
    """Name and description of each model. Those of diagrams are in TikZ."""
    return {
        p.stem: (ast.get_docstring(ast.parse(p.read_text("utf-8"))) or "")
        for p in sorted(GALLERY_DIR.glob("*.py"))
    } | diagrams()


@cache
def diagrams() -> dict[str, str]:
    """Models of diagrams. Their description is their first line, a comment."""
    paths = sorted(GALLERY_DIR.glob("diagram-*.tex"), key=lambda p: (p.stem != START, p.stem))
    return {p.stem: p.read_text("utf-8").split("\n", 1)[0].lstrip("% ") for p in paths}


def source_of(name: str) -> str | None:
    """Code of a model of the gallery, or None if it does not exist."""
    if name not in gallery():
        return None
    suffix = "tex" if name in diagrams() else "py"
    return (GALLERY_DIR / f"{name}.{suffix}").read_text(encoding="utf-8")


def picture_of(name: str) -> Path | None:
    """Image of a model of diagram."""
    return GALLERY_DIR / f"{name}.png" if name in diagrams() else None


@dataclass(frozen=True)
class Model:
    """A diagram of the user, kept to draw others."""

    name: str
    description: str


class ModelLibrary:
    """Diagrams kept by the user for all their projects, in the folder of the settings."""

    def __init__(self, directory: Path) -> None:
        self._folder = directory / "models"
        self._lock = Lock()

    def own(self) -> dict[str, Model]:
        """Models of the user, the latest first."""
        paths = [p for p in self._folder.glob(f"{OWN_PREFIX}*.json")]
        found = {}
        for path in sorted(paths, key=lambda p: p.stat().st_mtime, reverse=True):
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
                found[path.stem] = Model(str(raw["name"]), str(raw["description"]))
            except (OSError, ValueError, KeyError, TypeError):
                continue
        return found

    def listed(self) -> dict[str, str]:
        """Every model of diagram and its description, those of the user first."""
        own = {i: f"{m.name}. {m.description}".strip() for i, m in self.own().items()}
        return own | diagrams()

    def source_of(self, identifier: str) -> str:
        if identifier in self.own():
            return (self._folder / f"{identifier}.tex").read_text(encoding="utf-8")
        source = source_of(identifier) if identifier in diagrams() else None
        if source is None:
            names = ", ".join(self.listed())
            raise NotFoundError("Unknown model. Models: {names}", names=names)
        return source

    def picture_of(self, identifier: str) -> Path | None:
        if identifier in self.own():
            return self._folder / f"{identifier}.png"
        return picture_of(identifier)

    def save(self, name: str, description: str, source: str, picture: Path) -> str:
        """Keep a diagram, in place of the one that has this name. Gives its identifier."""
        name = " ".join(name.split())[:80]
        if not name:
            raise InvalidInputError("Give a name to this model.")
        with self._lock:
            own = self.own()
            known = next((i for i, m in own.items() if m.name.lower() == name.lower()), "")
            if not known and len(own) >= MAX_MODELS:
                raise InvalidInputError("There are too many models.")
            identifier = known or slug(
                f"{OWN_PREFIX}{slug(name, set(), 'model')}", set(own), "my-model"
            )
            self._folder.mkdir(parents=True, exist_ok=True)
            write_atomic(self._folder / f"{identifier}.tex", source)
            shutil.copyfile(picture, self._folder / f"{identifier}.png")
            about = {"name": name, "description": " ".join(description.split())[:500]}
            # last: a model exists once it is described
            write_atomic(self._folder / f"{identifier}.json", json.dumps(about, ensure_ascii=False))
        return identifier

    def remove(self, identifier: str) -> None:
        with self._lock:
            if identifier not in self.own():
                raise NotFoundError("This model does not exist.")
            for suffix in ("json", "tex", "png"):
                (self._folder / f"{identifier}.{suffix}").unlink(missing_ok=True)
