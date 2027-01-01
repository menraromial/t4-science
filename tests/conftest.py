"""Disposable test projects."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from t4science.project import Project

SCRIPT = """\
import pandas as pd
import t4fig as t4

t4.style()
d = pd.read_csv(t4.path("measures.csv"))
fig, ax = t4.figure(1, 1, height=2)
ax.plot(d.power, d.perf, label="measures")
ax.set_xlabel("Power (W)")
ax.set_ylabel("Performance")
ax.legend(loc="center left", bbox_to_anchor=(1.02, 0.5))
{extra}
t4.export(fig)
"""


@pytest.fixture(autouse=True)
def documents_folder(tmp_path_factory: pytest.TempPathFactory, monkeypatch: Any) -> Path:
    """Documents of the user, far from the real ones."""
    place = tmp_path_factory.mktemp("documents")
    monkeypatch.setenv("XDG_DOCUMENTS_DIR", str(place))
    return place


@pytest.fixture
def project(tmp_path: Path) -> Project:
    (tmp_path / "measures.csv").write_text(
        "server,power,perf\ndupont,100,1.5\nmartin,200,2.5\ndupont,300,\n", encoding="utf-8"
    )
    return Project.open(tmp_path)
