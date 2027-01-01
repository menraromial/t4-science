"""Conversion of the projects written by earlier versions.

Before version 0.2, files had French names and keys. They are first copied to
`t4-figures/.before-0.2`. Scripts are left as they are: the kit still accepts the former function
names. Before version 0.3, a project had a single conversation.
"""

from __future__ import annotations

import json
import re
import shutil
import uuid
from pathlib import Path
from typing import Any, Final

from t4science.files import write_atomic

BACKUP: Final = ".before-0.2"

MODES: Final = {"protege": "protected", "ouvert": "open"}
WIDTHS: Final = {"colonne": "column", "pleine": "full"}
OUTPUTS: Final = {
    "rapport.json": "report.json",
    "donnees.json": "data.json",
    "resultats.json": "results.json",
    "apercu.svg": "preview.svg",
}
TOOLS: Final = {
    "lister_fichiers": "list_files",
    "decrire_donnees": "describe_data",
    "voir_extrait": "view_sample",
    "aide_kit": "kit_help",
    "lire_modele": "read_model",
    "lister_figures": "list_figures",
    "lire_figure": "read_figure",
    "ecrire_figure": "write_figure",
    "expliquer_figure": "explain_figure",
    "voir_figure": "view_figure",
}
STATUS: Final = {"en_cours": "failed", "echec": "failed"}
TRACE: Final = {
    "couleur": "color",
    "epaisseur": "width",
    "trait": "line",
    "marqueur": "marker",
    "taille": "size",
    "opacite": "opacity",
    "remplissage": "fill",
    "palette": "colormap",
}
FIGURE: Final = {"hauteur": "height", "texte": "text", "traits": "lines", "police": "font"}
AXES: Final = {
    "grille": "grid",
    "grille_trait": "grid_line",
    "grille_couleur": "grid_color",
    "grille_epaisseur": "grid_width",
    "cadre": "frame",
    "graduations": "ticks",
    "couleur": "color",
    "epaisseur": "width",
}
LEGEND: Final = {"cadre": "frame", "colonnes": "columns"}
TEXT: Final = {
    "texte": "text",
    "taille": "size",
    "gras": "bold",
    "italique": "italic",
    "couleur": "color",
    "decalage": "offset",
}
VALUES: Final = {
    "aucune": "none",
    "aucun": "none",
    "ouvert": "open",
    "ferme": "closed",
    "sans": "none",
    "dehors": "out",
    "dedans": "in",
}
ELEMENTS: Final = {
    "courbe": "curve",
    "bande": "band",
    "barres": "bars",
    "forme": "shape",
    "carte": "map",
    "repere": "handle",
    "texte": "text",
    "legende": "legend",
    "titre_gauche": "title_left",
    "titre_droite": "title_right",
    "titre": "title",
    "nom_x": "x_label",
    "nom_y": "y_label",
}
SECTIONS: Final = {
    "en_bref": "summary",
    "lecture": "reading",
    "donnees": "data",
    "constats": "findings",
    "limites": "limits",
}
DEFECTS: Final = {
    "hauteur": "height",
    "largeur": "width",
    "texte_petit": "text_small",
    "texte_grand": "text_large",
    "chevauchement": "overlap",
    "point_sur_texte": "point_on_text",
}
RESULT: Final = {"cle": "key", "valeur": "value", "unite": "unit", "groupe": "group"}
GROUP_MARKER: Final = re.compile(r"\[\[groupe(?=[#\]])")


def migrate(app_dir: Path) -> None:
    """Convert a former project once. A project that is already up to date is left untouched."""
    if _is_former(app_dir) and not (app_dir / BACKUP).exists():
        _translate(app_dir)
    _move_conversation(app_dir)


def _translate(app_dir: Path) -> None:
    temporary = app_dir / f"{BACKUP}.tmp"
    shutil.rmtree(temporary, ignore_errors=True)
    shutil.copytree(
        app_dir, temporary, ignore=shutil.ignore_patterns("kit", ".*", "__pycache__"), symlinks=True
    )
    _convert_project(app_dir)
    for name in ("gabarits.json", "t4atelier.py"):
        (app_dir / "kit" / name).unlink(missing_ok=True)
    for script in app_dir.glob("*/figure.py"):
        if script.parent.name != "kit":
            _convert_figure(script.parent)
    temporary.rename(app_dir / BACKUP)  # last step: an interrupted conversion starts again


def _is_former(app_dir: Path) -> bool:
    if (app_dir / "projet.json").exists() or any(app_dir.glob("*/out/rapport.json")):
        return True
    return any("gabarit" in _read(path) for path in app_dir.glob("*/figure.json"))


def _read(path: Path) -> dict[str, Any]:
    try:
        found = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def _write(path: Path, data: Any) -> None:
    write_atomic(path, json.dumps(data, ensure_ascii=False, indent=1))


def _keys(part: Any, names: dict[str, str]) -> dict[str, Any]:
    return {names.get(str(k), str(k)): v for k, v in part.items()} if isinstance(part, dict) else {}


