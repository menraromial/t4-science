"""Comparer deux conditions au gabarit Nature : sans plafond (témoin gris) et
plafond prédit (couleur).

(a) courbes moyenne ± SEM avec P par point (fig. 4 b) ;
(b) barres + points individuels + crochet de P (fig. 4 c) ;
(c-d) essaims colorés par GPU, moyenne ± SEM, crochets, sous un titre de groupe
      à filet (fig. 3 b) ;
(e) quatre essaims côte à côte, étiquettes inclinées (fig. 4 i) ;
(f) mesures appariées avant/après (fig. 4 j).
Données synthétiques (graine fixe), séparateur décimal français.
"""
import sys
from pathlib import Path

import numpy as np
from scipy import stats

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "lib"))
import figpapier as fp  # noqa: E402

fp.style(gabarit="nature", virgule=True)
rng = np.random.default_rng(21)
TEMOIN, PLAF = fp.CONTROLE, fp.NATURE[1]
GPU = {"A100": fp.NATURE[0], "V100": fp.NATURE[3], "RTX 3090": fp.NATURE[7], "T4": fp.NATURE[10]}

fig = fp.figure(largeur="double", hauteur=5.3)[0]
fig.clf()
haut, bas = fig.subfigures(2, 1, height_ratios=[1, 1.05], hspace=0.08)
axa, axb, axc, axd = haut.subplots(1, 4, gridspec_kw={"width_ratios": [1.5, 0.75, 0.8, 0.8]})
axe = bas.subplots(1, 6, gridspec_kw={"width_ratios": [1, 1, 1, 1, 0.85, 0.85]})

# ---------------- (a) énergie cumulée par époque ----------------
ep = np.arange(2, 21, 3)
n = 8
# pente propre à chaque exécution : l'écart ne devient significatif qu'en fin de course
e_t = rng.normal(2.0, 0.22, (n, 1)) * ep[None, :] + rng.normal(0, 1.0, (n, ep.size)) + 2
e_p = rng.normal(1.55, 0.22, (n, 1)) * ep[None, :] + rng.normal(0, 1.0, (n, ep.size)) + 2
for serie, c, nom in ((e_t, TEMOIN, "sans plafond"), (e_p, PLAF, "plafond prédit")):
    fp.courbe_erreur(axa, ep, serie.mean(0), stats.sem(serie, axis=0), c, label=nom)
ps = [stats.ttest_ind(e_t[:, k], e_p[:, k]).pvalue for k in range(ep.size)]
garde = [k for k in range(ep.size - 3, ep.size) if ps[k] < 0.05]   # trois derniers points
fp.p_points(axa, ep[garde], (e_t.mean(0) + stats.sem(e_t, axis=0))[garde], np.array(ps)[garde])
axa.set_xticks(ep)
axa.set_ylim(0, 50)
axa.set_xlabel("Époque")
axa.set_ylabel("Énergie cumulée (kJ)")
axa.legend(loc="upper left")
fp.lettre(axa, "a", x=-0.22, y=1.0)

# ---------------- (b) énergie finale : barres + points ----------------
fin_t, fin_p = e_t[:, -1], e_p[:, -1]
fp.barres_points(axb, [fin_t, fin_p], [0, 1], [TEMOIN, PLAF])
axb.set_xticks([0, 1], ["sans\nplafond", "plafond\nprédit"])
axb.set_xlim(-0.6, 1.6)
axb.set_ylim(0, 60)
axb.set_ylabel("Énergie à 20 époques (kJ)")
fp.crochet(axb, 0, 1, fin_t.max() + 5, stats.ttest_ind(fin_t, fin_p).pvalue,
           pieds=(fin_t.max() + 2, fin_p.max() + 2))
fp.lettre(axb, "b", x=-0.55, y=1.0)

