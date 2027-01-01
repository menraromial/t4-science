"""Library copied next to the figures, used without the application."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from t4science.figures.templates import KIT_DIR

SCRIPT = """
import paperfig as fp
fp.style(decimal_comma=True)
fig, ax = fp.plt.subplots()
ax.plot([0, 9000], [0.0, 0.5])
fig.canvas.draw()
for labels in (ax.get_yticklabels(), ax.get_xticklabels()):
    print("|".join(text.get_text() for text in labels))
"""


@pytest.mark.parametrize("installed", [True, False])
def test_decimal_comma_without_the_french_locale(tmp_path: Path, installed: bool) -> None:
    environment = os.environ | {"PYTHONPATH": str(KIT_DIR), "MPLBACKEND": "agg"}
    if not installed:
        environment["LOCPATH"] = str(tmp_path)  # glibc then finds no language
    done = subprocess.run(
        [sys.executable, "-c", SCRIPT], env=environment, capture_output=True, text=True, timeout=60
    )
    assert done.returncode == 0, done.stderr
    small, large = done.stdout.splitlines()
    assert "0,2" in small
    assert "." not in small
    assert "4\u202f000" in large
