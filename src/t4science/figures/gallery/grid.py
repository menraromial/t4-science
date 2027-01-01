"""Small multiples: 3 metrics x 3 models, one series per power cap.

Shared legend on top, column titles, metrics on the y axis of the first column only (with the
↑/↓ arrow of the better direction), mean ± standard deviation over 5 seeds, epoch boundaries as
thin dashed lines. Synthetic data with a fixed seed.
"""

import numpy as np
import paperfig as fp
import t4fig as t4

t4.style()
rng = np.random.default_rng(7)

MODELS = {"ResNet-50": 268, "VGG-16": 292, "BERT-base": 236}  # uncapped power (W)
CAPS = [
    ("no cap", None, fp.Q["red"]),
    ("250 W", 250, fp.Q["orange"]),
    ("200 W", 200, fp.Q["purple"]),
    ("150 W", 150, fp.Q["green"]),
]
EPOCHS = np.arange(1, 21)
SEEDS = 5

fig, axes = t4.figure(3, 3, height=4.1, sharex=True, sharey="row")

for j, (model, p_free) in enumerate(MODELS.items()):
    for name, cap, color in CAPS:
        p_eff = p_free if cap is None else min(cap, p_free)
        slowdown = (p_free / p_eff) ** 0.55  # a cap makes the run longer
        # power measured per epoch and per seed
        p = p_eff * (1 - 0.04 * np.exp(-EPOCHS / 3))[None, :] + rng.normal(
            0, 4, (SEEDS, EPOCHS.size)
        )
        throughput = 1000 / slowdown * (1 + 0.02 * np.log(EPOCHS))[None, :] + rng.normal(
            0, 18, (SEEDS, EPOCHS.size)
        )
        e_epoch = p * 120 * slowdown / 1000  # kJ, 120 s per uncapped epoch
        e_total = np.cumsum(e_epoch, axis=1) / 1000  # MJ
        for i, series in enumerate((p, throughput, e_total)):
            fp.band(
                axes[i, j],
                EPOCHS,
                series.mean(0),
                series.std(0),
                color,
                label=name if (i, j) == (0, 0) else None,
                lw=1.1,
            )

for j, model in enumerate(MODELS):
    axes[0, j].set_title(model)
    axes[2, j].set_xlabel("Epoch")
    for i in range(3):
        fp.boundaries(axes[i, j], EPOCHS[:-1] + 0.5)
for i, label in enumerate(("Power (W)", "Throughput (img/s) ↑", "Total energy\n(MJ) ↓")):
    axes[i, 0].set_ylabel(label)
axes[2, 0].set_xticks([1, 10, 20])
axes[2, 0].set_xlim(1, 20)

fp.legend_top(fig, axes[0, 0].get_legend_handles_labels())
t4.export(fig)
