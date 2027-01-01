"""Creates entirely fictional test data in examples/test-data.

The names, machines and measurements are invented. The seed is fixed: two runs give the same values.
The laws behind them are described in GUIDE.md.

    uv run python examples/generate.py
"""

from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
import yaml
import zstandard

OUTPUT = Path(__file__).resolve().parent / "test-data"
SEED = 20270101

# name: (architecture, maximum power in W, maximum performance in Gop/s)
MACHINES = {
    "orion-1": ("Zephyr", 180, 95),
    "orion-2": ("Zephyr", 180, 92),
    "orion-3": ("Zephyr", 200, 104),
    "vega-1": ("Boreal", 300, 210),
    "vega-2": ("Boreal", 300, 204),
    "vega-3": ("Boreal", 320, 223),
    "lyra-1": ("Cirrus", 250, 150),
    "lyra-2": ("Cirrus", 250, 156),
    "lyra-3": ("Cirrus", 270, 163),
}


def hill(x: np.ndarray, v: float, k: float, n: float) -> np.ndarray:
    return v * x**n / (k**n + x**n)


def shape(architecture: str, x: np.ndarray) -> np.ndarray:
    """Relative performance against relative power, equal to 1 when x = 1."""
    laws = {
        "Zephyr": lambda u: hill(u, 1.0, 0.45, 3.0),
        "Boreal": lambda u: hill(u, 0.40, 0.25, 8.0) + hill(u, 0.75, 0.75, 9.0),
        "Cirrus": lambda u: u**0.8,
    }
    law = laws[architecture]
    return law(x) / law(np.array(1.0))


def machines(rng: np.random.Generator) -> None:
    """One YAML file per machine: performance and power measured at 18 caps."""
    folder = OUTPUT / "machines"
    folder.mkdir()
    caps = np.arange(15, 101, 5)
    for name, (architecture, watts, perf) in MACHINES.items():
        points = []
        for cap in caps:
            x = cap / 100
            runs = perf * shape(architecture, np.array(x)) * rng.normal(1, 0.02, 5)
            points.append(
                {
                    "cap_pct": int(cap),
                    "power_w": round(float(watts * x * rng.normal(1, 0.005)), 1),
                    "performance_gops": round(float(runs.mean()), 2),
                    "std_gops": round(float(runs.std(ddof=1)), 2),
                    "repeats": 5,
                }
            )
        sheet = {
            "machine": name,
            "architecture": architecture,
            "max_power_w": watts,
            "measurements": points,
        }
        (folder / f"{name}.yaml").write_text(
            yaml.safe_dump(sheet, allow_unicode=True, sort_keys=False), encoding="utf-8"
        )


def latencies(rng: np.random.Generator) -> None:
    """60,000 requests, three scheduling policies, 1% of the latencies missing."""
    n = 60_000
    policy = rng.choice(["fifo", "priority", "adaptive"], n)
    load = rng.uniform(0.1, 0.95, n)
    base = pd.Series(policy).map({"fifo": 12.0, "priority": 9.0, "adaptive": 8.0}).to_numpy()
    sensitivity = pd.Series(policy).map({"fifo": 1.0, "priority": 0.8, "adaptive": 0.45}).to_numpy()
    latency = base * (1 + sensitivity * load / (1 - load)) * rng.lognormal(0, 0.35, n)
    latency[rng.random(n) < 0.01] = np.nan
    start = pd.Timestamp("2026-11-02 08:00:00")
    pd.DataFrame(
        {
            "timestamp": start
            + pd.to_timedelta(np.sort(rng.uniform(0, 7200, n)).round(3), unit="s"),
            "policy": policy,
            "load": load.round(3),
            "latency_ms": latency.round(2),
        }
    ).to_csv(OUTPUT / "latencies.csv.gz", index=False, compression={"method": "gzip", "mtime": 0})


