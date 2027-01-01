"""Petits multiples : 3 métriques x 3 modèles, une série par plafond de puissance.

Grammaire des figures 4 et 5 de papers_illustrations : légende commune en tête,
titres de colonnes, métriques en ordonnée de la première colonne seulement
(avec la flèche ↑/↓ du « mieux »), moyenne ± écart-type sur 5 graines,
frontières d'époques en tirets fins. Données synthétiques (graine fixe).
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "lib"))
import figpapier as fp  # noqa: E402

fp.style()
rng = np.random.default_rng(7)

MODELES = {"ResNet-50": 268, "VGG-16": 292, "BERT-base": 236}      # puissance libre (W)
PLAFONDS = [("sans plafond", None, fp.Q["rouge"]), ("250 W", 250, fp.Q["orange"]),
            ("200 W", 200, fp.Q["violet"]), ("150 W", 150, fp.Q["vert"])]
EPOQUES = np.arange(1, 21)
GRAINES = 5

fig, axes = fp.figure(3, 3, largeur="double", hauteur=4.1, sharex=True, sharey="row")

for j, (modele, p_libre) in enumerate(MODELES.items()):
    for nom, cap, couleur in PLAFONDS:
        p_eff = p_libre if cap is None else min(cap, p_libre)
        ralenti = (p_libre / p_eff) ** 0.55                     # la durée croît sous plafond
        # puissance mesurée par époque et par graine
        p = p_eff * (1 - 0.04 * np.exp(-EPOQUES / 3))[None, :] \
            + rng.normal(0, 4, (GRAINES, EPOQUES.size))
        debit = 1000 / ralenti * (1 + 0.02 * np.log(EPOQUES))[None, :] \
            + rng.normal(0, 18, (GRAINES, EPOQUES.size))
        e_epoque = p * 120 * ralenti / 1000                       # kJ, 120 s par époque libre
        e_cumul = np.cumsum(e_epoque, axis=1) / 1000              # MJ
        for i, serie in enumerate((p, debit, e_cumul)):
            fp.bande(axes[i, j], EPOQUES, serie.mean(0), serie.std(0), couleur,
                     label=nom if (i, j) == (0, 0) else None, lw=1.1)

for j, modele in enumerate(MODELES):
    axes[0, j].set_title(modele)
    axes[2, j].set_xlabel("Époque")
    for i in range(3):
        fp.frontieres(axes[i, j], EPOQUES[:-1] + 0.5)
for i, etiquette in enumerate(("Puissance (W)", "Débit (img/s) ↑", "Énergie cumulée\n(MJ) ↓")):
    axes[i, 0].set_ylabel(etiquette)
axes[2, 0].set_xticks([1, 10, 20])
axes[2, 0].set_xlim(1, 20)

fp.legende_haut(fig, axes[0, 0].get_legend_handles_labels())
fp.sauver(fig, "courbe-grille")
