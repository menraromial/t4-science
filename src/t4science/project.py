"""A project: a main data folder, which holds `t4-figures`, and other folders read beside it."""

from __future__ import annotations

import json
import os
import re
import shutil
import unicodedata
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from t4science.errors import InvalidInputError, NotFoundError
from t4science.figures.templates import (
    KIT_DIR,
    KIT_FILES,
    OWN_PREFIX,
    TEMPLATES_FILE,
    Template,
    dump_templates,
    read_templates,
    shipped,
)
from t4science.files import write_atomic
from t4science.migration import migrate

Mode = Literal["protected", "open"]

APP_DIR: Final = "t4-figures"
FOLDERS_FILE: Final = "folders.json"
IGNORED_DIRS: Final = {APP_DIR, "node_modules", "__pycache__", "venv", "env", "site-packages"}
MAX_FILES: Final = 3000
MAX_FOLDERS: Final = 20


@dataclass(frozen=True)
class DataFile:
    """Data file visible in the project. A file of another folder is named `@alias/path`."""

    path: str
    size: int


class Preferences(BaseModel):
    """Settings of a project, kept in project.json."""

    model_config = ConfigDict(extra="ignore")

    mode: Mode = "protected"
    template: str = ""
    width: str = ""
    instructions: str = Field(default="", max_length=4000)


@dataclass(frozen=True)
class Project:
    """Folder opened by the user. Nothing is written outside `app_dir`."""

    root: Path

    @property
    def app_dir(self) -> Path:
        return self.root / APP_DIR

    @property
    def conversations_dir(self) -> Path:
        return self.app_dir / "conversations"

    @classmethod
    def open(
        cls,
        root: Path,
        folders: Mapping[str, Path] | None = None,
        styles: Mapping[str, Template] | None = None,
    ) -> Project:
        """Open a folder and prepare `t4-figures` in it the first time.

        The other folders are given by the application: a list found in the folder is never
        trusted, because it could point to personal files.
        """
        project = cls(checked_folder(root))
        kit = project.app_dir / "kit"
        kit.mkdir(parents=True, exist_ok=True)
        for name in KIT_FILES:
            shutil.copyfile(KIT_DIR / name, kit / name)
        migrate(project.app_dir)
        project.set_folders(folders or {})
        project.set_templates(styles or {})
        return project

    # --- settings -----------------------------------------------------------

    def preferences(self) -> Preferences:
        try:
            text = (self.app_dir / "project.json").read_text(encoding="utf-8")
            return Preferences.model_validate_json(text)
        except (FileNotFoundError, ValidationError):
            return Preferences()

    def set_preferences(self, **changes: Any) -> None:
        fresh = self.preferences().model_dump() | changes
        write_atomic(
            self.app_dir / "project.json", Preferences.model_validate(fresh).model_dump_json()
        )

    def mode(self) -> Mode:
        """Privacy mode: protected until the user chooses otherwise."""
        return self.preferences().mode

    # --- figure styles ------------------------------------------------------

    def templates(self) -> dict[str, Template]:
        """Styles that the figures of the project can use."""
        return read_templates(self.app_dir / "kit" / TEMPLATES_FILE) or shipped()

    def set_templates(self, own: Mapping[str, Template]) -> None:
        """Write the shipped styles and those of the user where the kit finds them.

        A style that is not theirs, or no longer, stays if a figure uses it. Its notes and its
        pages do not: in a folder received from someone else, they would be instructions given to
        the agent.
        """
        used = {self.preferences().template}
        for file in self.app_dir.glob("*/figure.json"):
            try:
                used.add(str(json.loads(file.read_text(encoding="utf-8")).get("template")))
            except (OSError, json.JSONDecodeError, AttributeError):
                continue
        for file in self.app_dir.glob("documents/*/.t4/document.json"):
            try:
                used.add(str(json.loads(file.read_text(encoding="utf-8")).get("figure_style")))
            except (OSError, json.JSONDecodeError, AttributeError):
                continue
        found = {
            identifier: template.model_copy(update={"notes": "", "sources": [], "kind": "own"})
            for identifier, template in self.templates().items()
            if identifier.startswith(OWN_PREFIX) and identifier in used
        }
        file = self.app_dir / "kit" / TEMPLATES_FILE
        text = dump_templates({**shipped(), **found, **own})
        if not file.is_file() or file.read_text(encoding="utf-8") != text:
            write_atomic(file, text)

    def has_format(self, template: str, width: str) -> bool:
        """True if the style exists and has this width."""
        found = self.templates().get(template)
        return found is not None and getattr(found.widths_in, width, None) is not None

    # --- folders ------------------------------------------------------------

    def folders(self) -> dict[str, Path]:
        """Other folders of the project, by alias. They are only read."""
        try:
            found = json.loads((self.app_dir / FOLDERS_FILE).read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError):
            return {}
        return {str(alias): Path(path) for alias, path in found.items()}

    def set_folders(self, folders: Mapping[str, Path]) -> None:
        """Write the list where the kit finds it, so that a script also runs by itself."""
        file = self.app_dir / FOLDERS_FILE
        if folders or file.exists():
            write_atomic(file, json.dumps({a: str(p) for a, p in folders.items()}, indent=1))

    def _locate(self, name: str) -> tuple[str, Path, str]:
        """Prefix, folder and rest of a file name."""
        if not name.startswith("@"):
            return "", self.root, name
        alias, _, rest = name[1:].partition("/")
        folder = self.folders().get(alias)
        if folder is None:
            raise NotFoundError("This folder is not in the project: {path}", path=f"@{alias}")
        return f"@{alias}/", folder, rest

    # --- files --------------------------------------------------------------

    def resolve(self, name: str) -> Path:
        """Path of a project file. Anything outside the folders is refused."""
        _, folder, rest = self._locate(name)
        candidate = (folder / rest).resolve()
        if not candidate.is_relative_to(folder.resolve()):
            raise InvalidInputError("This file is outside the project.")
        if not candidate.is_file():
            raise NotFoundError("File not found: {path}", path=name)
        return candidate

    def name_of(self, path: Path) -> str:
        """Name of a file of the project from its real path, or "" if it is outside."""
        for prefix, folder in [
            ("", self.root),
            *((f"@{a}/", f) for a, f in self.folders().items()),
        ]:
            if path.is_relative_to(folder.resolve()):
                return f"{prefix}{path.relative_to(folder.resolve())}"
        return ""

    def glob(self, pattern: str) -> list[str]:
        """Names of the files that match a pattern, without those of the application."""
        prefix, folder, rest = self._locate(pattern)
        try:
            found = sorted(folder.glob(rest))
        except (ValueError, NotImplementedError) as error:
            raise InvalidInputError("This pattern is not valid: {path}", path=pattern) from error
        return [
            f"{prefix}{p.relative_to(folder)}"
            for p in found
            if p.is_file() and not p.is_relative_to(self.app_dir)
        ]

    def files(self) -> list[DataFile]:
        """Project files, without hidden folders or those of the application."""
        found = walk(self.root, "")
        for alias, folder in self.folders().items():
            found += walk(folder, f"@{alias}/")
        return found[:MAX_FILES]


