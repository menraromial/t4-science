"""Files that the user gives with a message: pictures, documents and texts.

They are kept beside the conversation, where the tools of the agent read them like the other
documents of the project. Giving a file is an agreement to show it to the provider.
"""

from __future__ import annotations

import io
import re
import zipfile
from collections.abc import Container, Iterable
from pathlib import Path
from typing import Final

from PIL import Image

from t4science.data import documents, office, reader
from t4science.errors import InvalidInputError

MAX_FILES: Final = 10
MAX_BYTES: Final = 40_000_000
NAME_CHARS: Final = 100


def _plain(name: str) -> str:
    """Name without a folder, nor what a system or a sentence would misread."""
    last = re.split(r"[/\\]", name)[-1]
    clean = " ".join(re.sub(r"[\x00-\x1f\x7f<>:\"|?*`\[\]]", " ", last).split()).strip(". ")
    path = Path(clean or "file")
    return path.stem[: NAME_CHARS - len(path.suffix[:12])].strip() + path.suffix[:12]


def _free(name: str, taken: Container[str]) -> str:
    """This name, with a number if it is already taken."""
    path = Path(name)
    number, found = 1, name
    while found.lower() in taken:
        number += 1
        found = f"{path.stem} ({number}){path.suffix}"
    return found


def _readable(path: Path, content: bytes) -> bool:
    """Whether the agent can look at this file or read it, from its content."""
    if documents.is_picture(path):
        try:
            with Image.open(io.BytesIO(content), formats=documents.PICTURES):
                return True
        except (OSError, SyntaxError, ValueError, Image.DecompressionBombError):
            return False
    if path.suffix.lower() == ".pdf":
        return b"%PDF-" in content[:1024]
    if documents.is_office(path):
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as archive:
                return office.SUFFIXES[path.suffix.lower()] in archive.namelist()
        except zipfile.BadZipFile:
            return False
    try:
        return "\0" not in content.decode("utf-8")
    except UnicodeDecodeError:
        return False


def checked(files: Iterable[tuple[str, bytes]], taken: Iterable[str] = ()) -> dict[str, bytes]:
    """Files of a message with the names they will have, or an error that says what is wrong."""
    files = list(files)
    if len(files) > MAX_FILES:
        raise InvalidInputError("A message holds {count} files at most.", count=MAX_FILES)
    if sum(len(content) for _, content in files) > MAX_BYTES:
        raise InvalidInputError("The files of a message are too large (40 MB at most).")
    used = {name.lower() for name in taken}
    kept: dict[str, bytes] = {}
    for given, content in files:
        name = _plain(given)
        path = Path(name)
        if reader.base_suffix(path) in reader.TABLE_SUFFIXES:
            raise InvalidInputError(
                "{name} holds data. Put it in a folder of the project, where figures can read it.",
                name=name,
            )
        if not content or not _readable(path, content):
            raise InvalidInputError(
                "{name} cannot be read. Give pictures, PDF, Word, PowerPoint or text files.",
                name=name,
            )
        name = _free(name, used)
        used.add(name.lower())
        kept[name] = content
    return kept
