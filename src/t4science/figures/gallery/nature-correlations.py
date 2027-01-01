"""Twelve training workloads, for the Nature template: trajectories, correlations between means,
intensity score and Spearman matrix.

(a) mean ± SEM curves, legend in the order of the curves at the end of the run;
(b-d) means per workload with SEM on both axes, r and P in the corner;
(e) horizontal swarm of the score per run, vertical threshold, two-column legend
    "low / high intensity";
(f) bubble matrix: colour = Spearman r, area = −log10 P, two blocks of rows with side rules,
    colour bar and area legend.
Synthetic data with a fixed seed.
"""

import numpy as np
import paperfig as fp
import t4fig as t4
from scipy import stats

t4.style()
rng = np.random.default_rng(8)

# workloads sorted from most to least energy (same order as the palette)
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
COLOR = dict(zip(WORKLOADS, fp.NATURE))
slope = np.linspace(2.6, 0.55, 12) + rng.normal(0, 0.06, 12)

fig = t4.figure(height=7.6)[0]
fig.clf()
r1, r2, r3 = fig.subfigures(3, 1, height_ratios=[1, 0.95, 1.55], hspace=0.04)
axa, axe, axl = r1.subplots(1, 3, gridspec_kw={"width_ratios": [1.15, 0.78, 0.72]})
axl.axis("off")  # column reserved for the two legends of (e)
axb, axc, axd = r2.subplots(1, 3)
axf = r3.subplots()

# ---------------- (a) total energy ----------------
ep = np.arange(0, 16, 2)
n = 6
last = {}
for name, k in zip(WORKLOADS, slope):
    runs = 0.4 + k * ep[None, :] * rng.normal(1, 0.05, (n, 1)) + rng.normal(0, 0.25, (n, ep.size))
    runs[:, 0] = rng.normal(0.4, 0.05, n)
    fp.error_curve(
        axa, ep, runs.mean(0), stats.sem(runs, axis=0), COLOR[name], label=name, ms=4, lw=1.1
    )
    last[name] = runs[:, -1]
axa.set_xticks(range(0, 16, 3))
axa.set_ylim(0, 45)
axa.set_xlabel("Epoch")
axa.set_ylabel("Total energy (MJ)")
h, l = axa.get_legend_handles_labels()
axa.legend(
    h,
    l,
    loc="center left",
    bbox_to_anchor=(1.02, 0.5),
    handlelength=1.4,
    labelspacing=0.25,
    fontsize=6.8,
)
fp.panel_letter(axa, "a", x=-0.18, y=1.02)

# ---------------- (e) intensity score per run ----------------
scores, colors = [], []
for i, name in enumerate(WORKLOADS):
    center = np.interp(i, [0, 11], [0.78, 0.14])
    v = np.clip(rng.normal(center, 0.07, 14), 0.03, 0.97)
    scores.append(v)
    colors += [COLOR[name]] * v.size
scores = np.concatenate(scores)
dy = fp._swarm(scores, 0.045, 0.012)
axe.scatter(scores, dy, s=11, c=colors, edgecolors="none", zorder=3)
axe.axvline(0.4, ymin=0.08, ymax=0.92, color=fp.INK, lw=1.2)
axe.set_xlim(0, 1)
axe.set_ylim(-0.45, 0.45)
axe.set_yticks([])
axe.spines["left"].set_visible(False)
axe.set_xlabel("Energy intensity score")
low, high = WORKLOADS[6:][::-1], WORKLOADS[:6][::-1]
for col, (title, names) in enumerate((("Low\nintensity", low), ("High\nintensity", high))):
    leg = axl.legend(
        [fp.handle(COLOR[x], x, marker="s", ls="none") for x in names],
        names,
        title=title,
        loc="upper left",
        bbox_to_anchor=(-0.08 + 0.53 * col, 1.0),
        handletextpad=0.2,
        labelspacing=0.25,
        fontsize=6.8,
        title_fontsize=7,
        alignment="left",
        borderaxespad=0,
    )
    axl.add_artist(leg)
