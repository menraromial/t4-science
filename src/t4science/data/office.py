"""Reads Word and PowerPoint files: their text, and the pictures they hold."""

from __future__ import annotations

import re
import zipfile
from pathlib import Path
from typing import Final
from xml.etree import ElementTree

from t4science.errors import InvalidInputError

SUFFIXES: Final = {".docx": "word/document.xml", ".pptx": "ppt/presentation.xml"}
MAX_PART_BYTES: Final = 50_000_000
PICTURES: Final = re.compile(r"(?:word|ppt)/media/[^/]+\.(?:png|jpe?g|gif|webp|bmp|tiff?)", re.I)
SLIDE: Final = re.compile(r"ppt/slides/slide(\d+)\.xml")


def _part(archive: zipfile.ZipFile, name: str) -> bytes:
    if archive.getinfo(name).file_size > MAX_PART_BYTES:
        raise InvalidInputError("This document is too large to be read at once (50 MB at most).")
    return archive.read(name)


def _paragraphs(content: bytes) -> str:
    """Text of a part. Word and PowerPoint name their paragraphs, runs and tabs the same way."""
    if b"<!DOCTYPE" in content:
        raise InvalidInputError("This document cannot be read.")  # never written by Office
    lines = []
    for paragraph in ElementTree.fromstring(content).iter():  # noqa: S314  # no entities
        if paragraph.tag.rpartition("}")[2] != "p":
            continue
        words = []
        for node in paragraph.iter():
            kind = node.tag.rpartition("}")[2]
            if kind == "t":
                words.append(node.text or "")
            elif kind in {"tab", "br"}:
                words.append(" ")
        lines.append("".join(words))
    return "\n".join(lines).strip()


def _opened(path: Path) -> zipfile.ZipFile:
    try:
        archive = zipfile.ZipFile(path)
        archive.getinfo(SUFFIXES[path.suffix.lower()])
    except (zipfile.BadZipFile, KeyError, OSError) as error:
        raise InvalidInputError("This document cannot be read.") from error
    return archive


def text(path: Path) -> list[str]:
    """Text of a document: one part for Word, one per slide for PowerPoint."""
    with _opened(path) as archive:
        if path.suffix.lower() == ".docx":
            names = [SUFFIXES[".docx"]]
        else:
            slides = [m for n in archive.namelist() if (m := SLIDE.fullmatch(n))]
            names = [m.group() for m in sorted(slides, key=lambda m: int(m.group(1)))]
        try:
            return [_paragraphs(_part(archive, name)) for name in names]
        except (ElementTree.ParseError, zipfile.BadZipFile) as error:
            raise InvalidInputError("This document cannot be read.") from error


def pictures(path: Path) -> list[str]:
    """Names of the pictures of a document, in the order of their numbers."""
    with _opened(path) as archive:
        found = [n for n in archive.namelist() if PICTURES.fullmatch(n)]
    return sorted(found, key=lambda n: [int(d) for d in re.findall(r"\d+", n)])


def picture(path: Path, number: int) -> bytes:
    """A picture of a document, the first one having the number 1."""
    names = pictures(path)
    if not 1 <= number <= len(names):
        raise InvalidInputError("This document has {count} pictures.", count=len(names))
    with _opened(path) as archive:
        return _part(archive, names[number - 1])
