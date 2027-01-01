"""Composition of the energy per run and discriminating markers, for the Nature template.

(a) bars stacked to 100 % (one bar per run, grouped by workload and sorted by score), grey
    "intensity score" wedge, legend on the right;
(b) framed PCA: markers with an edge, dashed zero axes, coloured group labels near the points;
(c) LDA scores as diverging bars and bubble matrix per workload, slanted header and group arrows.
Synthetic data with a fixed seed.
"""

import matplotlib.patches as mpatches
import numpy as np
import paperfig as fp
import t4fig as t4

t4.style()
rng = np.random.default_rng(4)

WORKLOADS = [
    "GPT-2",
    "ViT-B/16",
    "VGG-16",
    "BERT-base",
    "U-Net",
    "YOLOv8",
    "DenseNet",
    "ResNet-50",
    "EfficientNet",
    "LSTM",
    "MobileNetV3",
    "GCN",
]
SHORT = ["GPT", "ViT", "VGG", "BERT", "UNet", "YOLO", "Dense", "Res", "Eff", "LSTM", "Mob", "GCN"]
COLOR = dict(zip(WORKLOADS, fp.NATURE))
PARTS = ["GPU compute", "GPU memory", "CPU", "DRAM", "Network and storage"]
FAMILY = dict(zip(["Compute", "Memory", "Host", "Interconnect", "Thermal"], fp.CATEGORIES))

fig = t4.figure(height=6.4)[0]
fig.clf()
r1, r2 = fig.subfigures(2, 1, height_ratios=[0.85, 1.3], hspace=0.04)
axa = r1.subplots()
axb, axl, axr = r2.subplots(1, 3, gridspec_kw={"width_ratios": [0.95, 0.75, 1.05]})
# no spacing between columns: the LDA bars and the bubbles touch
fig.get_layout_engine().set(wspace=0, w_pad=0)

# ---------------- (a) stacked bars ----------------
per_workload, gap = 5, 1.4
parts, pos, centers = [], [], []
x = 0.0
for i, name in enumerate(WORKLOADS):
    calc = np.interp(i, [0, 11], [0.70, 0.38])
    base = np.array([calc, 0.16, 0.08 + 0.02 * i / 11, 0.05, 0.03])
    for _ in range(per_workload):
        v = np.clip(base * rng.normal(1, 0.12, 5), 0.005, None)
        parts.append(v / v.sum() * 100)
        pos.append(x)
        x += 1
    centers.append(x - (per_workload + 1) / 2)
    x += gap - 1
fp.stacked_bars(axa, np.array(parts).T, fp.CATEGORIES, PARTS, positions=pos)
axa.set_xlim(-1, pos[-1] + 1)
axa.set_ylim(0, 100)
axa.set_xticks(centers, WORKLOADS, rotation=90)
axa.tick_params(axis="x", length=0)
axa.set_ylabel("Share of energy (%)")
fp.wedge(axa, "Energy intensity score", h=0.11)
h, l = axa.get_legend_handles_labels()
axa.legend(
    h[::-1],
    l[::-1],
    loc="center left",
    bbox_to_anchor=(1.01, 0.5),
    handlelength=1.0,
    handleheight=0.8,
)
fp.panel_letter(axa, "a", x=-0.07, y=1.05)

# ---------------- (b) PCA ----------------
# scatters spread on a ring (high intensity on the left, low on the right): readable labels
angle = np.linspace(0.6 * np.pi, 1.4 * np.pi, 6)
angle = np.concatenate([angle, angle + np.pi])
radius = rng.uniform(0.32, 0.46, 12)
centres_pca = np.c_[radius * np.cos(angle), radius * np.sin(angle)]
for i, name in enumerate(WORKLOADS):
    pts = centres_pca[i] + rng.normal(0, 0.03, (3, 2))
    axb.scatter(pts[:, 0], pts[:, 1], s=34, c=COLOR[name], edgecolors=fp.INK, lw=0.7, zorder=3)
    cx, cy = pts.mean(0)
    dx = 0.09 if cx >= 0 else -0.09
    axb.text(
        cx + dx,
        cy,
        SHORT[i],
        color=COLOR[name],
        fontsize=6.8,
        zorder=4,
        ha="left" if cx >= 0 else "right",
        va="center",
    )
axb.axhline(0, color=fp.INK, lw=0.6, ls=(0, (3, 2)), zorder=1)
axb.axvline(0, color=fp.INK, lw=0.6, ls=(0, (3, 2)), zorder=1)
axb.set_xlim(-0.8, 0.8)
axb.set_ylim(-0.65, 0.65)
axb.set_xticks([-0.5, 0, 0.5])
axb.set_yticks([-0.4, -0.2, 0, 0.2, 0.4])
for side in ("top", "right"):
    axb.spines[side].set_visible(True)
