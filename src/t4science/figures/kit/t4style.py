"""t4style : retouches de style appliquées après le script, sans toucher aux données.

Les retouches viennent du fichier style.json placé à côté du script, écrit par l'application.
Une série réunit tous les éléments d'une même couleur d'origine : courbe, points, bande et repère
de légende changent ensemble, dans tous les panneaux.

    figure    {hauteur, texte, traits, police}
    axes      {grille, grille_trait, grille_couleur, grille_epaisseur, cadre, graduations,
               couleur, epaisseur}
    legendes  {"legende1": {visible, cadre, colonnes, position}}
    series    {"#2f6db5": {couleur, epaisseur, trait, marqueur, taille, opacite, remplissage}}
    elements  {"p1.courbe2": même contenu que series, et palette pour une carte de couleurs}
    textes    {"p1.nom_x": {texte, taille, gras, italique, couleur, decalage}}
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from typing import Any

import matplotlib as mpl
import numpy as np
from matplotlib.collections import Collection, LineCollection, PathCollection
from matplotlib.colors import to_hex, to_rgba, to_rgba_array
from matplotlib.container import BarContainer, ErrorbarContainer
from matplotlib.legend import Legend
from matplotlib.lines import Line2D
from matplotlib.markers import MarkerStyle
from matplotlib.offsetbox import VPacker
from matplotlib.text import Annotation, Text
from matplotlib.transforms import Bbox, ScaledTranslation

PREFIXE = "t4-"
TRAITS = ("-", "--", ":", "-.")
POLICES = {
    "sans": ("sans-serif", "Liberation Sans"),
    "serif": ("serif", "Liberation Serif"),
}


@dataclass
class Element:
    """Partie de la figure que l'on peut choisir à la souris."""

    id: str
    genre: str  # courbe, points, bande, barres, forme, carte, repere, texte, legende
    panneau: int
    artistes: list[Any]
    couleurs: list[str] = field(default_factory=list)  # couleurs d'origine, la principale en tête
    role: str = ""
    nom: str = ""


# --- couleurs -----------------------------------------------------------------


def _acces(artiste: Any) -> list[tuple[Callable[[], Any], Callable[[Any], None]]]:
    """Lecteurs et modificateurs des couleurs d'un élément, la principale en tête."""
    if isinstance(artiste, Line2D):
        couples = [("color", _a_un_trait(artiste))]
        couples += [(f"marker{n}color", _a_un_marqueur(artiste)) for n in ("face", "edge")]
        noms = [nom for nom, utile in couples if utile]
    elif isinstance(artiste, Text):
        noms = ["color"]
    elif isinstance(artiste, LineCollection):
        noms = ["edgecolor"]
    else:
        noms = ["facecolor", "edgecolor"]
    return [
        (getattr(artiste, f"get_{n}"), getattr(artiste, f"set_{n}"))
        for n in noms
        if hasattr(artiste, f"get_{n}")
    ]


def _hex(rgba: Any) -> str:
    return to_hex(rgba, keep_alpha=False).lower()


def _tableau(valeur: Any) -> np.ndarray:
    if isinstance(valeur, str) and valeur in ("none", "None", "face"):
        return np.empty((0, 4))
    return to_rgba_array(valeur)


def _couleurs(artistes: list[Any]) -> list[str]:
    """Couleurs visibles, sans le blanc, qui sert de fond ou de liseré."""
    trouvees: dict[str, None] = {}
    for artiste in artistes:
        for lire, _ in _acces(artiste):
            for rgba in _tableau(lire()):
                if rgba[3] > 0 and _hex(rgba) != "#ffffff":
                    trouvees[_hex(rgba)] = None
    return list(trouvees)


def _recolorer(artiste: Any, ancienne: str, nouvelle: str) -> None:
    """Remplace une couleur par une autre en gardant la transparence."""
    for lire, ecrire in _acces(artiste):
        rgba = _tableau(lire()).copy()
        vises = np.array([_hex(c) == ancienne and c[3] > 0 for c in rgba], dtype=bool)
        if vises.any():
            rgba[vises, :3] = to_rgba(nouvelle)[:3]
            ecrire(rgba if isinstance(artiste, Collection) else tuple(rgba[0]))


# --- recensement --------------------------------------------------------------


