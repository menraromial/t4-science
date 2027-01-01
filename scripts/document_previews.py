"""Make the pictures of the document styles that come with the application.

Run it after changing a style: uv run python scripts/document_previews.py [style ...]
"""

from __future__ import annotations

import sys
from concurrent.futures import ThreadPoolExecutor

from t4science.latex.preview import try_style
from t4science.latex.styles import PREVIEW, SHIPPED_DIR, read_files, shipped
from t4science.latex.toolchain import Setup


def make(name: str) -> str:
    trial = try_style(shipped()[name], read_files(SHIPPED_DIR / name), Setup())
    if trial.png:
        (SHIPPED_DIR / name / PREVIEW).write_bytes(trial.png)
    return f"{name}: {[p.told('en') for p in trial.problems] or 'ok'}"


if __name__ == "__main__":
    with ThreadPoolExecutor(3) as pool:
        for line in pool.map(make, sys.argv[1:] or list(shipped())):
            print(line)
