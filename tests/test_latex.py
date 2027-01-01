"""LaTeX without compiling: markup, log, first version and styles of documents."""

from __future__ import annotations

from pathlib import Path

import pytest

from t4science.errors import InvalidInputError, NotFoundError
from t4science.figures.explanation import Explanation, Result
from t4science.latex import draft, markup
from t4science.latex.draft import Illustration
from t4science.latex.log import read_bibliography, read_log
from t4science.latex.styles import (
    PICTURES,
    SHIPPED_DIR,
    DocumentStyle,
    DocumentStyles,
    checked_name,
    main_of,
    shipped,
    skeleton,
)
from t4science.latex.toolchain import ENGINES, Setup, Toolchain

MAIN = b"\\documentclass{article}\n\\begin{document}\nHello\n\\end{document}\n"


# --- markup -----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("written", "latex"),
    [
        ("5% of a_b & c#1", r"5\% of a\_b \& c\#1"),
        ("**bold** and *slanted*, `x_1`", r"\textbf{bold} and \emph{slanted}, \texttt{x\_1}"),
        ("$x_1 < 5\\%$ holds", "$x_1 < 5\\%$ holds"),
        ("[[best#2]] of [[rows]]", r"\figvalue{fig}{best.2} of \figvalue{fig}{rows}"),
        ("10⁻³ ≤ α", r"10\ensuremath{^{-3}} \ensuremath{\leq} \ensuremath{\alpha}"),
        ("a\\b{c}", r"a\textbackslash{}b\{c\}"),
        ("[page](https://a.test/x%20y)", r"\href{https://a.test/x\%20y}{page}"),
    ],
)
def test_a_sentence_becomes_latex(written: str, latex: str) -> None:
    assert markup.inline(written, "fig") == latex


def test_lists_tables_and_formulas_become_latex() -> None:
    text = "First:\n\n$$ x = [[a]] $$\n\n- one\n  - inner\n- two\n\n| a | b |\n|---|---|\n| 1 | 2 |"

    written = markup.paragraphs(text, "fig")

    assert "First:\n\\[x = \\figvalue{fig}{a}\\]" in written
    assert written.count(r"\begin{itemize}") == written.count(r"\end{itemize}") == 2
    assert "a & b \\\\\n\\hline\n1 & 2 \\\\" in written


def test_values_follow_the_language() -> None:
    results = {
        "fig": [
            Result(key="gain", value=-12.5, unit="%", group="first & best"),
            Result(key="gain", value=3, unit="", group="second"),
            Result(key="small", value=0.00125, group="second"),
            Result(key="small", value=7, group="third"),
            Result(key="rows", value=59417),
        ]
    }

    english, french = (markup.values(results, language) for language in ("en", "fr"))

    assert r"figvalue@fig@gain.1\endcsname{\ensuremath{-}12.5\figunit{\%}}" in english
    assert r"figvalue@fig@gain.1\endcsname{\ensuremath{-}12{,}5\figunit{\%}}" in french
    assert r"figvalue@fig@gain.2\endcsname{3.0}" in english  # as many decimals as gain.1
    assert r"figvalue@fig@small.3\endcsname{7}" in english  # too many to add
    assert r"figvalue@fig@group.1\endcsname{first \& best}" in english
    assert r"figvalue@fig@rows\endcsname{59\,417}" in english


# --- log --------------------------------------------------------------------------

LOG = r"""This is pdfTeX
(./main.tex (/usr/share/texlive/texmf-dist/tex/latex/base/article.cls
Document Class: article)
main.tex:12: Undefined control sequence.
l.12 The \foo
             value
(./parts/method.tex
parts/method.tex:3: Missing $ inserted.
<inserted text>
LaTeX Warning: Reference `fig:none' on page 1 undefined on input line 7.
Overfull \hbox (57.0pt too wide) in paragraph at lines 9--10
 []\T1/cmr/m/n/10 (this parenthesis is in the text
Overfull \hbox (1.2pt too wide) in paragraph at lines 11--12
 []\T1/cmr/m/n/10 text )
Underfull \vbox (badness 10000) has occurred while \output is active
)
LaTeX Warning: Citation `smith' on page 1 undefined on input line 30.
main.tex:31: LaTeX Error: Environment theorem undefined.
Package figvalue Warning: latency gain.4 on input line 33.
Missing character: There is no ↓ (U+2193) in font lmr!
main.tex:40: ==> Fatal error occurred, no output PDF file produced!
)
"""


