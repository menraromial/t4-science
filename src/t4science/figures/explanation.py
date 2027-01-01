"""Explication affichée sous une figure, et résultats numériques qu'elle cite.

Le script enregistre ses résultats avec `t4.resultat`. Le texte les cite par des marqueurs comme
`[[mediane#1]]`, remplacés à l'affichage par les valeurs calculées : aucun nombre n'est recopié à
la main, et les noms de groupes lus dans les données ne passent pas par l'agent.
"""

from __future__ import annotations

import ast
import hashlib
import json
import math
import re
from collections.abc import Callable
from decimal import Decimal
from pathlib import Path
from typing import Any, Final

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError

from t4science.errors import InvalidInputError
from t4science.project import Mode, write_atomic

TITLES: Final = {
    "en_bref": "En bref",
    "lecture": "Comment lire la figure",
    "donnees": "Données",
    "transformations": "Transformations",
    "constats": "Ce que montre la figure",
    "limites": "Limites",
}
FOLDER: Final = "explications"
MAX_RESULTS: Final = 40
GROUP: Final = "groupe"
MARKER: Final = re.compile(r"\[\[([a-z][a-z0-9_]*)(?:#(\d+))?\]\]")
MATH: Final = re.compile(
    r"(?<!\\)\$\$.+?(?<!\\)\$\$|(?<!\\)\$[^$\n]+?(?<!\\)\$|\\\(.+?\\\)|\\\[.+?\\\]", re.DOTALL
)
SUPERSCRIPTS: Final = str.maketrans("-0123456789", "⁻⁰¹²³⁴⁵⁶⁷⁸⁹")
NBSP: Final = "\u00a0"
THIN: Final = "\u202f"


class Result(BaseModel):
    """Nombre calculé par le script."""

    model_config = ConfigDict(extra="ignore")

    cle: str = Field(pattern=r"^[a-z][a-z0-9_]{0,39}$")
    valeur: float = Field(allow_inf_nan=False)
    unite: str = Field(default="", max_length=30)
    groupe: str = Field(default="", max_length=120)


class Explanation(BaseModel):
    """Texte de l'explication, en Markdown avec formules LaTeX."""

    model_config = ConfigDict(extra="ignore")

    en_bref: str = Field(min_length=1, max_length=2000)
    lecture: str = Field(min_length=1, max_length=8000)
    donnees: str = Field(min_length=1, max_length=8000)
    transformations: str = Field(min_length=1, max_length=8000)
    constats: str = Field(min_length=1, max_length=8000)
    limites: str = Field(default="", max_length=8000)


class Saved(BaseModel):
    """Explication enregistrée, avec les résultats du moment pour rester lisible plus tard."""

    explication: Explanation
    resultats: list[Result]
    apparence: dict[str, Any] = Field(default_factory=dict)


_RESULTS: Final = TypeAdapter(list[Result])


def parse_results(raw: Any) -> list[Result]:
    """Résultats écrits par le script ; une liste mal formée est ignorée."""
    try:
        return _RESULTS.validate_python(raw)[:MAX_RESULTS]
    except ValidationError:
        return []


# --- marqueurs ----------------------------------------------------------------


def _groups(results: list[Result]) -> list[str]:
    return list(dict.fromkeys(r.groupe for r in results if r.groupe))


def _find(results: list[Result], key: str, number: str | None) -> Result | str | None:
    """Résultat ou nom de groupe désigné par un marqueur."""
    groups = _groups(results)
    wanted = ""
    if number is not None:
        if not 1 <= int(number) <= len(groups):
            return None
        wanted = groups[int(number) - 1]
        if key == GROUP:
            return wanted
    return next((r for r in results if r.cle == key and r.groupe == wanted), None)


def describe_results(results: list[Result], script: str, mode: Mode) -> list[dict[str, Any]]:
    """Résultats transmis à l'agent, valeurs arrondies à quatre chiffres significatifs.

    En mode protégé, un texte n'est transmis que s'il est écrit tel quel dans le script. Un nom
    venu des données est remplacé par son numéro de groupe, et une clé venue des données est omise.
    """
    known = _literals(script) if mode == "protege" else None
    groups = _groups(results)
    described = []
    for result in results:
        if known is not None and result.cle not in known:
            continue
        suffix = f"#{groups.index(result.groupe) + 1}" if result.groupe else ""
        item: dict[str, Any] = {
            "marqueur": f"[[{result.cle}{suffix}]]",
            "valeur": float(f"{result.valeur:.4g}"),
        }
        if result.unite and (known is None or result.unite in known):
            item["unite"] = result.unite
        if result.groupe:
            item["nom_du_groupe"] = (
                result.groupe
                if known is None or result.groupe in known
                else f"masqué, à citer par [[{GROUP}{suffix}]]"
            )
        described.append(item)
    return described


