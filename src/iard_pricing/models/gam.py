"""GAM de fréquence / coût : splines pénalisées sur les variables continues (scikit-learn).

Le GAM sert à (1) visualiser la forme réelle des effets continus (ex. âge du bâtiment, non linéaire)
et (2) choisir des découpages de tranches pertinents pour le GLM tarif.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import GammaRegressor, PoissonRegressor
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, SplineTransformer


@dataclass
class SplineGAM:
    categorical: list[str]
    continuous: list[str]
    kind: str = "frequency"
    alpha: float = 1e-4
    n_knots: int = 6

    def _pipeline(self) -> Pipeline:
        pre = ColumnTransformer(
            [
                (
                    "cat",
                    OneHotEncoder(handle_unknown="ignore", drop="first", sparse_output=False),
                    self.categorical,
                ),
                (
                    "spl",
                    SplineTransformer(
                        n_knots=self.n_knots, degree=3, knots="quantile", extrapolation="constant"
                    ),
                    self.continuous,
                ),
            ]
        )
        reg = (
            PoissonRegressor(alpha=self.alpha, max_iter=1000)
            if self.kind == "frequency"
            else GammaRegressor(alpha=self.alpha, max_iter=1000)
        )
        return Pipeline([("pre", pre), ("glm", reg)])

    def _X(self, df):
        X = df[self.categorical + self.continuous].copy()
        X[self.categorical] = X[self.categorical].astype(str)
        X[self.continuous] = np.log1p(X[self.continuous].astype(float))
        return X

    def fit(self, df: pd.DataFrame) -> SplineGAM:
        self.pipe_ = self._pipeline()
        if self.kind == "frequency":
            expo = df["exposition"].clip(lower=1e-6)
            self.pipe_.fit(self._X(df), df["nb_sinistres"] / expo, glm__sample_weight=expo)
        else:
            self.scale_ = float(df["charge_ecretee"].mean())
            self.pipe_.fit(self._X(df), df["charge_ecretee"] / self.scale_)
        self._ref = df
        return self

    def predict(self, df: pd.DataFrame) -> np.ndarray:
        pred = self.pipe_.predict(self._X(df))
        return pred if self.kind == "frequency" else pred * self.scale_

    def partial_effect(self, variable: str, n: int = 40) -> pd.DataFrame:
        """Effet marginal (relativité) d'une variable continue, autres variables fixées au profil médian."""
        grid = np.quantile(self._ref[variable], np.linspace(0.01, 0.99, n))
        base = self._ref.iloc[[0]].copy()
        for c in self.continuous:
            base[c] = self._ref[c].median()
        prof = pd.concat([base] * n, ignore_index=True)
        prof[variable] = grid
        pred = self.predict(prof)
        return pd.DataFrame({"variable": variable, "valeur": grid, "relativite": pred / np.median(pred)})