def test_the_log_gives_the_place_of_each_problem() -> None:
    problems = read_log(LOG, ["main.tex", "parts/method.tex"], "main.tex")

    assert [(p.level, p.code, p.file, p.line) for p in problems] == [
        ("error", "command", "main.tex", 12),
        ("error", "dollar", "parts/method.tex", 3),
        ("error", "environment", "main.tex", 31),
        ("warning", "reference", "parts/method.tex", 7),
        ("warning", "wide", "parts/method.tex", 9),
        ("warning", "citation", "main.tex", 30),
        ("warning", "value", "main.tex", 33),
        ("warning", "glyph", "main.tex", 0),
    ]
    assert problems[0].values == {"name": r"\foo"}
    assert problems[4].told("fr") == "Le texte dépasse la marge de 20,0\u00a0mm."


def test_the_errors_of_the_bibliography_are_read() -> None:
    log = "I was expecting a `,' or a `}'---line 4 of file refs.bib\nERROR - Cannot find 'x.bib'!\n"

    first, second = read_bibliography(log, ["refs.bib"])

    assert (first.file, first.line, second.file) == ("refs.bib", 4, "")
    assert "Cannot find" in second.told("en")


def test_the_engine_is_the_one_that_the_sources_need(monkeypatch: pytest.MonkeyPatch) -> None:
    engines = {name: Path("/tex", name) for name in ENGINES}
    monkeypatch.setattr(Toolchain, "engines", lambda _: engines)

    def engine(text: str) -> str:
        return Toolchain(Setup()).engine_for({"main.tex": text}, "main.tex").engine

    assert engine(r"\usepackage{amsmath}") == "pdflatex"
    assert engine(r"\usepackage{fontspec}") == "lualatex"
    assert engine(r"% \usepackage{fontspec}") == "pdflatex"
    assert engine("% !TEX program = xelatex\n\\usepackage{fontspec}") == "xelatex"


# --- first version ----------------------------------------------------------------

EXPLAINED = Illustration(
    "latency",
    Explanation(
        title="Latency & load",
        summary="Is it fast? [[p99]] at most.",
        reading="Lower is better.",
        data="One row per request.",
        transformations="None.",
        findings="- Yes.",
    ),
)


def test_a_report_explains_each_figure() -> None:
    style = (SHIPPED_DIR / "report/main.tex").read_text()

    source = draft.write(
        style,
        "report",
        [EXPLAINED, Illustration("other-figure")],
        title="A 100% report",
        author="Ada",
        language="fr",
        texts=["\\newenvironment{keypoints}"],
    )

    assert r"\title{A 100\% report}" in source
    assert r"\author{Ada}" in source
    assert r"\usepackage[french]{babel}" in source
    assert r"\begin{keypoints}{Résultats principaux}" in source
    assert r"\section{Latency \& load}" in source
    assert r"\caption{Is it fast? \figvalue{latency}{p99} at most.}" in source
    assert r"\subsection*{Données}" in source
    assert r"\includegraphics{figures/other-figure.pdf}" in source


def test_slides_hold_one_idea_each() -> None:
    style = (SHIPPED_DIR / "slides/main.tex").read_text()

    source = draft.write(style, "slides", [EXPLAINED], title="T", author="A", language="en")

    main, details = source.split(r"\appendix")
    assert main.count(r"\begin{frame}") == 3  # title, figure, findings
    assert "Latency \\& load (Data)" in details


