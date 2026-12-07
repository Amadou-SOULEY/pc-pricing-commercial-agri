"""Surveillance des dérives : stabilité du mix (PSI) et dérive de la sinistralité (A/E, CUSUM)."""

from __future__ import annotations

import numpy as np
import pandas as pd


def psi(expected: pd.Series, actual: pd.Series, bins: int = 10) -> float:
    """Population Stability Index entre deux distributions (numériques -> déciles de la référence)."""
    if pd.api.types.is_numeric_dtype(expected) and expected.nunique() > bins:
        edges = np.unique(np.quantile(expected.dropna(), np.linspace(0, 1, bins + 1)))
        edges[0], edges[-1] = -np.inf, np.inf
        e = pd.cut(expected, edges).value_counts(normalize=True, sort=False)
        a = pd.cut(actual, edges).value_counts(normalize=True, sort=False)
    else:
        e = expected.astype(str).value_counts(normalize=True)
        a = actual.astype(str).value_counts(normalize=True).reindex(e.index, fill_value=0)
    e, a = e.clip(lower=1e-4), a.reindex(e.index, fill_value=0).clip(lower=1e-4)
    return float(((a - e) * np.log(a / e)).sum())


def psi_report(
    df: pd.DataFrame,
    features: list[str],
    reference_year: int,
    warning: float,
    alert: float,
    population: pd.Series | None = None,
) -> pd.DataFrame:
    """PSI de chaque variable, chaque exercice vs l'exercice de référence (affaires nouvelles par défaut)."""
    d = df if population is None else df[population]
    ref = d[d["annee"] == reference_year]
    rows = []
    for year in sorted(d["annee"].unique()):
        if year == reference_year:
            continue
        cur = d[d["annee"] == year]
        for f in features:
            rows.append({"annee": year, "variable": f, "psi": psi(ref[f], cur[f])})
    out = pd.DataFrame(rows)
    out["statut"] = np.select([out["psi"] >= alert, out["psi"] >= warning], ["ALERTE", "VIGILANCE"], "OK")
    return out


def ae_drift(df: pd.DataFrame, expected: np.ndarray, by: str = "annee") -> pd.DataFrame:
    """Ratio observé / attendu (modèle figé) par exercice : une tendance signale une dérive du risque."""
    d = df.assign(attendu=expected)
    out = d.groupby(by).agg(observe=("nb_sinistres", "sum"), attendu=("attendu", "sum"))
    out["a_sur_e"] = out["observe"] / out["attendu"]
    return out.reset_index()


def cusum(
    ratios: pd.Series, target: float = 1.0, slack: float = 0.02, threshold: float = 0.08
) -> pd.DataFrame:
    """CUSUM unilatéral (hausse) sur une série de ratios A/E : alerte précoce d'une dérive persistante."""
    s, rows = 0.0, []
    for idx, r in ratios.items():
        s = max(0.0, s + (r - target - slack))
        rows.append({"periode": idx, "ratio": r, "cusum": s, "alerte": s > threshold})
    return pd.DataFrame(rows)