fp.panel_letter(axe, "e", x=-0.06, y=1.02)

# ---------------- (b-d) correlations between means ----------------
VAR = [
    (axb, "SM occupancy (%)", lambda k: 35 + 18 * k, 4.0, "b"),
    (axc, "Memory throughput (GB/s)", lambda k: 250 + 220 * k, 70, "c"),
    (axd, "Parameters (millions)", lambda k: 10 + 45 * k, 18, "d"),
]
mean_e = np.array([last[x].mean() for x in WORKLOADS])
sem_e = np.array([stats.sem(last[x]) for x in WORKLOADS])
for ax, x_name, f, noise, panel_letter in VAR:
    xs = np.array([f(k) + rng.normal(0, noise) for k in slope])
    ex = np.abs(rng.normal(noise * 0.35, noise * 0.1, 12))
    for i, c in enumerate(WORKLOADS):
        ax.errorbar(
            xs[i],
            mean_e[i],
            xerr=ex[i],
            yerr=sem_e[i],
            fmt="s",
            ms=4.5,
            color=COLOR[c],
            mec=COLOR[c],
            elinewidth=0.8,
            capsize=1.6,
        )
    r, p = stats.pearsonr(xs, mean_e)
    ax.text(
        0.97,
        0.05,
        f"$r$ = {fp._num(f'{r:.4f}')}\n$P$ = {fp.format_p(p)}",
        transform=ax.transAxes,
        ha="right",
        va="bottom",
    )
    ax.set_xlabel(x_name)
    ax.set_ylim(0, 45)
    fp.panel_letter(ax, panel_letter, x=-0.22, y=1.02)
axb.set_ylabel("Energy at 15 epochs (MJ)")

# ---------------- (f) Spearman matrix ----------------
METRICS = [
    "GPU energy",
    "CPU energy",
    "DRAM energy",
    "Peak power",
    "Duration",
    "Temperature",
    "SM frequency",
    "Throttling",
]
ROWS = METRICS + METRICS
COLUMNS = [
    "Parameters",
    "FLOP / iteration",
    "Batch size",
    "Mixed precision",
    "SM occupancy",
    "Memory throughput",
    "L2 accesses",
    "PCIe transfers",
    "Depth",
    "Width",
    "Cap (W)",
    "Intensity score",
]
base = rng.normal(0, 0.35, (8, 12))
base[:3, :2] += 0.5
base[0:3, 10] -= 0.6
base[6, 10] += 0.7
R = np.clip(np.vstack([base, base * 0.8 + rng.normal(0, 0.15, (8, 12))]), -0.95, 0.95)
P = np.clip(10 ** (-6 * np.abs(R) + rng.normal(0, 0.3, R.shape)), 1e-6, 1)
cloud = fp.bubbles(axf, R, P, ROWS, COLUMNS, size_max=150)
axf.set_box_aspect(len(ROWS) / len(COLUMNS) * 0.62)
fp.row_block(axf, 0, 7, "Training", x=1.015, text_gap=0.025)
fp.row_block(axf, 8, 15, "Inference", x=1.015, text_gap=0.025)
# colour bar and area legend below the row labels
cax = axf.inset_axes([-0.40, -0.47, 0.022, 0.25])
cb = fig.colorbar(cloud, cax=cax)
cb.outline.set_linewidth(0.6)
cb.set_ticks([-0.5, 0, 0.5])
axf.text(
    -0.42, -0.17, "Spearman\ncoefficient ($r$)", transform=axf.transAxes, ha="left", va="bottom"
)
fp.size_legend(
    axf,
    title="$P$",
    size_max=150,
    loc="lower left",
    bbox_to_anchor=(-0.26, -0.52),
    labelspacing=0.9,
)
fp.panel_letter(axf, "f", x=-0.45, y=1.0)

fp.finish(fig, exclude=[axf, axe, axl, cax])
fp.clip_axes(axe, y=False)
t4.export(fig)