def energy(rng: np.random.Generator) -> None:
    """Energy and duration of four programs under five caps, eight repeats."""
    programs = {
        "compression": (40, 120),
        "rendering": (95, 300),
        "simulation": (150, 420),
        "sorting": (22, 60),
    }
    rows = []
    for program, (kj, seconds) in programs.items():
        for cap in (100, 150, 200, 250, 300):
            # minimum energy at 200 W; the duration falls as the cap rises
            energy_factor = 0.80 + 0.20 * ((cap - 200) / 100) ** 2
            time_factor = (300 / cap) ** 0.5
            for repeat in range(1, 9):
                rows.append(
                    {
                        "program": program,
                        "cap_w": cap,
                        "repeat": repeat,
                        "energy_kj": round(kj * energy_factor * rng.normal(1, 0.03), 2),
                        "duration_s": round(seconds * time_factor * rng.normal(1, 0.02), 1),
                    }
                )
    pd.DataFrame(rows).to_parquet(OUTPUT / "energy.parquet", index=False)


def methods(rng: np.random.Generator) -> None:
    """Error of three prediction methods on twenty-four programs (Excel)."""
    table = pd.DataFrame({"program": [f"prog{i:02d}" for i in range(1, 25)]})
    for method, error in {"linear": 18.0, "trees": 9.0, "proposed": 5.0}.items():
        table[f"error_{method}_pct"] = (error * rng.lognormal(0, 0.3, 24)).round(2)
    table.to_excel(OUTPUT / "methods.xlsx", index=False)


def telemetry(rng: np.random.Generator) -> None:
    """One hour of power and temperature, one sample per second (JSONL, zstd)."""
    t = np.arange(3600)
    power = 140 + 45 * ((t // 600) % 2) + rng.normal(0, 4, t.size)
    temperature = np.empty(t.size)
    temperature[0] = 45.0
    for i in range(1, t.size):  # the temperature follows the power with a lag of 120 s
        balance = 30 + 0.2 * power[i]
        temperature[i] = temperature[i - 1] + (balance - temperature[i - 1]) / 120
    rows = "".join(
        json.dumps(
            {"t_s": int(s), "power_w": round(float(p), 1), "temperature_c": round(float(c), 2)}
        )
        + "\n"
        for s, p, c in zip(t, power, temperature, strict=True)
    )
    (OUTPUT / "telemetry.jsonl.zst").write_bytes(zstandard.compress(rows.encode()))


def log(rng: np.random.Generator) -> None:
    """Text log of a fictional scheduler."""
    start = pd.Timestamp("2026-11-02 08:00:00")
    times = start + pd.to_timedelta(np.sort(rng.integers(0, 7200, 1500)), unit="s")
    rows = []
    for number, time in enumerate(times, 1):
        machine = rng.choice(list(MACHINES))
        if rng.random() < 0.04:
            rows.append(
                f"{time} WARN  {machine} task={number} power cap exceeded "
                f"power={rng.normal(310, 8):.1f}W"
            )
        else:
            rows.append(
                f"{time} INFO  {machine} task={number} finished "
                f"duration={rng.gamma(4, 15):.1f}s energy={rng.gamma(5, 2):.2f}kJ"
            )
    (OUTPUT / "scheduler.log").write_text("\n".join(rows) + "\n", encoding="utf-8")


def campaign(rng: np.random.Generator) -> None:
    """Archive of three days of measurements, one CSV per day. The throughput gains 10% a day."""
    with zipfile.ZipFile(OUTPUT / "campaign.zip", "w", zipfile.ZIP_DEFLATED) as archive:
        for day in range(1, 4):
            clients = np.repeat([1, 2, 4, 8, 16, 32, 64], 10)
            throughput = 1000 * 1.1 ** (day - 1) * clients / (1 + clients / 24)
            buffer = io.StringIO()
            pd.DataFrame(
                {
                    "clients": clients,
                    "throughput_req_s": (throughput * rng.normal(1, 0.04, clients.size)).round(1),
                }
            ).to_csv(buffer, index=False)
            archive.writestr(zipfile.ZipInfo(f"day-{day}/throughput.csv"), buffer.getvalue())


def main() -> None:
    """Write all the datasets. An existing folder is never overwritten."""
    OUTPUT.mkdir()
    rng = np.random.default_rng(SEED)
    for create in (machines, latencies, energy, methods, telemetry, log, campaign):
        create(rng)
    print(f"Test data written to {OUTPUT}")


if __name__ == "__main__":
    main()
