"""figpapier : courbes au style « article scientifique » (matplotlib).

Grammaire relevée sur papers_illustrations/ (figures 1 à 5, 35, 37, 38) :
petits multiples alignés, légende commune en tête et sans cadre, titres de
ligne à gauche, moyenne + bande ±σ, frontières de tâches en pointillé, lettres
de panneaux en gras, axes ouverts (ni haut ni droite), étoiles de
significativité, iso-lignes grises en fond, densités grises avec repères
verticaux en tirets.

Usage dans un script de exemples/courbes/ :

    import figpapier as fp
    fp.style()
    fig, axes = fp.figure(2, 3, largeur="double")
    fp.bande(ax, x, moyenne, ecart, fp.Q["rouge"], label="PPO")
    fp.legende_haut(fig, ax.get_legend_handles_labels())
    fp.sauver(fig, "mon-nom")        # mon-nom.{pdf,png,svg} à côté du script

Utilisable depuis n'importe quel projet : le dossier lib/ est déclaré à Python
par ~/.local/lib/python3*/site-packages/diagramme.pth.

Les couleurs Q (séries) et TRIO sont celles de papier.sty (Qvert, Qbleu...).
"""
from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Iterable, Sequence

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np
from cycler import cycler
from matplotlib.lines import Line2D

RACINE = Path(__file__).resolve().parent.parent   # dossier diagramme/

# --- palette (identique aux couleurs Q* de papier.sty) -------------------
Q = {
    "vert": "#4DAF4A", "jaune": "#E9B824", "rouge": "#E4544B", "orange": "#F08A3E",
    "brun": "#8C4A2B", "violet": "#7A5BA8", "magenta": "#B3326B", "bleu": "#2F6DB5",
    "gris": "#9A9A9A",
}
SERIE = [Q[k] for k in ("vert", "jaune", "rouge", "orange", "brun", "violet", "magenta", "bleu")]
# trio contrasté « référence / variante / traitement » (figure 37)
TRIO = ("#2F6DB5", "#A8322D", "#E8922E")
ENCRE, GRIS, GRIS_CLAIR, FOND = "#1A1A1A", "#6B6B6B", "#BDBDBD", "#D9D9D9"

# largeurs usuelles en pouces : colonne d'article, double colonne, page de thèse
LARGEUR = {"colonne": 3.35, "double": 7.0, "page": 6.3}


# --- gabarit Nature (papers/, article 41586-2026-10750) ---------------------
# douze teintes ordonnées du chaud au froid, comme les douze régimes de la fig. 1
NATURE = ["#F28C3A", "#9C2348", "#D6325A", "#DD5DB6", "#9A63AC", "#D6B6DE",
          "#A9C3E3", "#3A8DC4", "#1D5A8A", "#2F7D45", "#4DAA62", "#A8D88E"]
CONTROLE = "#B5B5B5"          # condition témoin (IgG) : gris moyen
# cinq catégories contrastées (phylums des fig. 2, 3 et 5)
CATEGORIES = ["#3FA58A", "#1F4E6B", "#B3A12E", "#C64E9F", "#7B2F3B"]

_VIRGULE = False


