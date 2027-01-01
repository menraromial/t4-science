"""Figure styles of the user, shared by all their projects."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from threading import Lock
from typing import Final

from t4science import fonts
from t4science.errors import InvalidInputError, NotFoundError
from t4science.figures.templates import (
    OWN_PREFIX,
    Template,
    dump_templates,
    read_templates,
    shipped,
)
from t4science.files import write_atomic
from t4science.project import slug

MAX_STYLES: Final = 100


class StyleLibrary:
    """Reads and writes the styles, in the folder of the settings."""

    def __init__(self, directory: Path) -> None:
        self._file = directory / "styles.json"
        self._lock = Lock()
        self._own = read_templates(self._file)
        self.revision = 0

    def own(self) -> dict[str, Template]:
        return dict(self._own)

    def all(self) -> dict[str, Template]:
        """Those of the user first, then those of the application."""
        return {**self._own, **shipped()}

    def save(self, identifier: str, style: Template) -> str:
        """Add a style, or replace the one that has this identifier."""
        name = " ".join(style.name.split())
        if not name:
            raise InvalidInputError("Give a name to this style.")
        read_on = (style.read_on or date.today().isoformat()) if style.sources else ""
        style = style.model_copy(
            update={"name": name, "kind": "own", "source": "", "read_on": read_on}
        )
        known = fonts.installed()
        for font in sorted(style.look.every_font()):
            if known and font not in known:
                raise InvalidInputError("This font is not on this machine: {name}", name=font)
        with self._lock:
            if identifier and identifier not in self._own:
                raise NotFoundError("This style does not exist.")
            others = [t.name.lower() for i, t in self.all().items() if i != identifier]
            if name.lower() in others:
                raise InvalidInputError("Another style has this name: {name}", name=name)
            if not identifier:
                if len(self._own) >= MAX_STYLES:
                    raise InvalidInputError("There are too many styles.")
                taken = {i.removeprefix(OWN_PREFIX) for i in self._own}
                identifier = f"{OWN_PREFIX}{slug(name, taken, 'style')}"
            self._write({**self._own, identifier: style})
        return identifier

    def remove(self, identifier: str) -> None:
        with self._lock:
            if identifier not in self._own:
                raise NotFoundError("This style does not exist.")
            self._write({i: t for i, t in self._own.items() if i != identifier})

    def _write(self, own: dict[str, Template]) -> None:
        self._file.parent.mkdir(parents=True, exist_ok=True)
        write_atomic(self._file, dump_templates(own))
        self._own = own
        self.revision += 1
