"""Un projet : un dossier de données et, dedans, le dossier `t4-figures` de l'application."""

from __future__ import annotations

import json
import os
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final, Literal

from t4science.errors import InvalidInputError, NotFoundError
from t4science.figures.templates import KIT_DIR, KIT_FILES

Mode = Literal["protege", "ouvert"]

APP_DIR: Final = "t4-figures"
IGNORED_DIRS: Final = {APP_DIR, "node_modules", "__pycache__", "venv", "env", "site-packages"}
MAX_FILES: Final = 3000


def write_atomic(path: Path, text: str) -> None:
    """Écrit un fichier sans jamais laisser de version tronquée."""
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(text, encoding="utf-8")
    temporary.replace(path)


@dataclass(frozen=True)
class DataFile:
    """Fichier de données visible dans le projet."""

    path: str
    size: int


@dataclass(frozen=True)
class Project:
    """Dossier ouvert par l'utilisateur. Rien n'est écrit en dehors de `app_dir`."""

    root: Path

    @property
    def app_dir(self) -> Path:
        return self.root / APP_DIR

    @property
    def conversation_file(self) -> Path:
        return self.app_dir / "conversation.json"

    @classmethod
    def open(cls, root: Path) -> Project:
        """Ouvre un dossier et y prépare `t4-figures` au premier passage."""
        resolved = root.expanduser().resolve()
        if not resolved.is_dir():
            raise NotFoundError(f"Ce dossier n'existe pas : {root}")
        if resolved in (Path("/"), Path.home()):
            raise InvalidInputError(
                "Choisis un dossier de projet, pas la racine ni ton dossier personnel."
            )
        project = cls(resolved)
        kit = project.app_dir / "kit"
        kit.mkdir(parents=True, exist_ok=True)
        for name in KIT_FILES:
            shutil.copyfile(KIT_DIR / name, kit / name)
        return project

    # --- réglages -----------------------------------------------------------

    def mode(self) -> Mode:
        """Mode de confidentialité ; « protege » tant que l'utilisateur n'a pas choisi."""
        try:
            settings: dict[str, Any] = json.loads(
                (self.app_dir / "projet.json").read_text(encoding="utf-8")
            )
        except (FileNotFoundError, json.JSONDecodeError):
            return "protege"
        return "ouvert" if settings.get("mode") == "ouvert" else "protege"

    def set_mode(self, mode: Mode) -> None:
        write_atomic(self.app_dir / "projet.json", json.dumps({"mode": mode}))

    # --- fichiers -----------------------------------------------------------

    def resolve(self, relative: str) -> Path:
        """Chemin d'un fichier du projet ; refuse tout ce qui sort du dossier."""
        candidate = (self.root / relative).resolve()
        if not candidate.is_relative_to(self.root):
            raise InvalidInputError("Ce fichier est en dehors du projet.")
        if not candidate.is_file():
            raise NotFoundError(f"Fichier introuvable : {relative}")
        return candidate

    def files(self) -> list[DataFile]:
        """Fichiers du projet, sans les dossiers cachés ni ceux de l'application."""
        found: list[DataFile] = []
        for directory, subdirs, names in os.walk(self.root):
            subdirs[:] = sorted(d for d in subdirs if d not in IGNORED_DIRS and d[0] != ".")
            for name in sorted(names):
                path = Path(directory, name)
                if name[0] == "." or path.is_symlink() or not path.is_file():
                    continue
                found.append(DataFile(str(path.relative_to(self.root)), path.stat().st_size))
                if len(found) >= MAX_FILES:
                    return found
        return found