def style(taille: float = 7.5, police: str = "Liberation Sans", gabarit: str = "papier",
          virgule: bool = False) -> None:
    """Applique le style (à appeler une fois en tête de script).

    gabarit="nature" : traits de 1,6 pt, marqueurs de 5 pt cerclés, axes de 0,8 pt,
    moustaches à chapeaux ; à compléter par `finir(fig)` qui rogne les axes.
    virgule=True : séparateur décimal français sur les graduations et dans `format_p`."""
    global _VIRGULE
    _VIRGULE = virgule
    if virgule:
        import locale
        locale.setlocale(locale.LC_NUMERIC, "fr_FR.UTF-8")
    mpl.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": [police, "Arial", "Helvetica", "DejaVu Sans"],
        "font.size": taille,
        "axes.titlesize": taille + 0.5,
        "axes.labelsize": taille,
        "xtick.labelsize": taille - 0.5,
        "ytick.labelsize": taille - 0.5,
        "legend.fontsize": taille - 0.5,
        "mathtext.fontset": "custom",
        "mathtext.rm": police,
        "mathtext.it": f"{police}:italic",
        "mathtext.bf": f"{police}:bold",
        "mathtext.sf": police,
        "mathtext.cal": police,          # évite la recherche d'une police « cursive »
        # axes ouverts, traits fins, graduations vers l'extérieur
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.linewidth": 0.6,
        "axes.edgecolor": ENCRE,
        "axes.labelcolor": ENCRE,
        "axes.titlepad": 3.0,
        "axes.labelpad": 2.0,
        "axes.prop_cycle": cycler(color=SERIE),
        "axes.grid": False,
        "grid.color": "#E6E6E6",
        "grid.linewidth": 0.5,
        "xtick.direction": "out",
        "ytick.direction": "out",
        "xtick.major.size": 2.5,
        "ytick.major.size": 2.5,
        "xtick.major.width": 0.6,
        "ytick.major.width": 0.6,
        "xtick.major.pad": 1.5,
        "ytick.major.pad": 1.5,
        "xtick.color": ENCRE,
        "ytick.color": ENCRE,
        "text.color": ENCRE,
        "lines.linewidth": 1.2,
        "lines.markersize": 3.5,
        "legend.frameon": False,
        "legend.handlelength": 1.6,
        "legend.handletextpad": 0.4,
        "legend.columnspacing": 1.3,
        "legend.borderaxespad": 0.2,
        "figure.dpi": 150,
        "savefig.dpi": 300,
        "savefig.bbox": "tight",
        "savefig.pad_inches": 0.03,
        "pdf.fonttype": 42,     # polices embarquées (texte sélectionnable)
        "ps.fonttype": 42,
        "svg.fonttype": "none",
        "axes.formatter.use_locale": virgule,
    })
    if gabarit == "nature":
        mpl.rcParams.update({
            "axes.linewidth": 0.8,
            "xtick.major.width": 0.8,
            "ytick.major.width": 0.8,
            "xtick.major.size": 3.0,
            "ytick.major.size": 3.0,
            "lines.linewidth": 1.6,
            "lines.markersize": 5.0,
            "lines.markeredgewidth": 0.6,
            "errorbar.capsize": 2.2,
            "axes.prop_cycle": cycler(color=NATURE),
            "legend.handlelength": 1.8,
            "legend.labelspacing": 0.35,
        })


def figure(nl: int = 1, nc: int = 1, largeur: str | float = "double",
           hauteur: float | None = None, **kw):
    """Grille de petits multiples. Hauteur par défaut : 1,45 po par ligne."""
    l = LARGEUR.get(largeur, largeur) if isinstance(largeur, str) else largeur
    h = hauteur if hauteur is not None else 1.45 * nl
    kw.setdefault("constrained_layout", True)
    return plt.subplots(nl, nc, figsize=(l, h), **kw)


# --- habillage --------------------------------------------------------------
def lettre(ax, s: str, x: float = -0.16, y: float = 1.04, taille: float | None = None) -> None:
    """Lettre de panneau en gras (a, b, c) en haut à gauche, hors du cadre."""
    t = taille or mpl.rcParams["font.size"] + 3
    ax.text(x, y, s, transform=ax.transAxes, fontsize=t, fontweight="bold",
            va="bottom", ha="left")


def titre_ligne(ax, texte: str, x: float = -0.32) -> None:
    """Titre de ligne vertical à gauche d'une rangée (« Two tasks / physics »)."""
    ax.text(x, 0.5, texte, transform=ax.transAxes, rotation=90,
            va="center", ha="center", fontsize=mpl.rcParams["font.size"])


def poignee(couleur: str, label: str, marker: str | None = None, ls: str = "-",
            lw: float = 1.6) -> Line2D:
    """Entrée de légende construite à la main (trait et/ou marqueur)."""
    return Line2D([], [], color=couleur, marker=marker, ls=ls, lw=lw, label=label,
                  markersize=4)


def legende_haut(fig, poignees, etiquettes: Sequence[str] | None = None,
                 ncol: int | None = None, y: float = 1.0, **kw):
    """Légende commune centrée au-dessus de la figure, sur une ligne, sans cadre.

    `poignees` accepte une liste de Line2D ou le couple renvoyé par
    `ax.get_legend_handles_labels()`."""
    if isinstance(poignees, tuple) and len(poignees) == 2:
        poignees, etiquettes = poignees
    if etiquettes is None:
        etiquettes = [p.get_label() for p in poignees]
    return fig.legend(poignees, etiquettes, loc="lower center", bbox_to_anchor=(0.5, y),
                      ncol=ncol or len(etiquettes), frameon=False, **kw)


