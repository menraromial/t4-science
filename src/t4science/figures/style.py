"""Retouches de style choisies dans l'interface. Le kit les applique après le script."""

from __future__ import annotations

from typing import Annotated, Any, Final, Literal

from pydantic import BaseModel, ConfigDict, Field

from t4science.project import Mode

Color = Annotated[str, Field(pattern=r"^#[0-9a-f]{6}$")]
LineStyle = Literal["-", "--", ":", "-."]
Width = Annotated[float, Field(ge=0.1, le=10)]
Alpha = Annotated[float, Field(ge=0.05, le=1)]
ElementId = Annotated[str, Field(pattern=r"^[a-z][a-z0-9]*\.[a-z0-9_]+$", max_length=60)]
LegendId = Annotated[str, Field(pattern=r"^legende\d{1,2}$")]
Offset = Annotated[float, Field(ge=-1000, le=1000)]
Fraction = Annotated[float, Field(ge=-1, le=2)]

APPEARANCE: Final = ("couleur", "trait", "marqueur", "palette")


class _Part(BaseModel):
    model_config = ConfigDict(extra="forbid")


class FigurePart(_Part):
    hauteur: float | None = Field(default=None, ge=0.8, le=12)
    texte: float | None = Field(default=None, ge=0.5, le=2)
    traits: float | None = Field(default=None, ge=0.2, le=4)
    police: Literal["sans", "serif"] | None = None


class AxesPart(_Part):
    grille: Literal["aucune", "x", "y", "xy"] | None = None
    grille_trait: LineStyle | None = None
    grille_couleur: Color | None = None
    grille_epaisseur: Width | None = None
    cadre: Literal["ouvert", "ferme", "sans"] | None = None
    graduations: Literal["dehors", "dedans", "aucune"] | None = None
    couleur: Color | None = None
    epaisseur: Width | None = None


class LegendPart(_Part):
    visible: bool | None = None
    cadre: bool | None = None
    colonnes: int | None = Field(default=None, ge=1, le=12)
    position: tuple[Fraction, Fraction] | None = None


class Trace(_Part):
    """Aspect d'une courbe, d'un nuage de points, de barres ou d'une bande."""

    couleur: Color | None = None
    epaisseur: Width | None = None
    trait: LineStyle | None = None
    marqueur: Literal["aucun", "o", "s", "^", "v", "D", "P", "X", "*"] | None = None
    taille: float | None = Field(default=None, ge=0.5, le=40)
    opacite: Alpha | None = None
    remplissage: Alpha | None = None
    palette: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_]{2,30}$")


class TextPart(_Part):
    texte: str | None = Field(default=None, min_length=1, max_length=300)
    taille: float | None = Field(default=None, ge=3, le=40)
    gras: bool | None = None
    italique: bool | None = None
    couleur: Color | None = None
    decalage: tuple[Offset, Offset] | None = None


class Style(_Part):
    """Contenu de style.json. Un réglage absent laisse la figure comme le script l'a faite."""

    figure: FigurePart = FigurePart()
    axes: AxesPart = AxesPart()
    legendes: dict[LegendId, LegendPart] = Field(default_factory=dict, max_length=20)
    series: dict[Color, Trace] = Field(default_factory=dict, max_length=200)
    elements: dict[ElementId, Trace] = Field(default_factory=dict, max_length=500)
    textes: dict[ElementId, TextPart] = Field(default_factory=dict, max_length=500)

    def as_json(self) -> dict[str, Any]:
        """Réglages présents seulement, sans les parties vides."""
        return {k: v for k, v in self.model_dump(mode="json", exclude_none=True).items() if v}

    def appearance(self) -> dict[str, Any]:
        """Ce qu'une explication décrit : couleurs, traits et marqueurs."""
        found = {}
        for part in (self.series, self.elements):
            for key, trace in part.items():
                if kept := trace.model_dump(include=set(APPEARANCE), exclude_none=True):
                    found[key] = kept
        return found

    def for_agent(self, mode: Mode) -> dict[str, Any]:
        """Retouches transmises à l'agent ; un texte saisi peut citer des données."""
        if mode == "ouvert":
            return self.as_json()
        masked = self.model_copy(
            update={
                "textes": {k: t.model_copy(update={"texte": None}) for k, t in self.textes.items()}
            }
        )
        return masked.as_json()
