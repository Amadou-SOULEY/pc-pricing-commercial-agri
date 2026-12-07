"""Préparation de freMTPL2 pour la chaîne de tarification (noms canoniques, tranches, géographie).

freMTPL2 ne contient qu'un exercice : la validation se fait sur un échantillon de test tiré au hasard
(80/20, graine fixe), et non out-of-time.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

# Centroïdes approximatifs des 22 anciennes régions (pour le lissage spatial du zonier régional)
REGION_CENTROIDS = {
    "Alsace": (48.32, 7.44),
    "Aquitaine": (44.70, -0.30),
    "Auvergne": (45.45, 3.15),
    "Basse-Normandie": (49.00, -0.60),
    "Bourgogne": (47.25, 4.50),
    "Bretagne": (48.15, -2.90),
    "Centre": (47.50, 1.70),
    "Champagne-Ardenne": (49.00, 4.40),
    "Corse": (42.15, 9.10),
    "Franche-Comte": (47.10, 6.20),
    "Haute-Normandie": (49.45, 1.00),
    "Ile-de-France": (48.70, 2.50),
    "Languedoc-Roussillon": (43.60, 3.50),
    "Limousin": (45.80, 1.60),
    "Lorraine": (48.80, 6.20),
    "Midi-Pyrenees": (43.80, 1.50),
    "Nord-Pas-de-Calais": (50.50, 2.80),
    "Pays-de-la-Loire": (47.40, -0.80),
    "Picardie": (49.70, 2.70),
    "Poitou-Charentes": (46.10, -0.30),
    "Provence-Alpes-Cotes-D'Azur": (43.90, 6.20),
    "Rhone-Alpes": (45.60, 5.50),
}
BINS = {
    "vehpower_bin": ("vehpower", [4, 5, 6, 7, 8, 9, 10, 12, np.inf]),
    "vehage_bin": ("vehage", [0, 1, 2, 4, 7, 10, 15, np.inf]),
    "drivage_bin": ("drivage", [18, 21, 25, 30, 40, 50, 60, 70, 80, np.inf]),
    "bonusmalus_bin": ("bonusmalus", [50, 51, 60, 70, 80, 90, 100, 125, np.inf]),
    "density_bin": ("density", [0, 40, 100, 250, 600, 1500, 4000, np.inf]),
}
FREQ_FEATURES = [
    "vehpower_bin",
    "vehage_bin",
    "drivage_bin",
    "bonusmalus_bin",
    "density_bin",
    "vehbrand",
    "vehgas",
    "area",
]
SEV_FEATURES = ["vehage_bin", "drivage_bin", "bonusmalus_bin", "vehgas"]
CONTINUOUS = ["vehpower", "vehage", "drivage", "bonusmalus", "density"]


def _label(lo: float, hi: float) -> str:
    return f"{lo:g}-{'inf' if np.isinf(hi) else f'{hi:g}'}"


def prepare(freq: pd.DataFrame, sev: pd.DataFrame, cap: float) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Ajoute tranches et géographie ; écrête les sinistres à ``cap`` (charge_ecretee)."""
    f = freq.copy()
    for name, (src, edges) in BINS.items():
        labels = [_label(edges[i], edges[i + 1]) for i in range(len(edges) - 1)]
        f[name] = pd.cut(f[src], edges, labels=labels, right=False).astype(str)
    f["lat"] = f["region"].map(lambda r: REGION_CENTROIDS.get(r, (46.5, 2.5))[0])
    f["lon"] = f["region"].map(lambda r: REGION_CENTROIDS.get(r, (46.5, 2.5))[1])
    s = sev.copy()
    s["charge_ecretee"] = s["charge"].clip(upper=cap)
    capped = s.groupby("policy_id")["charge_ecretee"].sum()
    f["charge_ecretee"] = f["policy_id"].map(capped).fillna(0.0)
    s = s.merge(f.drop(columns=["charge", "charge_ecretee", "nb_sinistres"]), on="policy_id")
    return f, s


def random_split(
    df: pd.DataFrame, test_share: float = 0.2, seed: int = 0, key: str = "policy_id"
) -> np.ndarray:
    """Masque d'apprentissage déterministe par contrat (le même contrat reste du même côté)."""
    rng = np.random.default_rng(seed)
    ids = df[key].unique()
    test_ids = set(rng.choice(ids, int(len(ids) * test_share), replace=False))
    return ~df[key].isin(test_ids).to_numpy()


def region_communes(freq: pd.DataFrame) -> pd.DataFrame:
    """Référentiel « géographique » au grain région, au format attendu par le Zonier."""
    regs = sorted(freq["region"].unique())
    return pd.DataFrame(
        {
            "code_insee": regs,
            "region": regs,
            "lat": [REGION_CENTROIDS[r][0] for r in regs],
            "lon": [REGION_CENTROIDS[r][1] for r in regs],
        }
    )
