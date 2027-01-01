"""Criblage de compteurs au gabarit Nature : biplot, heatmap divergente, volcan, violons.

(a) biplot : exécutions colorées par charge, ellipses de dispersion par classe,
    flèches des variables les plus contributives, P du test global en coin (fig. 5 a) ;
(b) heatmap divergente (log2 du rapport à la référence), groupes titrés au-dessus,
    deux blocs de lignes, P par ligne à droite, petite barre de couleur (fig. 5 n) ;
(c) volcan : log2 FC contre −log10 P, seuils en pointillés, compteurs nommés (fig. 5 w) ;
(d) violons + points, deux classes (fig. 5 x-y).
Données synthétiques (graine fixe), séparateur décimal français.
"""
import sys
from pathlib import Path

import matplotlib as mpl
import numpy as np
from scipy import stats

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "lib"))
import figpapier as fp  # noqa: E402

fp.style(gabarit="nature", virgule=True)
rng = np.random.default_rng(12)
VIOLET, GRIS_C = "#9B4FB0", "#9A9A9A"

fig = fp.figure(largeur="double", hauteur=6.2)[0]
fig.clf()
r1, r2 = fig.subfigures(2, 1, height_ratios=[1, 1], hspace=0.05)
axa, axb = r1.subplots(1, 2, gridspec_kw={"width_ratios": [1.05, 1.3]})
axc, axd1, axd2 = r2.subplots(1, 3, gridspec_kw={"width_ratios": [1.5, 0.5, 0.5]})

# ---------------- (a) biplot ----------------
GROUPES = [("GPT-2", fp.NATURE[0], 1, (-0.42, -0.32)), ("ViT-B/16", fp.NATURE[4], 1, (-0.36, 0.12)),
           ("LSTM", fp.NATURE[9], 0, (0.32, 0.18)), ("GCN", fp.NATURE[11], 0, (0.42, -0.16))]
xs = {0: [], 1: []}
for nom, c, classe, (mx, my) in GROUPES:
    pts = np.c_[rng.normal(mx, 0.07, 5), rng.normal(my, 0.08, 5)]
    axa.scatter(pts[:, 0], pts[:, 1], s=14, c=c, lw=0, zorder=3)
    # étiquette du côté extérieur du nuage, pour ne pas mordre les points voisins
    axa.text(mx + np.sign(mx) * 0.16, my, nom, color=c, fontsize=6.8, zorder=4, va="center",
             ha="left" if mx > 0 else "right")
    xs[classe].append(pts)
for classe, teinte in ((1, VIOLET), (0, GRIS_C)):
    p = np.vstack(xs[classe])
    fp.ellipse(axa, p[:, 0], p[:, 1], n_std=2.2, fc=mpl.colors.to_rgba(teinte, 0.18), zorder=1)
FLECHES = [("Occupation SM", (-0.62, 0.62)), ("Instructions FP16", (-0.52, 0.34)),
           ("Débit HBM", (-0.58, -0.62)), ("Défauts L2", (-0.08, -0.86)),
           ("Transferts PCIe", (0.55, 0.66)), ("Attentes CPU", (0.68, 0.40)),
           ("Inactivité GPU", (0.62, -0.58))]
for nom, (dx, dy) in FLECHES:
    axa.annotate("", (dx, dy), (0, 0), arrowprops=dict(arrowstyle="-|>", lw=0.7,
                                                       color="#555555", mutation_scale=6))
    axa.text(dx * 1.07, dy * 1.07 + (0.05 if dy > 0 else -0.05), nom, style="italic",
             fontsize=6.3, ha="right" if dx < -0.2 else ("center" if dx < 0.2 else "left"),
             va="center")
axa.text(0.03, 0.03, "$P$ = 0,004", transform=axa.transAxes)
axa.set_xlim(-1.7, 1.7)
axa.set_ylim(-1.15, 1.0)
axa.set_xticks([-1, -0.5, 0, 0.5, 1])
axa.set_yticks([-1, -0.5, 0, 0.5])
for cote in ("top", "right"):
    axa.spines[cote].set_visible(True)
