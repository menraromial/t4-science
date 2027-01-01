"""Report of a run: what the user sees and what the agent receives."""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Final

from pydantic import BaseModel, ConfigDict, Field

from t4science.figures.explanation import Result, describe_results
from t4science.i18n import Language, translate
from t4science.latex.log import Problem
from t4science.project import Mode

MESSAGES: Final = {
    "height": "the figure exceeds the maximum height of its style",
    "width": "the figure exceeds the width of its style",
    "text_small": "text smaller than the minimum of its style",
    "text_large": "text larger than the maximum of its style",
    "overlap": "two texts overlap",
    "font": "a font is not on this machine, another one replaces it",
    "point_on_text": "points cover a text",
    "reduced": "the diagram was wider or higher than its style and has been reduced",
    "line_on_text": "a line goes through a text",
    "covered": "a shape hides a text",
    "glyph": "the font has no such character, it is missing in the figure",
}
ROLES: Final = {
    "title",
    "annotation",
    "legend",
    "figure text",
    *(f"{axis} {part}" for axis in "xy" for part in ("label", "multiplier", "tick")),
}
MAX_REPORTED: Final = 25
OUTPUT_TAIL: Final = 4000


class Defect(BaseModel):
    """Defect found by the kit. `detail` quotes texts of the figure."""

    model_config = ConfigDict(extra="ignore")

    code: str
    panel: int = 0
    roles: list[str] = Field(default_factory=list)
    detail: str = ""


class Report(BaseModel):
    """Content of out/report.json."""

    model_config = ConfigDict(extra="ignore")

    width_mm: float = 0
    height_mm: float = 0
    drawn_with: str = ""  # mark of the figure style
    defects: list[Defect] = Field(default_factory=list)


@dataclass(frozen=True)
class RunResult:
    """Complete result of a run, meant for the user."""

    ok: bool
    report: Report | None = None
    output: str = ""
    data: list[str] = field(default_factory=list)
    results: list[Result] = field(default_factory=list)
    script: str = ""
    problems: list[Problem] = field(default_factory=list)  # of the source of a diagram

    def told(self, language: Language) -> str:
        """Why it failed. The messages of Python are those of the script."""
        if not self.problems:
            return self.output
        return "\n".join(
            translate("Line {line}: {text}", language, line=p.line, text=p.told(language))
            if p.line
            else p.told(language)
            for p in self.problems
        )


def describe_defect(defect: Defect, *, with_detail: bool, language: Language = "en") -> str:
    """Readable sentence for a defect. Only known codes and roles are used."""
    text = translate(MESSAGES.get(defect.code, "unknown defect"), language)
    roles = [translate(r, language) for r in defect.roles if r in ROLES]
    if roles:
        text += f" ({' / '.join(roles)})"
    if defect.panel:
        text += translate(", panel {number}", language, number=defect.panel)
    if with_detail and defect.detail:
        text += f"{'\u00a0' if language == 'fr' else ''}: {defect.detail}"
    return text


def list_defects(
    defects: list[Defect], *, with_detail: bool, language: Language = "en"
) -> list[str]:
    """Defects in plain words, with repetitions grouped."""
    counts = Counter(
        describe_defect(d, with_detail=with_detail, language=language) for d in defects
    )
    return [
        f"{text} ({translate('{count} times', language, count=n)})" if n > 1 else text
        for text, n in counts.items()
    ]


def summarize_error(output: str) -> str:
    """Exception type and script line, without the message, which may quote data."""
    lines = re.findall(r'File "[^"]*/figure\.py", line (\d+)', output)
    kinds = re.findall(
        r"^(?:\w+\.)*([A-Z]\w{2,40}(?:Error|Exception|Warning|Interrupt))\b",
        output,
        flags=re.MULTILINE,
    )
    kind = kinds[-1] if kinds else "error"
    where = f" at line {lines[-1]} of figure.py" if lines else ""
    return f"{kind}{where}"


def for_agent(result: RunResult, mode: Mode) -> dict[str, Any]:
    """Version passed on to the agent, stripped in protected mode."""
    is_open = mode == "open"
    if result.problems:
        return {"ok": False, "errors": result.told("en").split("\n")[:MAX_REPORTED]}
    if not result.ok:
        if is_open:
            return {"ok": False, "output": result.output[-OUTPUT_TAIL:]}
        return {
            "ok": False,
            "error": summarize_error(result.output),
            "note": "Message hidden (protected project). The user sees it on screen.",
        }
    report = result.report or Report()
    answer: dict[str, Any] = {
        "ok": True,
        "width_mm": report.width_mm,
        "height_mm": report.height_mm,
        "defects": list_defects(report.defects, with_detail=is_open)[:MAX_REPORTED],
        "defect_count": len(report.defects),
        "results": describe_results(result.results, result.script, mode),
    }
    if is_open:
        answer["output"] = result.output[-OUTPUT_TAIL:]
    return answer
