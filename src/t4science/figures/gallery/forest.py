"""Forest plot and dumbbells: effect of three capping strategies per model.

(a) energy relative to "no cap": one point per seed in the background, mean and 95 % CI, vertical
    reference at 1, mean ratio and stars on the right;
(b) time overhead: dumbbells (grey line between extremes) and CI.
Dotted separator between families (CNN / Transformers). Synthetic data.
"""

import numpy as np
import paperfig as fp
import t4fig as t4
from matplotlib.transforms import blended_transform_factory
from scipy import stats

t4.style()
rng = np.random.default_rng(11)

MODELS = ["ResNet-50", "VGG-16", "MobileNetV3", "ViT-B/16", "BERT-base", "GPT-2 small"]
METHODS = [
    ("Fixed cap 200 W", fp.TRIO[0], "s"),
    ("Exhaustive profiling", fp.TRIO[1], "D"),
    ("Predicted cap (GNN)", fp.TRIO[2], "o"),
]
# mean effects (relative energy, time overhead in %) per method
EFFECT_E = np.array(
    [
        [0.86, 0.80, 0.97, 0.90, 0.88, 0.91],
        [0.80, 0.76, 0.90, 0.82, 0.81, 0.84],
        [0.82, 0.77, 0.92, 0.83, 0.82, 0.86],
    ]
)
EFFECT_T = np.array([[14, 18, 3, 11, 12, 9], [6, 9, 2, 7, 6, 5], [7, 10, 2, 8, 7, 6]], dtype=float)
SEEDS, SHIFT = 8, (0.24, 0.0, -0.24)

fig, (axa, axb) = t4.figure(1, 2, height=2.75, gridspec_kw={"width_ratios": [1.35, 1]})
ys = np.arange(len(MODELS))[::-1]
mean_t = np.zeros_like(EFFECT_T)

for k, (name, c, mk) in enumerate(METHODS):
    for i, y in enumerate(ys):
        e = EFFECT_E[k, i] + rng.normal(0, 0.025, SEEDS)
        t = EFFECT_T[k, i] + rng.normal(0, 1.6, SEEDS)
        yy = y + SHIFT[k]
        axa.scatter(
            e, yy + rng.uniform(-0.06, 0.06, SEEDS), s=5, color=c, alpha=0.35, lw=0, zorder=1
        )
        ci_e = stats.t.interval(0.95, SEEDS - 1, e.mean(), stats.sem(e))
        fp.point_ci(axa, yy, e.mean(), *ci_e, c, marker=mk, zorder=3)
        mean_t[k, i] = t.mean()
        ci_t = stats.t.interval(0.95, SEEDS - 1, t.mean(), stats.sem(t))
        fp.point_ci(axb, y, t.mean(), *ci_t, c, marker=mk, zorder=3)
        if k == 2:  # ratio and stars of the t test against 1 for our method
            p = stats.ttest_1samp(e, 1.0).pvalue
            axa.text(
                1.02,
                y,
                f"×{e.mean():.2f} {fp.stars(p)}",
                transform=blended_transform_factory(axa.transAxes, axa.transData),
                va="center",
                ha="left",
                color=c,
                fontsize=7,
            )

# dumbbells: grey line between the smallest and largest mean
for i, y in enumerate(ys):
    axb.plot(
        [mean_t[:, i].min(), mean_t[:, i].max()],
        [y, y],
        color=fp.FILL,
        lw=2.2,
        zorder=0,
        solid_capstyle="round",
    )

for ax in (axa, axb):
    ax.set_yticks(ys, MODELS)
    ax.set_ylim(-0.6, len(MODELS) - 0.4)
    ax.axhline(2.5, color=fp.GREY, lw=0.6, ls=(0, (1, 2)))  # CNN | Transformers
    ax.tick_params(axis="y", length=0)
    ax.spines["left"].set_visible(False)

axa.axvline(1.0, color=fp.LIGHT_GREY, lw=1.0, zorder=0)
axa.text(1.0, len(MODELS) - 0.45, "no cap", ha="center", va="bottom", color=fp.GREY, fontsize=6.5)
axa.set_xlabel("Energy relative to no cap (×) ↓")
axa.set_xlim(0.68, 1.06)
axb.set_xlabel("Time overhead (%) ↓")
axb.set_yticklabels([])
axb.set_xlim(-1, 22)
fp.panel_letter(axa, "a", x=-0.28)
fp.panel_letter(axb, "b", x=-0.06)

fp.legend_top(fig, [fp.handle(c, n, marker=m, ls="none") for n, c, m in METHODS])
t4.export(fig)