# ---------------- (c-d) essaims colorés par GPU, titre de groupe ----------------
noms_gpu = list(GPU)
for ax, (titre, m_t, m_p, ymax), lettre in zip(
        (axc, axd),
        (("Occupation des SM", 62, 71, 100), ("Débit mémoire", 48, 41, 80)), "cd"):
    groupes, couleurs = [], []
    for m in (m_t, m_p):
        g = rng.integers(0, 4, 22)
        groupes.append(np.clip(rng.normal(m, 9, 22), 5, ymax - 8))
        couleurs.append([GPU[noms_gpu[i]] for i in g])
    fp.points_moyenne(ax, groupes, [0, 1], couleurs)
    ax.set_xticks([0, 1], ["sans\nplafond", "plafond\nprédit"])
    ax.set_xlim(-0.6, 1.6)
    ax.set_ylim(0, ymax * 1.12)
    ax.set_title(titre, style="italic")
    ax.set_ylabel("% du maximum")
    p = stats.ttest_ind(*groupes).pvalue
    fp.crochet(ax, 0, 1, ymax, p, pieds=(max(groupes[0]) + 3, max(groupes[1]) + 3))
    fp.lettre(ax, lettre, x=-0.5, y=1.08)
fp.titre_groupe([axc, axd], "Pendant l'entraînement")

# ---------------- (e) quatre indicateurs, deux politiques ----------------
INDIC = [("Fréquence SM", 78, 64), ("Température", 81, 70),
         ("Ralentissement", 22, 9), ("Temps à P$_{max}$", 64, 30)]
for ax, (titre, m1, m2) in zip(axe[:4], INDIC):
    g1 = np.clip(rng.normal(m1, 4, 4), 0, 100)
    g2 = np.clip(rng.normal(m2, 14, 5), 0, 100)
    fp.points_moyenne(ax, [g1, g2], [0, 1], [PLAF, fp.NATURE[7]], pas=0.09)
    ax.set_ylim(0, 112)
    ax.set_xlim(-0.6, 1.6)
    ax.set_xticks([0, 1], ["300→200 W", "200→300 W"], rotation=40, ha="right",
                  rotation_mode="anchor")
    ax.set_title(titre)
    fp.crochet(ax, 0, 1, 100, stats.mannwhitneyu(g1, g2).pvalue)
axe[0].set_ylabel("% des itérations")
fp.lettre(axe[0], "e", x=-0.45, y=1.08)

# ---------------- (f) mesures appariées ----------------
av = rng.normal(285, 12, 6)
ap = av - rng.normal(70, 15, 6)
fp.paires(axe[4], av, ap, PLAF)
fp.crochet(axe[4], 0, 1, 330, stats.wilcoxon(av, ap).pvalue)
axe[4].set_ylim(150, 355)
axe[4].set_ylabel("Puissance moyenne (W)")
axe[4].set_title("GPU", style="italic")
av2 = rng.normal(31, 3, 6)
ap2 = av2 - rng.normal(4.5, 1.6, 6)
fp.paires(axe[5], av2, ap2, fp.NATURE[7])
fp.crochet(axe[5], 0, 1, 40, stats.wilcoxon(av2, ap2).pvalue)
axe[5].set_ylim(15, 43)
axe[5].set_ylabel("Énergie par époque (kJ)")
axe[5].set_title("Nœud", style="italic")
for ax in axe[4:]:
    ax.set_xlim(-0.4, 1.4)
    ax.set_xticks([0, 1], ["avant", "après"], rotation=40, ha="right", rotation_mode="anchor")
fp.lettre(axe[4], "f", x=-0.75, y=1.08)

# légende des couleurs de GPU (pour c-d), en colonne à droite de la rangée du haut
haut.legend([fp.poignee(c, n, marker="o", ls="none") for n, c in GPU.items()], list(GPU),
            loc="center left", bbox_to_anchor=(1.0, 0.5), handletextpad=0.1,
            title="GPU", alignment="left")

fp.finir(fig)
fp.sauver(fig, "courbe-nature-effets")
