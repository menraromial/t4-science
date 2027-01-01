"""Compromis énergie / temps et validation d'un prédicteur.

(a) un panneau par modèle : croix d'erreur (moyenne ± écart-type sur les deux
    axes) par méthode, iso-lignes grises du produit énergie x délai (EDP) en
    fond, iso-ligne de la référence foncée passant par le cercle « sans
    plafond » (figure 1) ;
(b) prédit contre mesuré, coloré par famille, diagonale en tirets, ρ de
    Spearman en coin, légende sous l'axe sur deux lignes (figure 3, droite).
Données synthétiques (graine fixe).
"""
import sys
from pathlib import Path

import numpy as np
from matplotlib.lines import Line2D
from scipy import stats

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "lib"))
import figpapier as fp  # noqa: E402

fp.style()
rng = np.random.default_rng(5)

fig = fp.figure(largeur="double", hauteur=2.25)[0]
fig.clf()
gauche, droite = fig.subfigures(1, 2, width_ratios=[3, 1.25])
axes = gauche.subplots(1, 3, sharey=True)

METHODES = [("Plafond fixe", fp.Q["bleu"], (1.22, 0.86)),
            ("DVFS", fp.Q["vert"], (1.10, 0.93)),
            ("Profilage", fp.Q["violet"], (1.07, 0.82)),
            ("GNN (nous)", fp.Q["orange"], (1.08, 0.83))]
MODELES = {"ResNet-50": 0.0, "VGG-16": -0.03, "BERT-base": 0.02}

for ax, (modele, d) in zip(axes, MODELES.items()):
    fp.isolignes(ax, lambda t, e: t * e, (0.85, 1.4), (0.7, 1.1),
                 niveaux=np.arange(0.6, 1.5, 0.1))
    t = np.linspace(0.88, 1.38, 50)
    ax.plot(t, 1 / t, color="#555555", lw=1.1, zorder=1)          # EDP de la référence
    ax.scatter([1], [1], s=55, facecolor="#DDDDDD", edgecolor="#555555", lw=0.9, zorder=4)
    for nom, c, (mt, me) in METHODES:
        tt = mt + d + rng.normal(0, 0.03, 6)
        ee = me + d + rng.normal(0, 0.025, 6)
        ax.errorbar(tt.mean(), ee.mean(), xerr=tt.std(), yerr=ee.std(), fmt="none",
                    ecolor=c, elinewidth=1.4, zorder=3)
    ax.set_title(modele)
    ax.set_xlim(0.9, 1.35)
    ax.set_ylim(0.72, 1.06)
    ax.set_xlabel("Temps relatif")
axes[0].set_ylabel("Énergie relative ↓")
fp.lettre(axes[0], "a", x=-0.38, y=1.02)
gauche.legend([fp.poignee(c, n, ls="-") for n, c, _ in METHODES]
              + [Line2D([], [], marker="o", ls="none", ms=6, mfc="#DDDDDD", mec="#555555")],
              [n for n, _, _ in METHODES] + ["sans plafond"],
              loc="lower center", bbox_to_anchor=(0.5, 1.0), ncol=5)

# ---------------- (b) prédit contre mesuré ----------------
axb = droite.subplots()
FAMILLES = [("CNN", fp.Q["vert"]), ("Transformer", fp.Q["rouge"]), ("RNN", fp.Q["violet"]),
            ("GNN", fp.Q["jaune"])]
tout_m, tout_p = [], []
for nom, c in FAMILLES:
    m = rng.uniform(5, 95, 12)
    p = m * rng.normal(1.0, 0.08, m.size) + rng.normal(0, 3, m.size)
    axb.scatter(m, p, s=10, color=c, lw=0, label=nom, zorder=3)
    tout_m.append(m)
    tout_p.append(p)
rho = stats.spearmanr(np.concatenate(tout_m), np.concatenate(tout_p)).statistic
axb.plot([0, 100], [0, 100], color=fp.GRIS_CLAIR, ls=(0, (3, 2)), lw=0.8, zorder=1)
axb.text(0.97, 0.05, f"Spearman $\\rho$ = {rho:.2f}\nMAPE 7,4 %", transform=axb.transAxes,
         ha="right", va="bottom", fontsize=6.8)
axb.set_xlim(0, 100)
axb.set_ylim(0, 110)
axb.set_xlabel("Énergie mesurée (kJ)")
axb.set_ylabel("Énergie prédite (kJ)")
axb.legend(loc="upper center", bbox_to_anchor=(0.5, -0.3), ncol=2, handletextpad=0.1,
           markerscale=1.2)
fp.lettre(axb, "b", x=-0.3, y=1.02)

fp.sauver(fig, "courbe-compromis")
