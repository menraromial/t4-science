"""Douze charges d'entraînement au gabarit Nature : trajectoires, corrélations
entre moyennes, score d'intensité et matrice de Spearman.

(a) courbes moyenne ± SEM, légende ordonnée comme les courbes en fin de course (fig. 1 c) ;
(b-d) moyennes par charge avec SEM sur les deux axes, r et P en coin (fig. 1 d-f) ;
(e) essaim horizontal du score par exécution, seuil vertical, légende en deux
    colonnes « faible / forte intensité » (fig. 1 g) ;
(f) matrice de bulles : couleur = r de Spearman, aire = −log10 P, deux blocs de
    lignes avec accolades, barre de couleur et légende des aires (fig. 1 h).
Données synthétiques (graine fixe), séparateur décimal français.
"""
import sys
from pathlib import Path

import numpy as np
from scipy import stats

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "lib"))
import figpapier as fp  # noqa: E402

fp.style(gabarit="nature", virgule=True)
rng = np.random.default_rng(8)

# charges classées de la plus à la moins énergivore (même ordre que la palette)
CHARGES = ["GPT-2", "ViT-B/16", "VGG-16", "BERT-base", "U-Net", "YOLOv8",
           "DenseNet", "ResNet-50", "EfficientNet", "LSTM", "MobileNetV3", "GCN"]
COUL = dict(zip(CHARGES, fp.NATURE))
pente = np.linspace(2.6, 0.55, 12) + rng.normal(0, 0.06, 12)

fig = fp.figure(largeur="double", hauteur=7.6)[0]
fig.clf()
r1, r2, r3 = fig.subfigures(3, 1, height_ratios=[1, 0.95, 1.55], hspace=0.04)
axa, axe, axl = r1.subplots(1, 3, gridspec_kw={"width_ratios": [1.15, 0.78, 0.72]})
axl.axis("off")                      # colonne réservée aux deux légendes de (e)
axb, axc, axd = r2.subplots(1, 3)
axf = r3.subplots()

# ---------------- (a) énergie cumulée ----------------
ep = np.arange(0, 16, 2)
n = 6
fin = {}
for nom, k in zip(CHARGES, pente):
    runs = 0.4 + k * ep[None, :] * rng.normal(1, 0.05, (n, 1)) + rng.normal(0, 0.25, (n, ep.size))
    runs[:, 0] = rng.normal(0.4, 0.05, n)
    fp.courbe_erreur(axa, ep, runs.mean(0), stats.sem(runs, axis=0), COUL[nom], label=nom,
                     ms=4, lw=1.1)
    fin[nom] = runs[:, -1]
axa.set_xticks(range(0, 16, 3))
axa.set_ylim(0, 45)
axa.set_xlabel("Époque")
axa.set_ylabel("Énergie cumulée (MJ)")
h, l = axa.get_legend_handles_labels()
axa.legend(h, l, loc="center left", bbox_to_anchor=(1.02, 0.5), handlelength=1.4,
           labelspacing=0.25, fontsize=6.8)
fp.lettre(axa, "a", x=-0.18, y=1.02)

# ---------------- (e) score d'intensité par exécution ----------------
scores, couleurs = [], []
for i, nom in enumerate(CHARGES):
    centre = np.interp(i, [0, 11], [0.78, 0.14])
    v = np.clip(rng.normal(centre, 0.07, 14), 0.03, 0.97)
    scores.append(v)
    couleurs += [COUL[nom]] * v.size
scores = np.concatenate(scores)
dy = fp._essaim(scores, 0.045, 0.012)
axe.scatter(scores, dy, s=11, c=couleurs, edgecolors="none", zorder=3)
axe.axvline(0.4, ymin=0.08, ymax=0.92, color=fp.ENCRE, lw=1.2)
axe.set_xlim(0, 1)
axe.set_ylim(-0.45, 0.45)
axe.set_yticks([])
axe.spines["left"].set_visible(False)
axe.set_xlabel("Score d'intensité énergétique")
faible, forte = CHARGES[6:][::-1], CHARGES[:6][::-1]
for col, (titre, noms) in enumerate((("Faible\nintensité", faible), ("Forte\nintensité", forte))):
    leg = axl.legend([fp.poignee(COUL[x], x, marker="s", ls="none") for x in noms], noms,
                     title=titre, loc="upper left", bbox_to_anchor=(-0.08 + 0.53 * col, 1.0),
                     handletextpad=0.2, labelspacing=0.25, fontsize=6.8, title_fontsize=7,
                     alignment="left", borderaxespad=0)
    axl.add_artist(leg)
