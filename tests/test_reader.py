"""Lecture des formats et absence de valeurs textuelles dans les profils."""

from __future__ import annotations

import gzip
import json
import tarfile
import zipfile
from dataclasses import asdict
from pathlib import Path

import pandas as pd
import pytest
import zstandard

from t4science.data import reader
from t4science.errors import InvalidInputError, NotFoundError

CSV = "nom,watts\ndupont,10\nmartin,30\n"


def _write_all(directory: Path) -> dict[str, Path]:
    frame = pd.DataFrame({"nom": ["dupont", "martin"], "watts": [10, 30]})
    paths = {
        n: directory / n
        for n in (
            "a.csv",
            "a.csv.gz",
            "a.csv.zst",
            "a.tsv",
            "a.parquet",
            "a.jsonl",
            "a.json",
            "a.xlsx",
        )
    }
    paths["a.csv"].write_text(CSV)
    paths["a.csv.gz"].write_bytes(gzip.compress(CSV.encode()))
    paths["a.csv.zst"].write_bytes(zstandard.compress(CSV.encode()))
    paths["a.tsv"].write_text(CSV.replace(",", "\t"))
    frame.to_parquet(paths["a.parquet"])
    frame.to_json(paths["a.jsonl"], orient="records", lines=True)
    frame.to_json(paths["a.json"], orient="records")
    frame.to_excel(paths["a.xlsx"], index=False)
    return paths


def test_every_table_format_gives_the_same_profile(tmp_path: Path) -> None:
    for name, path in _write_all(tmp_path).items():
        profile = reader.profile(path)

        assert (profile.kind, profile.rows) == ("table", 2), name
        watts = next(c for c in profile.columns if c.name == "watts")
        assert (watts.min, watts.max, watts.mean) == (10, 30, 20), name


def test_profiles_never_contain_text_values(tmp_path: Path) -> None:
    paths = list(_write_all(tmp_path).values())
    (tmp_path / "d.yaml").write_text("equipe:\n  - nom: dupont\n    w: 1\n  - nom: martin\n")
    (tmp_path / "e.log").write_text("2026-01-02 dupont a lu 3 fichiers\n" * 3)
    for path in [*paths, tmp_path / "d.yaml", tmp_path / "e.log"]:
        described = json.dumps(asdict(reader.profile(path)), default=str)

        assert "dupont" not in described, path.name
        assert "martin" not in described, path.name


def test_yaml_outline_merges_list_items(tmp_path: Path) -> None:
    path = tmp_path / "p.yaml"
    path.write_text("caps:\n  - {pct: 10, v: 1}\n  - {pct: 90, v: 5}\n")

    columns = {c.name: c for c in reader.profile_documents([path, path]).columns}

    assert columns["caps[].pct"].max == 90
    assert columns["caps[].v"].mean == 3


def test_archive_members_are_listed_and_read(tmp_path: Path) -> None:
    source = tmp_path / "a.csv"
    source.write_text(CSV)
    with zipfile.ZipFile(tmp_path / "z.zip", "w") as archive:
        archive.write(source, "dossier/a.csv")
    with tarfile.open(tmp_path / "t.tar.gz", "w:gz") as tar:
        tar.add(source, "dossier/a.csv")

    for name in ("z.zip", "t.tar.gz"):
        assert reader.profile(tmp_path / name).members == ["dossier/a.csv"]
        assert reader.preview(tmp_path / name, "dossier/a.csv").rows == [
            ["dupont", 10],
            ["martin", 30],
        ]
        with pytest.raises(NotFoundError):
            reader.preview(tmp_path / name, "absent.csv")


def test_preview_pages_through_rows(tmp_path: Path) -> None:
    (tmp_path / "a.csv").write_text("x\n" + "\n".join(map(str, range(50))))

    assert reader.preview(tmp_path / "a.csv", offset=10, limit=2).rows == [[10], [11]]


def test_unreadable_files_give_an_expected_error(tmp_path: Path) -> None:
    (tmp_path / "a.parquet").write_bytes(b"pas du parquet")
    (tmp_path / "a.yaml").write_text("a: [1, 2")
    for name in ("a.parquet", "a.yaml"):
        with pytest.raises(InvalidInputError):
            reader.profile(tmp_path / name)


def test_log_shape_hides_words_and_numbers() -> None:
    assert reader.line_shape("12:03 GET /u/dupont 200\n") == "9:9 a /a/a 9"
