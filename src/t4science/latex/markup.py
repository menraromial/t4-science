"""Turns the explanations of the figures, in Markdown with formulas, into LaTeX.

The numbers stay linked to the figures: a marker such as `[[median#1]]` becomes
`\\figvalue{latency}{median.1}`, whose value is in a file written again at each compilation.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from typing import Final

from t4science.figures.explanation import GROUP, MARKER, MATH, SEPARATORS, THIN, Result, decimal
from t4science.i18n import Language

ESCAPES: Final = {
    "\\": r"\textbackslash{}",
    "{": r"\{",
    "}": r"\}",
    "$": r"\$",
    "&": r"\&",
    "#": r"\#",
    "_": r"\_",
    "%": r"\%",
    "^": r"\textasciicircum{}",
    "~": r"\textasciitilde{}",
    "\u00a0": "~",
    THIN: r"\,",
    "\u2212": r"\ensuremath{-}",
    "…": r"\dots{}",
    "µ": r"\ensuremath{\mu}",
    "°": r"\ensuremath{^\circ}",
    "Ω": r"\ensuremath{\Omega}",
    "Δ": r"\ensuremath{\Delta}",
}
# signs that few text fonts hold
SIGNS: Final = {
    **{"×": r"\times", "±": r"\pm", "≤": r"\leq", "≥": r"\geq", "≠": r"\neq", "≈": r"\approx"},
    **{"∼": r"\sim", "→": r"\rightarrow", "←": r"\leftarrow", "↑": r"\uparrow"},
    **{"↓": r"\downarrow", "⇒": r"\Rightarrow", "∞": r"\infty", "·": r"\cdot", "∑": r"\sum"},
    **{"√": r"\surd", "∈": r"\in", "∝": r"\propto", "÷": r"\div", "−": "-", "⋅": r"\cdot"},
}
GREEK: Final = {
    **{"α": "alpha", "β": "beta", "γ": "gamma", "δ": "delta", "ε": "varepsilon", "ζ": "zeta"},
    **{"η": "eta", "θ": "theta", "κ": "kappa", "λ": "lambda", "μ": "mu", "ν": "nu", "ξ": "xi"},
    **{"π": "pi", "ρ": "rho", "σ": "sigma", "τ": "tau", "φ": "varphi", "χ": "chi", "ψ": "psi"},
    "ω": "omega",
}
RAISED: Final = dict(zip("⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻ⁿ", "0123456789+-n", strict=True))
LOWERED: Final = dict(zip("₀₁₂₃₄₅₆₇₈₉₊₋", "0123456789+-", strict=True))
SHIFTED: Final = re.compile(f"[{''.join(RAISED)}]+|[{''.join(LOWERED)}]+")
_PLAIN: Final = {
    **{sign: f"\\ensuremath{{{command}}}" for sign, command in SIGNS.items()},
    **{letter: f"\\ensuremath{{\\{name}}}" for letter, name in GREEK.items()},
    **ESCAPES,
}

INLINE: Final = re.compile(
    r"(?P<math>" + MATH.pattern + r")"
    r"|(?P<marker>" + MARKER.pattern.replace("(", "(?:").replace("(?:?:", "(?:") + r")"
    r"|`(?P<code>[^`\n]+)`"
    r"|\*\*(?P<bold>.+?)\*\*"
    r"|(?<![\w*])\*(?P<slanted>[^*\s](?:[^*]*[^*\s])?)\*(?![\w*])"
    r"|(?<![\w_])_(?P<underlined>[^_\s](?:[^_]*[^_\s])?)_(?![\w_])"
    r"|\[(?P<words>[^\]\n]+)\]\((?P<url>https?://[^)\s]+)\)"
    r"|\\(?P<escaped>[\\`*_{}\[\]()#+\-.!$%&|~<>])",
    re.DOTALL,
)
ITEM: Final = re.compile(r"^(?P<indent>\s*)(?:[-*+]|(?P<number>\d+)[.)])\s+(?P<text>.*)$")
HEADING: Final = re.compile(r"^#{1,6}\s+(.*?)\s*#*$")
ROW: Final = re.compile(r"^\s*\|(.+)\|\s*$")
RULE: Final = re.compile(r"^[\s|:-]+$")


def _shifted(match: re.Match[str]) -> str:
    """Exponent or index written with the small digits of Unicode."""
    signs = match.group(0)
    raised = signs[0] in RAISED
    plain = "".join((RAISED if raised else LOWERED)[c] for c in signs)
    return f"\\ensuremath{{{'^' if raised else '_'}{{{plain}}}}}"


def escape(text: str) -> str:
    """Plain text, with the active characters of LaTeX neutralised."""
    parts, position = [], 0
    for match in SHIFTED.finditer(text):
        parts.append("".join(_PLAIN.get(c, c) for c in text[position : match.start()]))
        parts.append(_shifted(match))
        position = match.end()
    return "".join([*parts, *(_PLAIN.get(c, c) for c in text[position:])])


def _reference(marker: str, figure: str) -> str:
    match = MARKER.fullmatch(marker)
    if match is None:
        return escape(marker)
    key, group = match.groups()
    return f"\\figvalue{{{figure}}}{{{key}{f'.{group}' if group else ''}}}"


def _formula(text: str, figure: str) -> str:
    body = MARKER.sub(lambda m: _reference(m.group(0), figure), text)
    if body.startswith("$$"):
        return f"\\[{body[2:-2].strip()}\\]"
    return body


def inline(text: str, figure: str = "") -> str:
    """A sentence: emphasis, code, links, formulas and markers."""
    parts, position = [], 0
    for match in INLINE.finditer(text):
        parts.append(escape(text[position : match.start()]))
        position = match.end()
        given = match.groupdict()
        if given["math"]:
            parts.append(_formula(given["math"], figure))
        elif given["marker"]:
            parts.append(_reference(given["marker"], figure))
        elif given["code"]:
            parts.append(f"\\texttt{{{escape(given['code'])}}}")
        elif given["bold"]:
            parts.append(f"\\textbf{{{inline(given['bold'], figure)}}}")
        elif given["slanted"] or given["underlined"]:
            parts.append(f"\\emph{{{inline(given['slanted'] or given['underlined'], figure)}}}")
        elif given["words"]:
            address = re.sub(r"([%#])", r"\\\1", given["url"])
            parts.append(f"\\href{{{address}}}{{{inline(given['words'], figure)}}}")
        else:
            parts.append(escape(given["escaped"]))
    parts.append(escape(text[position:]))
    return "".join(parts)


def paragraphs(text: str, figure: str = "") -> str:
    """Several paragraphs, lists and tables."""
    written: list[str] = []
    block: list[str] = []

    def flush() -> None:
        if block:
            written.append(inline("\n".join(block), figure))
            block.clear()

    lines = iter(text.strip().splitlines())
    pending: list[str] = []
    for line in lines:
        if ITEM.match(line) or ROW.match(line):
            flush()
            pending = [line]
            kind = ITEM if ITEM.match(line) else ROW
            for following in lines:
                continued = kind is ITEM and following.startswith((" ", "\t")) and following.strip()
                if not (kind.match(following) or continued):
                    break
                pending.append(following)
            else:
                following = ""
            written.append(_list(pending, figure) if kind is ITEM else _table(pending, figure))
            line = following
        heading = HEADING.match(line)
        if heading is not None:
            flush()
            written.append(f"\\textbf{{{inline(heading.group(1), figure)}}}")
        elif line.strip():
            block.append(line.strip())
        else:
            flush()
    flush()
    # a blank line before a formula would start a paragraph
    return "\n\n".join(written).replace("\n\n\\[", "\n\\[")


def _list(lines: list[str], figure: str) -> str:
    """A list, with the lists inside it."""
    items: list[tuple[int, str, str]] = []
    for line in lines:
        match = ITEM.match(line)
        if match is not None:
            kind = "enumerate" if match["number"] else "itemize"
            items.append((len(match["indent"].expandtabs(4)), kind, match["text"]))
        elif items:
            indent, kind, words = items[-1]
            items[-1] = (indent, kind, f"{words} {line.strip()}")
    written: list[str] = []
    opened: list[tuple[int, str]] = []
    for indent, kind, words in items:
        while opened and indent < opened[-1][0]:
            written.append(f"{'  ' * (len(opened) - 1)}\\end{{{opened.pop()[1]}}}")
        if not opened or indent > opened[-1][0]:
            written.append(f"{'  ' * len(opened)}\\begin{{{kind}}}")
            opened.append((indent, kind))
        written.append(f"{'  ' * len(opened)}\\item {inline(words, figure)}")
    while opened:
        written.append(f"{'  ' * (len(opened) - 1)}\\end{{{opened.pop()[1]}}}")
    return "\n".join(written)


def _table(lines: list[str], figure: str) -> str:
    rows = [
        [inline(cell.strip(), figure) for cell in match.group(1).split("|")]
        for line in lines
        if not RULE.match(line) and (match := ROW.match(line))
    ]
    if not rows:
        return ""
    columns = max(map(len, rows))
    body = [" & ".join([*row, *[""] * (columns - len(row))]) + r" \\" for row in rows]
    body.insert(1, r"\hline")
    table = "\n".join(body)
    return (
        f"\\begin{{center}}\n\\begin{{tabular}}{{{'l' * columns}}}\n{table}\n"
        "\\end{tabular}\n\\end{center}"
    )


# --- values of the figures ------------------------------------------------------

MAX_SHARED: Final = 2  # more decimals would only add zeros to the large values
HEADER: Final = r"""% Written by T4 Science from the results of the figures, at each compilation.
\providecommand{\figunit}{}
\DeclareRobustCommand{\figunit}[1]{\ifmmode\,\mbox{#1}\else~#1\fi}
\providecommand{\figvaluemissing}{}
\DeclareRobustCommand{\figvaluemissing}[2]{\PackageWarning{figvalue}{#1 #2}\textbf{??}}
\providecommand{\figvalue}[2]{\ifcsname figvalue@#1@#2\endcsname
  \csname figvalue@#1@#2\expandafter\endcsname\else\figvaluemissing{#1}{#2}\fi}
"""


def number(result: Result, language: Language, decimals: int = 0) -> str:
    """Value and unit, in the text as in a formula, with at least this number of decimals."""
    mantissa, exponent = decimal(result.value, decimals)
    written = mantissa.replace("-", r"\ensuremath{-}").replace(THIN, r"\,")
    if language != "en":
        written = written.replace(".", f"{{{SEPARATORS[language]}}}")
    if exponent:
        written += f"\\ensuremath{{\\times 10^{{{exponent}}}}}"
    return written + (f"\\figunit{{{escape(result.unit)}}}" if result.unit else "")


def _decimals(found: list[Result]) -> dict[str, int]:
    """Decimals that the values of the groups share, so that a column of a table is even."""
    shared: dict[str, int] = {}
    for r in found:
        mantissa, exponent = decimal(r.value)
        if r.group and not exponent:
            shared[r.key] = max(shared.get(r.key, 0), len(mantissa.partition(".")[2]))
    return {key: n for key, n in shared.items() if n <= MAX_SHARED}


def values(results: Mapping[str, Iterable[Result]], language: Language) -> str:
    """File that gives the numbers quoted in a document."""
    lines = [HEADER]
    for figure in sorted(results):
        found = list(results[figure])
        groups = list(dict.fromkeys(r.group for r in found if r.group))
        decimals = _decimals(found)
        named = [(f"{GROUP}.{i}", escape(name)) for i, name in enumerate(groups, 1)]
        for r in found:
            place = f"{r.key}.{groups.index(r.group) + 1}" if r.group else r.key
            named.append((place, number(r, language, decimals.get(r.key, 0) if r.group else 0)))
        for place, written in named:
            lines.append(
                f"\\expandafter\\def\\csname figvalue@{figure}@{place}\\endcsname{{{written}}}"
            )
    return "\n".join(lines) + "\n"
