"""t4fig : liaison entre un script de figure, le gabarit choisi et l'export.

Le script reste relançable sans l'application : il lui suffit du dossier `kit/`
(t4fig.py, t4style.py, figpapier.py, gabarits.json) et des fichiers figure.json et style.json
placés à côté de lui.

    import t4fig as t4
    import figpapier as fp

    t4.style()
    fig, ax = t4.figure(1, 1, hauteur=2.4)
    donnees = pandas.read_csv(t4.chemin("mesures.csv.gz"))
    ...
    t4.resultat("mediane", donnees.latence.median(), "ms")
    t4.exporter(fig)
"""

from __future__ import annotations

import itertools
import json
import math
import re
import sys
import tarfile
import tempfile
import zipfile
from pathlib import Path

import figpapier as fp
import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import t4style
from matplotlib.collections import PathCollection
from matplotlib.transforms import Bbox

KIT = Path(__file__).resolve().parent
RACINE = KIT.parent.parent  # dossier de données ouvert dans l'application
DOSSIER = Path(sys.argv[0]).resolve().parent  # dossier de la figure
GABARITS = json.loads((KIT / "gabarits.json").read_text(encoding="utf-8"))
MARGE = 0.02  # marge autour du dessin, en pouces
TOLERANCE_RECOUVREMENT = 0.12  # part du plus petit texte couverte à partir de laquelle on signale

RESULTATS_MAX = 40

_lues: set[str] = set()
_resultats: dict[tuple[str, str], dict] = {}
_captees: list | None = None  # figures retenues par l'atelier au lieu d'être écrites


def _reglages() -> dict:
    fichier = DOSSIER / "figure.json"
    lus = json.loads(fichier.read_text(encoding="utf-8")) if fichier.exists() else {}
    return {"gabarit": "sigmetrics", "largeur": "pleine", "virgule": False} | lus


def _gabarit() -> dict:
    return GABARITS[_reglages()["gabarit"]]


def largeur() -> float:
    """Largeur finale imposée par le gabarit, en pouces."""
    largeurs = _gabarit()["largeurs_po"]
    return largeurs.get(_reglages()["largeur"], largeurs["pleine"])


# --- données ----------------------------------------------------------------


def chemin(nom: str) -> Path:
    """Chemin absolu d'un fichier du projet ; « archive.zip::membre » extrait le membre."""
    archive, _, membre = nom.partition("::")
    fichier = RACINE / archive
    if not fichier.exists():
        raise FileNotFoundError(nom)
    _lues.add(nom)
    return _extraire(fichier, membre) if membre else fichier


def chemins(motif: str) -> list[Path]:
    """Chemins triés des fichiers du projet qui suivent un motif, ex. « profils/*.yaml »."""
    trouves = sorted(
        p for p in RACINE.glob(motif) if p.is_file() and not p.is_relative_to(KIT.parent)
    )
    if not trouves:
        raise FileNotFoundError(motif)
    _lues.update(str(p.relative_to(RACINE)) for p in trouves)
    return trouves


def _extraire(archive: Path, membre: str) -> Path:
    cible = Path(tempfile.mkdtemp()) / Path(membre).name
    if zipfile.is_zipfile(archive):
        with zipfile.ZipFile(archive) as z:
            cible.write_bytes(z.read(membre))
    else:
        with tarfile.open(archive) as t:
            flux = t.extractfile(membre)
            if flux is None:
                raise FileNotFoundError(membre)
            cible.write_bytes(flux.read())
    return cible


# --- résultats --------------------------------------------------------------


def resultat(cle: str, valeur: float, unite: str = "", groupe: str = "") -> None:
    """Enregistre un nombre calculé, cité dans l'explication de la figure. `cle` : minuscules sans
    accent, chiffres et tirets bas (« latence_mediane »). `groupe` : catégorie concernée, qui peut
    venir des données."""
    if not re.fullmatch(r"[a-z][a-z0-9_]{0,39}", cle) or cle == "groupe":
        raise ValueError(f"clé de résultat invalide : {cle}")
    nombre = float(valeur)
    if not math.isfinite(nombre):
        raise ValueError(f"le résultat {cle} n'est pas un nombre fini")
    identite = (cle, str(groupe)[:120])
    if identite not in _resultats and len(_resultats) >= RESULTATS_MAX:
        raise ValueError(f"plus de {RESULTATS_MAX} résultats")
    _resultats[identite] = {
        "cle": cle,
        "valeur": nombre,
        "unite": str(unite)[:30],
        "groupe": identite[1],
    }


# --- mise en page -----------------------------------------------------------


