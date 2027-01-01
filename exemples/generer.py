"""Crée des données d'essai entièrement fictives dans exemples/donnees-test.

Les noms, les machines et les mesures sont inventés. La graine est fixe : deux exécutions
donnent les mêmes valeurs. Les lois utilisées sont décrites dans GUIDE.md.

    uv run python exemples/generer.py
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

SORTIE = Path(__file__).resolve().parent / "donnees-test"
GRAINE = 20270101

# nom : (architecture, puissance maximale en W, performance maximale en Gop/s)
MACHINES = {
    "orion-1": ("Alizé", 180, 95),
    "orion-2": ("Alizé", 180, 92),
    "orion-3": ("Alizé", 200, 104),
    "vega-1": ("Boréal", 300, 210),
    "vega-2": ("Boréal", 300, 204),
    "vega-3": ("Boréal", 320, 223),
    "lyra-1": ("Cirrus", 250, 150),
    "lyra-2": ("Cirrus", 250, 156),
    "lyra-3": ("Cirrus", 270, 163),
}


def hill(x: np.ndarray, v: float, k: float, n: float) -> np.ndarray:
    return v * x**n / (k**n + x**n)


def forme(architecture: str, x: np.ndarray) -> np.ndarray:
    """Performance relative en fonction de la puissance relative ; vaut 1 quand x = 1."""
    lois = {
        "Alizé": lambda u: hill(u, 1.0, 0.45, 3.0),
        "Boréal": lambda u: hill(u, 0.40, 0.25, 8.0) + hill(u, 0.75, 0.75, 9.0),
        "Cirrus": lambda u: u**0.8,
    }
    loi = lois[architecture]
    return loi(x) / loi(np.array(1.0))


def machines(rng: np.random.Generator) -> None:
    """Un fichier YAML par machine : performance et puissance mesurées à 18 plafonds."""
    dossier = SORTIE / "machines"
    dossier.mkdir()
    plafonds = np.arange(15, 101, 5)
    for nom, (architecture, watts, perf) in MACHINES.items():
        mesures = []
        for plafond in plafonds:
            x = plafond / 100
            essais = perf * forme(architecture, np.array(x)) * rng.normal(1, 0.02, 5)
            mesures.append(
                {
                    "plafond_pct": int(plafond),
                    "puissance_w": round(float(watts * x * rng.normal(1, 0.005)), 1),
                    "performance_gops": round(float(essais.mean()), 2),
                    "ecart_type_gops": round(float(essais.std(ddof=1)), 2),
                    "repetitions": 5,
                }
            )
        fiche = {
            "machine": nom,
            "architecture": architecture,
            "puissance_max_w": watts,
            "mesures": mesures,
        }
        (dossier / f"{nom}.yaml").write_text(
            yaml.safe_dump(fiche, allow_unicode=True, sort_keys=False), encoding="utf-8"
        )


def latences(rng: np.random.Generator) -> None:
    """60 000 requêtes, trois politiques d'ordonnancement, 1 % de latences manquantes."""
    n = 60_000
    politique = rng.choice(["fifo", "priorite", "adaptative"], n)
    charge = rng.uniform(0.1, 0.95, n)
    base = pd.Series(politique).map({"fifo": 12.0, "priorite": 9.0, "adaptative": 8.0}).to_numpy()
    sensibilite = (
        pd.Series(politique).map({"fifo": 1.0, "priorite": 0.8, "adaptative": 0.45}).to_numpy()
    )
    latence = base * (1 + sensibilite * charge / (1 - charge)) * rng.lognormal(0, 0.35, n)
    latence[rng.random(n) < 0.01] = np.nan
    debut = pd.Timestamp("2026-11-02 08:00:00")
    pd.DataFrame(
        {
            "horodatage": debut
            + pd.to_timedelta(np.sort(rng.uniform(0, 7200, n)).round(3), unit="s"),
            "politique": politique,
            "charge": charge.round(3),
            "latence_ms": latence.round(2),
        }
    ).to_csv(SORTIE / "latences.csv.gz", index=False, compression={"method": "gzip", "mtime": 0})


