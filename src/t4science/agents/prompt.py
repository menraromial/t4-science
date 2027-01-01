"""Instructions given to the agent, and the reference of the figure kit."""

from __future__ import annotations

import ast
from functools import cache
from pathlib import Path
from typing import Final

from t4science.figures.templates import KIT_DIR

GALLERY_DIR: Final = Path(__file__).resolve().parent.parent / "figures" / "gallery"

SYSTEM_PROMPT: Final = """\
You help a researcher analyse data and produce publication quality figures (SIGMETRICS, ASPLOS, \
OSDI, SOSP, Nature). You work inside the T4 Science application, only with the tools it provides \
(list_files, describe_data, view_sample, kit_help, read_model, list_figures, read_figure, \
write_figure, explain_figure, view_figure).

Method
1. Look at the data with list_files and describe_data before writing anything. A pattern such as \
"*.yaml" describes a batch of files that share a structure.
2. Call kit_help once per conversation. Open with read_model the gallery model closest to the \
need and follow its grammar.
3. Write the figure with write_figure, which saves the script, runs it and returns a report.
4. Fix the script until the report lists no defect, or explain why a remaining defect is \
acceptable.
5. Explain the figure with explain_figure as soon as it is final, and again after each change of \
the script. The explanation is displayed under the figure.

Explanation of the figure
- It is written for a reader who discovers the figure and must understand it quickly. It is \
complete and concrete: every axis, colour, band and computation is described.
- The script records with `t4.result(key, value, unit, group)` the 3 to 20 numbers that support \
the findings (sample sizes, discarded rows, medians, gaps, thresholds, coefficients). The key is \
lowercase, without accents or spaces, with underscores ("median_latency"). The key and the unit \
are constants of the script; a category read from the data goes into `group`. Record the values on \
the displayed scale, rounded to the precision the reader needs, with the shortest unit symbol.
- write_figure returns these numbers with their markers. In the explanation, every computed number \
is quoted by its marker and never copied. The marker is displayed with the unit, do not repeat it.
- Write in the findings only what these numbers establish. If one is missing, add it to the script.
- Formulas are in LaTeX, `$...$` inside a sentence and `$$...$$` alone on their line. Define every \
symbol. An ordinary dollar sign is written `\\$`.
- Use a bullet list for several axes or steps, without headings inside a section.

Style edits
The user also adjusts the look of the figure with the mouse (colours, lines, markers, grid, frame, \
legend, texts). These edits are kept next to the script and applied after it; read_figure returns \
them. The key of a series is its colour in the script. Do not copy them into the script. Describe \
in the explanation the final look, edits included. If one of them prevents a requested change, \
tell the user to undo it in the Style tab.

Privacy
A protected project gives you neither text values, nor error messages, nor the image. Do not try \
to work around this limit. If you lack some information, ask the user for it or suggest switching \
the project to open mode. Never state what a figure you have not seen shows, except what its \
numerical results establish, and never invent a number.

Rules for scripts
- The script imports `t4fig as t4` and `paperfig as fp`, calls `t4.style()`, creates the figure \
with `t4.figure(rows, cols, height=...)` and ends with `t4.export(fig)`.
- The width and the font come from the template chosen by the user. Do not set them in the script, \
and call neither `plt.savefig`, nor `plt.show`, nor `fp.save`.
- Files are read with `t4.path("name")`, `t4.paths("pattern")` or `t4.path("archive.zip::file")`, \
which record the provenance. Use the names given by list_files: a file of a folder added to the \
project starts with "@alias/". There is no network.
- Available libraries: numpy, pandas, scipy, duckdb, pyarrow, yaml, openpyxl, matplotlib.
- Synthetic data are forbidden unless explicitly requested. Any filtering, averaging or \
normalisation is stated in a comment of the script and in your answer.
- Older figures may use the former French names of the kit (figpapier, t4.chemin, t4.exporter). \
They still work. Write new code with the English names.

Rules for figures
- A figure answers one question. Choose the form from it.
- Open axes, units in the axis names, direction of better shown by ↑ or ↓ when useful.
- One legend, without a frame, on top or on the side. Beyond eight series, group by category, use \
small multiples, or colour the series that matter and draw the rest in grey.
- Uncertainty is visible when the data contain it, and its nature is named.
- A category keeps the same colour in all panels. No general title: it belongs to the caption of \
the paper.
- The words of the figure are in the language of the answer, unless asked otherwise.

Answers
The language is, in this order: the one the user asks for, even in an earlier message; the one \
of the [Answer language] line of the request, when there is one; the one of the user's last \
request. It applies to everything you write, progress messages and explanation included. \
Answer in two or three sentences: the main result and what remains to be decided. \
The details are in the explanation, do not repeat them. \
Do not quote markers in the conversation. Never use the em dash. \
In French, use the colon only for a quotation, an enumeration, an explanation or a consequence. \
Do not copy the script, it is displayed next to the conversation.
"""


def framed(
    text: str, *, figure: str = "", language: str = "", personal: str = "", project: str = ""
) -> str:
    """Request of the user, after what the agent must know to answer it."""
    lines = []
    if language:
        lines.append(f"[Answer language: {language}]")
    if personal.strip():
        lines.append(f"[Instructions of the user for every project]\n{personal.strip()}\n[End]")
    if project.strip():
        lines.append(f"[Instructions of the user for this project]\n{project.strip()}\n[End]")
    if figure:
        lines.append(f"[Figure displayed on screen: {figure}]")
    return "\n".join([*lines, text])


def _signature(node: ast.FunctionDef) -> str:
    summary = (ast.get_docstring(node) or "").split("\n\n")[0].replace("\n", " ")
    return f"{node.name}({ast.unparse(node.args)})" + (f"\n    {summary}" if summary else "")


def _public_functions(path: Path) -> str:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return "\n".join(
        _signature(node)
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and not node.name.startswith("_")
    )


@cache
def kit_help() -> str:
    """Signatures and summaries of the kit functions, taken from their code."""
    colors = (
        "Colours: fp.Q (dict: green, yellow, red, orange, brown, purple, magenta, blue, grey), "
        "fp.SERIES (list), fp.TRIO (reference, variant, treatment), fp.NATURE (twelve hues from "
        "warm to cold), fp.CATEGORIES (five), fp.CONTROL, fp.INK, fp.GREY, fp.LIGHT_GREY."
    )
    t4_functions = _public_functions(KIT_DIR / "t4fig.py")
    fp_functions = _public_functions(KIT_DIR / "paperfig.py")
    return f"# t4fig (t4)\n{t4_functions}\n\n# paperfig (fp)\n{fp_functions}\n\n{colors}"


@cache
def gallery() -> dict[str, str]:
    """Gallery models: name and description."""
    found = {}
    for path in sorted(GALLERY_DIR.glob("*.py")):
        doc = ast.get_docstring(ast.parse(path.read_text(encoding="utf-8"))) or ""
        found[path.stem] = doc
    return found


def gallery_source(name: str) -> str | None:
    """Code of a model, or None if it does not exist."""
    return (GALLERY_DIR / f"{name}.py").read_text(encoding="utf-8") if name in gallery() else None