def walk(root: Path, prefix: str) -> list[DataFile]:
    """Visible files of a folder, each name starting with `prefix`."""
    found: list[DataFile] = []
    for directory, subdirs, names in os.walk(root):
        subdirs[:] = sorted(d for d in subdirs if d not in IGNORED_DIRS and d[0] != ".")
        for name in sorted(names):
            path = Path(directory, name)
            if name[0] == "." or path.is_symlink() or not path.is_file():
                continue
            found.append(DataFile(f"{prefix}{path.relative_to(root)}", path.stat().st_size))
            if len(found) >= MAX_FILES:
                return found
    return found


def checked_folder(path: Path) -> Path:
    """Real path of a folder the user has chosen."""
    resolved = path.expanduser().resolve()
    if not resolved.is_dir():
        raise NotFoundError("This folder does not exist: {path}", path=path)
    if Path.home().is_relative_to(resolved):
        raise InvalidInputError(
            "Choose a project folder, not the root of the disk or your home folder."
        )
    return resolved


def named_folders(root: Path, paths: Iterable[Path]) -> dict[str, Path]:
    """Give an alias to each folder added to the project, from its name."""
    folders: dict[str, Path] = {}
    for path in dict.fromkeys(map(checked_folder, paths)):
        for other in (root, *folders.values()):
            if path.is_relative_to(other) or other.is_relative_to(path):
                raise InvalidInputError(
                    "{path} and {other} overlap: one contains the other.", path=path, other=other
                )
        folders[slug(path.name, set(folders), "folder")] = path
    if len(folders) > MAX_FOLDERS:
        raise InvalidInputError("There are too many folders.")
    return folders


def slug(name: str, taken: set[str], default: str) -> str:
    """Short identifier made from a name, different from those already taken."""
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    base = re.sub(r"[^a-z0-9]+", "-", plain).strip("-")[:50].rstrip("-") or default
    number = 1
    found = base
    while found in taken:
        number += 1
        found = f"{base}-{number}"
    return found
