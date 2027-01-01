"""Screening of counters, for the Nature template: biplot, diverging heatmap, volcano, violins.

(a) biplot: runs coloured by workload, dispersion ellipses per class, arrows of the variables that
    contribute most, P of the global test in the corner;
(b) diverging heatmap (log2 of the ratio to the reference), titled groups above, two blocks of
    rows, P per row on the right, small colour bar;
(c) volcano: log2 FC against −log10 P, dotted thresholds, named counters;
(d) violins and points, two classes.
Synthetic data with a fixed seed.
"""

import matplotlib as mpl
import numpy as np
import paperfig as fp
import t4fig as t4
from scipy import stats

t4.style()
rng = np.random.default_rng(12)
PURPLE, GREY_C = "#9B4FB0", "#9A9A9A"

fig = t4.figure(height=6.2)[0]
fig.clf()
r1, r2 = fig.subfigures(2, 1, height_ratios=[1, 1], hspace=0.05)
axa, axb = r1.subplots(1, 2, gridspec_kw={"width_ratios": [1.05, 1.3]})
axc, axd1, axd2 = r2.subplots(1, 3, gridspec_kw={"width_ratios": [1.5, 0.5, 0.5]})

# ---------------- (a) biplot ----------------
GROUPS = [
    ("GPT-2", fp.NATURE[0], 1, (-0.42, -0.32)),
    ("ViT-B/16", fp.NATURE[4], 1, (-0.36, 0.12)),
    ("LSTM", fp.NATURE[9], 0, (0.32, 0.18)),
    ("GCN", fp.NATURE[11], 0, (0.42, -0.16)),
]
xs = {0: [], 1: []}
for name, c, group, (mx, my) in GROUPS:
    pts = np.c_[rng.normal(mx, 0.07, 5), rng.normal(my, 0.08, 5)]
    axa.scatter(pts[:, 0], pts[:, 1], s=14, c=c, lw=0, zorder=3)
    # label on the outer side of the scatter, away from the neighbouring points
    axa.text(
        mx + np.sign(mx) * 0.16,
        my,
        name,
        color=c,
        fontsize=6.8,
        zorder=4,
        va="center",
        ha="left" if mx > 0 else "right",
    )
    xs[group].append(pts)
for group, hue in ((1, PURPLE), (0, GREY_C)):
    p = np.vstack(xs[group])
    fp.ellipse(axa, p[:, 0], p[:, 1], n_std=2.2, fc=mpl.colors.to_rgba(hue, 0.18), zorder=1)
ARROWS = [
    ("SM occupancy", (-0.62, 0.62)),
    ("FP16 instructions", (-0.52, 0.34)),
    ("HBM throughput", (-0.58, -0.62)),
    ("L2 misses", (-0.08, -0.86)),
    ("PCIe transfers", (0.55, 0.66)),
    ("CPU stalls", (0.68, 0.40)),
    ("GPU idle", (0.62, -0.58)),
]
for name, (dx, dy) in ARROWS:
    axa.annotate(
        "",
        (dx, dy),
        (0, 0),
        arrowprops=dict(arrowstyle="-|>", lw=0.7, color="#555555", mutation_scale=6),
    )
    axa.text(
        dx * 1.07,
        dy * 1.07 + (0.05 if dy > 0 else -0.05),
        name,
        style="italic",
        fontsize=6.3,
        ha="right" if dx < -0.2 else ("center" if dx < 0.2 else "left"),
        va="center",
    )
axa.text(0.03, 0.03, "$P$ = 0.004", transform=axa.transAxes)
axa.set_xlim(-1.7, 1.7)
axa.set_ylim(-1.15, 1.0)
axa.set_xticks([-1, -0.5, 0, 0.5, 1])
axa.set_yticks([-1, -0.5, 0, 0.5])
for side in ("top", "right"):
    axa.spines[side].set_visible(True)
axa.set_xlabel("Axis 1 (45.7 %)")
axa.set_ylabel("Axis 2 (36.7 %)")
fp.panel_letter(axa, "a", x=-0.2, y=1.02)

