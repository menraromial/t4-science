"""Composition de l'énergie par exécution et marqueurs discriminants, au gabarit Nature.

(a) barres empilées à 100 % (une barre par exécution, groupées par charge et
    ordonnées par score), coin gris « score d'intensité », légende à droite (fig. 2 a-b) ;
(b) ACP encadrée : marqueurs cerclés, axes zéro en tirets, étiquettes de groupe
    colorées près des nuages (fig. 2 c, 3 i) ;
(c) scores LDA en barres divergentes + matrice de bulles par charge, en-tête
    incliné et flèches de groupe (fig. 2 d, 3 a, 5 b).
Données synthétiques (graine fixe), séparateur décimal français.
"""
import sys
from pathlib import Path

import matplotlib.patches as mpatches
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "lib"))
import figpapier as fp  # noqa: E402

fp.style(gabarit="nature", virgule=True)
rng = np.random.default_rng(4)

CHARGES = ["GPT-2", "ViT-B/16", "VGG-16", "BERT-base", "U-Net", "YOLOv8",
           "DenseNet", "ResNet-50", "EfficientNet", "LSTM", "MobileNetV3", "GCN"]
ABREV = ["GPT", "ViT", "VGG", "BERT", "UNet", "YOLO", "Dense", "Res", "Eff", "LSTM", "Mob", "GCN"]
COUL = dict(zip(CHARGES, fp.NATURE))
POSTES = ["Calcul GPU", "Mémoire GPU", "CPU", "DRAM", "Réseau et stockage"]
FAMILLE = dict(zip(["Calcul", "Mémoire", "Hôte", "Interconnexion", "Thermique"], fp.CATEGORIES))

fig = fp.figure(largeur="double", hauteur=6.4)[0]
fig.clf()
r1, r2 = fig.subfigures(2, 1, height_ratios=[0.85, 1.3], hspace=0.04)
axa = r1.subplots()
axb, axl, axr = r2.subplots(1, 3, gridspec_kw={"width_ratios": [0.95, 0.75, 1.05]})
# pas d'espacement ajouté entre colonnes : les barres LDA et les bulles se touchent
fig.get_layout_engine().set(wspace=0, w_pad=0)

# ---------------- (a) barres empilées ----------------
par_charge, ecart = 5, 1.4
parts, pos, centres = [], [], []
x = 0.0
for i, nom in enumerate(CHARGES):
    calc = np.interp(i, [0, 11], [0.70, 0.38])
    base = np.array([calc, 0.16, 0.08 + 0.02 * i / 11, 0.05, 0.03])
    for _ in range(par_charge):
        v = np.clip(base * rng.normal(1, 0.12, 5), 0.005, None)
        parts.append(v / v.sum() * 100)
        pos.append(x)
        x += 1
    centres.append(x - (par_charge + 1) / 2)
    x += ecart - 1
fp.barres_empilees(axa, np.array(parts).T, fp.CATEGORIES, POSTES, positions=pos)
axa.set_xlim(-1, pos[-1] + 1)
axa.set_ylim(0, 100)
axa.set_xticks(centres, CHARGES, rotation=90)
axa.tick_params(axis="x", length=0)
axa.set_ylabel("Part de l'énergie (%)")
fp.bandeau_degrade(axa, "Score d'intensité énergétique", h=0.11)
h, l = axa.get_legend_handles_labels()
axa.legend(h[::-1], l[::-1], loc="center left", bbox_to_anchor=(1.01, 0.5), handlelength=1.0,
           handleheight=0.8)
fp.lettre(axa, "a", x=-0.07, y=1.05)

# ---------------- (b) ACP ----------------
# nuages répartis en couronne (forte intensité à gauche, faible à droite) : étiquettes lisibles
angle = np.linspace(0.6 * np.pi, 1.4 * np.pi, 6)
angle = np.concatenate([angle, angle + np.pi])
rayon = rng.uniform(0.32, 0.46, 12)
centres_pca = np.c_[rayon * np.cos(angle), rayon * np.sin(angle)]
for i, nom in enumerate(CHARGES):
    pts = centres_pca[i] + rng.normal(0, 0.03, (3, 2))
    axb.scatter(pts[:, 0], pts[:, 1], s=34, c=COUL[nom], edgecolors=fp.ENCRE, lw=0.7, zorder=3)
    cx, cy = pts.mean(0)
    dx = 0.09 if cx >= 0 else -0.09
    axb.text(cx + dx, cy, ABREV[i], color=COUL[nom], fontsize=6.8, zorder=4,
             ha="left" if cx >= 0 else "right", va="center")
axb.axhline(0, color=fp.ENCRE, lw=0.6, ls=(0, (3, 2)), zorder=1)
axb.axvline(0, color=fp.ENCRE, lw=0.6, ls=(0, (3, 2)), zorder=1)
axb.set_xlim(-0.8, 0.8)
axb.set_ylim(-0.65, 0.65)
axb.set_xticks([-0.5, 0, 0.5])
axb.set_yticks([-0.4, -0.2, 0, 0.2, 0.4])
for cote in ("top", "right"):
    axb.spines[cote].set_visible(True)
