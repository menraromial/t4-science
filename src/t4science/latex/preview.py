"""Picture of a style of documents, made from a sample text and a sample figure."""

from __future__ import annotations

import io
import shutil
import tempfile
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

from PIL import Image

from t4science.data import documents
from t4science.figures.explanation import Explanation, Result
from t4science.latex import compiler, draft, markup
from t4science.latex.draft import FOLDER, Illustration
from t4science.latex.log import Problem, read_log
from t4science.latex.styles import MAIN, DocumentStyle, is_text
from t4science.latex.toolchain import Setup, Toolchain

SAMPLE: Final = Path(__file__).resolve().parent / "sample.pdf"
PIXELS: Final = 640
GAP: Final = 10
RESULTS: Final = [
    Result(key="saving", value=21, unit="%"),
    Result(key="best_cap", value=200, unit="W"),
]
TEXT: Final = Explanation(
    title="Energy and power cap",
    summary="Which power cap uses the least energy? [[best_cap]], with [[saving]] less energy than "
    "without a cap.",
    reading="- **x axis**: power cap, in W.\n"
    "- **y axis**: energy of a run, in kJ; lower is better.",
    data="Each point is the mean of ten runs of the same program.",
    transformations="The energy is the integral of the power over the run:\n"
    "$$E = \\int_0^T P(t)\\,\\mathrm{d}t$$",
    findings="- A low cap slows the program down.\n- A high cap wastes power.\n"
    "- In between, [[best_cap]] saves [[saving]].",
    limits="One machine was measured.",
)


@dataclass(frozen=True)
class Trial:
    """Result of a style on the sample."""

    ok: bool
    png: bytes | None = None
    problems: list[Problem] = field(default_factory=list)


def try_style(style: DocumentStyle, files: Mapping[str, bytes], setup: Setup) -> Trial:
    """Compile the sample with a style."""
    sources = {n: c.decode("utf-8", "replace") for n, c in files.items() if is_text(n)}
    text = draft.write(
        sources[MAIN],
        style.kind,
        [Illustration("sample", TEXT, True)],
        title="Title of the document",
        author="First author, Second author",
        language="en",
        texts=list(sources.values()),
    )
    # one drawing serves every page size
    fitted = text.replace(r"\includegraphics{", r"\includegraphics[width=\linewidth]{")
    fitted = fitted.replace("sample_column", "sample").replace("{figure}[t]", "{figure}[h]")
    # a style can then show what a document has only once the user gives it, such as logos
    sources[MAIN] = fitted.replace(r"\documentclass", r"\def\TFourSample{}\documentclass", 1)
    with tempfile.TemporaryDirectory(prefix="t4-style-") as temporary:
        document, build = Path(temporary, "document"), Path(temporary, "build")
        build.mkdir()
        for name, content in files.items():
            (document / name).parent.mkdir(parents=True, exist_ok=True)
            (build / name).parent.mkdir(parents=True, exist_ok=True)
            (document / name).write_bytes(content)
        (document / FOLDER).mkdir(exist_ok=True)
        (document / MAIN).write_text(sources[MAIN], encoding="utf-8")
        shutil.copyfile(SAMPLE, document / FOLDER / "sample.pdf")
        (document / FOLDER / "values.tex").write_text(
            markup.values({"sample": RESULTS}, "en"), encoding="utf-8"
        )
        engine = Toolchain(setup).engine_for(sources, MAIN).engine
        compiler.compile_document(document, build, MAIN, engine, setup)
        log, pdf = build / "main.log", build / "main.pdf"
        problems = []
        if log.is_file():
            problems = read_log(log.read_text("utf-8", "replace"), sources, MAIN)
        errors = [p for p in problems if p.level == "error"]
        if not pdf.is_file():
            return Trial(False, None, errors or [Problem("empty")])
        return Trial(not errors, _picture(pdf, style.kind), errors)


def _picture(pdf: Path, kind: str) -> bytes:
    """First page, or the title and the first figure of slides."""
    count = len(documents.pdf_sizes(pdf))
    pages = range(1, min(count, 2 if kind == "slides" else 1) + 1)
    images = [Image.open(io.BytesIO(documents.pdf_page(pdf, n, PIXELS))) for n in pages]
    height = sum(i.height for i in images) + GAP * (len(images) - 1)
    sheet = Image.new("RGB", (images[0].width, height), "#8a919c")
    top = 0
    for image in images:
        sheet.paste(image, (0, top))
        top += image.height + GAP
    buffer = io.BytesIO()
    sheet.convert("P", palette=Image.Palette.ADAPTIVE, colors=64).save(buffer, "PNG", optimize=True)
    return buffer.getvalue()