def _a_un_trait(ligne: Line2D) -> bool:
    return ligne.get_linestyle() not in ("None", "none", "", " ") and ligne.get_linewidth() > 0


def _a_un_marqueur(ligne: Line2D) -> bool:
    return ligne.get_marker() not in ("None", "none", "", " ", None)


def _sous_figures(fig: Any) -> Iterator[Any]:
    yield fig
    for sous in fig.subfigs:
        yield from _sous_figures(sous)


def _est_barre_de_couleur(ax: Any) -> bool:
    return ax.get_label() == "<colorbar>"


def _axes(fig: Any) -> list[Any]:
    """Panneaux de données, sans les barres de couleur ni les axes masqués."""
    return [a for a in fig.axes if a.get_visible() and a.axison and not _est_barre_de_couleur(a)]


def _genre(artiste: Any) -> str:
    if isinstance(artiste, Line2D):
        return "courbe" if _a_un_trait(artiste) else "points"
    if getattr(artiste, "get_array", lambda: None)() is not None:
        return "carte"
    if isinstance(artiste, PathCollection):
        return "points"
    if isinstance(artiste, LineCollection):
        return "courbe"
    return "bande" if isinstance(artiste, Collection) else "forme"


def _traces(ax: Any) -> Iterator[tuple[str, list[Any]]]:
    """Tracés d'un panneau ; une courbe garde ses barres d'erreur avec elle."""
    pris: set[int] = set()
    for conteneur in ax.containers:
        if isinstance(conteneur, ErrorbarContainer):
            ligne, chapeaux, barres = conteneur.lines
            groupe = [a for a in (ligne, *chapeaux, *barres) if a is not None]
            pris.update(map(id, groupe))
            yield _genre(groupe[0]), groupe
        elif isinstance(conteneur, BarContainer):
            pris.update(map(id, conteneur.patches))
            par_couleur: dict[str, list[Any]] = {}
            for barre in conteneur.patches:
                par_couleur.setdefault(next(iter(_couleurs([barre])), ""), []).append(barre)
            for barres_unies in par_couleur.values():
                yield "barres", barres_unies
    for artiste in [*ax.lines, *ax.collections, *ax.images, *ax.patches]:
        if id(artiste) not in pris:
            yield _genre(artiste), [artiste]


def _textes_axe(ax: Any) -> Iterator[tuple[str, str, Text]]:
    for cle, nom, texte in (
        ("titre", "Titre", ax.title),
        ("titre_gauche", "Titre à gauche", ax._left_title),
        ("titre_droite", "Titre à droite", ax._right_title),
    ):
        yield cle, nom, texte
    if ax.axison:
        yield "nom_x", "Nom de l'axe horizontal", ax.xaxis.label
        yield "nom_y", "Nom de l'axe vertical", ax.yaxis.label
    for j, texte in enumerate(ax.texts, 1):
        yield f"texte{j}", "Annotation", texte


def legendes(fig: Any) -> list[Legend]:
    """Légendes de la figure et des panneaux."""
    trouvees = [leg for sous in _sous_figures(fig) for leg in sous.legends]
    for ax in fig.axes:
        candidates = [ax.get_legend(), *ax.artists]
        trouvees += [a for a in candidates if isinstance(a, Legend) and a not in trouvees]
    return trouvees


