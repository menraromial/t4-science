"""Reads data files: tables, structured documents, text, archives."""

from __future__ import annotations

import gzip
import io
import json
import math
import re
import tarfile
import tempfile
import zipfile
from collections import Counter
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final, Literal

from t4science.data.documents import pdf_pages
from t4science.errors import InvalidInputError, NotFoundError

# The libraries below take time and memory: each one is loaded by the first file that needs it.
if TYPE_CHECKING:
    import duckdb

Kind = Literal["table", "document", "text", "archive"]

COMPRESSED: Final = {".gz", ".zst"}
TABLE_SUFFIXES: Final = {".csv", ".tsv", ".parquet", ".jsonl", ".ndjson", ".xlsx"}
MAX_DOCUMENT_BYTES: Final = 50_000_000
MAX_MEMBER_BYTES: Final = 2_000_000_000
FULL_PROFILE_BYTES: Final = 500_000_000
PROFILE_ROWS: Final = 1_000_000
TEXT_PREVIEW_LINES: Final = 400
PDF_PAGES: Final = 200
SHAPE_LINES: Final = 20_000
MAX_PATHS: Final = 300


@dataclass(frozen=True)
class Column:
    """Statistics of a column, or of a path in a document."""

    name: str
    type: str
    missing: float = 0.0
    distinct: int | None = None
    min: float | str | None = None
    max: float | str | None = None
    mean: float | None = None


@dataclass(frozen=True)
class Profile:
    """Description of a file, without any text value from the data."""

    kind: Kind
    rows: int | None = None
    partial: bool = False
    columns: list[Column] = field(default_factory=list)
    shapes: list[str] = field(default_factory=list)
    members: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class Preview:
    """Extract shown on screen."""

    kind: Kind
    columns: list[str] = field(default_factory=list)
    rows: list[list[Any]] = field(default_factory=list)
    text: str = ""


def base_suffix(path: Path) -> str:
    """Useful extension, without that of the compression: "a.csv.gz" gives ".csv"."""
    suffixes = [s.lower() for s in path.suffixes]
    if suffixes and suffixes[-1] in COMPRESSED:
        suffixes.pop()
    return suffixes[-1] if suffixes else ""


def _is_archive(path: Path) -> bool:
    return path.suffix.lower() in {".zip", ".tar", ".tgz"} or base_suffix(path) == ".tar"


@contextmanager
def open_text(path: Path) -> Iterator[io.TextIOBase]:
    """Open a text file, compressed or not."""
    options: dict[str, Any] = {"encoding": "utf-8", "errors": "replace"}
    if path.suffix.lower() == ".pdf":
        yield io.StringIO("\n".join(pdf_pages(path, PDF_PAGES)))
    elif path.suffix.lower() == ".gz":
        with gzip.open(path, "rt", **options) as stream:
            yield stream
    elif path.suffix.lower() == ".zst":
        import zstandard

        with path.open("rb") as raw, zstandard.ZstdDecompressor().stream_reader(raw) as binary:
            yield io.TextIOWrapper(binary, **options)
    else:
        with path.open(**options) as stream:
            yield stream


def read_text(path: Path) -> str:
    """Whole text of a file of a reasonable size."""
    with open_text(path) as stream:
        text = stream.read(MAX_DOCUMENT_BYTES + 1)
    if len(text) > MAX_DOCUMENT_BYTES:
        raise InvalidInputError("This document is too large to be read at once (50 MB at most).")
    return text


# --- archives ---------------------------------------------------------------


def archive_members(path: Path) -> list[str]:
    """Files inside a zip or tar archive."""
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as archive:
            return [i.filename for i in archive.infolist() if not i.is_dir()]
    with tarfile.open(path) as tar:
        return [m.name for m in tar if m.isfile()]


@contextmanager
def materialize(path: Path, member: str) -> Iterator[Path]:
    """Extract an archive member to a temporary folder. Without a member, give the file itself."""
    if not member:
        yield path
        return
    with tempfile.TemporaryDirectory(prefix="t4-") as directory:
        target = Path(directory, Path(member).name)
        try:
            _extract(path, member, target)
        except KeyError as error:
            raise NotFoundError("{member} is not in this archive.", member=member) from error
        yield target