def ouvrir(ax, gauche: bool = True, bas: bool = True) -> None:
    """Retire aussi l'axe gauche ou bas (panneaux de petits multiples internes)."""
    ax.spines["left"].set_visible(gauche)
    ax.spines["bottom"].set_visible(bas)
    if not gauche:
        ax.tick_params(left=False, labelleft=False)
    if not bas:
        ax.tick_params(bottom=False, labelbottom=False)


# --- tracés ------------------------------------------------------------------
def bande(ax, x, moyenne, ecart, couleur: str, label: str | None = None,
          alpha: float = 0.2, **kw):
    """Moyenne en trait plein + bande ±écart de la même teinte."""
    (ligne,) = ax.plot(x, moyenne, color=couleur, label=label, **kw)
    ax.fill_between(x, np.asarray(moyenne) - ecart, np.asarray(moyenne) + ecart,
                    color=couleur, alpha=alpha, lw=0)
    return ligne


def frontieres(ax, xs: Iterable[float], couleur: str = GRIS_CLAIR) -> None:
    """Frontières de tâches / d'époques : verticales fines en tirets."""
    for x in xs:
        ax.axvline(x, color=couleur, lw=0.5, ls=(0, (3, 2)), zorder=0)


def zone(ax, x0: float, x1: float, couleur: str = "#F2F2F2") -> None:
    """Fond gris d'une phase (ex. période d'évaluation, figure 4)."""
    ax.axvspan(x0, x1, color=couleur, lw=0, zorder=-1)


def etoiles(p: float) -> str:
    """Notation usuelle de significativité."""
    return "***" if p < 1e-3 else "**" if p < 1e-2 else "*" if p < 0.05 else ""


def point_ic(ax, y: float, m: float, bas: float, haut: float, couleur: str,
             marker: str = "o", plein: bool = True, taille: float = 4.0, **kw):
    """Point + intervalle de confiance horizontal à moustaches (forest plot)."""
    face = couleur if plein else "white"
    return ax.errorbar([m], [y], xerr=[[m - bas], [haut - m]], fmt=marker, color=couleur,
                       mfc=face, mec=couleur, ms=taille, elinewidth=1.0, capsize=2.2,
                       capthick=1.0, **kw)


def kde(ax, donnees, grille, couleur: str = FOND, bord: str = GRIS, largeur=None):
    """Densité estimée remplie en gris avec contour (figure 37 f)."""
    from scipy.stats import gaussian_kde
    d = gaussian_kde(donnees, bw_method=largeur)(grille)
    ax.fill_between(grille, d, color=couleur, lw=0)
    ax.plot(grille, d, color=bord, lw=0.9)
    return d


def repere(ax, x: float, couleur: str, **kw) -> None:
    """Repère vertical en tirets épais (moyenne d'une condition sur une densité)."""
    kw.setdefault("lw", 1.3)
    ax.axvline(x, color=couleur, ls=(0, (4, 2.5)), **kw)


def violon(ax, series, positions, couleurs, largeur: float = 0.7):
    """Violons à fond clair et bord épais de la couleur + moyenne ± erreur (fig. 38)."""
    parts = ax.violinplot(series, positions=positions, widths=largeur,
                          showextrema=False, showmeans=False)
    for corps, c in zip(parts["bodies"], couleurs):
        corps.set_facecolor(mpl.colors.to_rgba(c, 0.35))
        corps.set_edgecolor(c)
        corps.set_linewidth(1.6)
        corps.set_alpha(None)
    for s, p in zip(series, positions):
        m, e = np.mean(s), np.std(s) / np.sqrt(len(s)) * 1.96
        ax.errorbar([p], [m], yerr=[e], fmt="o", color=ENCRE, ms=3, capsize=2, lw=1)
    return parts


def boites(ax, series, etiquettes, couleur: str = "#92C5DE"):
    """Boîtes à moustaches pleines, médiane fine, sans valeurs extrêmes (fig. 35 c)."""
    return ax.boxplot(series, tick_labels=etiquettes, patch_artist=True, widths=0.55,
                      showfliers=False,
                      boxprops=dict(facecolor=couleur, edgecolor=GRIS, lw=0.8),
                      medianprops=dict(color=GRIS, lw=1.0),
                      whiskerprops=dict(color=GRIS, lw=0.8),
                      capprops=dict(color=GRIS, lw=0.8))


