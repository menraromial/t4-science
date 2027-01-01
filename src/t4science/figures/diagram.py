"""Diagrams: a figure whose source is TikZ, compiled with the LaTeX of the machine.

A diagram sees no data: the sandbox holds its source and the drawing library, t4diagram.sty
and the objects that it draws.
"""

from __future__ import annotations

import re
import shutil
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

import pypdfium2 as pdfium

from t4science import fonts
from t4science.errors import InvalidInputError
from t4science.figures import inspection, sketch
from t4science.figures.report import Defect, Report
from t4science.figures.templates import KIT_DIR, Template
from t4science.latex import compiler
from t4science.latex.log import Problem, read_log
from t4science.latex.toolchain import MAGIC, Choice, Setup, Toolchain, suited_to
from t4science.pdfium import ALONE

SOURCE: Final = "figure.tex"
LIBRARY: Final = ("t4diagram.sty", "t4objects.tex")
SETTINGS: Final = "t4diagram-style.tex"
NODES: Final = "t4-nodes.tex"
RECORDER: Final = Path(__file__).resolve().parent / "diagram-nodes.tex"
WITH_NODES: Final = rf"\AddToHook{{package/tikz/after}}{{\input{{{NODES}}}}}"
USES_LIBRARY: Final = re.compile(r"^[^%\n]*\\usepackage(?:\[[^\]]*\])?\{[^}]*t4diagram", re.M)
# what one reading of the source cannot place
TWICE: Final = re.compile(r"remember picture|\\(?:page)?ref\b|\\cite")
FASTEST: Final = "xelatex"
MM: Final = 25.4 / 72
DPI: Final = 300
ENOUGH: Final = 0.995  # below, a diagram is reduced to the width of its style

Limits = tuple[float, float | None]  # largest width and height, in points


@dataclass(frozen=True)
class Drawn:
    """Result of a compilation. The files are in the output folder when there is no error."""

    ok: bool
    problems: list[Problem] = field(default_factory=list)


def draw(
    source: str, style: Template, width: str, out: Path, setup: Setup, *, images: bool = True
) -> Drawn:
    """Compile a diagram, and write its PDF, its images and its report in `out`."""
    limits = _limits(style, width)
    with tempfile.TemporaryDirectory(prefix="t4-diagram-") as temporary:
        place, build = Path(temporary, "source"), Path(temporary, "build")
        place.mkdir()
        build.mkdir()
        (place / SOURCE).write_text(source, encoding="utf-8")
        (place / SETTINGS).write_text(settings(style, width), encoding="utf-8")
        for name in LIBRARY:
            shutil.copyfile(KIT_DIR / name, place / name)
        shutil.copyfile(RECORDER, place / NODES)
        choice = engine_of(source, setup)
        outcome = compiler.compile_document(
            place,
            build,
            SOURCE,
            choice.engine,
            setup,
            start=WITH_NODES,
            once=TWICE.search(source) is None,
        )
        try:
            log = (build / "figure.log").read_text("utf-8", "replace")
        except OSError:
            log = ""
        problems = read_log(log, [SOURCE], SOURCE)
        if outcome.seconds:
            problems.insert(0, Problem("late", values={"count": outcome.seconds}))
        if outcome.offline:
            problems.insert(0, Problem("offline"))
        errors = [p for p in problems if p.level == "error"]
        if errors:
            return Drawn(ok=False, problems=errors)
        if not (build / "figure.pdf").is_file():
            return Drawn(ok=False, problems=[Problem("empty")])
        with ALONE:
            sizes = _sizes(build / "figure.pdf")
        if len(sizes) != 1:
            return Drawn(ok=False, problems=[Problem("pages", values={"count": len(sizes)})])
        with ALONE:
            found = _finish(build / "figure.pdf", out / "figure.pdf", style, limits, images=images)
        asked = style.look.every_font()
        found.defects += [
            Defect(code=p.code, detail=str(p.values["name"]))
            for p in problems
            if p.code == "glyph" or (p.code == "font" and p.values["name"] in asked)
        ]
        (out / "report.json").write_text(found.model_dump_json(), encoding="utf-8")
        places = sketch.make(log, source, sizes[0], style.look)
        if places is not None:
            (out / sketch.FILE).write_text(places.model_dump_json(), encoding="utf-8")
        if not images:
            return Drawn(ok=True)
        shutil.copyfile(out / "figure.pdf", build / "figure.pdf")
        if compiler.vectorize(place, build, SOURCE, choice.engine, setup):
            shutil.copyfile(build / "figure.svg", out / "figure.svg")
    return Drawn(ok=True)