def test_an_article_in_two_columns_uses_both_widths() -> None:
    style = (SHIPPED_DIR / "acm/main.tex").read_text()
    narrow = Illustration("narrow", None, single_column=True)

    source = draft.write(
        style, "article", [EXPLAINED, narrow], title="T", author="A", language="en"
    )

    assert r"\includegraphics{figures/narrow_column.pdf}" in source
    assert "\\begin{figure*}[t]\n  \\centering\n  \\includegraphics{figures/latency.pdf}" in source
    assert "%% T4" not in source


def test_a_style_without_a_title_receives_one() -> None:
    source = draft.write(MAIN.decode(), "report", [], title="T", author="A", language="en")

    french = draft.write(MAIN.decode(), "report", [], title="T", author="A", language="fr")
    assert french.startswith("\\documentclass{article}\n\\usepackage[french]{babel}\n")
    assert "babel" not in source
    assert "\\title{T}\n\\author{A}\n\\begin{document}\n\\maketitle" in source


# --- styles -----------------------------------------------------------------------


def test_every_style_of_the_application_is_complete() -> None:
    found = shipped()

    assert {style.kind for style in found.values()} == {"report", "slides", "article"}
    assert {p.name for p in SHIPPED_DIR.iterdir()} == set(found)
    for name in found:
        folder = SHIPPED_DIR / name
        assert (folder / "preview.png").stat().st_size < 60_000
        text = (folder / "main.tex").read_text()
        assert r"\input{figures/values}" in text
        assert "\u2014" not in text
        pictures = {p.name for p in folder.rglob("*") if p.suffix in PICTURES}
        assert pictures == {"preview.png"}  # no logo, in particular


def test_a_style_keeps_the_look_of_a_document_without_its_text() -> None:
    made = skeleton({"paper.tex": MAIN, "my.sty": b"%"}, "report")

    main = made.pop("main.tex").decode()
    assert made == {"my.sty": b"%"}
    assert "Hello" not in main
    assert main.index(r"\input{figures/values}") < main.index(r"\begin{document}")


def test_a_preamble_alone_makes_a_style() -> None:
    slides = skeleton({"preamble.tex": b"\\usetheme{Madrid}"}, "slides")["main.tex"].decode()
    report = skeleton({"lab.sty": b"%"}, "report")["main.tex"].decode()

    assert slides.startswith(r"\documentclass[11pt,aspectratio=169]{beamer}")
    assert r"\input{preamble}" in slides
    assert r"\usepackage{lab}" in report
    assert r"\usepackage{graphicx}" in report
    with pytest.raises(InvalidInputError, match="at least one"):
        skeleton({"logo.png": b""}, "report")


def test_the_styles_of_the_user_are_apart(tmp_path: Path) -> None:
    library = DocumentStyles(tmp_path)

    identifier = library.save(DocumentStyle(name="My  lab"), {"paper.tex": MAIN})

    assert identifier == "my-my-lab"
    assert next(iter(library.all())) == identifier
    assert library.get(identifier).name == "My lab"
    with pytest.raises(InvalidInputError, match="Another style"):
        library.save(DocumentStyle(name="my lab"), {"paper.tex": MAIN})
    library.change(identifier, {"notes": "Short."})
    assert library.get(identifier).notes == "Short."
    for call in (library.remove, lambda name: library.change(name, {})):
        with pytest.raises(NotFoundError):
            call("report")
    library.remove(identifier)
    assert library.own() == {}


@pytest.mark.parametrize(
    "name", ["../x.tex", "/etc/x.tex", ".t4/document.tex", "run.sh", "a/.b/x.tex", "", "x.tex/"]
)
def test_unsafe_file_names_are_refused(name: str) -> None:
    if name == "x.tex/":
        assert checked_name(name) == "x.tex"
        return
    with pytest.raises(InvalidInputError):
        checked_name(name)


def test_the_main_file_is_the_one_with_a_class() -> None:
    assert main_of({"b.tex": MAIN, "a/x.tex": MAIN, "c.tex": b"% \\documentclass{x}"}) == "b.tex"
    assert main_of({"b.tex": MAIN, "main.tex": MAIN}) == "main.tex"
    assert main_of({"c.tex": b"text"}) == ""
