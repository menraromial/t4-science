"""Changes made on the image of a figure: `changes` writes them in its script, the kit draws."""

from __future__ import annotations

from typing import Annotated, Any, Final, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from t4science.figures.templates import FontName, Fonts

Color = Annotated[str, Field(pattern=r"^#[0-9a-f]{6}$")]
LineStyle = Literal["-", "--", ":", "-."]
Width = Annotated[float, Field(ge=0.1, le=10)]
Alpha = Annotated[float, Field(ge=0.05, le=1)]
ElementId = Annotated[str, Field(pattern=r"^[a-z][a-z0-9]*\.[a-z0-9_]+$", max_length=60)]
LegendId = Annotated[str, Field(pattern=r"^legend\d{1,2}$")]
PanelId = Annotated[str, Field(pattern=r"^p\d{1,2}$")]
AxisId = Annotated[str, Field(pattern=r"^p\d{1,2}\.[xy]$")]
Number = Annotated[float, Field(allow_inf_nan=False)]
Place = tuple[Number, Number]
Size = Annotated[float, Field(ge=3, le=40)]
Offset = Annotated[float, Field(ge=-1000, le=1000)]
Fraction = Annotated[float, Field(ge=-1, le=2)]

APPEARANCE: Final = ("color", "line", "marker", "colormap")


class _Part(BaseModel):
    model_config = ConfigDict(extra="forbid")


class FigurePart(_Part):
    width: float | None = Field(default=None, ge=0.8, le=40)  # else the one of the style
    height: float | None = Field(default=None, ge=0.5, le=40)
    text: float | None = Field(default=None, ge=0.5, le=2)
    lines: float | None = Field(default=None, ge=0.2, le=4)
    font: FontName | None = None  # "sans" and "serif" in the files of the first versions
    fonts: Fonts | None = None
    background: Color | None = None


class AxesPart(_Part):
    grid: Literal["none", "x", "y", "xy"] | None = None
    grid_line: LineStyle | None = None
    grid_color: Color | None = None
    grid_width: Width | None = None
    frame: Literal["open", "closed", "none"] | None = None
    ticks: Literal["out", "in", "none"] | None = None
    color: Color | None = None
    width: Width | None = None
    background: Color | None = None


class PanelPart(AxesPart):
    """Axes of one panel, and its share of the figure compared with what the script gives."""

    wide: float | None = Field(default=None, ge=0.2, le=5)
    high: float | None = Field(default=None, ge=0.2, le=5)


class ScalePart(_Part):
    """One axis of a panel."""

    min: Number | None = None
    max: Number | None = None
    scale: Literal["linear", "log", "symlog"] | None = None
    reversed: bool | None = None
    step: float | None = Field(default=None, gt=0, allow_inf_nan=False)
    numbers: bool | None = None  # shown along the axis
    rotation: float | None = Field(default=None, ge=-90, le=90)
    size: Size | None = None
    names: dict[str, Annotated[str, Field(max_length=300)]] | None = Field(
        default=None, max_length=100
    )  # other words for some of its labels


class LegendPart(_Part):
    visible: bool | None = None
    size: Size | None = None
    frame: bool | None = None
    columns: int | None = Field(default=None, ge=1, le=12)
    position: tuple[Fraction, Fraction] | None = None


class Trace(_Part):
    """Appearance of a curve, a scatter, bars or a band. The values never change."""

    visible: bool | None = None
    color: Color | None = None
    width: Width | None = None
    line: LineStyle | None = None
    marker: Literal["none", "o", "s", "^", "v", "D", "P", "X", "*"] | None = None
    size: float | None = Field(default=None, ge=0.5, le=40)
    opacity: Alpha | None = None
    fill: Alpha | None = None
    colormap: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_]{2,30}$")
    path: Literal["straight", "smooth", "steps"] | None = None  # between the points of a curve
    area: Alpha | None = None  # opacity of the surface under a curve
    every: int | None = Field(default=None, ge=1, le=1000)  # one marker out of several
    hollow: bool | None = None
    edge: Color | None = None
    edge_width: float | None = Field(default=None, ge=0, le=10)
    hatch: Literal["none", "/", "\\", "x", "-", "|", ".", "o", "+", "*"] | None = None
    thick: float | None = Field(default=None, ge=0.1, le=3)  # bars, compared with the script
    order: float | None = Field(default=None, ge=-1000, le=1000)