def _literals(script: str) -> set[str]:
    try:
        tree = ast.parse(script)
    except (SyntaxError, ValueError):
        return set()
    return {n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and type(n.value) is str}


def check_markers(
    explanation: Explanation, results: list[Result], available: list[dict[str, Any]]
) -> None:
    """Refuse un marqueur sans résultat. `available` est la liste déjà transmise à l'agent."""
    unknown = {
        match.group(0)
        for text in explanation.model_dump().values()
        for match in MARKER.finditer(text)
        if _find(results, match.group(1), match.group(2)) is None
    }
    if unknown:
        offered = ", ".join(r["marqueur"] for r in available) or "aucun"
        raise InvalidInputError(
            f"Marqueurs inconnus : {', '.join(sorted(unknown))}. Marqueurs disponibles : {offered}."
        )


def render(text: str, results: list[Result]) -> str:
    """Remplace les marqueurs par les valeurs, dans le texte comme dans les formules."""
    parts = []
    position = 0
    for formula in MATH.finditer(text):
        parts.append(_substitute(text[position : formula.start()], results, _in_text))
        parts.append(_substitute(formula.group(0), results, _in_math))
        position = formula.end()
    parts.append(_substitute(text[position:], results, _in_text))
    return "".join(parts)


def _substitute(
    text: str, results: list[Result], write: Callable[[Result | str | None], str]
) -> str:
    return MARKER.sub(lambda m: write(_find(results, m.group(1), m.group(2))), text)


def format_result(result: Result) -> str:
    """Valeur et unité, à la française."""
    unit = f"{NBSP}{result.unite}" if result.unite else ""
    mantissa, exponent = _decimal(result.valeur)
    power = f"{NBSP}×{NBSP}10{str(exponent).translate(SUPERSCRIPTS)}" if exponent else ""
    return f"{mantissa.replace('-', '\u2212').replace('.', ',')}{power}{unit}"


def _in_text(found: Result | str | None) -> str:
    if found is None:
        return "?"
    plain = found if isinstance(found, str) else format_result(found)
    return re.sub(r"([\\`*_{}\[\]<>#$|~])", r"\\\1", plain)


def _in_math(found: Result | str | None) -> str:
    if found is None:
        return r"\text{?}"
    if isinstance(found, str):
        return f"\\text{{{_tex(found)}}}"
    mantissa, exponent = _decimal(found.valeur)
    number = mantissa.replace(".", "{,}").replace(THIN, r"\,")
    power = f" \\times 10^{{{exponent}}}" if exponent else ""
    unit = f"\\,\\mathrm{{{_tex(found.unite)}}}" if found.unite else ""
    return f"{number}{power}{unit}"


def _tex(text: str) -> str:
    """Texte placé dans une formule ; les caractères actifs de LaTeX sont neutralisés."""
    text = re.sub(r"[\\{}$^~]", " ", text)
    return re.sub(r"([%#&_])", r"\\\1", text).replace("\n", " ")


def _decimal(value: float) -> tuple[str, int]:
    """Écriture à quatre chiffres significatifs (un entier est écrit en entier), et exposant."""
    size = abs(value)
    if size and not 1e-4 <= size < 1e9:
        exponent = math.floor(math.log10(size))
        return f"{value / 10**exponent:.4g}", exponent
    exact = f"{value:.0f}" if value.is_integer() else f"{value:.4g}"
    whole, dot, rest = format(Decimal(exact), "f").partition(".")
    if len(whole.lstrip("-")) > 4:
        whole = f"{int(whole):,}".replace(",", THIN)
    return whole + dot + rest, 0


# --- fichiers -------------------------------------------------------------------


def _path(directory: Path, script: str) -> Path:
    digest = hashlib.sha256(script.encode()).hexdigest()[:16]
    return directory / FOLDER / f"{digest}.json"


def save(
    directory: Path,
    script: str,
    explanation: Explanation,
    results: list[Result],
    appearance: dict[str, Any],
) -> None:
    """Attache l'explication à cette version exacte du script et à l'aspect de la figure."""
    (directory / FOLDER).mkdir(exist_ok=True)
    saved = Saved(explication=explanation, resultats=results, apparence=appearance)
    write_atomic(
        _path(directory, script), json.dumps(saved.model_dump(), ensure_ascii=False, indent=1)
    )


def load(directory: Path, script: str) -> tuple[Saved | None, bool]:
    """Explication de ce script, sinon la plus récente ; vrai si elle décrit un autre script."""
    current = _read(_path(directory, script))
    if current is not None:
        return current, False
    others = sorted(
        (directory / FOLDER).glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True
    )
    latest = next((saved for path in others if (saved := _read(path)) is not None), None)
    return latest, latest is not None


def _read(path: Path) -> Saved | None:
    try:
        return Saved.model_validate_json(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValidationError):
        return None
