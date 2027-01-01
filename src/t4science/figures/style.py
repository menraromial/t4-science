"""Style edits chosen in the interface. The kit applies them after the script."""

from __future__ import annotations

from typing import Annotated, Any, Final, Literal

from pydantic import BaseModel, ConfigDict, Field

from t4science.figures.templates import FontName, Fonts
from t4science.project import Mode

Color = Annotated[str, Field(pattern=r"^#[0-9a-f]{6}$")]
LineStyle = Literal["-", "--", ":", "-."]
Width = Annotated[float, Field(ge=0.1, le=10)]
Alpha = Annotated[float, Field(ge=0.05, le=1)]
ElementId = Annotated[str, Field(pattern=r"^[a-z][a-z0-9]*\.[a-z0-9_]+$", max_length=60)]
LegendId = Annotated[str, Field(pattern=r"^legend\d{1,2}$")]
Offset = Annotated[float, Field(ge=-1000, le=1000)]
Fraction = Annotated[float, Field(ge=-1, le=2)]

APPEARANCE: Final = ("color", "line", "marker", "colormap")


class _Part(BaseModel):
    model_config = ConfigDict(extra="forbid")


class FigurePart(_Part):
    height: float | None = Field(default=None, ge=0.8, le=12)
    text: float | None = Field(default=None, ge=0.5, le=2)
    lines: float | None = Field(default=None, ge=0.2, le=4)
    font: FontName | None = None  # "sans" and "serif" in the files of the first versions
    fonts: Fonts | None = None


class AxesPart(_Part):
    grid: Literal["none", "x", "y", "xy"] | None = None
    grid_line: LineStyle | None = None
    grid_color: Color | None = None
    grid_width: Width | None = None
    frame: Literal["open", "closed", "none"] | None = None
    ticks: Literal["out", "in", "none"] | None = None
    color: Color | None = None
    width: Width | None = None


class LegendPart(_Part):
    visible: bool | None = None
    frame: bool | None = None
    columns: int | None = Field(default=None, ge=1, le=12)
    position: tuple[Fraction, Fraction] | None = None


class Trace(_Part):
    """Appearance of a curve, a scatter, bars or a band."""

    color: Color | None = None
    width: Width | None = None
    line: LineStyle | None = None
    marker: Literal["none", "o", "s", "^", "v", "D", "P", "X", "*"] | None = None
    size: float | None = Field(default=None, ge=0.5, le=40)
    opacity: Alpha | None = None
    fill: Alpha | None = None
    colormap: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_]{2,30}$")


class TextPart(_Part):
    text: str | None = Field(default=None, min_length=1, max_length=300)
    size: float | None = Field(default=None, ge=3, le=40)
    bold: bool | None = None
    italic: bool | None = None
    font: FontName | None = None
    color: Color | None = None
    offset: tuple[Offset, Offset] | None = None


class Style(_Part):
    """Content of style.json. A missing setting leaves the figure as the script made it."""

    figure: FigurePart = FigurePart()
    axes: AxesPart = AxesPart()
    legends: dict[LegendId, LegendPart] = Field(default_factory=dict, max_length=20)
    series: dict[Color, Trace] = Field(default_factory=dict, max_length=200)
    elements: dict[ElementId, Trace] = Field(default_factory=dict, max_length=500)
    texts: dict[ElementId, TextPart] = Field(default_factory=dict, max_length=500)

    def as_json(self) -> dict[str, Any]:
        """Settings that are present, without the empty parts."""
        return {k: v for k, v in self.model_dump(mode="json", exclude_none=True).items() if v}

    def appearance(self) -> dict[str, Any]:
        """What an explanation describes: colours, lines and markers."""
        found = {}
        for part in (self.series, self.elements):
            for key, trace in part.items():
                if kept := trace.model_dump(include=set(APPEARANCE), exclude_none=True):
                    found[key] = kept
        return found

    def for_agent(self, mode: Mode) -> dict[str, Any]:
        """Edits passed on to the agent. Typed texts may quote data: hidden when protected."""
        if mode == "open":
            return self.as_json()
        masked = self.model_copy(
            update={
                "texts": {k: t.model_copy(update={"text": None}) for k, t in self.texts.items()}
            }
        )
        return masked.as_json()
