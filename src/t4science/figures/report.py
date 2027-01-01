"""Rapport d'une exécution : ce que voit l'utilisateur et ce que reçoit l'agent."""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Final

from pydantic import BaseModel, ConfigDict, Field

from t4science.figures.explanation import Result, describe_results
from t4science.project import Mode

MESSAGES: Final = {
    "hauteur": "la figure dépasse la hauteur maximale du gabarit",
    "largeur": "la figure dépasse la largeur du gabarit",
    "texte_petit": "texte plus petit que le minimum du gabarit",
    "texte_grand": "texte plus grand que le maximum du gabarit",
    "chevauchement": "deux textes se chevauchent",
    "point_sur_texte": "des points couvrent un texte",
}
ROLES: Final = re.compile(
    r"(titre|annotation|légende|texte de figure|(nom d'axe|multiplicateur|graduation) [xy])"
)
MAX_REPORTED: Final = 25
OUTPUT_TAIL: Final = 4000


class Defect(BaseModel):
    """Défaut relevé par le kit. `detail` cite des textes de la figure."""

    model_config = ConfigDict(extra="ignore")

    code: str
    panneau: int = 0
    roles: list[str] = Field(default_factory=list)
    detail: str = ""


class Report(BaseModel):
    """Contenu de out/rapport.json."""

    model_config = ConfigDict(extra="ignore")

    largeur_mm: float = 0
    hauteur_mm: float = 0
    defauts: list[Defect] = Field(default_factory=list)


@dataclass(frozen=True)
class RunResult:
    """Résultat complet d'une exécution, destiné à l'utilisateur."""

    ok: bool
    report: Report | None = None
    output: str = ""
    data: list[str] = field(default_factory=list)
    results: list[Result] = field(default_factory=list)
    script: str = ""


def describe_defect(defect: Defect, *, with_detail: bool) -> str:
    """Phrase lisible pour un défaut ; seuls les codes et rôles connus sont repris."""
    text = MESSAGES.get(defect.code, "défaut inconnu")
    roles = [r for r in defect.roles if ROLES.fullmatch(r)]
    if roles:
        text += f" ({' / '.join(roles)})"
    if defect.panneau:
        text += f", panneau {defect.panneau}"
    if with_detail and defect.detail:
        text += f" : {defect.detail}"
    return text


def list_defects(defects: list[Defect], *, with_detail: bool) -> list[str]:
    """Défauts en clair, les répétitions regroupées."""
    counts = Counter(describe_defect(d, with_detail=with_detail) for d in defects)
    return [f"{text} ({n} fois)" if n > 1 else text for text, n in counts.items()]


def summarize_error(output: str) -> str:
    """Type d'exception et lignes du script, sans le message, qui peut citer des données."""
    lines = re.findall(r'File "[^"]*/figure\.py", line (\d+)', output)
    kinds = re.findall(
        r"^(?:\w+\.)*([A-Z]\w{2,40}(?:Error|Exception|Warning|Interrupt))\b",
        output,
        flags=re.MULTILINE,
    )
    kind = kinds[-1] if kinds else "erreur"
    where = f" à la ligne {lines[-1]} de figure.py" if lines else ""
    return f"{kind}{where}"


def for_agent(result: RunResult, mode: Mode) -> dict[str, Any]:
    """Version transmise à l'agent, expurgée en mode protégé."""
    is_open = mode == "ouvert"
    if not result.ok:
        if is_open:
            return {"reussi": False, "sortie": result.output[-OUTPUT_TAIL:]}
        return {
            "reussi": False,
            "erreur": summarize_error(result.output),
            "remarque": "Message masqué (projet protégé). L'utilisateur le voit à l'écran.",
        }
    report = result.report or Report()
    answer: dict[str, Any] = {
        "reussi": True,
        "largeur_mm": report.largeur_mm,
        "hauteur_mm": report.hauteur_mm,
        "defauts": list_defects(report.defauts, with_detail=is_open)[:MAX_REPORTED],
        "nombre_de_defauts": len(report.defauts),
        "resultats": describe_results(result.results, result.script, mode),
    }
    if is_open:
        answer["sortie"] = result.output[-OUTPUT_TAIL:]
    return answer