axb.set_box_aspect(1)
axb.set_title("Hardware counters")
axb.set_xlabel("PC1 (24 %)")
axb.set_ylabel("PC2 (15 %)")
fp.panel_letter(axb, "b", x=-0.3, y=1.05)

# ---------------- (c) LDA and bubbles ----------------
MARKERS = [
    ("SM occupancy", 2.7, "Compute"),
    ("FP16 instructions", 2.6, "Compute"),
    ("Tensor Core cycles", 2.4, "Compute"),
    ("HBM throughput", 2.3, "Memory"),
    ("L2 misses", 2.0, "Memory"),
    ("Temperature", 1.8, "Thermal"),
    ("CPU stalls", -1.7, "Host"),
    ("PCIe transfers", -2.0, "Interconnect"),
    ("Network throughput", -2.2, "Interconnect"),
    ("Disk reads", -2.4, "Host"),
    ("GPU idle", -2.7, "Thermal"),
    ("Context switches", -2.8, "Host"),
]
names = [m[0] for m in MARKERS]
lda = np.array([m[1] for m in MARKERS])
y = np.arange(len(MARKERS))
axl.barh(
    y, lda, height=0.62, color=np.where(lda > 0, "#1C2A8C", "#D4D4D4"), edgecolor=fp.INK, lw=0.6
)
axl.set_yticks(y, names)
axl.set_ylim(len(MARKERS) - 0.4, -0.6)
axl.set_xlim(-3.2, 3.2)
axl.set_xticks([-3, -2, -1, 0, 1, 2, 3])
axl.axvline(0, color=fp.INK, lw=0.6)
axl.set_xlabel("LDA score")
for side in ("top", "right"):
    axl.spines[side].set_visible(True)
axl.legend(
    [
        mpatches.Patch(fc="#1C2A8C", ec=fp.INK, lw=0.6),
        mpatches.Patch(fc="#D4D4D4", ec=fp.INK, lw=0.6),
    ],
    ["High intensity", "Low intensity"],
    loc="lower left",
    bbox_to_anchor=(0.0, 1.0),
    handlelength=1.0,
    borderaxespad=0.3,
)

# bubble matrix: relative share of each counter per workload
part = np.clip(rng.lognormal(1.2, 0.9, (len(MARKERS), 12)), 0.2, 100)
part[:6, :6] *= 2.2
part[6:, 6:] *= 2.2
col = [FAMILY[m[2]] for m in MARKERS]
jj, ii = np.meshgrid(np.arange(12), y)
axr.scatter(
    jj.ravel(),
    ii.ravel(),
    s=(np.sqrt(part) * 9).ravel(),
    c=np.repeat(col, 12, axis=0),
    lw=0,
    zorder=3,
)
axr.set_xlim(-0.7, 11.7)
axr.set_ylim(len(MARKERS) - 0.4, -0.6)
axr.set_yticks([])
axr.xaxis.tick_top()
axr.set_xticks(range(12), WORKLOADS, rotation=45, ha="left", rotation_mode="anchor")
axr.tick_params(axis="x", length=0, pad=24)
for side in ("top", "right"):
    axr.spines[side].set_visible(True)
# group arrows below the column names
for a, b, text in ((5.4, -0.4, "High intensity"), (6.6, 11.4, "Low intensity")):
    axr.annotate(
        "",
        (b, -0.95),
        (a, -0.95),
        annotation_clip=False,
        arrowprops=dict(arrowstyle="-|>", lw=0.8, color=fp.INK, mutation_scale=7),
    )
    axr.text((a + b) / 2, -1.08, text, ha="center", va="bottom", clip_on=False)
# legends: areas and families
sizes = [fp.handle(fp.INK, "", marker="o", ls="none") for _ in range(3)]
for t, v in zip(sizes, (1, 10, 100)):
    t.set_markersize(np.sqrt(np.sqrt(v) * 9))
leg1 = axr.legend(
    sizes,
    ["≤ 1", "10", "100"],
    title="Relative share (%)",
    loc="upper left",
    bbox_to_anchor=(1.03, 1.0),
    labelspacing=0.6,
    alignment="left",
)
axr.add_artist(leg1)
axr.legend(
    [fp.handle(c, f, marker="o", ls="none") for f, c in FAMILY.items()],
    list(FAMILY),
    title="Family",
    loc="upper left",
    bbox_to_anchor=(1.03, 0.55),
    handletextpad=0.1,
    alignment="left",
)
fp.panel_letter(axl, "c", x=-0.78, y=1.05)

fp.finish(fig, exclude=[axa, axb, axl, axr])
fp.clip_axes(axa, x=False)
t4.export(fig)
