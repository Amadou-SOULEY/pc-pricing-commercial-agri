"""Sinistres graves : théorie des valeurs extrêmes (POT / loi de Pareto généralisée).

Appliqué aux sinistres **incendie d'entreprises** (frecomfire) et **pertes d'exploitation** (frebiloss) :

* fonction d'excès moyen et stabilité du paramètre de forme -> choix du seuil ;
* ajustement GPD au-delà du seuil, intervalles par bootstrap ;
* niveaux de retour (sinistre centennal…) à partir de la fréquence annuelle des dépassements ;
* **chargement d'écrêtement** : part de la charge au-delà d'un plafond, à mutualiser dans le tarif.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy import stats


def mean_excess(x: np.ndarray, thresholds: np.ndarray) -> pd.DataFrame:
    x = np.asarray(x, float)
    rows = [
        {"seuil": u, "exces_moyen": float((x[x > u] - u).mean()), "n_depassements": int((x > u).sum())}
        for u in thresholds
        if (x > u).sum() >= 10
    ]
    return pd.DataFrame(rows)


def shape_stability(x: np.ndarray, thresholds: np.ndarray) -> pd.DataFrame:
    rows = []
    for u in thresholds:
        exc = x[x > u] - u
        if len(exc) < 30:
            continue
        xi, _, sigma = stats.genpareto.fit(exc, floc=0)
        rows.append({"seuil": u, "forme_xi": xi, "echelle_sigma": sigma, "n_depassements": len(exc)})
    return pd.DataFrame(rows)


@dataclass
class GPDTail:
    threshold: float
    xi: float = np.nan
    sigma: float = np.nan
    rate_per_year: float = np.nan
    n_exceed: int = 0

    def fit(self, x: np.ndarray, n_years: float) -> GPDTail:
        x = np.asarray(x, float)
        exc = x[x > self.threshold] - self.threshold
        self.xi, _, self.sigma = stats.genpareto.fit(exc, floc=0)
        self.n_exceed = len(exc)
        self.rate_per_year = len(exc) / n_years
        self._x = x
        return self

    def bootstrap_xi(self, n: int = 200, seed: int = 0) -> tuple[float, float]:
        rng = np.random.default_rng(seed)
        exc = self._x[self._x > self.threshold] - self.threshold
        xis = [stats.genpareto.fit(rng.choice(exc, len(exc)), floc=0)[0] for _ in range(n)]
        return float(np.quantile(xis, 0.05)), float(np.quantile(xis, 0.95))

    def return_level(self, years: float) -> float:
        """Montant dépassé en moyenne une fois tous les ``years`` ans."""
        p = 1 / (years * self.rate_per_year)
        return float(self.threshold + stats.genpareto.ppf(1 - p, self.xi, scale=self.sigma))

    def capping_loading(self, cap: float) -> float:
        """E[(X - cap)+] / E[min(X, cap)] : empirique sous le seuil, GPD au-delà (queue lissée)."""
        x = self._x
        below = np.minimum(x, cap).sum()
        if cap <= self.threshold:
            return float(np.clip(x - cap, 0, None).sum() / below)
        # espérance de l'excès au-delà de cap pour une GPD (xi < 1)
        p_u = (x > self.threshold).mean()
        surv_cap = stats.genpareto.sf(cap - self.threshold, self.xi, scale=self.sigma)
        mean_excess_cap = (self.sigma + self.xi * (cap - self.threshold)) / (1 - self.xi)
        excess_mean = p_u * surv_cap * mean_excess_cap
        return float(excess_mean * len(x) / below)

    def summary(self) -> dict:
        return {
            "seuil": self.threshold,
            "forme_xi": self.xi,
            "echelle_sigma": self.sigma,
            "depassements_par_an": self.rate_per_year,
            "n_depassements": self.n_exceed,
        }


def annual_profile(df: pd.DataFrame, amount: str = "charge_keur_2007") -> pd.DataFrame:
    return (
        df.groupby("annee")
        .agg(
            nb_sinistres=(amount, "size"),
            charge_totale=(amount, "sum"),
            sinistre_max=(amount, "max"),
            mediane=(amount, "median"),
        )
        .reset_index()
    )
