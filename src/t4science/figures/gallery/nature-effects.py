"""Comparing two conditions, for the Nature template: no cap (grey control) and predicted cap
(colour).

(a) mean ± SEM curves with P per point;
(b) bars, individual points and P bracket;
(c-d) swarms coloured by GPU, mean ± SEM, brackets, under a ruled group title;
(e) four swarms side by side, slanted labels;
(f) paired before/after measurements.
Synthetic data with a fixed seed.
"""

import numpy as np
import paperfig as fp
import t4fig as t4
from scipy import stats

t4.style()
rng = np.random.default_rng(21)
BASELINE, CAPPED = fp.CONTROL, fp.NATURE[1]
GPU = {"A100": fp.NATURE[0], "V100": fp.NATURE[3], "RTX 3090": fp.NATURE[7], "T4": fp.NATURE[10]}

fig = t4.figure(height=5.3)[0]
fig.clf()
top, bottom = fig.subfigures(2, 1, height_ratios=[1, 1.05], hspace=0.08)
axa, axb, axc, axd = top.subplots(1, 4, gridspec_kw={"width_ratios": [1.5, 0.75, 0.8, 0.8]})
axe = bottom.subplots(1, 6, gridspec_kw={"width_ratios": [1, 1, 1, 1, 0.85, 0.85]})

# ---------------- (a) total energy per epoch ----------------
ep = np.arange(2, 21, 3)
n = 8
# one slope per run: the gap only becomes significant at the end
e_t = rng.normal(2.0, 0.22, (n, 1)) * ep[None, :] + rng.normal(0, 1.0, (n, ep.size)) + 2
e_p = rng.normal(1.55, 0.22, (n, 1)) * ep[None, :] + rng.normal(0, 1.0, (n, ep.size)) + 2
for series, c, name in ((e_t, BASELINE, "no cap"), (e_p, CAPPED, "predicted cap")):
    fp.error_curve(axa, ep, series.mean(0), stats.sem(series, axis=0), c, label=name)
ps = [stats.ttest_ind(e_t[:, k], e_p[:, k]).pvalue for k in range(ep.size)]
kept = [k for k in range(ep.size - 3, ep.size) if ps[k] < 0.05]  # last three points
fp.p_labels(axa, ep[kept], (e_t.mean(0) + stats.sem(e_t, axis=0))[kept], np.array(ps)[kept])
axa.set_xticks(ep)
axa.set_ylim(0, 50)
axa.set_xlabel("Epoch")
axa.set_ylabel("Total energy (kJ)")
axa.legend(loc="upper left")
fp.panel_letter(axa, "a", x=-0.22, y=1.0)

# ---------------- (b) final energy: bars and points ----------------
last_t, last_p = e_t[:, -1], e_p[:, -1]
fp.bars_points(axb, [last_t, last_p], [0, 1], [BASELINE, CAPPED])
axb.set_xticks([0, 1], ["no\ncap", "predicted\ncap"])
axb.set_xlim(-0.6, 1.6)
axb.set_ylim(0, 60)
axb.set_ylabel("Energy at 20 epochs (kJ)")
fp.bracket(
    axb,
    0,
    1,
    last_t.max() + 5,
    stats.ttest_ind(last_t, last_p).pvalue,
    feet=(last_t.max() + 2, last_p.max() + 2),
)
fp.panel_letter(axb, "b", x=-0.55, y=1.0)

# ---------------- (c-d) swarms coloured by GPU, group title ----------------
gpu_names = list(GPU)
for ax, (title, m_t, m_p, ymax), panel_letter in zip(
    (axc, axd), (("SM occupancy", 62, 71, 100), ("Memory throughput", 48, 41, 80)), "cd"
):
    groups, colors = [], []
    for m in (m_t, m_p):
        g = rng.integers(0, 4, 22)
        groups.append(np.clip(rng.normal(m, 9, 22), 5, ymax - 8))
        colors.append([GPU[gpu_names[i]] for i in g])
    fp.points_mean(ax, groups, [0, 1], colors)
    ax.set_xticks([0, 1], ["no\ncap", "predicted\ncap"])
    ax.set_xlim(-0.6, 1.6)
    ax.set_ylim(0, ymax * 1.12)
    ax.set_title(title, style="italic")
    ax.set_ylabel("% of maximum")
    p = stats.ttest_ind(*groups).pvalue
    fp.bracket(ax, 0, 1, ymax, p, feet=(max(groups[0]) + 3, max(groups[1]) + 3))
    fp.panel_letter(ax, panel_letter, x=-0.5, y=1.08)
fp.group_title([axc, axd], "During training")

# ---------------- (e) four metrics, two policies ----------------
METRICS = [
    ("SM frequency", 78, 64),
    ("Temperature", 81, 70),
    ("Throttling", 22, 9),
    ("Time at P$_{max}$", 64, 30),
]
for ax, (title, m1, m2) in zip(axe[:4], METRICS):
    g1 = np.clip(rng.normal(m1, 4, 4), 0, 100)
    g2 = np.clip(rng.normal(m2, 14, 5), 0, 100)
    fp.points_mean(ax, [g1, g2], [0, 1], [CAPPED, fp.NATURE[7]], step=0.09)
    ax.set_ylim(0, 112)
    ax.set_xlim(-0.6, 1.6)
    ax.set_xticks(
        [0, 1], ["300→200 W", "200→300 W"], rotation=40, ha="right", rotation_mode="anchor"
    )
    ax.set_title(title)
    fp.bracket(ax, 0, 1, 100, stats.mannwhitneyu(g1, g2).pvalue)
axe[0].set_ylabel("% of iterations")
fp.panel_letter(axe[0], "e", x=-0.45, y=1.08)

# ---------------- (f) paired measurements ----------------
before = rng.normal(285, 12, 6)
after = before - rng.normal(70, 15, 6)
fp.pairs(axe[4], before, after, CAPPED)
fp.bracket(axe[4], 0, 1, 330, stats.wilcoxon(before, after).pvalue)
axe[4].set_ylim(150, 355)
axe[4].set_ylabel("Mean power (W)")
axe[4].set_title("GPU", style="italic")
before2 = rng.normal(31, 3, 6)
after2 = before2 - rng.normal(4.5, 1.6, 6)
fp.pairs(axe[5], before2, after2, fp.NATURE[7])
fp.bracket(axe[5], 0, 1, 40, stats.wilcoxon(before2, after2).pvalue)
axe[5].set_ylim(15, 43)
axe[5].set_ylabel("Energy per epoch (kJ)")
axe[5].set_title("Node", style="italic")
for ax in axe[4:]:
    ax.set_xlim(-0.4, 1.4)
    ax.set_xticks([0, 1], ["before", "after"], rotation=40, ha="right", rotation_mode="anchor")
fp.panel_letter(axe[4], "f", x=-0.75, y=1.08)

# legend of the GPU colours (for c-d), on the right of the top row
top.legend(
    [fp.handle(c, n, marker="o", ls="none") for n, c in GPU.items()],
    list(GPU),
    loc="center left",
    bbox_to_anchor=(1.0, 0.5),
    handletextpad=0.1,
    title="GPU",
    alignment="left",
)

fp.finish(fig)
t4.export(fig)
