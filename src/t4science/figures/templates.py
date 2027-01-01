"""Accès aux gabarits de publication fournis avec le kit."""

from __future__ import annotations

import json
from functools import cache
from pathlib import Path
from typing import Any

KIT_DIR = Path(__file__).resolve().parent / "kit"
KIT_FILES = ("t4fig.py", "t4style.py", "t4atelier.py", "figpapier.py", "gabarits.json")


@cache
def load_templates() -> dict[str, dict[str, Any]]:
    """Gabarits indexés par identifiant (sigmetrics, acm, osdi, nature)."""
    data: dict[str, dict[str, Any]] = json.loads(
        (KIT_DIR / "gabarits.json").read_text(encoding="utf-8")
    )
    return data


def is_valid_format(template: str, width: str) -> bool:
    """Vrai si le gabarit existe et propose cette largeur."""
    found = load_templates().get(template)
    return found is not None and width in found["largeurs_po"]