def isolignes(ax, f, xlim, ylim, niveaux, couleur: str = "#DADADA", n: int = 200):
    """Iso-lignes grises de f(x, y) en fond (ex. iso-EDP, iso-compromis, fig. 1)."""
    X, Y = np.meshgrid(np.linspace(*xlim, n), np.linspace(*ylim, n))
    return ax.contour(X, Y, f(X, Y), levels=niveaux, colors=couleur,
                      linewidths=0.7, zorder=0)


# =============================================================================
#  Gabarit Nature : axes rognés, points + moyenne ± SEM, crochets de P,
#  barres + points, bulles, barres empilées, volcan, heatmap divergente,
#  paires avant/après, ellipses, titres de groupe.
#  Références : papers/41586_2026_10750_Fig1..5.
# =============================================================================
def _num(texte: str) -> str:
    return texte.replace(".", ",") if _VIRGULE else texte


def format_p(p: float, decimales: int | None = None) -> str:
    """P exact à trois chiffres significatifs : « 0.0044 », « 5.5 × 10⁻⁵ », « 10⁻⁵ ».

    decimales=3 : arrondi fixe (« 0.002 ») tant que P ≥ 10⁻³, comme au-dessus des courbes."""
    if decimales is not None and p >= 10 ** -decimales:
        return _num(f"{p:.{decimales}f}")
    if p >= 1e-3:
        return _num(f"{p:.3g}")
    exp = int(np.floor(np.log10(p)))
    mant = p / 10 ** exp
    if round(mant, 1) == 1.0:
        return f"10$^{{{exp}}}$"
    return _num(f"{mant:.1f}") + f" × 10$^{{{exp}}}$"


def rogner(ax, decalage: float = 4.0, x: bool = True, y: bool = True) -> None:
    """Épines limitées aux graduations extrêmes et décollées du coin (style Prism/Nature).

    À appeler quand les limites sont définitives (ou via `finir`). Décaler une épine
    recrée les graduations : on mémorise puis on réapplique l'inclinaison des étiquettes."""
    garde = []
    for axe in (ax.xaxis, ax.yaxis):
        lab = axe.get_ticklabels()
        if lab:
            garde.append((axe, lab[0].get_rotation(), lab[0].get_horizontalalignment(),
                          lab[0].get_rotation_mode(), lab[0].get_fontstyle()))
    for cote, faire, axe, lim in (("bottom", x, ax.xaxis, ax.get_xlim()),
                                  ("left", y, ax.yaxis, ax.get_ylim())):
        sp = ax.spines[cote]
        if not sp.get_visible():
            continue
        sp.set_position(("outward", decalage))
        if not faire:
            continue
        lo, hi = min(lim), max(lim)
        t = [v for v in axe.get_majorticklocs() if lo - 1e-9 <= v <= hi + 1e-9]
        if len(t) >= 2:
            sp.set_bounds(t[0], t[-1])
    for axe, rot, ha, mode, fstyle in garde:
        for lab in axe.get_ticklabels():
            lab.set_rotation(rot)
            lab.set_horizontalalignment(ha)
            lab.set_rotation_mode(mode)
            lab.set_fontstyle(fstyle)


def finir(fig, decalage: float = 4.0, exclure: Sequence = ()) -> None:
    """Rogne tous les axes d'une figure (sauf ceux de `exclure`, ex. cartes, ACP encadrées)."""
    for ax in fig.get_axes():
        if ax in exclure or not ax.axison:
            continue
        rogner(ax, decalage)