def _convert_project(app_dir: Path) -> None:
    former = app_dir / "projet.json"
    if former.exists():
        mode = str(_read(former).get("mode", ""))
        _write(app_dir / "project.json", {"mode": MODES.get(mode, "protected")})
        former.unlink()
    conversation = _read(app_dir / "conversation.json")
    if conversation:
        for item in conversation.get("items", []):
            item["tool"] = TOOLS.get(item.get("tool", ""), item.get("tool", ""))
            item["status"] = STATUS.get(item.get("status", "ok"), item.get("status", "ok"))
        # the agent of that conversation knows the former tools: a new session starts
        conversation["session"] = None
        _write(app_dir / "conversation.json", conversation)


def _move_conversation(app_dir: Path) -> None:
    """A project had a single conversation before version 0.3."""
    former = app_dir / "conversation.json"
    if former.exists():
        folder = app_dir / "conversations"
        folder.mkdir(exist_ok=True)
        if _read(former).get("items"):
            former.replace(folder / f"{uuid.uuid4().hex[:12]}.json")
        else:
            former.unlink()


def _convert_figure(directory: Path) -> None:
    settings = _read(directory / "figure.json")
    if "gabarit" in settings:
        width = settings.get("largeur", "full")
        _write(
            directory / "figure.json",
            {
                "template": settings["gabarit"],
                "width": WIDTHS.get(width, width),
                "decimal_comma": bool(settings.get("virgule", False)),
            },
        )
    if style := _read(directory / "style.json"):
        _write(directory / "style.json", convert_style(style))
    for path in (directory / "explications").glob("*.json"):
        (directory / "explanations").mkdir(exist_ok=True)
        _write(directory / "explanations" / path.name, convert_explanation(_read(path)))
        shutil.copystat(path, directory / "explanations" / path.name)
    shutil.rmtree(directory / "explications", ignore_errors=True)
    _convert_outputs(directory / "out")
    (directory / ".verrou").unlink(missing_ok=True)


def _convert_outputs(out: Path) -> None:
    report = _read(out / "rapport.json")
    if report:
        sizes = {"largeur_mm": "width_mm", "hauteur_mm": "height_mm"}
        defects = [
            {
                "code": DEFECTS.get(str(d.get("code")), ""),
                "panel": d.get("panneau", 0),
                "detail": d.get("detail", ""),
            }
            for d in report.get("defauts", [])
        ]
        converted = {sizes[k]: v for k, v in report.items() if k in sizes}
        _write(out / "rapport.json", converted | {"defects": defects})
    try:
        results = json.loads((out / "resultats.json").read_text(encoding="utf-8"))
        _write(out / "resultats.json", [_keys(r, RESULT) for r in results])
    except (OSError, ValueError, TypeError):
        pass
    for former, name in OUTPUTS.items():
        if (out / former).exists():
            (out / former).replace(out / name)
    # the description of the drawing is rebuilt when the figure is displayed
    (out / "elements.json").unlink(missing_ok=True)


def _element(identifier: str) -> str:
    """Former identifier of an element, such as p1.courbe2 or legende1.texte3."""
    return ".".join(
        re.sub(
            r"^([a-z_]+?)(\d*)$",
            lambda m: ELEMENTS.get(m.group(1), m.group(1)) + m.group(2),
            part,
        )
        for part in identifier.split(".")
    )


def convert_style(style: dict[str, Any]) -> dict[str, Any]:
    """Former content of style.json with the current names."""

    def traces(part: Any) -> dict[str, Any]:
        return {
            _element(key): {
                k: VALUES.get(v, v) if k == "marker" else v for k, v in _keys(t, TRACE).items()
            }
            for key, t in (part or {}).items()
        }

    axes = _keys(style.get("axes"), AXES)
    for key in ("grid", "frame", "ticks"):
        if key in axes:
            axes[key] = VALUES.get(axes[key], axes[key])
    converted = {
        "figure": _keys(style.get("figure"), FIGURE),
        "axes": axes,
        "legends": {
            _element(k): _keys(v, LEGEND) for k, v in (style.get("legendes") or {}).items()
        },
        "series": traces(style.get("series")),
        "elements": traces(style.get("elements")),
        "texts": {_element(k): _keys(v, TEXT) for k, v in (style.get("textes") or {}).items()},
    }
    return {k: v for k, v in converted.items() if v}


def convert_explanation(saved: dict[str, Any]) -> dict[str, Any]:
    """Former explanation with the current names."""
    texts = _keys(saved.get("explication"), SECTIONS)
    appearance = {
        _element(key): _keys(trace, TRACE) for key, trace in (saved.get("apparence") or {}).items()
    }
    return {
        "explanation": {k: GROUP_MARKER.sub("[[group", str(v)) for k, v in texts.items()},
        "results": [_keys(r, RESULT) for r in saved.get("resultats") or []],
        "appearance": appearance,
    }