def recenser(fig: Any) -> list[Element]:
    """Éléments de la figure, dans un ordre stable d'une exécution à l'autre."""
    elements: list[Element] = []
    for i, ax in enumerate(fig.axes, 1):
        if not ax.get_visible() or _est_barre_de_couleur(ax):
            continue
        compte: dict[str, int] = {}
        for genre, artistes in _traces(ax):
            compte[genre] = compte.get(genre, 0) + 1
            couleurs = [] if genre == "carte" else _couleurs(artistes)
            nom = str(artistes[0].get_label() or "")
            elements.append(
                Element(
                    f"p{i}.{genre}{compte[genre]}",
                    genre,
                    i,
                    artistes,
                    couleurs,
                    nom="" if nom.startswith("_") else nom,
                )
            )
        for cle, role, texte in _textes_axe(ax):
            if texte.get_text().strip():
                couleurs = _couleurs([texte])
                elements.append(Element(f"p{i}.{cle}", "texte", i, [texte], couleurs, role))
    for sous in _sous_figures(fig):
        for j, texte in enumerate((t for t in sous.texts if t.get_text().strip()), 1):
            elements.append(
                Element(f"fig.texte{j}", "texte", 0, [texte], _couleurs([texte]), "Texte")
            )
    for k, leg in enumerate(legendes(fig), 1):
        elements.append(Element(f"legende{k}", "legende", 0, [leg]))
        for j, (repere, texte) in enumerate(zip(leg.legend_handles, leg.texts, strict=False), 1):
            if repere is not None and hasattr(repere, "get_visible"):
                elements.append(
                    Element(
                        f"legende{k}.repere{j}",
                        "repere",
                        0,
                        [repere],
                        _couleurs([repere]),
                        nom=texte.get_text(),
                    )
                )
            couleurs = _couleurs([texte])
            elements.append(
                Element(f"legende{k}.texte{j}", "texte", 0, [texte], couleurs, "Légende")
            )
        titre = leg.get_title()
        if titre.get_text().strip():
            elements.append(
                Element(f"legende{k}.titre", "texte", 0, [titre], role="Titre de légende")
            )
    return elements


def _encre(fig: Any) -> set[str]:
    """Couleurs des textes et des axes, qui ne désignent pas une série quand un texte les porte."""
    return {_hex(mpl.rcParams[c]) for c in ("text.color", "axes.labelcolor")} | {"#000000"}


# --- application ----------------------------------------------------------------


def appliquer(fig: Any, retouches: dict[str, Any]) -> list[Element]:
    """Applique les retouches ; celles qui visent un élément disparu sont ignorées."""
    elements = recenser(fig)
    encre = _encre(fig)
    _appliquer_figure(fig, elements, retouches.get("figure") or {})
    _appliquer_axes(fig, retouches.get("axes") or {})
    for cle, trace in (retouches.get("series") or {}).items():
        vises = [e for e in elements if cle in e.couleurs]
        _appliquer_trace([e for e in vises if e.genre != "texte"], cle, trace)
        if trace.get("couleur") and cle not in encre:
            for e in vises:
                if e.genre == "texte":
                    _recolorer(e.artistes[0], cle, trace["couleur"])
    par_id = {e.id: e for e in elements}
    for cle, trace in (retouches.get("elements") or {}).items():
        if cle in par_id:
            _appliquer_trace([par_id[cle]], None, trace)
    for cle, reglages in (retouches.get("textes") or {}).items():
        if cle in par_id:
            _appliquer_texte(fig, par_id[cle].artistes[0], reglages)
    for cle, reglages in (retouches.get("legendes") or {}).items():
        if cle in par_id:
            _appliquer_legende(fig, par_id[cle].artistes[0], reglages)
    return elements


def _appliquer_figure(fig: Any, elements: list[Element], r: dict[str, Any]) -> None:
    if r.get("hauteur"):
        fig.set_figheight(r["hauteur"])
    if r.get("traits"):
        for e in elements:
            for a in e.artistes:
                if e.genre not in ("texte", "legende", "carte"):
                    a.set_linewidth(np.asarray(a.get_linewidth()) * r["traits"])
    textes = [e.artistes[0] for e in elements if e.genre == "texte"]
    if r.get("police"):
        famille, police = POLICES[r["police"]]
        mpl.rcParams.update({"font.family": famille, f"font.{famille}": [police, "DejaVu Sans"]})
        styles = {"rm": "", "sf": "", "cal": "", "it": ":italic", "bf": ":bold"}
        mpl.rcParams.update({f"mathtext.{k}": police + suffixe for k, suffixe in styles.items()})
        for t in [*textes, *(a.get_offset_text() for ax in fig.axes for a in (ax.xaxis, ax.yaxis))]:
            t.set_fontfamily(police)
        for ax in fig.axes:
            ax.tick_params(which="both", labelfontfamily=police)
    if r.get("texte"):
        for t in textes:
            t.set_fontsize(t.get_fontsize() * r["texte"])
        for ax in fig.axes:
            for nom, axe in (("x", ax.xaxis), ("y", ax.yaxis)):
                axe.get_offset_text().set_fontsize(
                    axe.get_offset_text().get_fontsize() * r["texte"]
                )
                if graduations := axe.get_ticklabels():
                    taille = graduations[0].get_fontsize() * r["texte"]
                    ax.tick_params(axis=nom, which="both", labelsize=taille)


