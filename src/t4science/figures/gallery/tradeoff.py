"""Energy/time trade-off and validation of a predictor.

(a) one panel per model: error crosses (mean ± standard deviation on both axes) per method, grey
    contour lines of the energy-delay product (EDP) in the background, the contour of the
    reference in a darker shade through the "no cap" circle;
(b) predicted against measured, coloured by family, dashed diagonal, Spearman ρ in the corner,
    legend below the axis on two rows.
Synthetic data with a fixed seed.
"""

import numpy as np
import paperfig as fp
import t4fig as t4
from matplotlib.lines import Line2D
from scipy import stats

t4.style()
rng = np.random.default_rng(5)

fig = t4.figure(height=2.25)[0]
fig.clf()
left, right = fig.subfigures(1, 2, width_ratios=[3, 1.25])
axes = left.subplots(1, 3, sharey=True)

METHODS = [
    ("Fixed cap", fp.Q["blue"], (1.22, 0.86)),
    ("DVFS", fp.Q["green"], (1.10, 0.93)),
    ("Profiling", fp.Q["purple"], (1.07, 0.82)),
    ("GNN (ours)", fp.Q["orange"], (1.08, 0.83)),
]
MODELS = {"ResNet-50": 0.0, "VGG-16": -0.03, "BERT-base": 0.02}

for ax, (model, d) in zip(axes, MODELS.items()):
    fp.contours(ax, lambda t, e: t * e, (0.85, 1.4), (0.7, 1.1), levels=np.arange(0.6, 1.5, 0.1))
    t = np.linspace(0.88, 1.38, 50)
    ax.plot(t, 1 / t, color="#555555", lw=1.1, zorder=1)  # EDP of the reference
    ax.scatter([1], [1], s=55, facecolor="#DDDDDD", edgecolor="#555555", lw=0.9, zorder=4)
    for name, c, (mt, me) in METHODS:
        tt = mt + d + rng.normal(0, 0.03, 6)
        ee = me + d + rng.normal(0, 0.025, 6)
        ax.errorbar(
            tt.mean(),
            ee.mean(),
            xerr=tt.std(),
            yerr=ee.std(),
            fmt="none",
            ecolor=c,
            elinewidth=1.4,
            zorder=3,
        )
    ax.set_title(model)
    ax.set_xlim(0.9, 1.35)
    ax.set_ylim(0.72, 1.06)
    ax.set_xlabel("Relative time")
axes[0].set_ylabel("Relative energy ↓")
fp.panel_letter(axes[0], "a", x=-0.38, y=1.02)
left.legend(
    [fp.handle(c, n, ls="-") for n, c, _ in METHODS]
    + [Line2D([], [], marker="o", ls="none", ms=6, mfc="#DDDDDD", mec="#555555")],
    [n for n, _, _ in METHODS] + ["no cap"],
    loc="lower center",
    bbox_to_anchor=(0.5, 1.0),
    ncol=5,
)

# ---------------- (b) predicted against measured ----------------
axb = right.subplots()
FAMILIES = [
    ("CNN", fp.Q["green"]),
    ("Transformer", fp.Q["red"]),
    ("RNN", fp.Q["purple"]),
    ("GNN", fp.Q["yellow"]),
]
all_m, all_p = [], []
for name, c in FAMILIES:
    m = rng.uniform(5, 95, 12)
    p = m * rng.normal(1.0, 0.08, m.size) + rng.normal(0, 3, m.size)
    axb.scatter(m, p, s=10, color=c, lw=0, label=name, zorder=3)
    all_m.append(m)
    all_p.append(p)
rho = stats.spearmanr(np.concatenate(all_m), np.concatenate(all_p)).statistic
axb.plot([0, 100], [0, 100], color=fp.LIGHT_GREY, ls=(0, (3, 2)), lw=0.8, zorder=1)
axb.text(
    0.97,
    0.05,
    f"Spearman $\\rho$ = {rho:.2f}\nMAPE 7.4 %",
    transform=axb.transAxes,
    ha="right",
    va="bottom",
    fontsize=6.8,
)
axb.set_xlim(0, 100)
axb.set_ylim(0, 110)
axb.set_xlabel("Measured energy (kJ)")
axb.set_ylabel("Predicted energy (kJ)")
axb.legend(
    loc="upper center", bbox_to_anchor=(0.5, -0.3), ncol=2, handletextpad=0.1, markerscale=1.2
)
fp.panel_letter(axb, "b", x=-0.3, y=1.02)

t4.export(fig)