axa.set_xlabel("Axe 1 (45,7 %)")
axa.set_ylabel("Axe 2 (36,7 %)")
fp.lettre(axa, "a", x=-0.2, y=1.02)

# ---------------- (b) heatmap divergente ----------------
LIGNES = ["Énergie GPU", "Énergie DRAM", "Puissance crête", "Température",
          "Fréquence SM", "Occupation SM", "Débit HBM", "Défauts L2"]
GRP = [("GPT-2", 5), ("ViT-B/16", 5), ("LSTM", 5), ("GCN", 5)]
M = rng.normal(0, 0.7, (8, 20))
M[:4, :10] += 1.0
M[:4, 10:] -= 0.8
M[4:, :10] -= 0.5
M[4:, 10:] += 0.6
M = np.clip(M, -2, 2)
im = fp.heatmap_divergente(axb, M, LIGNES, cmap="PiYG_r", vmax=2, groupes=GRP, separations=[4])
for i in range(8):
    p = stats.ttest_ind(M[i, :10], M[i, 10:]).pvalue
    axb.text(20.4, i + 0.5, f"$P$ = {fp.format_p(p)}", va="center", ha="left")
cax = axb.inset_axes([1.36, 0.55, 0.025, 0.3])
cb = fig.colorbar(im, cax=cax, ticks=[-2, 0, 2])
cb.outline.set_linewidth(0.5)
cax.set_title("log$_2$\nrapport", fontsize=6.8, pad=3)
fp.lettre(axb, "b", x=-0.3, y=1.08)

# ---------------- (c) volcan ----------------
n = 900
lfc = rng.normal(0, 0.45, n)
logp = np.abs(rng.normal(0, 0.45, n)) + np.abs(lfc) * 0.7
haut = rng.choice(n, 14, replace=False)
lfc[haut] = rng.uniform(0.35, 1.0, 14)
logp[haut] = rng.uniform(1.4, 2.6, 14)
lfc[haut[:2]] = [-0.25, -0.4]
logp[haut[:2]] = [1.6, 1.4]
noms = {"Commutations": haut[0], "Attentes CPU": haut[1], "Occupation SM": haut[2],
        "Cycles Tensor Core": haut[3], "Débit HBM": haut[4], "Instructions FP16": haut[5]}
fp.volcan(ax=axc, lfc=lfc, logp=logp, couleurs=("#2E6F7E", VIOLET), etiquettes=noms, taille=5)
axc.set_xlim(-2.5, 2.5)
axc.set_ylim(0, 3)
axc.set_xlabel("log$_2$(rapport des moyennes)")
axc.set_ylabel("−log$_{10}$($P$)")
axc.set_title("Exécutions efficaces contre inefficaces")
fp.lettre(axc, "c", x=-0.12, y=1.02)

# ---------------- (d) violons + points ----------------
for ax, titre, (m0, m1) in ((axd1, "Occupation SM", (0.0, 0.45)), (axd2, "Débit HBM", (-0.4, 0.3))):
    g0 = rng.normal(m0, 0.35, 30)
    g1 = rng.normal(m1, 0.7, 30)
    fp.violon(ax, [g0, g1], [0, 1], ["#2E6F7E", VIOLET], largeur=0.7)
    for v, x0, c in ((g0, 0, "#2E6F7E"), (g1, 1, VIOLET)):
        ax.scatter(x0 + fp._essaim(v, 0.05, 0.08), v, s=7, c=c, edgecolors=fp.ENCRE, lw=0.3,
                   zorder=3)
    ax.axhline(0, color=fp.ENCRE, lw=0.6, ls=(0, (1, 1.5)))
    ax.set_xticks([0, 1], ["inefficaces", "efficaces"], rotation=40, ha="right",
                  rotation_mode="anchor")
    ax.set_xlim(-0.6, 1.6)
    ax.set_ylim(-2.5, 3)
    ax.set_title(titre)
    fp.crochet(ax, 0, 1, 2.6, stats.ttest_ind(g0, g1).pvalue)
axd1.set_ylabel("log$_2$ rapport")
fp.lettre(axd1, "d", x=-0.55, y=1.02)

fp.finir(fig, exclure=[axa, axb, cax])
fp.sauver(fig, "courbe-nature-omique")