def _appliquer_axes(fig: Any, r: dict[str, Any]) -> None:
    if not r:
        return
    for ax in _axes(fig):
        _appliquer_grille(ax, r)
        if r.get("cadre"):
            cotes = {
                "ouvert": ("left", "bottom"),
                "ferme": ("left", "bottom", "top", "right"),
                "sans": (),
            }[r["cadre"]]
            for cote, epine in ax.spines.items():
                if r["cadre"] == "ferme":
                    _recoller(epine)
                epine.set_visible(cote in cotes)
        if r.get("graduations") == "aucune":
            ax.tick_params(which="both", length=0)
        elif r.get("graduations"):
            sens = {"dehors": "out", "dedans": "in"}[r["graduations"]]
            ax.tick_params(which="both", direction=sens)
        if r.get("couleur"):
            ax.tick_params(which="both", colors=r["couleur"])
            for epine in ax.spines.values():
                epine.set_edgecolor(r["couleur"])
            for axe in (ax.xaxis, ax.yaxis):
                axe.label.set_color(r["couleur"])
        if r.get("epaisseur"):
            ax.tick_params(which="both", width=r["epaisseur"])
            for epine in ax.spines.values():
                epine.set_linewidth(r["epaisseur"])


def _recoller(epine: Any) -> None:
    """Ramène au bord du panneau une épine décollée ou rognée."""
    epine._bounds = None
    if epine.axis is None or epine._position in (None, ("outward", 0.0)):
        return
    # le déplacement recrée les graduations : l'inclinaison des étiquettes est remise ensuite
    proprietes = ("rotation", "horizontalalignment", "rotation_mode", "fontstyle")
    avant = [{p: getattr(t, f"get_{p}")() for p in proprietes} for t in epine.axis.get_ticklabels()]
    epine.set_position(("outward", 0.0))
    for texte, garde in zip(epine.axis.get_ticklabels(), avant, strict=False):
        texte.set(**garde)


def _grille_actuelle(ax: Any) -> str:
    """Grille visible : aucune, x (verticales), y (horizontales) ou xy."""
    visibles = [
        nom
        for nom, axe in (("x", ax.xaxis), ("y", ax.yaxis))
        if any(g.get_visible() for g in axe.get_gridlines())
    ]
    return "".join(visibles) or "aucune"


def _appliquer_grille(ax: Any, r: dict[str, Any]) -> None:
    if not any(cle.startswith("grille") for cle in r):
        return
    voulue = r.get("grille") or _grille_actuelle(ax)
    options = {
        "color": r.get("grille_couleur") or "#e0e0e0",
        "linestyle": r.get("grille_trait") or "-",
        "linewidth": r.get("grille_epaisseur") or 0.5,
    }
    for nom in "xy":
        ax.grid(visible=False, which="both", axis=nom)
        if nom in voulue and voulue != "aucune":
            ax.grid(visible=True, which="major", axis=nom, **options)
    ax.set_axisbelow(True)


def _appliquer_trace(elements: list[Element], serie: str | None, r: dict[str, Any]) -> None:
    """Retouche une série (`serie` est sa couleur d'origine) ou un seul élément."""
    artistes = [a for e in elements for a in e.artistes]
    lignes = [a for a in artistes if isinstance(a, Line2D)]
    if r.get("couleur"):
        for e in elements:
            ancienne = serie or next(iter(_couleurs(e.artistes)), None)
            for a in e.artistes:
                if ancienne:
                    _recolorer(a, ancienne, r["couleur"])
    traits = [a for a in lignes if _a_un_trait(a)]
    traits += [e.artistes[0] for e in elements if isinstance(e.artistes[0], LineCollection)]
    for a in traits:
        if r.get("epaisseur"):
            a.set_linewidth(r["epaisseur"])
        if r.get("trait"):
            a.set_linestyle(r["trait"])
    nuages = [a for a in artistes if isinstance(a, PathCollection) and a.get_array() is None]
    if r.get("marqueur"):
        _changer_marqueur(elements, nuages, r["marqueur"])
    if r.get("taille"):
        for a in lignes:
            a.set_markersize(r["taille"])
        for a in nuages:
            # un nuage à tailles variables garde ses proportions
            a.set_sizes(a.get_sizes() * r["taille"] ** 2 / np.median(a.get_sizes()))
    for e in elements:
        cle = "remplissage" if e.genre == "bande" else "opacite"
        if r.get(cle) is not None:
            for a in e.artistes:
                a.set_alpha(r[cle])
        if r.get("palette") and e.genre == "carte":
            e.artistes[0].set_cmap(r["palette"])


