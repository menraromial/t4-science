"""Reads documents page by page: PDF files, pictures, and texts cut into pages."""

from __future__ import annotations

import io
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

import pypdfium2 as pdfium
from PIL import Image

from t4science.data import looks, office
from t4science.data.looks import Box
from t4science.errors import InvalidInputError
from t4science.pdfium import ALONE

ANSWER_CHARS: Final = 20_000
PAGE_CHARS: Final = 8_000
MAX_PAGE_CHARS: Final = 40_000
MAX_PDF_PAGES: Final = 3000
IMAGE_PIXELS: Final = 1600
SEEN_WIDTH: Final = 1400  # of a figure shown to a model
MAX_PAGE_PIXELS: Final = 6000  # height of a page on the screen
MAX_PICTURE_PIXELS: Final = 80_000_000
MAX_ZOOM: Final = 8  # pixels per point of a PDF
PICTURES: Final = ("PNG", "JPEG", "WEBP", "GIF", "TIFF", "BMP")
PICTURE_SUFFIXES: Final = {
    *(".png", ".jpg", ".jpeg", ".webp", ".gif", ".tif", ".tiff", ".bmp"),
}


@dataclass(frozen=True)
class Reading:
    """Consecutive pages of a document. `empty` lists those without text, such as scans."""

    pages: int
    first: int
    last: int
    text: str
    empty: tuple[int, ...] = ()

    def for_agent(self) -> dict[str, object]:
        answer: dict[str, object] = {
            "pages": self.pages,
            "read": f"{self.first}-{self.last}",
            "text": self.text,
        }
        if self.empty:
            answer["pages_without_text"] = list(self.empty)
        if self.last < self.pages:
            answer["next_page"] = self.last + 1
        return answer


@contextmanager
def _opened(source: Path | bytes) -> Iterator[pdfium.PdfDocument]:
    with ALONE:
        try:
            document = pdfium.PdfDocument(source)
        except pdfium.PdfiumError as error:
            raise InvalidInputError("This PDF cannot be read: {error}", error=error) from error
        try:
            yield document
        finally:
            document.close()


def pdf_pages(source: Path | bytes, limit: int = MAX_PDF_PAGES) -> list[str]:
    """Text of each page."""
    with _opened(source) as document:
        pages = []
        for index in range(min(len(document), limit)):
            text = document[index].get_textpage().get_text_bounded()
            pages.append(text.replace("\r\n", "\n").replace("\ufffe", "").strip())
    return pages


@dataclass(frozen=True)
class Shown:
    """A page or a picture to look at, with what can be measured on it."""

    png: bytes
    look: dict[str, Any]


def _png(image: Image.Image) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def checked_area(area: list[float] | None) -> Box | None:
    """Part of a page: left, top, right and bottom, from 0 to 1."""
    if not area:
        return None
    if len(area) != 4 or not (0 <= area[0] < area[2] <= 1 and 0 <= area[1] < area[3] <= 1):
        raise InvalidInputError(
            "An area is [left, top, right, bottom], from 0 to 1 from the top left corner."
        )
    return area[0], area[1], area[2], area[3]


def pdf_image(source: Path | bytes, page: int, area: Box | None = None) -> Shown:
    """A page of a PDF, or a part of it, drawn as a PNG image."""
    with _opened(source) as document:
        if not 1 <= page <= len(document):
            raise InvalidInputError("This document has {count} pages.", count=len(document))
        shown = document[page - 1]
        width, height = shown.get_size()
        left, top, right, bottom = area or (0.0, 0.0, 1.0, 1.0)
        largest = max((right - left) * width, (bottom - top) * height)
        scale = min(IMAGE_PIXELS / max(largest, 1), MAX_ZOOM)
        crop = (left * width, (1 - bottom) * height, (1 - right) * width, top * height)
        image = shown.render(scale=scale, crop=crop).to_pil()
        look = looks.of_page(shown, area)
    return Shown(_png(image), look | {"colours": looks.colours(image)})


