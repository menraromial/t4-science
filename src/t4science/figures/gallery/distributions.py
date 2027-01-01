"""Distributions: densities with markers, two-colour violins, box plots.

(a) grey density of the measured population and the means of three methods as dashed vertical
    lines, one panel per GPU;
(b) grey reference and red method violins with mean ± CI;
(c) light blue box plots.
Synthetic data with a fixed seed.
"""

import numpy as np
import paperfig as fp
import t4fig as t4

t4.style()
rng = np.random.default_rng(3)

# two subfigures: the top columns do not line up with the bottom ones
fig = t4.figure(height=3.6)[0]
fig.clf()
top, bottom = fig.subfigures(2, 1, height_ratios=[1, 1.15])
axes_a = top.subplots(1, 4)
axb, axc = bottom.subplots(1, 2)

# ---------------- (a) optimal cap measured over the job population ----------------
GPUS = {"A100": (190, 28), "V100": (165, 22), "RTX 3090": (240, 35), "T4": (52, 8)}
METHODS = [
    ("Fixed cap", fp.TRIO[0], 0.80),
    ("Profiling", fp.TRIO[1], 0.99),
    ("GNN", fp.TRIO[2], 1.03),
]
for j, (gpu, (mu, sd)) in enumerate(GPUS.items()):
    ax = axes_a[j]
    x = np.concatenate([rng.normal(mu, sd, 400), rng.normal(mu * 1.25, sd * 0.6, 120)])
    grid = np.linspace(x.min() - sd, x.max() + sd, 300)
    d = fp.kde(ax, x, grid)
    for name, c, factor in METHODS:
        fp.marker_line(ax, mu * factor, c)
    if j == 0:
        ax.text(
            mu * 1.08, d.max() * 0.1, "Measurements", color=fp.GREY, fontsize=8, fontweight="bold"
        )
        fp.panel_letter(ax, "a", x=-0.12, y=1.12)
    ax.set_title(gpu)
    ax.set_yticks([])
    ax.spines["left"].set_visible(False)
    ax.set_xlabel("optimal cap (W)")
fig.legend(
    [fp.handle(c, n, ls=(0, (4, 2.5))) for n, c, _ in METHODS],
    [n for n, _, _ in METHODS],
    loc="lower center",
    bbox_to_anchor=(0.5, 1.0),
    ncol=3,
)

# ---------------- (b) violins: relative prediction error ----------------
TARGETS = ["Energy", "Duration", "Power"]
series, positions, colors = [], [], []
for i, (m_ref, m_gnn) in enumerate([(14, 5), (11, 6), (8, 3)]):
    for k, (m, c) in enumerate([(m_ref, fp.LIGHT_GREY), (m_gnn, fp.TRIO[1])]):
        series.append(np.abs(rng.normal(m, m * 0.45, 60)))
        positions.append(i * 1.0 + (k - 0.5) * 0.36)
        colors.append(c)
fp.violin(axb, series, positions, colors, width=0.32)
axb.set_xticks(range(3), TARGETS)
axb.set_ylabel("Relative error (%) ↓")
axb.axhline(0, color=fp.GREY, lw=0.6, ls=(0, (3, 2)))
axb.text(-0.18, 31, "MLP", color=fp.GREY, fontsize=8, fontweight="bold", ha="center")
axb.text(0.18, 21, "GNN", color=fp.TRIO[1], fontsize=8, fontweight="bold", ha="center")
fp.panel_letter(axb, "b", x=-0.12)

# ---------------- (c) box plots: detection of badly capped jobs ----------------
scores = [np.clip(rng.normal(m, s, 50), 0, 1) for m, s in [(0.86, 0.06), (0.78, 0.1), (0.81, 0.07)]]
fp.boxes(axc, scores, ["Precision", "Recall", "F1"])
axc.set_ylabel("Score")
axc.set_ylim(0.4, 1.02)
axc.yaxis.grid(True)
axc.set_axisbelow(True)
fp.panel_letter(axc, "c", x=-0.12)

t4.export(fig)