def _changer_marqueur(elements: list[Element], nuages: list[Any], marqueur: str) -> None:
    principales = [e.artistes[0] for e in elements if isinstance(e.artistes[0], Line2D)]
    marquees = [a for a in principales if _a_un_marqueur(a)]
    if marqueur == "aucun":
        for a in marquees:
            if _a_un_trait(a):  # sans trait ni marqueur, la série disparaîtrait
                a.set_marker("None")
        return
    for a in marquees or ([] if nuages else principales):
        a.set_marker(marqueur)
    forme = MarkerStyle(marqueur)
    for a in nuages:
        a.set_paths([forme.get_path().transformed(forme.get_transform())])


def _appliquer_texte(fig: Any, t: Text, r: dict[str, Any]) -> None:
    if r.get("texte") is not None:
        t.set_text(r["texte"])
    if r.get("taille"):
        t.set_fontsize(r["taille"])
    if r.get("gras") is not None:
        t.set_fontweight("bold" if r["gras"] else "normal")
    if r.get("italique") is not None:
        t.set_fontstyle("italic" if r["italique"] else "normal")
    if r.get("couleur"):
        t.set_color(r["couleur"])
    if r.get("decalage"):
        ecart = ScaledTranslation(0, 0, fig.dpi_scale_trans)
        dx, dy = r["decalage"]
        fig._t4_decalages = [*_decalages(fig), (ecart, (dx / 72, dy / 72))]
        if t.axes is not None and t in (t.axes.title, t.axes._left_title, t.axes._right_title):
            # matplotlib remonte un titre qui touche le panneau : il ne le fait plus une fois posé
            fig._t4_titres = [*getattr(fig, "_t4_titres", []), (t.axes, t.axes._autotitlepos)]
        if isinstance(t, Annotation):
            repere = t.anncoords
            t.anncoords = lambda rendu: t._get_xy_transform(rendu, repere) + ecart
        else:
            t.set_transform(t.get_transform() + ecart)


def _decalages(fig: Any) -> list[tuple[ScaledTranslation, tuple[float, float]]]:
    return getattr(fig, "_t4_decalages", [])


def decaler_textes(fig: Any, actif: bool) -> None:
    """Met les textes déplacés à leur place d'origine ou à la place choisie.

    La mise en page se fait à leur place d'origine. Sinon elle bougerait les panneaux pour
    compenser, et le texte ne resterait pas là où l'utilisateur l'a posé."""
    for ecart, voulu in _decalages(fig):
        ecart._t = voulu if actif else (0.0, 0.0)
        ecart.invalidate()
    for ax, automatique in getattr(fig, "_t4_titres", []):
        ax._autotitlepos = False if actif else automatique


def _appliquer_legende(fig: Any, leg: Legend, r: dict[str, Any]) -> None:
    if r.get("visible") is not None:
        leg.set_visible(r["visible"])
    if r.get("cadre") is not None:
        leg.set_frame_on(r["cadre"])
        leg.get_frame().set(facecolor="white", alpha=0.9, edgecolor="#bdbdbd", linewidth=0.5)
    if r.get("colonnes"):
        _mettre_en_colonnes(leg, r["colonnes"])
    if r.get("position"):
        _placer(fig, leg, r["position"])


def _mettre_en_colonnes(leg: Legend, nombre: int) -> None:
    boite = leg._legend_handle_box
    colonnes = boite.get_children()
    entrees = [e for colonne in colonnes for e in colonne.get_children()]
    modele = colonnes[0]
    nouvelles = [
        VPacker(pad=0, sep=modele.sep, align=modele.align, children=list(part))
        for part in np.array_split(np.array(entrees, dtype=object), min(nombre, len(entrees)))
    ]
    for colonne in nouvelles:
        colonne.set_figure(leg.get_figure(root=False))
    boite._children = nouvelles