def pdf_sizes(source: Path) -> list[tuple[float, float]]:
    """Width and height of each page, in points."""
    with _opened(source) as document:
        count = min(len(document), MAX_PDF_PAGES)
        sizes = (document.get_page_size(index) for index in range(count))
        return [(round(width, 1), round(height, 1)) for width, height in sizes]


def pdf_page(source: Path, page: int, pixels: int) -> bytes:
    """A page as a PNG image of this width."""
    with _opened(source) as document:
        if not 1 <= page <= len(document):
            raise InvalidInputError("This document has {count} pages.", count=len(document))
        shown = document[page - 1]
        width, height = shown.get_size()
        scale = min(pixels / max(width, 1), MAX_PAGE_PIXELS / max(height, 1))
        image = shown.render(scale=scale).to_pil()
    return _png(image)


def picture(content: bytes, area: Box | None = None) -> Shown:
    """A picture as a PNG image of a reasonable size."""
    try:
        with Image.open(io.BytesIO(content), formats=PICTURES) as image:
            if image.width * image.height > MAX_PICTURE_PIXELS:
                raise InvalidInputError("This picture is too large.")
            shown = image.convert("RGBA")
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError) as error:
        raise InvalidInputError("This picture cannot be read.") from error
    if area is not None:
        width, height = shown.size
        left, top = int(area[0] * width), int(area[1] * height)
        right = max(left + 1, round(area[2] * width))
        shown = shown.crop((left, top, right, max(top + 1, round(area[3] * height))))
    size = list(shown.size)
    on_white = Image.new("RGBA", shown.size, "white")
    on_white.alpha_composite(shown)
    plain = on_white.convert("RGB")
    found = looks.colours(plain)
    plain.thumbnail((IMAGE_PIXELS, IMAGE_PIXELS))
    return Shown(_png(plain), {"size_px": size, "colours": found})


def is_picture(path: Path) -> bool:
    return path.suffix.lower() in PICTURE_SUFFIXES


def is_office(path: Path) -> bool:
    return path.suffix.lower() in office.SUFFIXES


def file_image(path: Path, page: int, area: Box | None = None) -> Shown:
    """What a file shows: a page of a PDF, a picture, or one of those of a Word or slide file."""
    if path.suffix.lower() == ".pdf":
        return pdf_image(path, page, area)
    if is_picture(path):
        return picture(path.read_bytes(), area)
    if is_office(path):
        shown = picture(office.picture(path, page), area)
        return Shown(shown.png, {"pictures": len(office.pictures(path))} | shown.look)
    raise InvalidInputError("Only a PDF, a picture or the pictures of a document can be shown.")


def text_pages(text: str) -> list[str]:
    """Cut a text into pages, at the end of a line when there is one."""
    pages = []
    while len(text) > PAGE_CHARS:
        end = text.rfind("\n", PAGE_CHARS // 2, PAGE_CHARS) + 1 or PAGE_CHARS
        pages.append(text[:end])
        text = text[end:]
    return [*pages, text]


def read(pages: list[str], start: int = 1) -> Reading:
    """Pages from `start`, as many as an answer can hold."""
    if not pages:
        raise InvalidInputError("This document is empty.")
    if not 1 <= start <= len(pages):
        raise InvalidInputError("This document has {count} pages.", count=len(pages))
    parts: list[str] = []
    size, last = 0, start
    for number in range(start, len(pages) + 1):
        text = pages[number - 1]
        if len(text) > MAX_PAGE_CHARS:
            text = f"{text[:MAX_PAGE_CHARS]}\n[page cut]"
        if parts and size + len(text) > ANSWER_CHARS:
            break
        parts.append(f"[page {number}]\n{text}")
        size, last = size + len(text), number
    empty = tuple(n for n in range(start, last + 1) if not pages[n - 1].strip())
    return Reading(len(pages), start, last, "\n\n".join(parts), empty)


def shrink_png(path: Path) -> bytes:
    """Image reduced to a reasonable width for a model."""
    with Image.open(path) as image:
        image.thumbnail((SEEN_WIDTH, SEEN_WIDTH))
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
    return buffer.getvalue()
