"""Make the pictures of the models of diagrams that come with the application.

Run it after changing a model or the library: uv run python scripts/diagram_previews.py [model ...]
"""

from __future__ import annotations

import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image

from t4science.figures import diagram
from t4science.figures.models import GALLERY_DIR, diagrams, source_of
from t4science.figures.templates import shipped
from t4science.latex.toolchain import Setup

WIDTH = 900  # pixels


def make(name: str) -> str:
    with tempfile.TemporaryDirectory() as temporary:
        out = Path(temporary)
        drawn = diagram.draw(source_of(name) or "", shipped()["article"], "full", out, Setup())
        if drawn.ok:
            with Image.open(out / "figure.png") as image:
                image.thumbnail((WIDTH, WIDTH), Image.Resampling.LANCZOS)
                small = image.convert("P", palette=Image.Palette.ADAPTIVE, colors=200)
                small.save(GALLERY_DIR / f"{name}.png", optimize=True)
    return f"{name}: {[p.told('en') for p in drawn.problems] or 'ok'}"


if __name__ == "__main__":
    with ThreadPoolExecutor(3) as pool:
        for line in pool.map(make, sys.argv[1:] or list(diagrams())):
            print(line)