def zone_de_trace(fig: Any) -> Bbox:
    """Rectangle qui entoure tous les panneaux, en pixels."""
    return Bbox.union([ax.get_window_extent() for ax in _axes(fig) or fig.axes])


def _placer(fig: Any, leg: Legend, position: tuple[float, float]) -> None:
    """Centre la légende en un point de la zone de tracé (0 à 1, dépassement permis)."""

    def coin(largeur: float, hauteur: float, dx: float, dy: float, _rendu: Any) -> Any:
        zone = zone_de_trace(fig)
        x = zone.x0 + position[0] * zone.width - largeur / 2
        y = zone.y0 + position[1] * zone.height - hauteur / 2
        return x + dx, y + dy

    leg._legend_box.set_offset(coin)
    leg.set_in_layout(False)  # sinon la mise en page lui réserve une place ailleurs


def deplacees(fig: Any) -> list[Legend]:
    """Légendes posées à la main, à compter dans la taille finale."""
    return [leg for leg in legendes(fig) if leg.get_visible() and not leg.get_in_layout()]


# --- description pour l'interface -------------------------------------------------


def marquer(fig: Any, elements: list[Element]) -> None:
    """Nomme les éléments dans le SVG, pour que l'interface sache ce qui est sous la souris."""
    for ax in fig.axes:
        ax.patch.set_gid(f"{PREFIXE}axes")
        for partie in (ax.xaxis, ax.yaxis, *ax.spines.values()):
            partie.set_gid(f"{PREFIXE}axes")
    for e in elements:
        for a in e.artistes:
            a.set_gid(PREFIXE + e.id)


def decrire(fig: Any, elements: list[Element], cadre: Bbox) -> dict[str, Any]:
    """Réglages actuels de chaque élément, lus sur la figure retouchée."""
    noms = _noms_des_series(elements, _encre(fig))
    zone = zone_de_trace(fig)
    ppp = fig.dpi / 72

    def en_points(b: Bbox) -> list[float]:
        """Rectangle en points, origine en haut à gauche, comme dans le SVG."""
        x, y = b.x0 / ppp - cadre.x0 * 72, cadre.y1 * 72 - b.y1 / ppp
        return [round(v, 2) for v in (x, y, b.width / ppp, b.height / ppp)]

    axes = _axes(fig)
    return {
        "elements": [
            _decrire(e)
            | (
                {"boite": en_points(e.artistes[0].get_window_extent())}
                if e.genre == "texte"
                else {}
            )
            for e in elements
        ],
        "series": [{"cle": c, "nom": nom} for c, nom in noms.items()],
        "axes": _decrire_axes(axes[0]) if axes else None,
        "legendes": [
            {
                "id": e.id,
                "visible": e.artistes[0].get_visible(),
                "cadre": e.artistes[0].get_frame_on(),
                "colonnes": len(e.artistes[0]._legend_handle_box.get_children()),
                "entrees": len(e.artistes[0].texts),
                "boite": en_points(e.artistes[0].get_window_extent()),
            }
            for e in elements
            if e.genre == "legende"
        ],
        "hauteur": round(fig.get_figheight(), 3),
        "zone": en_points(zone),
    }


def _noms_des_series(elements: list[Element], encre: set[str]) -> dict[str, str]:
    """Nom de chaque couleur : légende, sinon étiquette, texte de même couleur ou panneau."""
    noms: dict[str, str] = {}
    panneaux: dict[str, int] = {}
    textes = {e.couleurs[0]: e for e in elements if e.genre == "texte" and e.couleurs}
    titres = {
        e.panneau: e.artistes[0].get_text()
        for e in elements
        if e.genre == "texte" and e.id.partition(".")[2].startswith("titre") and e.panneau
    }
    traces = [e for e in elements if e.genre not in ("texte", "legende", "carte")]
    for e in sorted(traces, key=lambda e: e.genre != "repere"):  # la légende d'abord
        for couleur in e.couleurs:
            if e.nom and couleur == e.couleurs[0]:
                connus = noms.get(couleur, "")
                if e.genre == "repere" and connus:
                    if e.nom not in connus.split(" / "):
                        noms[couleur] = f"{connus} / {e.nom}"
                elif not connus:
                    noms[couleur] = e.nom
            if e.panneau:
                panneaux.setdefault(couleur, e.panneau)
    rangs: dict[int, int] = {}
    for couleur, panneau in panneaux.items():
        rangs[panneau] = rangs.get(panneau, 0) + 1
        if couleur in noms:
            continue
        if couleur in textes and couleur not in encre:
            noms[couleur] = textes[couleur].artistes[0].get_text()
        else:
            lieu = titres.get(panneau, f"Panneau {panneau}")
            seule = list(panneaux.values()).count(panneau) == 1
            noms[couleur] = lieu if seule else f"{lieu}, couleur {rangs[panneau]}"
    ordre = dict.fromkeys([*panneaux, *noms])
    return {couleur: noms[couleur] for couleur in ordre}