# ---------------- (b) diverging heatmap ----------------
ROWS = [
    "GPU energy",
    "DRAM energy",
    "Peak power",
    "Temperature",
    "SM frequency",
    "SM occupancy",
    "HBM throughput",
    "L2 misses",
]
GRP = [("GPT-2", 5), ("ViT-B/16", 5), ("LSTM", 5), ("GCN", 5)]
M = rng.normal(0, 0.7, (8, 20))
M[:4, :10] += 1.0
M[:4, 10:] -= 0.8
M[4:, :10] -= 0.5
M[4:, 10:] += 0.6
M = np.clip(M, -2, 2)
im = fp.diverging_heatmap(axb, M, ROWS, cmap="PiYG_r", vmax=2, groups=GRP, separations=[4])
for i in range(8):
    p = stats.ttest_ind(M[i, :10], M[i, 10:]).pvalue
    axb.text(20.4, i + 0.5, f"$P$ = {fp.format_p(p)}", va="center", ha="left")
cax = axb.inset_axes([1.36, 0.55, 0.025, 0.3])
cb = fig.colorbar(im, cax=cax, ticks=[-2, 0, 2])
cb.outline.set_linewidth(0.5)
cax.set_title("log$_2$\nratio", fontsize=6.8, pad=3)
fp.panel_letter(axb, "b", x=-0.3, y=1.08)

# ---------------- (c) volcano ----------------
n = 900
lfc = rng.normal(0, 0.45, n)
logp = np.abs(rng.normal(0, 0.45, n)) + np.abs(lfc) * 0.7
top = rng.choice(n, 14, replace=False)
lfc[top] = rng.uniform(0.35, 1.0, 14)
logp[top] = rng.uniform(1.4, 2.6, 14)
lfc[top[:2]] = [-0.25, -0.4]
logp[top[:2]] = [1.6, 1.4]
names = {
    "Context switches": top[0],
    "CPU stalls": top[1],
    "SM occupancy": top[2],
    "Tensor Core cycles": top[3],
    "HBM throughput": top[4],
    "FP16 instructions": top[5],
}
fp.volcano(ax=axc, lfc=lfc, logp=logp, colors=("#2E6F7E", PURPLE), labels=names, size=5)
axc.set_xlim(-2.5, 2.5)
axc.set_ylim(0, 3)
axc.set_xlabel("log$_2$(ratio of means)")
axc.set_ylabel("−log$_{10}$($P$)")
axc.set_title("Efficient against inefficient runs")
fp.panel_letter(axc, "c", x=-0.12, y=1.02)

# ---------------- (d) violins and points ----------------
for ax, title, (m0, m1) in (
    (axd1, "SM occupancy", (0.0, 0.45)),
    (axd2, "HBM throughput", (-0.4, 0.3)),
):
    g0 = rng.normal(m0, 0.35, 30)
    g1 = rng.normal(m1, 0.7, 30)
    fp.violin(ax, [g0, g1], [0, 1], ["#2E6F7E", PURPLE], width=0.7)
    for v, x0, c in ((g0, 0, "#2E6F7E"), (g1, 1, PURPLE)):
        ax.scatter(x0 + fp._swarm(v, 0.05, 0.08), v, s=7, c=c, edgecolors=fp.INK, lw=0.3, zorder=3)
    ax.axhline(0, color=fp.INK, lw=0.6, ls=(0, (1, 1.5)))
    ax.set_xticks(
        [0, 1], ["inefficient", "efficient"], rotation=40, ha="right", rotation_mode="anchor"
    )
    ax.set_xlim(-0.6, 1.6)
    ax.set_ylim(-2.5, 3)
    ax.set_title(title)
    fp.bracket(ax, 0, 1, 2.6, stats.ttest_ind(g0, g1).pvalue)
axd1.set_ylabel("log$_2$ ratio")
fp.panel_letter(axd1, "d", x=-0.55, y=1.02)

fp.finish(fig, exclude=[axa, axb, cax])
t4.export(fig)