def _extract(path: Path, member: str, target: Path) -> None:
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as archive:
            size = archive.getinfo(member).file_size
            source = archive.open(member)
            _copy(source, size, target)
        return
    with tarfile.open(path) as tar:
        stream = tar.extractfile(member)
        if stream is None:
            raise NotFoundError("{member} is not a file.", member=member)
        _copy(stream, tar.getmember(member).size, target)


def _copy(source: Any, size: int, target: Path) -> None:
    if size > MAX_MEMBER_BYTES:
        raise InvalidInputError("This archive member is larger than 2 GB.")
    with source, target.open("wb") as out:
        remaining = MAX_MEMBER_BYTES
        while chunk := source.read(min(1 << 20, remaining)):
            out.write(chunk)
            remaining -= len(chunk)


# --- tables -----------------------------------------------------------------


def _plain(value: Any) -> Any:
    """Value that JSON can carry."""
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if value is None or isinstance(value, bool | int | float | str):
        return value
    return str(value)


def _number(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


@contextmanager
def _table(path: Path) -> Iterator[duckdb.DuckDBPyConnection]:
    """Connection where the view `t` gives the content of the file."""
    import duckdb

    with duckdb.connect() as con:
        suffix = base_suffix(path)
        try:
            if suffix == ".xlsx":
                _load_rows(con, _excel_rows(path))
            elif suffix == ".json":
                _load_rows(con, json.loads(read_text(path)))
            elif suffix == ".parquet":
                con.read_parquet(str(path)).create_view("t")
            elif suffix in {".jsonl", ".ndjson"}:
                con.read_json(str(path)).create_view("t")
            else:
                con.read_csv(str(path)).create_view("t")
            yield con
        except duckdb.Error as error:
            raise InvalidInputError("This file cannot be read: {error}", error=error) from error


def _excel_rows(path: Path) -> list[dict[str, Any]]:
    import openpyxl

    book = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        sheet = book.worksheets[0]
        rows = sheet.iter_rows(values_only=True)
        header = [str(h) if h is not None else f"column{i}" for i, h in enumerate(next(rows, ()))]
        return [dict(zip(header, row, strict=False)) for row in rows]
    finally:
        book.close()


def _load_rows(con: duckdb.DuckDBPyConnection, rows: list[dict[str, Any]]) -> None:
    import pandas as pd

    con.register("t", pd.DataFrame(rows))


def _profile_table(path: Path) -> Profile:
    partial = path.stat().st_size > FULL_PROFILE_BYTES and base_suffix(path) != ".parquet"
    with _table(path) as con:
        source = f"(SELECT * FROM t LIMIT {PROFILE_ROWS})" if partial else "t"  # noqa: S608
        summary = con.execute(f"SUMMARIZE SELECT * FROM {source}")  # noqa: S608
        names = [d[0] for d in summary.description or []]
        records = [dict(zip(names, row, strict=True)) for row in summary.fetchall()]
        counted = con.execute(f"SELECT count(*) FROM {source}").fetchone()  # noqa: S608
    columns = [_column(record) for record in records]
    return Profile("table", rows=counted[0] if counted else 0, partial=partial, columns=columns)


def _column(record: dict[str, Any]) -> Column:
    kind = str(record["column_type"])
    textual = kind.startswith(("VARCHAR", "STRUCT", "MAP", "JSON", "BLOB")) or kind.endswith("[]")
    low, high = (None, None) if textual else (record["min"], record["max"])
    return Column(
        name=str(record["column_name"]),
        type=kind,
        missing=round(float(record["null_percentage"] or 0), 2),
        distinct=record["approx_unique"],
        min=_number(low) if _number(low) is not None else _plain(low),
        max=_number(high) if _number(high) is not None else _plain(high),
        mean=None if textual else _number(record["avg"]),
    )


def _preview_table(path: Path, offset: int, limit: int) -> Preview:
    with _table(path) as con:
        cursor = con.execute("SELECT * FROM t LIMIT ? OFFSET ?", [limit, offset])
        columns = [d[0] for d in cursor.description or []]
        rows = [[_plain(v) for v in row] for row in cursor.fetchall()]
    return Preview("table", columns=columns, rows=rows)


# --- documents (YAML, JSON) -------------------------------------------------


def _load_documents(path: Path) -> list[Any]:
    import yaml

    text = read_text(path)
    try:
        if base_suffix(path) == ".json":
            return [json.loads(text)]
        return list(yaml.load_all(text, Loader=getattr(yaml, "CSafeLoader", yaml.SafeLoader)))
    except (yaml.YAMLError, json.JSONDecodeError) as error:
        raise InvalidInputError("This file cannot be read: {error}", error=error) from error


def _is_json_table(path: Path) -> bool:
    if base_suffix(path) != ".json" or path.stat().st_size > MAX_DOCUMENT_BYTES:
        return False
    try:
        document = json.loads(read_text(path))
    except json.JSONDecodeError as error:
        raise InvalidInputError("This file cannot be read: {error}", error=error) from error
    return isinstance(document, list) and bool(document) and isinstance(document[0], dict)


def _walk(node: Any, prefix: str, leaves: dict[str, list[Any]]) -> None:
    if isinstance(node, dict):
        for key, value in node.items():
            _walk(value, f"{prefix}.{key}" if prefix else str(key), leaves)
    elif isinstance(node, list):
        for value in node:
            _walk(value, f"{prefix}[]", leaves)
    else:
        leaves.setdefault(prefix, []).append(node)


def _outline(documents: list[Any]) -> list[Column]:
    leaves: dict[str, list[Any]] = {}
    for document in documents:
        _walk(document, "", leaves)
    return [_leaf_column(name, values) for name, values in list(leaves.items())[:MAX_PATHS]]


def _leaf_column(name: str, values: list[Any]) -> Column:
    present = [v for v in values if v is not None]
    numbers = [float(v) for v in present if isinstance(v, int | float) and not isinstance(v, bool)]
    kinds = Counter("date" if isinstance(v, date | datetime) else type(v).__name__ for v in present)
    numeric = bool(numbers) and len(numbers) == len(present)
    return Column(
        name=name,
        type="/".join(k for k, _ in kinds.most_common()) or "null",
        missing=round(100 * (1 - len(present) / len(values)), 2),
        distinct=len({str(v) for v in present}),
        min=min(numbers) if numeric else None,
        max=max(numbers) if numeric else None,
        mean=sum(numbers) / len(numbers) if numeric else None,
    )


# --- text -------------------------------------------------------------------


def line_shape(line: str) -> str:
    """Shape of a log line: each word becomes "a", each number "9"."""
    return re.sub(r"\d+", "9", re.sub(r"[^\W\d_]+", "a", line.rstrip("\n")))[:200]


def _profile_text(path: Path) -> Profile:
    shapes: Counter[str] = Counter()
    count = 0
    with open_text(path) as stream:
        for count, line in enumerate(stream, 1):
            if count <= SHAPE_LINES:
                shapes[line_shape(line)] += 1
    return Profile("text", rows=count, shapes=[f"{n} x {s}" for s, n in shapes.most_common(12)])


def _preview_text(path: Path) -> Preview:
    with open_text(path) as stream:
        lines = [line for _, line in zip(range(TEXT_PREVIEW_LINES), stream, strict=False)]
    return Preview("text", text="".join(lines)[:200_000])


# --- public entry points ----------------------------------------------------


def kind_of(path: Path) -> Kind:
    """Family of a file, from its extension and, for JSON, its content."""
    if _is_archive(path):
        return "archive"
    suffix = base_suffix(path)
    if suffix in TABLE_SUFFIXES:
        return "table"
    if suffix == ".json":
        return "table" if _is_json_table(path) else "document"
    return "document" if suffix in {".yaml", ".yml"} else "text"


def profile(path: Path, member: str = "") -> Profile:
    """Describe a file: columns, types, missing values, numerical ranges."""
    with materialize(path, member) as target:
        kind = kind_of(target)
        if kind == "archive":
            return Profile("archive", members=archive_members(target)[:500])
        if kind == "table":
            return _profile_table(target)
        if kind == "document":
            documents = _load_documents(target)
            return Profile("document", rows=len(documents), columns=_outline(documents))
        return _profile_text(target)


def profile_documents(paths: list[Path]) -> Profile:
    """Describe documents of the same structure together, such as a batch of YAML files."""
    documents = [document for path in paths for document in _load_documents(path)]
    return Profile("document", rows=len(documents), columns=_outline(documents))


def preview(path: Path, member: str = "", offset: int = 0, limit: int = 100) -> Preview:
    """Extract to show to the user."""
    with materialize(path, member) as target:
        kind = kind_of(target)
        if kind == "archive":
            return Preview("archive", rows=[[m] for m in archive_members(target)[:500]])
        if kind == "table":
            return _preview_table(target, offset, limit)
        result = _preview_text(target)
        return Preview(kind, text=result.text)
