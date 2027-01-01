"""French names of `paperfig` and `t4fig`, for the scripts written before version 0.2.

    import t4fig as t4
    import figpapier as fp

Importing this module also gives `t4fig` its former function names. New scripts use `paperfig`.
"""

from __future__ import annotations

import functools
from typing import Any

import paperfig
import t4fig
from paperfig import *  # noqa: F403

Q = dict(
    zip(
        ("vert", "jaune", "rouge", "orange", "brun", "violet", "magenta", "bleu", "gris"),
        paperfig.Q.values(),
        strict=True,
    )
)
SERIE, CONTROLE, LARGEUR = paperfig.SERIES, paperfig.CONTROL, {"colonne": 3.35} | paperfig.WIDTH
ENCRE, GRIS, GRIS_CLAIR, FOND = paperfig.INK, paperfig.GREY, paperfig.LIGHT_GREY, paperfig.FILL

COMMON = {
    "couleur": "color",
    "couleurs": "colors",
    "texte": "text",
    "taille": "size",
    "largeur": "width",
    "hauteur": "height",
    "decalage": "offset",
    "decimales": "decimals",
    "etiquettes": "labels",
    "moyenne": "mean",
    "valeurs": "values",
    "lignes": "rows",
    "nl": "rows",
    "nc": "cols",
    "pas": "step",
    "bord": "edge",
    "titre": "title",
    "taille_max": "size_max",
    "taille_min": "size_min",
    "nom": "name",
    "virgule": "decimal_comma",
    "police": "font",
    "gabarit": "template",
}
# former name: (new name, parameters that differ from COMMON)
FUNCTIONS: dict[str, tuple[str, dict[str, str]]] = {
    "style": ("style", {}),
    "figure": ("figure", {}),
    "lettre": ("panel_letter", {}),
    "titre_ligne": ("row_title", {}),
    "poignee": ("handle", {}),
    "legende_haut": ("legend_top", {"poignees": "handles"}),
    "ouvrir": ("open_axes", {"gauche": "left", "bas": "bottom"}),
    "bande": ("band", {"ecart": "spread"}),
    "frontieres": ("boundaries", {}),
    "zone": ("shade", {}),
    "etoiles": ("stars", {}),
    "point_ic": ("point_ci", {"bas": "low", "haut": "high", "plein": "filled"}),
    "kde": ("kde", {"donnees": "data", "grille": "grid"}),
    "repere": ("marker_line", {}),
    "violon": ("violin", {}),
    "boites": ("boxes", {}),
    "isolignes": ("contours", {"niveaux": "levels"}),
    "format_p": ("format_p", {}),
    "rogner": ("clip_axes", {}),
    "finir": ("finish", {"exclure": "exclude"}),
    "points_moyenne": ("points_mean", {"erreur": "error"}),
    "barres_points": ("bars_points", {}),
    "crochet": ("bracket", {"pieds": "feet"}),
    "courbe_erreur": ("error_curve", {"erreur": "error"}),
    "p_points": ("p_labels", {}),
    "titre_groupe": ("group_title", {"ecart": "gap", "italique": "italic"}),
    "bulles": ("bubbles", {"pvaleurs": "pvalues", "colonnes": "columns"}),
    "bloc_lignes": ("row_block", {"largeur_texte": "text_gap"}),
    "legende_tailles": ("size_legend", {}),
    "barres_empilees": ("stacked_bars", {}),
    "bandeau_degrade": ("wedge", {"vers_droite": "rightwards"}),
    "heatmap_divergente": ("diverging_heatmap", {"groupes": "groups"}),
    "volcan": ("volcano", {"seuil_p": "p_threshold", "seuil_lfc": "lfc_threshold"}),
    "paires": ("pairs", {"avant": "before", "apres": "after"}),
    "sauver": ("save", {"dossier": "folder"}),
}
T4_FUNCTIONS: dict[str, tuple[str, dict[str, str]]] = {
    "figure": ("figure", {}),
    "style": ("style", {}),
    "largeur": ("width", {}),
    "chemin": ("path", {}),
    "chemins": ("paths", {"motif": "pattern"}),
    "resultat": ("result", {"cle": "key", "valeur": "value", "unite": "unit", "groupe": "group"}),
    "exporter": ("export", {}),
}
_essaim, _num = paperfig._swarm, paperfig._num
VALUES = {"colonne": "column", "papier": "paper"}


def _french(function: Any, parameters: dict[str, str]) -> Any:
    """Same function, called with the former names of its parameters."""
    renamed = COMMON | parameters

    @functools.wraps(function)
    def call(*args: Any, **kw: Any) -> Any:
        return function(
            *args,
            **{
                renamed.get(k, k): VALUES.get(v, v) if isinstance(v, str) else v
                for k, v in kw.items()
            },
        )

    return call


for _old, (_new, _parameters) in FUNCTIONS.items():
    globals()[_old] = _french(getattr(paperfig, _new), _parameters)
volcan = functools.partial(globals()["volcan"], sides=("en baisse", "en hausse"))
for _old, (_new, _parameters) in T4_FUNCTIONS.items():
    setattr(t4fig, _old, _french(getattr(t4fig, _new), _parameters))
