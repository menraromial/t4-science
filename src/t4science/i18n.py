"""Translation of the messages produced by the server. English text is the key of the catalogue."""

from __future__ import annotations

import json
from functools import cache
from pathlib import Path
from typing import Any, Final, Literal

Language = Literal["en", "fr"]
DEFAULT_LANGUAGE: Final[Language] = "en"


@cache
def catalogue(language: Language) -> dict[str, str]:
    """Translations of a language, empty for English."""
    if language == "en":
        return {}
    path = Path(__file__).resolve().parent / "locales" / f"{language}.json"
    found: dict[str, str] = json.loads(path.read_text(encoding="utf-8"))
    return found


def translate(message: str, language: Language, **values: Any) -> str:
    """Message in `language`. Text without values is returned as it is, braces included."""
    text = catalogue(language).get(message, message)
    return text.format(**values) if values else text
