"""Forest plot + haltères : effet de trois stratégies de plafonnement par modèle.

(a) énergie relative à « sans plafond » : points par graine en fond, moyenne et
    IC 95 %, référence verticale à 1, ratio moyen et étoiles à droite (fig. 3) ;
(b) surcoût en temps : haltères (trait gris entre extrêmes) + IC (fig. 37 a-b).
Séparateur pointillé entre familles (CNN / Transformers). Données synthétiques.
"""
import sys
from pathlib import Path

import numpy as np
from matplotlib.transforms import blended_transform_factory
from scipy import stats

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "lib"))
import figpapier as fp  # noqa: E402

fp.style()
rng = np.random.default_rng(11)

MODELES = ["ResNet-50", "VGG-16", "MobileNetV3", "ViT-B/16", "BERT-base", "GPT-2 small"]
METHODES = [("Plafond fixe 200 W", fp.TRIO[0], "s"),
            ("Profilage exhaustif", fp.TRIO[1], "D"),
            ("Plafond prédit (GNN)", fp.TRIO[2], "o")]
# effets moyens (énergie relative, surcoût temps en %) par méthode
EFFET_E = np.array([[0.86, 0.80, 0.97, 0.90, 0.88, 0.91],
                    [0.80, 0.76, 0.90, 0.82, 0.81, 0.84],
                    [0.82, 0.77, 0.92, 0.83, 0.82, 0.86]])
EFFET_T = np.array([[14, 18, 3, 11, 12, 9],
                    [6, 9, 2, 7, 6, 5],
                    [7, 10, 2, 8, 7, 6]], dtype=float)
GRAINES, DECAL = 8, (0.24, 0.0, -0.24)

fig, (axa, axb) = fp.figure(1, 2, largeur="double", hauteur=2.75,
                            gridspec_kw={"width_ratios": [1.35, 1]})
ys = np.arange(len(MODELES))[::-1]
moy_t = np.zeros_like(EFFET_T)

for k, (nom, c, mk) in enumerate(METHODES):
    for i, y in enumerate(ys):
        e = EFFET_E[k, i] + rng.normal(0, 0.025, GRAINES)
        t = EFFET_T[k, i] + rng.normal(0, 1.6, GRAINES)
        yy = y + DECAL[k]
        axa.scatter(e, yy + rng.uniform(-0.06, 0.06, GRAINES), s=5, color=c, alpha=0.35,
                    lw=0, zorder=1)
        ic_e = stats.t.interval(0.95, GRAINES - 1, e.mean(), stats.sem(e))
        fp.point_ic(axa, yy, e.mean(), *ic_e, c, marker=mk, zorder=3)
        moy_t[k, i] = t.mean()
        ic_t = stats.t.interval(0.95, GRAINES - 1, t.mean(), stats.sem(t))
        fp.point_ic(axb, y, t.mean(), *ic_t, c, marker=mk, zorder=3)
        if k == 2:   # ratio + étoiles du test t contre 1 pour la méthode proposée
            p = stats.ttest_1samp(e, 1.0).pvalue
            axa.text(1.02, y, f"×{e.mean():.2f} {fp.etoiles(p)}",
                     transform=blended_transform_factory(axa.transAxes, axa.transData),
                     va="center", ha="left", color=c, fontsize=7)

# haltères : trait gris entre la plus petite et la plus grande moyenne
for i, y in enumerate(ys):
    axb.plot([moy_t[:, i].min(), moy_t[:, i].max()], [y, y], color=fp.FOND, lw=2.2,
             zorder=0, solid_capstyle="round")

for ax in (axa, axb):
    ax.set_yticks(ys, MODELES)
    ax.set_ylim(-0.6, len(MODELES) - 0.4)
    ax.axhline(2.5, color=fp.GRIS, lw=0.6, ls=(0, (1, 2)))           # CNN | Transformers
    ax.tick_params(axis="y", length=0)
    ax.spines["left"].set_visible(False)

axa.axvline(1.0, color=fp.GRIS_CLAIR, lw=1.0, zorder=0)
axa.text(1.0, len(MODELES) - 0.45, "sans plafond", ha="center", va="bottom",
         color=fp.GRIS, fontsize=6.5)
axa.set_xlabel("Énergie relative à « sans plafond » (×) ↓")
axa.set_xlim(0.68, 1.06)
axb.set_xlabel("Surcoût en temps (%) ↓")
axb.set_yticklabels([])
axb.set_xlim(-1, 22)
fp.lettre(axa, "a", x=-0.28)
fp.lettre(axb, "b", x=-0.06)

fp.legende_haut(fig, [fp.poignee(c, n, marker=m, ls="none") for n, c, m in METHODES])
fp.sauver(fig, "courbe-forest")
