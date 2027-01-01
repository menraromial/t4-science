"""Distributions : densités à repères, violons bicolores, boîtes à moustaches.

(a) densité grise de la population mesurée + moyennes de trois méthodes en
    tirets verticaux, un panneau par GPU (figure 37 f) ;
(b) violons « référence grise / méthode rouge » avec moyenne ± IC (figure 38 a) ;
(c) boîtes à moustaches pleines bleu clair (figure 35 c).
Données synthétiques (graine fixe).
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "lib"))
import figpapier as fp  # noqa: E402

fp.style()
rng = np.random.default_rng(3)

# deux sous-figures : les colonnes du haut ne s'alignent pas sur celles du bas
fig = fp.figure(largeur="double", hauteur=3.6)[0]
fig.clf()
haut, bas = fig.subfigures(2, 1, height_ratios=[1, 1.15])
axes_a = haut.subplots(1, 4)
axb, axc = bas.subplots(1, 2)

# ---------------- (a) plafond optimal mesuré sur la population de tâches ----------------
GPUS = {"A100": (190, 28), "V100": (165, 22), "RTX 3090": (240, 35), "T4": (52, 8)}
METHODES = [("Plafond fixe", fp.TRIO[0], 0.80), ("Profilage", fp.TRIO[1], 0.99),
            ("GNN", fp.TRIO[2], 1.03)]
for j, (gpu, (mu, sd)) in enumerate(GPUS.items()):
    ax = axes_a[j]
    x = np.concatenate([rng.normal(mu, sd, 400), rng.normal(mu * 1.25, sd * 0.6, 120)])
    grille = np.linspace(x.min() - sd, x.max() + sd, 300)
    d = fp.kde(ax, x, grille)
    for nom, c, facteur in METHODES:
        fp.repere(ax, mu * facteur, c)
    if j == 0:
        ax.text(mu * 1.08, d.max() * 0.1, "Mesures", color=fp.GRIS, fontsize=8,
                fontweight="bold")
        fp.lettre(ax, "a", x=-0.12, y=1.12)
    ax.set_title(gpu)
    ax.set_yticks([])
    ax.spines["left"].set_visible(False)
    ax.set_xlabel("plafond optimal (W)")
fig.legend([fp.poignee(c, n, ls=(0, (4, 2.5))) for n, c, _ in METHODES],
           [n for n, _, _ in METHODES], loc="lower center", bbox_to_anchor=(0.5, 1.0),
           ncol=3)

# ---------------- (b) violons : erreur relative de prédiction ----------------
CIBLES = ["Énergie", "Durée", "Puissance"]
series, positions, couleurs = [], [], []
for i, (m_ref, m_gnn) in enumerate([(14, 5), (11, 6), (8, 3)]):
    for k, (m, c) in enumerate([(m_ref, fp.GRIS_CLAIR), (m_gnn, fp.TRIO[1])]):
        series.append(np.abs(rng.normal(m, m * 0.45, 60)))
        positions.append(i * 1.0 + (k - 0.5) * 0.36)
        couleurs.append(c)
fp.violon(axb, series, positions, couleurs, largeur=0.32)
axb.set_xticks(range(3), CIBLES)
axb.set_ylabel("Erreur relative (%) ↓")
axb.axhline(0, color=fp.GRIS, lw=0.6, ls=(0, (3, 2)))
axb.text(-0.18, 31, "MLP", color=fp.GRIS, fontsize=8, fontweight="bold", ha="center")
axb.text(0.18, 21, "GNN", color=fp.TRIO[1], fontsize=8, fontweight="bold", ha="center")
fp.lettre(axb, "b", x=-0.12)

# ---------------- (c) boîtes : détection des tâches mal plafonnées ----------------
scores = [np.clip(rng.normal(m, s, 50), 0, 1) for m, s in [(0.86, 0.06), (0.78, 0.1), (0.81, 0.07)]]
fp.boites(axc, scores, ["Précision", "Rappel", "F1"])
axc.set_ylabel("Score")
axc.set_ylim(0.4, 1.02)
axc.yaxis.grid(True)
axc.set_axisbelow(True)
fp.lettre(axc, "c", x=-0.12)

fp.sauver(fig, "courbe-distributions")
