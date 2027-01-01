"""Access to the publication templates shipped with the kit."""

from __future__ import annotations

import json
from functools import cache
from pathlib import Path
from typing import Any

KIT_DIR = Path(__file__).resolve().parent / "kit"
KIT_FILES = (
    "t4fig.py",
    "t4style.py",
    "t4worker.py",
    "paperfig.py",
    "figpapier.py",
    "templates.json",
)


@cache
def load_templates() -> dict[str, dict[str, Any]]:
    """Templates by identifier (sigmetrics, acm, osdi, nature)."""
    data: dict[str, dict[str, Any]] = json.loads(
        (KIT_DIR / "templates.json").read_text(encoding="utf-8")
    )
    return data


def is_valid_format(template: str, width: str) -> bool:
    """True if the template exists and offers this width."""
    found = load_templates().get(template)
    return found is not None and width in found["widths_in"]