def energie(rng: np.random.Generator) -> None:
    """Énergie et durée de quatre programmes sous cinq plafonds, huit répétitions."""
    programmes = {
        "compression": (40, 120),
        "rendu": (95, 300),
        "simulation": (150, 420),
        "tri": (22, 60),
    }
    lignes = []
    for programme, (kj, secondes) in programmes.items():
        for plafond in (100, 150, 200, 250, 300):
            # minimum d'énergie à 200 W ; la durée diminue quand le plafond augmente
            facteur_e = 0.80 + 0.20 * ((plafond - 200) / 100) ** 2
            facteur_t = (300 / plafond) ** 0.5
            for repetition in range(1, 9):
                lignes.append(
                    {
                        "programme": programme,
                        "plafond_w": plafond,
                        "repetition": repetition,
                        "energie_kj": round(kj * facteur_e * rng.normal(1, 0.03), 2),
                        "duree_s": round(secondes * facteur_t * rng.normal(1, 0.02), 1),
                    }
                )
    pd.DataFrame(lignes).to_parquet(SORTIE / "energie.parquet", index=False)


def methodes(rng: np.random.Generator) -> None:
    """Erreur de trois méthodes de prédiction sur vingt-quatre programmes (Excel)."""
    tableau = pd.DataFrame({"programme": [f"prog{i:02d}" for i in range(1, 25)]})
    for methode, erreur in {"lineaire": 18.0, "arbres": 9.0, "proposee": 5.0}.items():
        tableau[f"erreur_{methode}_pct"] = (erreur * rng.lognormal(0, 0.3, 24)).round(2)
    tableau.to_excel(SORTIE / "methodes.xlsx", index=False)


def telemetrie(rng: np.random.Generator) -> None:
    """Une heure de puissance et de température, une mesure par seconde (JSONL, zstd)."""
    t = np.arange(3600)
    puissance = 140 + 45 * ((t // 600) % 2) + rng.normal(0, 4, t.size)
    temperature = np.empty(t.size)
    temperature[0] = 45.0
    for i in range(1, t.size):  # la température suit la puissance avec un retard de 120 s
        equilibre = 30 + 0.2 * puissance[i]
        temperature[i] = temperature[i - 1] + (equilibre - temperature[i - 1]) / 120
    lignes = "".join(
        json.dumps(
            {"t_s": int(s), "puissance_w": round(float(p), 1), "temperature_c": round(float(c), 2)}
        )
        + "\n"
        for s, p, c in zip(t, puissance, temperature, strict=True)
    )
    (SORTIE / "telemetrie.jsonl.zst").write_bytes(zstandard.compress(lignes.encode()))


def journal(rng: np.random.Generator) -> None:
    """Journal texte d'un ordonnanceur fictif."""
    debut = pd.Timestamp("2026-11-02 08:00:00")
    instants = debut + pd.to_timedelta(np.sort(rng.integers(0, 7200, 1500)), unit="s")
    lignes = []
    for numero, instant in enumerate(instants, 1):
        machine = rng.choice(list(MACHINES))
        if rng.random() < 0.04:
            lignes.append(
                f"{instant} WARN  {machine} tache={numero} plafond depasse "
                f"puissance={rng.normal(310, 8):.1f}W"
            )
        else:
            lignes.append(
                f"{instant} INFO  {machine} tache={numero} terminee "
                f"duree={rng.gamma(4, 15):.1f}s energie={rng.gamma(5, 2):.2f}kJ"
            )
    (SORTIE / "ordonnanceur.log").write_text("\n".join(lignes) + "\n", encoding="utf-8")


def campagne(rng: np.random.Generator) -> None:
    """Archive de trois jours de mesures, un CSV par jour. Le débit gagne 10 % par jour."""
    with zipfile.ZipFile(SORTIE / "campagne.zip", "w", zipfile.ZIP_DEFLATED) as archive:
        for jour in range(1, 4):
            clients = np.repeat([1, 2, 4, 8, 16, 32, 64], 10)
            debit = 1000 * 1.1 ** (jour - 1) * clients / (1 + clients / 24)
            tampon = io.StringIO()
            pd.DataFrame(
                {
                    "clients": clients,
                    "debit_req_s": (debit * rng.normal(1, 0.04, clients.size)).round(1),
                }
            ).to_csv(tampon, index=False)
            archive.writestr(zipfile.ZipInfo(f"jour-{jour}/debit.csv"), tampon.getvalue())


def main() -> None:
    """Écrit tous les jeux de données ; refuse d'écraser un dossier existant."""
    SORTIE.mkdir()
    rng = np.random.default_rng(GRAINE)
    for creer in (machines, latences, energie, methodes, telemetrie, journal, campagne):
        creer(rng)
    print(f"Données d'essai écrites dans {SORTIE}")


if __name__ == "__main__":
    main()