fp.lettre(axe, "e", x=-0.06, y=1.02)

# ---------------- (b-d) corrélations entre moyennes ----------------
VAR = [(axb, "Occupation des SM (%)", lambda k: 35 + 18 * k, 4.0, "b"),
       (axc, "Débit mémoire (Go/s)", lambda k: 250 + 220 * k, 70, "c"),
       (axd, "Paramètres (millions)", lambda k: 10 + 45 * k, 18, "d")]
moy_e = np.array([fin[x].mean() for x in CHARGES])
sem_e = np.array([stats.sem(fin[x]) for x in CHARGES])
for ax, nom_x, f, bruit, lettre in VAR:
    xs = np.array([f(k) + rng.normal(0, bruit) for k in pente])
    ex = np.abs(rng.normal(bruit * 0.35, bruit * 0.1, 12))
    for i, c in enumerate(CHARGES):
        ax.errorbar(xs[i], moy_e[i], xerr=ex[i], yerr=sem_e[i], fmt="s", ms=4.5, color=COUL[c],
                    mec=COUL[c], elinewidth=0.8, capsize=1.6)
    r, p = stats.pearsonr(xs, moy_e)
    ax.text(0.97, 0.05, f"$r$ = {fp._num(f'{r:.4f}')}\n$P$ = {fp.format_p(p)}",
            transform=ax.transAxes, ha="right", va="bottom")
    ax.set_xlabel(nom_x)
    ax.set_ylim(0, 45)
    fp.lettre(ax, lettre, x=-0.22, y=1.02)
axb.set_ylabel("Énergie à 15 époques (MJ)")

# ---------------- (f) matrice de Spearman ----------------
INDIC = ["Énergie GPU", "Énergie CPU", "Énergie DRAM", "Puissance crête", "Durée",
         "Température", "Fréquence SM", "Ralentissement"]
LIGNES = INDIC + INDIC
COLONNES = ["Paramètres", "FLOP / itération", "Taille de lot", "Précision mixte",
            "Occupation SM", "Débit mémoire", "Accès L2", "Transferts PCIe",
            "Profondeur", "Largeur", "Plafond (W)", "Score d'intensité"]
base = rng.normal(0, 0.35, (8, 12))
base[:3, :2] += 0.5
base[0:3, 10] -= 0.6
base[6, 10] += 0.7
R = np.clip(np.vstack([base, base * 0.8 + rng.normal(0, 0.15, (8, 12))]), -0.95, 0.95)
P = np.clip(10 ** (-6 * np.abs(R) + rng.normal(0, 0.3, R.shape)), 1e-6, 1)
nuage = fp.bulles(axf, R, P, LIGNES, COLONNES, taille_max=150)
axf.set_box_aspect(len(LIGNES) / len(COLONNES) * 0.62)
fp.bloc_lignes(axf, 0, 7, "Entraînement", x=1.015, largeur_texte=0.025)
fp.bloc_lignes(axf, 8, 15, "Inférence", x=1.015, largeur_texte=0.025)
# barre de couleur et légende des aires sous les libellés de lignes (comme la fig. 1 h)
cax = axf.inset_axes([-0.40, -0.47, 0.022, 0.25])
cb = fig.colorbar(nuage, cax=cax)
cb.outline.set_linewidth(0.6)
cb.set_ticks([-0.5, 0, 0.5])
axf.text(-0.42, -0.17, "Coefficient de\nSpearman ($r$)", transform=axf.transAxes,
         ha="left", va="bottom")
fp.legende_tailles(axf, titre="$P$", taille_max=150, loc="lower left",
                   bbox_to_anchor=(-0.26, -0.52), labelspacing=0.9)
fp.lettre(axf, "f", x=-0.45, y=1.0)

fp.finir(fig, exclure=[axf, axe, axl, cax])
fp.rogner(axe, y=False)
fp.sauver(fig, "courbe-nature-correlations")