def style(**kw) -> None:
    """Applique le style du gabarit choisi (police, tailles, traits)."""
    g = _gabarit()
    options = {"taille": g["taille"], "gabarit": g["style"], "virgule": _reglages()["virgule"]}
    fp.style(**(options | kw))
    plt.rcParams["savefig.bbox"] = None  # la taille finale est fixée par exporter()
    plt.rcParams["svg.hashsalt"] = "t4"  # SVG identique d'une exécution à l'autre


def figure(nl: int = 1, nc: int = 1, hauteur: float | None = None, **kw):
    """Grille de panneaux à la largeur du gabarit. `hauteur` en pouces."""
    return fp.figure(nl, nc, largeur=largeur(), hauteur=hauteur, **kw)


def _boite(fig) -> Bbox:
    """Étendue du dessin en pouces, légendes déplacées à la main comprises."""
    rendu = fig.canvas.get_renderer()
    libres = [leg.get_window_extent(rendu) for leg in t4style.deplacees(fig)]
    en_pouces = fig.dpi_scale_trans.inverted()
    return Bbox.union([fig.get_tightbbox(rendu), *(b.transformed(en_pouces) for b in libres)])


def _cadrer(fig) -> Bbox:
    """Ajuste la largeur jusqu'à ce que le dessin, légendes comprises, ait la largeur voulue."""
    cible = largeur()
    mise_en_page = fig.get_layout_engine()
    for _ in range(8):
        t4style.decaler_textes(fig, actif=False)
        if mise_en_page is not None:
            mise_en_page.execute(fig)
        t4style.decaler_textes(fig, actif=True)
        boite = _boite(fig)
        ecart = cible - (boite.width + 2 * MARGE)
        if abs(ecart) < 0.004:
            break
        fig.set_figwidth(max(fig.get_figwidth() + ecart, 0.5))
    fig.set_layout_engine(
        "none"
    )  # la mise en page est faite, les exports la reprennent telle quelle
    fig.canvas.draw()  # place les textes de légende, dont le contrôle lit la position
    centre = (boite.x0 + boite.x1) / 2
    return Bbox([[centre - cible / 2, boite.y0 - MARGE], [centre + cible / 2, boite.y1 + MARGE]])


def exporter(fig) -> None:
    """Écrit out/figure.{pdf,svg,png}, le rapport de contrôle, les données lues et les résultats."""
    if _captees is not None:
        _captees.append(fig)
        return
    preparer(fig)  # même point de départ que dans l'atelier, pour un dessin identique
    fichier = DOSSIER / "style.json"
    ecrire(fig, json.loads(fichier.read_text(encoding="utf-8")) if fichier.exists() else {})


def capturer(executer):
    """Exécute un script et rend sa figure sans l'écrire."""
    global _captees
    _captees = []
    executer()
    if not _captees:
        raise RuntimeError("Le script s'est terminé sans appeler t4.exporter(fig).")
    return _captees[-1]


def preparer(fig) -> None:
    """Met la figure à la bonne largeur et charge les polices, pour des copies rapides."""
    mise_en_page = fig.get_layout_engine()
    _cadrer(fig)
    fig.set_layout_engine(mise_en_page)


def ecrire(fig, retouches: dict, *, complet: bool = True) -> None:
    """Applique les retouches puis écrit l'aperçu de l'interface et, si `complet`, les exports."""
    sortie = DOSSIER / "out"
    sortie.mkdir(exist_ok=True)
    elements = t4style.appliquer(fig, retouches)
    cadre = _cadrer(fig)
    rapport = _controler(fig, cadre)
    description = t4style.decrire(fig, elements, cadre)
    (sortie / "elements.json").write_text(
        json.dumps(description, ensure_ascii=False), encoding="utf-8"
    )
    (sortie / "rapport.json").write_text(json.dumps(rapport, ensure_ascii=False), encoding="utf-8")
    t4style.marquer(fig, elements)
    with plt.rc_context({"svg.fonttype": "path"}):  # même dessin sur tous les écrans
        fig.savefig(
            sortie / "apercu.svg", bbox_inches=cadre, facecolor="white", metadata={"Date": None}
        )
    if not complet:
        return
    sans_date = {"pdf": {"CreationDate": None}, "svg": {"Date": None}, "png": {}}
    for ext, meta in sans_date.items():
        fig.savefig(
            sortie / f"figure.{ext}", bbox_inches=cadre, facecolor="white", dpi=300, metadata=meta
        )
    (sortie / "donnees.json").write_text(
        json.dumps(sorted(_lues), ensure_ascii=False), encoding="utf-8"
    )
    (sortie / "resultats.json").write_text(
        json.dumps(list(_resultats.values()), ensure_ascii=False), encoding="utf-8"
    )


# --- contrôle ---------------------------------------------------------------


def _sous_figures(fig):
    yield fig
    for sous in fig.subfigs:
        yield from _sous_figures(sous)


