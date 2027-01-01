"""Pictures that the user puts in a document: made readable by LaTeX, with a name it accepts."""

from __future__ import annotations

import io
import re
import unicodedata
from collections.abc import Mapping
from functools import lru_cache
from pathlib import Path, PurePosixPath
from typing import Final

from PIL import Image, ImageOps

from t4science.data import documents
from t4science.errors import InvalidInputError

FOLDER: Final = "images"
KEPT: Final = {"PNG": ".png", "JPEG": ".jpg"}  # the other formats become PNG
EPS_STARTS: Final = (b"%!PS", b"\xc5\xd0\xd3\xc6")
ORIENTATION: Final = 0x0112
NAME_CHARS: Final = 60


def _clean(name: str) -> str:
    """Name without accents, spaces or signs, which some compilers do not find."""
    plain = unicodedata.normalize("NFKD", PurePosixPath(name.replace("\\", "/")).stem)
    words = re.findall(r"[A-Za-z0-9_]+", plain.encode("ascii", "ignore").decode())
    return "-".join(words)[:NAME_CHARS].strip("-_") or "image"


def readable(name: str, content: bytes) -> tuple[str, bytes]:
    """Extension and content that LaTeX can show. The extension follows the content."""
    if b"%PDF-" in content[:1024]:
        return ".pdf", content
    if content.startswith(EPS_STARTS):
        return ".eps", content
    try:
        with Image.open(io.BytesIO(content), formats=documents.PICTURES) as image:
            suffix = KEPT.get(image.format or "")
            turned = image.getexif().get(ORIENTATION, 1) != 1  # LaTeX does not turn photos
            if suffix and not turned:
                return suffix, content
            shown = ImageOps.exif_transpose(image)
            buffer = io.BytesIO()
            if suffix == ".jpg":
                shown.save(buffer, "JPEG", quality=95)
                return suffix, buffer.getvalue()
            usual = shown.mode in {"1", "L", "LA", "RGB", "RGBA"}
            (shown if usual else shown.convert("RGBA")).save(buffer, "PNG")
            return ".png", buffer.getvalue()
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError) as error:
        raise InvalidInputError(
            "LaTeX cannot show this file: {name}. Export it as PDF, PNG or JPEG.", name=name
        ) from error


def named(name: str, suffix: str, content: bytes, known: Mapping[str, bytes]) -> str:
    """Where to put a picture: a free name, or the one of the same picture."""
    stem, number = _clean(name), 1
    while True:
        found = f"{FOLDER}/{stem}{'' if number == 1 else f'-{number}'}{suffix}"
        if known.get(found, content) == content:
            return found
        number += 1


@lru_cache(maxsize=512)
def _pages(path: Path, _changed: int) -> int:
    try:
        return len(documents.pdf_sizes(path))
    except InvalidInputError:
        return 0


def page_count(path: Path) -> int:
    """Pages of a PDF, 1 for a picture, 0 for a PDF that cannot be read."""
    return _pages(path, path.stat().st_mtime_ns) if path.suffix.lower() == ".pdf" else 1


def thumbnail(path: Path, width: int) -> bytes:
    """Small PNG image of a picture, or of the first page of a PDF."""
    if path.suffix.lower() == ".pdf":
        return documents.pdf_page(path, 1, width)
    try:
        with Image.open(path, formats=documents.PICTURES) as image:
            image.thumbnail((width, width))
            buffer = io.BytesIO()
            image.convert("RGBA").save(buffer, "PNG")
            return buffer.getvalue()
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError) as error:
        raise InvalidInputError("This picture cannot be read.") from error