class TextPart(_Part):
    visible: bool | None = None
    text: str | None = Field(default=None, min_length=1, max_length=300)
    size: Size | None = None
    bold: bool | None = None
    italic: bool | None = None
    font: FontName | None = None
    color: Color | None = None
    rotation: float | None = Field(default=None, ge=-360, le=360)
    offset: tuple[Offset, Offset] | None = None


# what each form needs, besides its look
PLACED: Final[dict[str, tuple[str, ...]]] = {
    "text": ("at", "text"),
    "object": ("at", "name"),
    **dict.fromkeys(("arrow", "line", "bracket"), ("start", "end")),
    **dict.fromkeys(("box", "ellipse", "triangle", "diamond", "hexagon", "star"), ("start", "end")),
    "band": (),
    "rule": (),
    "pen": ("points",),
}


class Mark(_Part):
    """Annotation added to the figure.

    A place is in the units of the axes of its panel, from 0 to 1 in the panel, or, without a
    panel, from 0 to 1 in the area of all the panels.
    """

    kind: Literal[
        "text", "object", "arrow", "line", "bracket", "box", "ellipse", "triangle", "diamond",
        "hexagon", "star", "band", "rule", "pen",
    ]  # fmt: skip
    panel: int = Field(default=1, ge=0, le=99)
    units: Literal["data", "panel"] | None = None
    at: Place | None = None
    start: Place | None = None
    end: Place | None = None
    to: Place | None = None  # what a text points at
    points: list[Place] | None = Field(default=None, min_length=2, max_length=400)
    x: Number | Place | None = None
    y: Number | Place | None = None
    text: str | None = Field(default=None, min_length=1, max_length=300)
    name: str | None = Field(default=None, pattern=r"^[a-z0-9 -]{1,40}$")
    color: Color | None = None
    fill: Color | Literal["none"] | None = None
    width: Width | None = None
    line: LineStyle | None = None
    opacity: Alpha | None = None
    head: Literal["end", "both", "none"] | None = None
    bend: float | None = Field(default=None, ge=-2, le=2)
    round: float | None = Field(default=None, ge=0, le=60)
    size: float | None = Field(default=None, ge=3, le=400)
    bold: bool | None = None
    italic: bool | None = None
    font: FontName | None = None
    rotation: float | None = Field(default=None, ge=-360, le=360)
    order: Literal["front", "back"] | None = None

    @model_validator(mode="after")
    def _complete(self) -> Self:
        missing = [k for k in PLACED[self.kind] if getattr(self, k) is None]
        if missing:
            raise ValueError(f"{self.kind} needs {', '.join(missing)}")
        if self.kind in ("band", "rule"):
            wanted = tuple if self.kind == "band" else (int, float)
            if sum(isinstance(v, wanted) for v in (self.x, self.y)) != 1:
                raise ValueError(f"{self.kind} needs either x or y")
        return self


class Style(_Part):
    """Every change of a figure. A missing setting leaves it as the script made it."""

    figure: FigurePart = FigurePart()
    axes: AxesPart = AxesPart()
    panels: dict[PanelId, PanelPart] = Field(default_factory=dict, max_length=100)
    scales: dict[AxisId, ScalePart] = Field(default_factory=dict, max_length=200)
    legends: dict[LegendId, LegendPart] = Field(default_factory=dict, max_length=20)
    series: dict[Color, Trace] = Field(default_factory=dict, max_length=200)
    elements: dict[ElementId, Trace] = Field(default_factory=dict, max_length=500)
    texts: dict[ElementId, TextPart] = Field(default_factory=dict, max_length=500)
    marks: list[Mark] = Field(default_factory=list, max_length=300)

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