def _textes_axe(ax):
    yield from (("titre", t) for t in (ax.title, ax._left_title, ax._right_title))
    if ax.axison:
        for nom, axe in (("x", ax.xaxis), ("y", ax.yaxis)):
            if not axe.get_visible():
                continue
            yield f"nom d'axe {nom}", axe.label
            yield f"multiplicateur {nom}", axe.get_offset_text()
            for grad in axe._update_ticks():
                yield from ((f"graduation {nom}", t) for t in (grad.label1, grad.label2))
    yield from (("annotation", t) for t in ax.texts)
    for legende in [ax.get_legend(), *[a for a in ax.artists if hasattr(a, "get_texts")]]:
        if legende is not None:
            yield from (("légende", t) for t in legende.get_texts())


def _textes(fig):
    """Textes réellement dessinés, sous la forme (rôle, numéro de panneau, objet)."""
    for i, ax in enumerate(fig.axes, 1):
        if ax.get_visible():
            yield from ((role, i, t) for role, t in _textes_axe(ax))
    for sous in _sous_figures(fig):
        yield from (("texte de figure", 0, t) for t in sous.texts)
        for legende in sous.legends:
            yield from (("légende", 0, t) for t in legende.get_texts())


def _points(ax) -> np.ndarray:
    """Positions à l'écran des marqueurs d'un panneau."""
    blocs = [
        c.get_offset_transform().transform(np.ma.filled(c.get_offsets(), np.nan))
        for c in ax.collections
        if isinstance(c, PathCollection) and c.get_visible() and len(c.get_offsets())
    ]
    blocs += [
        ligne.get_transform().transform(ligne.get_xydata())
        for ligne in ax.lines
        if ligne.get_visible()
        and ligne.get_marker() not in ("None", "none", "", " ", None)
        and len(ligne.get_xydata())
    ]
    return np.vstack(blocs) if blocs else np.empty((0, 2))


def _controler(fig, cadre: Bbox) -> dict:
    g = _gabarit()
    rendu = fig.canvas.get_renderer()
    textes = [
        (role, panneau, t, t.get_window_extent(rendu))
        for role, panneau, t in _textes(fig)
        if t.get_visible() and t.get_text().strip()
    ]
    defauts: list[dict] = []
    if g["hauteur_max_po"] and cadre.height > g["hauteur_max_po"] + 0.005:
        defauts.append({"code": "hauteur"})
    if cadre.width > largeur() + 0.005:
        defauts.append({"code": "largeur"})
    mini, maxi = g["texte_pt"]
    for role, panneau, t, _ in textes:
        taille = t.get_fontsize()
        if taille < mini - 0.01 or taille > maxi + 0.01:
            code = "texte_petit" if taille < mini else "texte_grand"
            defauts.append(
                {
                    "code": code,
                    "panneau": panneau,
                    "roles": [role],
                    "detail": f"« {t.get_text()} », {taille:.1f} pt",
                }
            )
    defauts += _chevauchements(textes)
    defauts += _points_sur_texte(fig, textes)
    return {
        "largeur_mm": round(cadre.width * 25.4, 1),
        "hauteur_mm": round(cadre.height * 25.4, 1),
        "defauts": defauts,
    }


def _droit(t) -> bool:
    return t.get_rotation() % 90 == 0  # la boîte d'un texte oblique est trop grande pour conclure


def _chevauchements(textes) -> list[dict]:
    defauts = []
    droits = [x for x in textes if _droit(x[2])]
    for (r1, p1, t1, b1), (r2, p2, t2, b2) in itertools.combinations(droits, 2):
        commun = Bbox.intersection(b1, b2)
        if commun is None:
            continue
        petit = min(b1.width * b1.height, b2.width * b2.height)
        if petit > 0 and commun.width * commun.height / petit > TOLERANCE_RECOUVREMENT:
            defauts.append(
                {
                    "code": "chevauchement",
                    "panneau": p1 or p2,
                    "roles": [r1, r2],
                    "detail": f"« {t1.get_text()} » et « {t2.get_text()} »",
                }
            )
    return defauts


def _points_sur_texte(fig, textes) -> list[dict]:
    defauts = []
    for i, ax in enumerate(fig.axes, 1):
        pts = _points(ax)
        for role, panneau, t, b in textes:
            if not len(pts) or panneau not in (0, i) or role.startswith("graduation"):
                continue
            dedans = (
                (pts[:, 0] > b.x0) & (pts[:, 0] < b.x1) & (pts[:, 1] > b.y0) & (pts[:, 1] < b.y1)
            )
            if dedans.any():
                defauts.append(
                    {
                        "code": "point_sur_texte",
                        "panneau": i,
                        "roles": [role],
                        "detail": f"« {t.get_text()} »",
                    }
                )
    return defauts
