"""First version of a document, written from the figures and their explanations.

An agent, or the user, then makes a text of it. Nothing here needs an AI.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final, Literal

from t4science.figures.explanation import Explanation
from t4science.i18n import Language, translate
from t4science.latex import markup

Kind = Literal["report", "slides", "article"]
KINDS: Final[tuple[Kind, ...]] = ("report", "slides", "article")
FOLDER: Final = "figures"
START, END = r"\begin{document}", r"\end{document}"
TWO_COLUMNS: Final = re.compile(
    r"\\documentclass\[[^\]]*(?:sigconf|sigplan|twocolumn|conference)[^\]]*\]|\{usenix[^}]*\}"
)
# the style decides of the lists and the captions: babel would put long dashes before the items
ENGLISH: Final = r"\usepackage[english]{babel}"
FRENCH: Final = (
    "\\usepackage[french]{babel}\n\\frenchsetup{StandardLists=true,SmallCapsFigTabCaptions=false}"
)
LANGUAGES: Final = re.compile(r"\{(?:babel|polyglossia)\}")
CLASS_LINE: Final = re.compile(r"^[^%\n]*\\documentclass[^{]*\{[^}]*\}.*$", re.M)
LONG_SLIDE: Final = 600  # characters of a text that may need two slides
SUMMARY, METHOD, RESULTS = "%% T4 summary", "%% T4 method", "%% T4 results"
HEADINGS: Final = {
    "key": "Main results",
    "reading": "How to read it",
    "data": "Data",
    "transformations": "Method",
    "limits": "Limits",
    "details": "Details",
}


@dataclass(frozen=True)
class Illustration:
    """A figure of the project, for a document."""

    name: str
    explanation: Explanation | None = None
    single_column: bool = False  # its width in the project
    diagram: bool = False  # it shows how something works, and no data


def heading(figure: Illustration) -> str:
    """Title given by the agent, else the name of the figure."""
    title = figure.explanation.title.strip().rstrip(".") if figure.explanation else ""
    return title or figure.name.replace("-", " ").capitalize()


def _balanced(text: str, start: int) -> int:
    """Position after the brace that closes the one at `start`, or -1."""
    depth = 0
    for position in range(start, len(text)):
        if text[position] in "{}" and text[position - 1] != "\\":
            depth += 1 if text[position] == "{" else -1
            if depth == 0:
                return position + 1
    return -1


def with_command(source: str, command: str, content: str) -> str:
    """Give the first `\\command{...}` another content. The short form, if any, is removed.

    A style that has none receives it at the end of its preamble.
    """
    found = re.search(rf"^([^%\n]*?)\\{command}\s*(?:\[[^\]]*\])?\s*(?=\{{)", source, re.M)
    if found is None:
        return source.replace(START, f"\\{command}{{{content}}}\n{START}", 1)
    end = _balanced(source, found.end())
    if end < 0:
        return source
    return f"{source[: found.end(1)]}\\{command}{{{content}}}{source[end:]}"


def write(
    skeleton: str,
    kind: Kind,
    figures: Sequence[Illustration],
    *,
    title: str,
    author: str,
    language: Language,
    texts: Sequence[str] = (),
) -> str:
    """Source of a new document, `skeleton` being the one of its style and `texts` all its files."""
    source = with_command(skeleton, "title", markup.escape(title))
    source = with_command(source, "author", markup.escape(author))
    if language == "fr":
        source = source.replace(ENGLISH, FRENCH)
        if not any(LANGUAGES.search(text) for text in (source, *texts)):
            source = CLASS_LINE.sub(lambda m: f"{m.group(0)}\n{FRENCH}", source, count=1)
    writer = _Writer(language, two_columns=TWO_COLUMNS.search(source) is not None)
    if any(mark in source for mark in (SUMMARY, METHOD, RESULTS)):
        return writer.article(source, figures)
    before, _, rest = source.partition(START)
    after = rest.partition(END)[2]
    if kind == "slides":
        body = writer.slides(figures)
    else:
        boxed = any("{keypoints}" in text for text in texts)
        body = writer.report(figures, has_keypoints=boxed)
    return f"{before}{START}\n{body}\n\n{END}{after or '\n'}"


def figure(source: str, kind: Kind, illustration: Illustration, language: Language) -> str:
    """Passage that shows one more figure in this document."""
    writer = _Writer(language, two_columns=TWO_COLUMNS.search(source) is not None)
    return writer.figure_slide(illustration) if kind == "slides" else writer.include(illustration)


class _Writer:
    def __init__(self, language: Language, *, two_columns: bool) -> None:
        self._language = language
        self._two_columns = two_columns

    def _say(self, key: str) -> str:
        return translate(HEADINGS[key], self._language)

    def include(self, figure: Illustration) -> str:
        """Figure with its caption."""
        wide = self._two_columns and not figure.single_column
        environment = "figure*" if wide else "figure"
        caption = ""
        if figure.explanation is not None:
            caption = markup.inline(" ".join(figure.explanation.summary.split()), figure.name)
        file = f"{figure.name}_column" if self._two_columns and not wide else figure.name
        place = "[t]" if self._two_columns else "[htbp]"
        return (
            f"\\begin{{{environment}}}{place}\n  \\centering\n"
            f"  \\includegraphics{{{FOLDER}/{file}.pdf}}\n"
            f"  \\caption{{{caption}}}\n  \\label{{fig:{figure.name}}}\n\\end{{{environment}}}"
        )

    def _part(self, figure: Illustration, section: str) -> str:
        if figure.explanation is None:
            return ""
        return markup.paragraphs(getattr(figure.explanation, section), figure.name)

    def report(self, figures: Sequence[Illustration], *, has_keypoints: bool) -> str:
        parts = [r"\maketitle"]
        explained = [f for f in figures if f.explanation is not None and not f.diagram]
        if explained:
            items = "\n".join(
                f"  \\item {markup.inline(' '.join(f.explanation.summary.split()), f.name)}"
                for f in explained
                if f.explanation is not None
            )
            points = f"\\begin{{itemize}}\n{items}\n\\end{{itemize}}"
            if has_keypoints:
                parts.append(
                    f"\\begin{{keypoints}}{{{self._say('key')}}}\n{points}\n\\end{{keypoints}}"
                )
            else:
                parts.append(f"\\section*{{{self._say('key')}}}\n{points}")
        for figure in figures:
            parts.append(f"\\section{{{markup.escape(heading(figure))}}}\n\n{self.include(figure)}")
            parts.append(self._part(figure, "reading" if figure.diagram else "findings"))
            for section in ("reading", "data", "transformations", "limits"):
                text = self._part(figure, section)
                if text and not (figure.diagram and section == "reading"):
                    parts.append(f"\\subsection*{{{self._say(section)}}}\n{text}")
        return "\n\n".join(filter(None, parts))

    @staticmethod
    def figure_slide(figure: Illustration) -> str:
        image = (
            "\\includegraphics[width=\\linewidth,height=0.66\\textheight,keepaspectratio]"
            f"{{{FOLDER}/{figure.name}.pdf}}"
        )
        summary = ""
        if figure.explanation is not None:
            words = markup.inline(" ".join(figure.explanation.summary.split()), figure.name)
            summary = f"\n\n  \\smallskip\n  {{\\footnotesize {words}\\par}}"
        title = markup.escape(heading(figure))
        return f"\\begin{{frame}}{{{title}}}\n  \\centering\n  {image}{summary}\n\\end{{frame}}"

    def slides(self, figures: Sequence[Illustration]) -> str:
        parts = ["\\begin{frame}[plain]\n  \\titlepage\n\\end{frame}"]
        details = []
        for figure in figures:
            parts.append(self.figure_slide(figure))
            if figure.explanation is None:
                continue
            title = markup.escape(heading(figure))
            if findings := self._part(figure, "findings"):
                parts.append(self._text_slide(title, findings, "small"))
            details += [
                self._text_slide(f"{title} ({self._say(s)})", self._part(figure, s), "footnotesize")
                for s in ("reading", "data", "transformations", "limits")
                if self._part(figure, s)
            ]
        if details:
            parts += ["\\appendix", *details]
        return "\n\n".join(parts)

    @staticmethod
    def _text_slide(title: str, text: str, size: str) -> str:
        options = "t,allowframebreaks" if len(text) > LONG_SLIDE else "t"
        return f"\\begin{{frame}}[{options}]{{{title}}}\n\\{size}\n{text}\n\\end{{frame}}"

    def article(self, source: str, figures: Sequence[Illustration]) -> str:
        explained = [f for f in figures if f.explanation is not None]
        summary = " ".join(
            markup.inline(" ".join(f.explanation.summary.split()), f.name)
            for f in explained
            if f.explanation is not None
        )
        method = []
        for f in figures:
            shown = [self.include(f), self._part(f, "reading")] if f.diagram else []
            shown += [self._part(f, "data"), self._part(f, "transformations")]
            if text := "\n\n".join(filter(None, shown)):
                method.append(f"\\subsection{{{markup.escape(heading(f))}}}\n\n{text}")
        results = [
            f"\\subsection{{{markup.escape(heading(f))}}}\n\n"
            f"{self.include(f)}\n\n{self._part(f, 'findings')}".rstrip()
            for f in figures
            if not f.diagram
        ]
        for mark, text in (
            (SUMMARY, summary),
            (METHOD, "\n\n".join(method)),
            (RESULTS, "\n\n".join(results)),
        ):
            source = source.replace(f"{mark}\n", f"{text}\n" if text else "")
        return source
