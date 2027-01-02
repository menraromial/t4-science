"""Figure styles: the width, text and look a figure is drawn with.

Those shipped with the kit follow the rules of a publication, or are general. Users add their own.
In the files they keep their first name, "template", as opposed to the changes of a script.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from functools import cache
from pathlib import Path
from typing import Annotated, Any, Final, Literal, Self

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    TypeAdapter,
    ValidationError,
    model_validator,
)

KIT_DIR = Path(__file__).resolve().parent / "kit"
TEMPLATES_FILE: Final = "templates.json"
KIT_FILES = (
    "t4fig.py",
    "t4style.py",
    "t4marks.py",
    "t4objects.json",
    "t4worker.py",
    "paperfig.py",
    "t4diagram.sty",
    "t4objects.tex",
    "figpapier.py",
)
GENERAL: Final = "auto"  # style of a figure for which nothing was chosen: the agent decides
OWN_PREFIX: Final = "my-"  # a later version can ship a style without taking the name of a user's

Color = Annotated[
    str,
    BeforeValidator(lambda v: v.strip().lower() if isinstance(v, str) else v),
    Field(pattern=r"^#[0-9a-f]{6}$"),
]
Inches = Annotated[float, Field(ge=0.8, le=40)]
Points = Annotated[float, Field(ge=3, le=60)]
FontName = Annotated[str, Field(min_length=1, max_length=80, pattern=r"^[\w .&+'()-]+$")]
# address of a web page, or name of a file that the user gave
Source = Annotated[str, Field(max_length=500, pattern=r"^(https?://\S+|[^/\\\r\n]+)$")]
LineWidth = Annotated[float, Field(ge=0.1, le=10)]


class _Part(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Widths(_Part):
    """Width of a figure in one column, when there are several, and in full width."""

    column: Inches | None = None
    full: Inches


class Fonts(_Part):
    """Fonts of some texts only. The others have that of the figure."""

    title: FontName | None = None
    labels: FontName | None = Field(default=None, description="names of the axes")
    ticks: FontName | None = Field(default=None, description="numbers along the axes")
    legend: FontName | None = None
    annotations: FontName | None = None


class Look(_Part):
    """What the style changes in the drawing. A missing setting keeps that of the kit."""

    font: FontName | None = None
    fonts: Fonts | None = None
    colors: list[Color] | None = Field(default=None, min_length=1, max_length=24)
    ink: Color | None = Field(default=None, description="texts and axes")
    background: Color | None = Field(default=None, description="inside the axes")
    line_width: LineWidth | None = None
    marker_size: float | None = Field(default=None, ge=0.5, le=40)
    axis_width: LineWidth | None = None
    frame: Literal["open", "closed", "none"] | None = None
    ticks: Literal["out", "in", "none"] | None = None
    grid: Literal["none", "x", "y", "xy"] | None = None
    grid_line: Literal["-", "--", ":", "-."] | None = None
    grid_color: Color | None = None
    legend_frame: bool | None = None

    def every_font(self) -> set[str]:
        """Fonts that this look needs."""
        chosen = {self.font, *(self.fonts.model_dump().values() if self.fonts else ())}
        return {font for font in chosen if font}


class Template(_Part):
    """A figure style. `notes` is what the user wants, in their words, for the agent to follow."""

    name: str = Field(min_length=1, max_length=80)
    kind: Literal["publication", "general", "own"] = "own"
    widths_in: Widths
    max_height_in: Inches | None = None
    text_pt: tuple[Points, Points] | None = None  # no limit when missing
    size: Points = 8
    style: Literal["paper", "nature"] = "paper"
    look: Look = Look()
    notes: str = Field(default="", max_length=4000)
    source: str = Field(default="", max_length=500)
    sources: list[Source] = Field(default_factory=list, max_length=10)  # of a user's style
    read_on: str = Field(default="", max_length=10)

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        if self.text_pt is not None and self.text_pt[0] > self.text_pt[1]:
            raise ValueError("the smallest text is larger than the largest")
        return self

    def as_json(self) -> dict[str, Any]:
        return self.model_dump(mode="json", exclude_none=True)

    def drawing(self) -> str:
        """Mark that changes with what is drawn. The kit computes the same one."""
        return drawing_mark(self.as_json())


_Templates = TypeAdapter(dict[str, Template])


def drawing_mark(template: Mapping[str, Any]) -> str:
    """Mark of the settings that change a drawing, without the name or the notes."""
    told = {"name", "kind", "notes", "source", "sources", "read_on"}
    drawn = {k: v for k, v in template.items() if k not in told}
    return hashlib.sha256(json.dumps(drawn, sort_keys=True).encode()).hexdigest()[:12]


@cache
def shipped() -> dict[str, Template]:
    """Styles of the kit, by identifier."""
    return _Templates.validate_json((KIT_DIR / TEMPLATES_FILE).read_bytes())


def read_templates(file: Path) -> dict[str, Template]:
    """Styles of a file, without those that are not valid."""
    try:
        found = json.loads(file.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}
    valid = {}
    for identifier, raw in found.items() if isinstance(found, dict) else ():
        try:
            valid[str(identifier)] = Template.model_validate(raw)
        except ValidationError:
            continue
    return valid


def dump_templates(templates: Mapping[str, Template]) -> str:
    content = {identifier: t.as_json() for identifier, t in templates.items()}
    return json.dumps(content, ensure_ascii=False, indent=1)
