"""Gradient boosting (LightGBM) : benchmark de performance et détection d'interactions pour le GLM."""

from __future__ import annotations

from dataclasses import dataclass, field
from itertools import combinations

import lightgbm as lgb
import numpy as np
import pandas as pd


@dataclass
class GBMModel:
    features: list[str]
    kind: str = "frequency"
    params: dict = field(default_factory=dict)
    seed: int = 0

    def _X(self, df: pd.DataFrame) -> pd.DataFrame:
        X = df[self.features].copy()
        for c in self.features:
            if X[c].dtype == object or str(X[c].dtype) in ("string", "str", "category"):
                X[c] = pd.Categorical(X[c].astype(str), categories=self.categories_.get(c))
        return X

    def fit(self, df: pd.DataFrame) -> GBMModel:
        self.categories_ = {
            c: sorted(df[c].astype(str).unique())
            for c in self.features
            if df[c].dtype == object or str(df[c].dtype) in ("string", "str", "category")
        }
        p = {
            "n_estimators": 400,
            "learning_rate": 0.04,
            "num_leaves": 15,
            "min_child_samples": 200,
            "subsample": 0.8,
            "subsample_freq": 1,
            "colsample_bytree": 0.8,
            "verbose": -1,
            "random_state": self.seed,
            **self.params,
        }
        X = self._X(df)
        if self.kind == "frequency":
            expo = df["exposition"].clip(lower=1e-6)
            self.model_ = lgb.LGBMRegressor(objective="poisson", **p)
            self.model_.fit(X, df["nb_sinistres"] / expo, sample_weight=expo)
        else:
            self.model_ = lgb.LGBMRegressor(objective="gamma", **p)
            self.model_.fit(X, df["charge_ecretee"])
        return self

    def predict(self, df: pd.DataFrame) -> np.ndarray:
        return self.model_.predict(self._X(df))

    def importance(self, df: pd.DataFrame, sample: int = 20_000) -> pd.DataFrame:
        """Importance SHAP (moyenne des |contributions| en log) — plus fiable que le gain."""
        X = self._X(df.sample(min(sample, len(df)), random_state=0))
        contrib = self.model_.predict(X, pred_contrib=True)[:, :-1]
        imp = np.abs(contrib).mean(axis=0)
        return pd.DataFrame({"variable": self.features, "shap_moyen": imp}).sort_values(
            "shap_moyen", ascending=False
        )


def interaction_scan(
    df: pd.DataFrame, log_ratio: np.ndarray, features: list[str], weight: np.ndarray, min_weight: float = 50.0
) -> pd.DataFrame:
    """Repère les interactions manquantes du GLM.

    ``log_ratio = log(pred_GBM / pred_GLM)``. Pour chaque paire (a, b), on mesure la part de variance
    du ratio expliquée par les cellules croisées *au-delà* des effets additifs de a et de b.
    Une valeur élevée suggère d'ajouter l'interaction a x b au GLM.
    """
    d = pd.DataFrame({"rw": log_ratio * weight, "w": weight})
    mu = d["rw"].sum() / d["w"].sum()
    total_var = np.average((log_ratio - mu) ** 2, weights=weight)
    keys = {f: df[f].astype(str).to_numpy() for f in features}
    means = {f: d.groupby(keys[f]).sum().pipe(lambda g: g["rw"] / g["w"]) for f in features}
    rows = []
    for a, b in combinations(features, 2):
        cell = d.groupby([keys[a], keys[b]]).sum()
        cell = cell[cell["w"] >= min_weight]
        if cell.empty:
            continue
        la, lb = cell.index.get_level_values(0), cell.index.get_level_values(1)
        resid = (
            cell["rw"] / cell["w"] - means[a].reindex(la).to_numpy() - means[b].reindex(lb).to_numpy() + mu
        )
        strength = np.average(resid**2, weights=cell["w"])
        rows.append({"variable_a": a, "variable_b": b, "force_interaction": strength / max(total_var, 1e-12)})
    return pd.DataFrame(rows).sort_values("force_interaction", ascending=False).reset_index(drop=True)