axb.set_box_aspect(1)
axb.set_title("Compteurs matériels")
axb.set_xlabel("CP1 (24 %)")
axb.set_ylabel("CP2 (15 %)")
fp.lettre(axb, "b", x=-0.3, y=1.05)

# ---------------- (c) LDA + bulles ----------------
MARQ = [("Occupation SM", 2.7, "Calcul"), ("Instructions FP16", 2.6, "Calcul"),
        ("Cycles Tensor Core", 2.4, "Calcul"), ("Débit HBM", 2.3, "Mémoire"),
        ("Défauts L2", 2.0, "Mémoire"), ("Température", 1.8, "Thermique"),
        ("Attentes CPU", -1.7, "Hôte"), ("Transferts PCIe", -2.0, "Interconnexion"),
        ("Débit réseau", -2.2, "Interconnexion"), ("Lectures disque", -2.4, "Hôte"),
        ("Inactivité GPU", -2.7, "Thermique"), ("Commutations", -2.8, "Hôte")]
noms = [m[0] for m in MARQ]
lda = np.array([m[1] for m in MARQ])
y = np.arange(len(MARQ))
axl.barh(y, lda, height=0.62, color=np.where(lda > 0, "#1C2A8C", "#D4D4D4"),
         edgecolor=fp.ENCRE, lw=0.6)
axl.set_yticks(y, noms)
axl.set_ylim(len(MARQ) - 0.4, -0.6)
axl.set_xlim(-3.2, 3.2)
axl.set_xticks([-3, -2, -1, 0, 1, 2, 3])
axl.axvline(0, color=fp.ENCRE, lw=0.6)
axl.set_xlabel("Score LDA")
for cote in ("top", "right"):
    axl.spines[cote].set_visible(True)
axl.legend([mpatches.Patch(fc="#1C2A8C", ec=fp.ENCRE, lw=0.6),
            mpatches.Patch(fc="#D4D4D4", ec=fp.ENCRE, lw=0.6)],
           ["Forte intensité", "Faible intensité"], loc="lower left", bbox_to_anchor=(0.0, 1.0),
           handlelength=1.0, borderaxespad=0.3)

# matrice de bulles : part relative du compteur par charge
part = np.clip(rng.lognormal(1.2, 0.9, (len(MARQ), 12)), 0.2, 100)
part[:6, :6] *= 2.2
part[6:, 6:] *= 2.2
col = [FAMILLE[m[2]] for m in MARQ]
jj, ii = np.meshgrid(np.arange(12), y)
axr.scatter(jj.ravel(), ii.ravel(), s=(np.sqrt(part) * 9).ravel(),
            c=np.repeat(col, 12, axis=0), lw=0, zorder=3)
axr.set_xlim(-0.7, 11.7)
axr.set_ylim(len(MARQ) - 0.4, -0.6)
axr.set_yticks([])
axr.xaxis.tick_top()
axr.set_xticks(range(12), CHARGES, rotation=45, ha="left", rotation_mode="anchor")
axr.tick_params(axis="x", length=0, pad=24)
for cote in ("top", "right"):
    axr.spines[cote].set_visible(True)
# flèches de groupe sous les noms de colonnes
for (a, b, texte) in ((5.4, -0.4, "Forte intensité"), (6.6, 11.4, "Faible intensité")):
    axr.annotate("", (b, -0.95), (a, -0.95), annotation_clip=False,
                 arrowprops=dict(arrowstyle="-|>", lw=0.8, color=fp.ENCRE, mutation_scale=7))
    axr.text((a + b) / 2, -1.08, texte, ha="center", va="bottom", clip_on=False)
# légendes : aires et familles
tailles = [fp.poignee(fp.ENCRE, "", marker="o", ls="none") for _ in range(3)]
for t, v in zip(tailles, (1, 10, 100)):
    t.set_markersize(np.sqrt(np.sqrt(v) * 9))
leg1 = axr.legend(tailles, ["≤ 1", "10", "100"], title="Part relative (%)", loc="upper left",
                  bbox_to_anchor=(1.03, 1.0), labelspacing=0.6, alignment="left")
axr.add_artist(leg1)
axr.legend([fp.poignee(c, f, marker="o", ls="none") for f, c in FAMILLE.items()], list(FAMILLE),
           title="Famille", loc="upper left", bbox_to_anchor=(1.03, 0.55), handletextpad=0.1,
           alignment="left")
fp.lettre(axl, "c", x=-0.78, y=1.05)

fp.finir(fig, exclure=[axa, axb, axl, axr])
fp.rogner(axa, x=False)
fp.sauver(fig, "courbe-nature-composition")