def engine_of(source: str, setup: Setup) -> Choice:
    """Engine of a diagram. The fonts of its style need one that reads those of the machine."""
    tools = Toolchain(setup)
    if USES_LIBRARY.search(source):
        modern = {SOURCE: f"{source}\n\\usepackage{{fontspec}}"}
        # the quickest of those that read the fonts, unless the user or the source names another
        free = not setup.engine and not MAGIC.search(source) and FASTEST in suited_to(modern)
        try:
            return tools.engine_for(
                modern, SOURCE, FASTEST if free and FASTEST in tools.engines() else ""
            )
        except InvalidInputError:
            pass
    return tools.engine_for({SOURCE: source}, SOURCE)


def _limits(style: Template, width: str) -> Limits:
    room = (style.widths_in.column if width == "column" else None) or style.widths_in.full
    return room * 72, style.max_height_in * 72 if style.max_height_in else None


def settings(style: Template, width: str) -> str:
    """What the drawing library takes from the style of the figure."""
    limits = _limits(style, width)
    smallest = style.text_pt[0] if style.text_pt else style.size * 0.8
    lines = [
        f"\\renewcommand{{\\TFsize}}{{{style.size:g}}}",
        f"\\renewcommand{{\\TFsmallest}}{{{smallest:g}}}",
        f"\\renewcommand{{\\TFlargest}}{{{style.text_pt[1] if style.text_pt else 60:g}}}",
        f"\\renewcommand{{\\TFfont}}{{{style.look.font or fonts.kit()}}}",
        f"\\setlength{{\\diagramwidth}}{{{limits[0]:.2f}bp}}",
    ]
    if limits[1]:
        lines.append(f"\\setlength{{\\diagramheight}}{{{limits[1]:.2f}bp}}")
    if style.look.ink:
        lines.append(f"\\definecolor{{ink}}{{HTML}}{{{style.look.ink[1:].upper()}}}")
    if style.look.colors:
        colours = ",".join(c[1:].upper() for c in _enough(style.look.colors))
        lines.append(f"\\diagramcolors{{{colours}}}")
    return "\n".join(lines) + "\n"


def _enough(colours: list[str], wanted: int = 8) -> list[str]:
    """A source can name eight colours, whatever the style."""
    return [colours[i % len(colours)] for i in range(max(wanted, len(colours)))]


def _sizes(made: Path) -> list[tuple[float, float]]:
    with pdfium.PdfDocument(made) as document:
        return [page.get_size() for page in document]


def _finish(
    made: Path,
    target: Path,
    style: Template,
    limits: Limits,
    *,
    images: bool,
) -> Report:
    """Check the page and reduce it to the size of its style."""
    with pdfium.PdfDocument(made) as document:
        page = document[0]
        width, height = page.get_size()
        scale = min(1.0, limits[0] / width, limits[1] / height if limits[1] else 1.0)
        if scale > ENOUGH:
            scale = 1.0
        defects = inspection.defects(page, style.text_pt, scale)
        if scale < 1:
            defects.insert(0, Defect(code="reduced", detail=f"{100 * scale:.0f} %"))
            _reduce(document, scale, target)
        else:
            shutil.copyfile(made, target)
    if images:
        with pdfium.PdfDocument(target) as final:
            image = final[0].render(scale=DPI / 72).to_pil()
            image.save(target.with_suffix(".png"), dpi=(DPI, DPI))
    return Report(
        width_mm=round(width * scale * MM, 1),
        height_mm=round(height * scale * MM, 1),
        drawn_with=style.drawing(),
        defects=defects,
    )


def _reduce(document: pdfium.PdfDocument, scale: float, target: Path) -> None:
    """Write a smaller copy of the only page."""
    width, height = document[0].get_size()
    with pdfium.PdfDocument.new() as smaller:
        shape = document.page_as_xobject(0, smaller).as_pageobject()
        shape.set_matrix(pdfium.PdfMatrix().scale(scale, scale))
        page = smaller.new_page(width * scale, height * scale)
        page.insert_obj(shape)
        page.gen_content()
        smaller.save(target)