def _essaim(vals, pas: float, tol: float):
    """Décalages horizontaux d'un essaim (beeswarm) : pas de recouvrement à `tol` près."""
    vals = np.asarray(vals, float)
    xs = np.zeros(vals.size)
    places: list[tuple[float, float]] = []
    for i in np.argsort(vals):
        k = 0
        while True:
            off = 0.0 if k == 0 else ((k + 1) // 2) * pas * (1 if k % 2 else -1)
            if all(abs(off - xo) >= pas * 0.999 or abs(vals[i] - vo) >= tol for xo, vo in places):
                break
            k += 1
        xs[i] = off
        places.append((off, vals[i]))
    return xs


def points_moyenne(ax, series, positions, couleurs, pas: float = 0.07, tol: float | None = None,
                   taille: float = 16, largeur: float = 0.42, erreur: str = "sem",
                   bord: str = ENCRE):
    """Points individuels en essaim + trait épais de moyenne + moustaches SEM (fig. 3 b-h).

    `couleurs[i]` : une couleur pour tout le groupe ou une liste (une par point)."""
    if tol is None:
        tout = np.concatenate([np.asarray(v, float) for v in series])
        tol = (tout.max() - tout.min()) * 0.035 or 1.0
    for v, x0, c in zip(series, positions, couleurs):
        v = np.asarray(v, float)
        dx = _essaim(v, pas, tol)
        ax.scatter(x0 + dx, v, s=taille, c=c if not isinstance(c, str) else [c] * v.size,
                   edgecolors=bord, linewidths=0.5, zorder=3, clip_on=False)
        m = v.mean()
        e = v.std(ddof=1) / np.sqrt(v.size) if erreur == "sem" else v.std(ddof=1)
        ax.plot([x0 - largeur / 2, x0 + largeur / 2], [m, m], color=ENCRE, lw=1.6,
                zorder=4, solid_capstyle="butt")
        ax.errorbar([x0], [m], yerr=[e], color=ENCRE, lw=1.0, capsize=largeur * 9,
                    capthick=1.0, zorder=4)


def barres_points(ax, series, positions, couleurs, largeur: float = 0.62, pas: float = 0.06,
                  taille: float = 14):
    """Barre de moyenne (bord noir) + SEM + points individuels (fig. 4 c, 5 f)."""
    tout = np.concatenate([np.asarray(v, float) for v in series])
    tol = (tout.max() - tout.min()) * 0.035 or 1.0
    for v, x0, c in zip(series, positions, couleurs):
        v = np.asarray(v, float)
        m, e = v.mean(), v.std(ddof=1) / np.sqrt(v.size)
        ax.bar(x0, m, width=largeur, color=c, edgecolor=ENCRE, linewidth=0.8, zorder=1)
        ax.errorbar([x0], [m], yerr=[e], color=ENCRE, lw=0.9, capsize=3, zorder=2)
        ax.scatter(x0 + _essaim(v, pas, tol), v, s=taille, c=[c] * v.size, edgecolors=ENCRE,
                   linewidths=0.5, zorder=3, clip_on=False)


def crochet(ax, x1: float, x2: float, y: float, p: float | None = None, texte: str | None = None,
            pieds: tuple[float, float] | None = None, h: float | None = None,
            taille: float | None = None) -> None:
    """Crochet de comparaison avec P exact au-dessus (pieds de longueurs libres, fig. 3 b)."""
    if h is None:
        lo, hi = ax.get_ylim()
        h = (hi - lo) * 0.04
    b1, b2 = pieds if pieds is not None else (y - h, y - h)
    ax.plot([x1, x1, x2, x2], [b1, y, y, b2], color=ENCRE, lw=0.7, clip_on=False,
            solid_joinstyle="miter")
    ax.annotate(texte if texte is not None else format_p(p), ((x1 + x2) / 2, y),
                xytext=(0, 1.5), textcoords="offset points", ha="center", va="bottom",
                fontsize=taille or mpl.rcParams["font.size"], annotation_clip=False)


def courbe_erreur(ax, x, moyenne, erreur, couleur: str, label: str | None = None,
                  marker: str = "o", ls="-", **kw):
    """Trait + marqueurs pleins + moustaches à chapeaux de la même teinte (fig. 1 c, 4 b)."""
    kw.setdefault("ms", mpl.rcParams["lines.markersize"])
    return ax.errorbar(x, moyenne, yerr=erreur, color=couleur, marker=marker, ls=ls,
                       mfc=couleur, mec=couleur, ecolor=couleur, elinewidth=0.9, capthick=0.9,
                       label=label, **kw)


def p_points(ax, xs, ys, ps, decalage: float = 4.0, decimales: int | None = 3) -> None:
    """Écrit le P au-dessus de points choisis d'une courbe (fig. 2 f, 4 b)."""
    for x, y, p in zip(xs, ys, ps):
        ax.annotate(format_p(p, decimales), (x, y), xytext=(0, decalage), textcoords="offset points",
                    ha="center", va="bottom", fontsize=mpl.rcParams["font.size"] - 0.5)


def titre_groupe(axes, texte: str, ecart: float = 3.0, italique: bool = False) -> None:
    """Titre commun à plusieurs panneaux, filet horizontal dessous (« Before tumour injection »).

    Calculé au moment du dessin à partir des boîtes réelles des axes (titres compris)."""
    from matplotlib.transforms import Bbox

    axes = list(axes)
    fig = axes[0].figure

    def boite(renderer):
        bb = Bbox.union([a.get_tightbbox(renderer) for a in axes])
        x0 = min(a.get_window_extent(renderer).x0 for a in axes)
        x1 = max(a.get_window_extent(renderer).x1 for a in axes)
        pad = ecart * fig.dpi / 72
        return Bbox.from_extents(x0, bb.y0, x1, bb.y1 + pad)

    fig.add_artist(mpl.text.Annotation("", (1, 1), xycoords=boite, xytext=(0, 1),
                                       textcoords=boite,
                                       arrowprops=dict(arrowstyle="-", lw=0.7, color=ENCRE,
                                                       shrinkA=0, shrinkB=0)))
    fig.add_artist(mpl.text.Annotation(texte, (0.5, 1), xycoords=boite, xytext=(0, 2),
                                       textcoords="offset points", ha="center", va="bottom",
                                       style="italic" if italique else "normal"))


def bulles(ax, valeurs, pvaleurs, lignes, colonnes, cmap: str = "viridis",
           vmin: float = -0.8, vmax: float = 0.8, taille_max: float = 210, taille_min: float = 4):
    """Matrice de bulles : couleur = coefficient, aire = −log10 P (fig. 1 h).

    Renvoie le nuage (pour `fig.colorbar`)."""
    valeurs, pvaleurs = np.asarray(valeurs, float), np.asarray(pvaleurs, float)
    n, m = valeurs.shape
    jj, ii = np.meshgrid(np.arange(m), np.arange(n))
    force = np.clip(-np.log10(pvaleurs) / 3.0, 0, 1)            # P = 0,001 -> taille maxi
    tailles = taille_min + (taille_max - taille_min) * force
    nuage = ax.scatter(jj.ravel(), ii.ravel(), s=tailles.ravel(), c=valeurs.ravel(), cmap=cmap,
                       vmin=vmin, vmax=vmax, edgecolors=ENCRE, linewidths=0.4, zorder=3)
    ax.set_xticks(range(m), colonnes, rotation=90)
    ax.set_yticks(range(n), lignes)
    ax.set_xlim(-0.6, m - 0.4)
    ax.set_ylim(n - 0.4, -0.6)
    ax.tick_params(length=0)
    return nuage


def bloc_lignes(ax, i0: float, i1: float, texte: str, x: float = 1.01,
                largeur_texte: float = 0.025) -> None:
    """Filet vertical à droite d'un bloc de lignes [i0, i1] avec libellé vertical
    (« Baseline (15 weeks) » / « End-point », fig. 1 h)."""
    from matplotlib.transforms import blended_transform_factory
    tr = blended_transform_factory(ax.transAxes, ax.transData)
    ax.plot([x, x], [i0 - 0.4, i1 + 0.4], color=ENCRE, lw=0.8, transform=tr, clip_on=False)
    ax.text(x + largeur_texte, (i0 + i1) / 2, texte, transform=tr, rotation=90,
            ha="center", va="center", rotation_mode="anchor")


def legende_tailles(ax, ps=(0.05, 0.01, 0.001), titre: str = "P", taille_max: float = 210,
                    taille_min: float = 4, **kw):
    """Légende des aires de `bulles` (cercles vides, comme la fig. 1 h)."""
    poignees = []
    for p in ps:
        s = taille_min + (taille_max - taille_min) * min(-np.log10(p) / 3.0, 1)
        poignees.append(ax.scatter([], [], s=s, facecolors="none", edgecolors=ENCRE, lw=0.6))
    etiq = ["<" + _num(f"{p:g}") for p in ps]
    kw.setdefault("labelspacing", 1.2)
    kw.setdefault("borderpad", 0.6)
    return ax.legend(poignees, etiq, title=titre, frameon=False, **kw)


def barres_empilees(ax, parts, couleurs, etiquettes=None, positions=None, largeur: float = 0.86):
    """Barres empilées à 100 % (une colonne par échantillon), sans bord (fig. 2 a-b).

    `parts` : tableau (catégories × échantillons)."""
    parts = np.asarray(parts, float)
    x = np.arange(parts.shape[1]) if positions is None else np.asarray(positions)
    bas = np.zeros(parts.shape[1])
    for k, (ligne, c) in enumerate(zip(parts, couleurs)):
        ax.bar(x, ligne, bottom=bas, width=largeur, color=c, lw=0,
               label=None if etiquettes is None else etiquettes[k])
        bas += ligne
    return x


def bandeau_degrade(ax, texte: str, y0: float = 1.03, h: float = 0.09,
                    couleur: str = "#D4D4D4", vers_droite: bool = True) -> None:
    """Coin gris décroissant au-dessus de l'axe, avec son libellé (« Metabolic score », fig. 2 a)."""
    from matplotlib.patches import Polygon
    pts = [(0, y0), (0, y0 + h), (1, y0)] if vers_droite else [(0, y0), (1, y0 + h), (1, y0)]
    ax.add_patch(Polygon(pts, closed=True, transform=ax.transAxes, color=couleur, lw=0,
                         clip_on=False))
    ax.text(0.01 if vers_droite else 0.99, y0 + h * 0.45, texte, transform=ax.transAxes,
            ha="left" if vers_droite else "right", va="center",
            fontsize=mpl.rcParams["font.size"] - 0.5)


def heatmap_divergente(ax, valeurs, lignes, cmap="PiYG_r", vmax: float | None = None,
                       groupes: Sequence[tuple[str, int]] = (), separations: Sequence[int] = ()):
    """Heatmap divergente à cases séparées par des filets blancs (fig. 5 n).

    `groupes` : [(libellé, nb de colonnes)...] titrés au-dessus avec un filet chacun ;
    `separations` : indices de lignes avant lesquels laisser un blanc."""
    valeurs = np.asarray(valeurs, float)
    vmax = vmax or np.nanmax(np.abs(valeurs))
    n, m = valeurs.shape
    im = ax.pcolormesh(np.arange(m + 1), np.arange(n + 1), valeurs, cmap=cmap, vmin=-vmax,
                       vmax=vmax, edgecolors="white", linewidth=0.8)
    ax.set_ylim(n, 0)
    ax.set_yticks(np.arange(n) + 0.5, lignes)
    ax.set_xticks([])
    ax.tick_params(length=0)
    for sp in ax.spines.values():
        sp.set_visible(False)
    for i in separations:
        ax.axhline(i, color="white", lw=5)
    debut = 0
    for libelle, k in groupes:
        ax.plot([debut + 0.15, debut + k - 0.15], [-0.25, -0.25], color=ENCRE, lw=0.8,
                clip_on=False)
        ax.text(debut + k / 2, -0.4, libelle, ha="center", va="bottom")
        debut += k
    return im


def volcan(ax, lfc, logp, seuil_p: float = 0.05, seuil_lfc: float = 0.0,
           couleurs=("#2E6F7E", "#8A5BA8"), etiquettes: dict | None = None, taille: float = 9):
    """Volcan : log2 FC contre −log10 P ; points significatifs colorés et nommés,
    seuils en pointillés, effectifs « n Down / n Up » dans les coins (fig. 5 w)."""
    lfc, logp = np.asarray(lfc, float), np.asarray(logp, float)
    lim = -np.log10(seuil_p)
    bas = (logp >= lim) & (lfc < -seuil_lfc)
    haut = (logp >= lim) & (lfc > seuil_lfc)
    autres = ~(bas | haut)
    ax.scatter(lfc[autres], logp[autres], s=taille, c=ENCRE, lw=0, zorder=2)
    ax.scatter(lfc[bas], logp[bas], s=taille * 1.6, c=couleurs[0], lw=0, zorder=3)
    ax.scatter(lfc[haut], logp[haut], s=taille * 1.6, c=couleurs[1], lw=0, zorder=3)
    for v in (-seuil_lfc, seuil_lfc) if seuil_lfc else (0,):
        ax.axvline(v, color=GRIS, lw=0.6, ls=(0, (1, 1.5)), zorder=1)
    ax.axhline(lim, color=GRIS, lw=0.6, ls=(0, (1, 1.5)), zorder=1)
    ax.text(0.02, 0.97, f"{bas.sum()} en baisse", transform=ax.transAxes, color=couleurs[0],
            ha="left", va="top")
    ax.text(0.98, 0.97, f"{haut.sum()} en hausse", transform=ax.transAxes, color=couleurs[1],
            ha="right", va="top")
    # noms rangés en colonne à côté du groupe coloré, espacés, reliés par un trait fin
    etiquettes = etiquettes or {}
    ecart = 0.075 * (logp.max() - logp.min())
    for signe, masque in ((1, haut), (-1, bas)):
        choix = sorted(((n, i) for n, i in etiquettes.items() if np.sign(lfc[i]) == signe),
                       key=lambda t: -logp[t[1]])
        if not choix:
            continue
        x_txt = (lfc[masque].max() + 0.25) if signe > 0 else (lfc[masque].min() - 0.25)
        y_txt = logp[choix[0][1]]
        for nom, i in choix:
            y_txt = min(y_txt, logp[i])
            ax.annotate(nom, (lfc[i], logp[i]), xytext=(x_txt, y_txt), textcoords="data",
                        ha="left" if signe > 0 else "right", va="center",
                        fontsize=mpl.rcParams["font.size"] - 0.5,
                        arrowprops=dict(arrowstyle="-", lw=0.4, color=GRIS, shrinkA=1,
                                        shrinkB=2))
            y_txt -= ecart
    return bas, haut


def paires(ax, avant, apres, couleur: str, x=(0, 1), taille: float = 16) -> None:
    """Mesures appariées avant/après reliées par un trait (fig. 4 j-k)."""
    for a, b in zip(avant, apres):
        ax.plot(x, [a, b], color=ENCRE, lw=0.8, zorder=1)
    ax.scatter([x[0]] * len(avant), avant, s=taille, c=couleur, edgecolors=ENCRE, lw=0.5,
               zorder=2)
    ax.scatter([x[1]] * len(apres), apres, s=taille, c=couleur, edgecolors=ENCRE, lw=0.5,
               zorder=2)


def ellipse(ax, x, y, n_std: float = 2.0, **kw):
    """Ellipse de dispersion (covariance) d'un nuage, pleine et transparente (fig. 5 a)."""
    from matplotlib.patches import Ellipse
    cov = np.cov(x, y)
    val, vec = np.linalg.eigh(cov)
    ordre = val.argsort()[::-1]
    val, vec = val[ordre], vec[:, ordre]
    angle = np.degrees(np.arctan2(vec[1, 0], vec[0, 0]))
    kw.setdefault("lw", 0)
    e = Ellipse((np.mean(x), np.mean(y)), 2 * n_std * np.sqrt(val[0]),
                2 * n_std * np.sqrt(val[1]), angle=angle, **kw)
    ax.add_patch(e)
    return e


def _dossier_par_defaut() -> Path:
    """$FIGPAPIER_SORTIE, sinon le dossier du script lancé, sinon le dossier courant."""
    env = os.environ.get("FIGPAPIER_SORTIE")
    if env:
        return Path(env)
    script = getattr(sys.modules.get("__main__"), "__file__", None)
    return Path(script).resolve().parent if script else Path.cwd()


def sauver(fig, nom: str, formats: Sequence[str] = ("pdf", "png", "svg"),
           dossier: str | Path | None = None) -> None:
    """Écrit <dossier>/<nom>.<fmt> (PNG à 300 dpi, fond blanc).

    Dossier : argument `dossier`, sinon variable FIGPAPIER_SORTIE, sinon le
    dossier du script appelant (dossier courant dans un notebook)."""
    cible = Path(dossier) if dossier is not None else _dossier_par_defaut()
    cible.mkdir(parents=True, exist_ok=True)
    for fmt in formats:
        chemin = cible / f"{nom}.{fmt}"
        fig.savefig(chemin, facecolor="white")
        try:
            affiche = chemin.resolve().relative_to(Path.cwd())
        except ValueError:
            affiche = chemin.resolve()
        print(f"{fmt.upper():4} {affiche}")
    plt.close(fig)