def _decrire(e: Element) -> dict[str, Any]:
    a = e.artistes[0]
    fiche: dict[str, Any] = {
        "id": e.id,
        "genre": e.genre,
        "panneau": e.panneau,
        "series": [] if e.genre == "texte" else e.couleurs,
        "couleur": next(iter(_couleurs(e.artistes)), None) if e.genre != "carte" else None,
    }
    if e.genre == "texte":
        return fiche | {
            "role": e.role,
            "texte": a.get_text(),
            "taille": round(a.get_fontsize(), 2),
            "gras": a.get_fontweight() in ("bold", 700),
            "italique": a.get_fontstyle() == "italic",
        }
    if e.genre in ("legende", "forme", "barres", "bande"):
        return fiche | ({} if e.genre == "legende" else {"opacite": _opacite(a)})
    if e.genre == "carte":
        return fiche | {"palette": a.get_cmap().name}
    if isinstance(a, Line2D):
        return fiche | {
            "epaisseur": round(float(a.get_linewidth()), 2) if _a_un_trait(a) else None,
            "trait": _nom_du_trait(a) if _a_un_trait(a) else None,
            "marqueur": str(a.get_marker()) if _a_un_marqueur(a) else "aucun",
            "taille": round(float(a.get_markersize()), 2) if _a_un_marqueur(a) else None,
            "opacite": _opacite(a),
        }
    if isinstance(a, PathCollection):
        tailles = a.get_sizes()
        taille = round(float(np.sqrt(np.median(tailles))), 2) if len(tailles) else None
        return fiche | {"marqueur": "", "taille": taille, "opacite": _opacite(a)}
    if isinstance(a, LineCollection):
        largeurs = np.atleast_1d(a.get_linewidth())
        return fiche | {
            "epaisseur": round(float(largeurs[0]), 2) if len(largeurs) else None,
            "trait": "",
            "opacite": _opacite(a),
        }
    return fiche | {"opacite": _opacite(a)}


def _opacite(a: Any) -> float:
    alpha = a.get_alpha()
    if alpha is None and hasattr(a, "get_facecolor") and len(fonds := _tableau(a.get_facecolor())):
        alpha = fonds[0][3]
    return round(float(np.max(alpha)), 2) if alpha is not None else 1.0


def _nom_du_trait(ligne: Line2D) -> str:
    """Un motif de tirets réglé au point près se présente comme des tirets."""
    trait = ligne.get_linestyle()
    return trait if trait in TRAITS else "--"


def _decrire_axes(ax: Any) -> dict[str, Any]:
    visibles = {cote for cote, epine in ax.spines.items() if epine.get_visible()}
    grille = [g for axe in (ax.xaxis, ax.yaxis) for g in axe.get_gridlines() if g.get_visible()]
    grads = ax.yaxis.get_major_ticks() or ax.xaxis.get_major_ticks()
    sens = {"out": "dehors", "in": "dedans"}.get(grads[0].get_tickdir(), "") if grads else ""
    sans = not grads or not grads[0].tick1line.get_markersize()
    return {
        "grille": _grille_actuelle(ax),
        "grille_trait": _nom_du_trait(grille[0]) if grille else "-",
        "grille_couleur": _hex(grille[0].get_color()) if grille else "#e0e0e0",
        "grille_epaisseur": round(grille[0].get_linewidth(), 2) if grille else 0.5,
        "cadre": "ferme" if len(visibles) == 4 else "ouvert" if visibles else "sans",
        "graduations": "aucune" if sans else sens,
        "couleur": _hex(ax.spines["left"].get_edgecolor()),
        "epaisseur": round(ax.spines["left"].get_linewidth(), 2),
    }
