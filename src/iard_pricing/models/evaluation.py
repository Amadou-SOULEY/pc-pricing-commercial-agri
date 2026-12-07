"""Métriques de performance tarifaire : déviances, Gini, lift, double lift, A/E par variable."""

from __future__ import annotations

import numpy as np
import pandas as pd


def poisson_deviance(y: np.ndarray, mu: np.ndarray, w: np.ndarray | None = None) -> float:
    """Déviance de Poisson moyenne (y et mu en nombres de sinistres sur l'exposition)."""
    y, mu = np.asarray(y, float), np.clip(np.asarray(mu, float), 1e-12, None)
    w = np.ones_like(y) if w is None else np.asarray(w, float)
    term = np.where(y > 0, y * np.log(np.where(y > 0, y, 1) / mu), 0.0)
    return float(np.sum(w * 2 * (term - (y - mu))) / np.sum(w))


def gamma_deviance(y: np.ndarray, mu: np.ndarray) -> float:
    y, mu = np.asarray(y, float), np.clip(np.asarray(mu, float), 1e-12, None)
    return float(np.mean(2 * (-np.log(y / mu) + (y - mu) / mu)))


def gini(observed: np.ndarray, predicted: np.ndarray, exposure: np.ndarray | None = None) -> float:
    """Gini (courbe de Lorenz ordonnée par le prédit) : capacité à classer les risques. 0 = aléatoire."""
    observed = np.asarray(observed, float)
    exposure = np.ones_like(observed) if exposure is None else np.asarray(exposure, float)
    order = np.argsort(np.asarray(predicted, float) / 1.0, kind="mergesort")
    cum_expo = np.cumsum(exposure[order]) / exposure.sum()
    cum_obs = np.cumsum(observed[order]) / observed.sum()
    trapezoid = getattr(np, "trapezoid", None) or np.trapz  # noqa: NPY201 (numpy < 2)
    area = trapezoid(cum_obs, cum_expo)
    return float(1 - 2 * area)


def lift_table(observed, predicted, exposure, n_bins: int = 10) -> pd.DataFrame:
    """Observé vs prédit par décile de prédit (à exposition égale)."""
    df = pd.DataFrame(
        {
            "obs": observed,
            "pred": np.asarray(predicted) * np.asarray(exposure),
            "rate": predicted,
            "expo": exposure,
        }
    )
    df = df.sort_values("rate")
    df["decile"] = np.minimum((df["expo"].cumsum() / df["expo"].sum() * n_bins).astype(int), n_bins - 1) + 1
    out = df.groupby("decile").agg(exposition=("expo", "sum"), observe=("obs", "sum"), predit=("pred", "sum"))
    out["freq_observee"] = out["observe"] / out["exposition"]
    out["freq_predite"] = out["predit"] / out["exposition"]
    out["ratio_o_p"] = out["observe"] / out["predit"]
    return out.reset_index()


def double_lift(observed, pred_a, pred_b, exposure, n_bins: int = 10) -> pd.DataFrame:
    """Double lift : triés par pred_a / pred_b ; le modèle dont la courbe suit l'observé l'emporte."""
    df = pd.DataFrame(
        {
            "obs": observed,
            "a": np.asarray(pred_a) * exposure,
            "b": np.asarray(pred_b) * exposure,
            "ratio": np.asarray(pred_a) / np.asarray(pred_b),
            "expo": exposure,
        }
    ).sort_values("ratio")
    df["bin"] = np.minimum((df["expo"].cumsum() / df["expo"].sum() * n_bins).astype(int), n_bins - 1) + 1
    out = df.groupby("bin").agg(obs=("obs", "sum"), a=("a", "sum"), b=("b", "sum"))
    mean = out["obs"].sum()
    for c in ("obs", "a", "b"):
        out[c] = out[c] / out[c].sum() * mean
    out["obs_sur_a"] = out["obs"] / out["a"]
    out["obs_sur_b"] = out["obs"] / out["b"]
    return out.reset_index()


def actual_vs_expected(df: pd.DataFrame, variable: str, observed: str, expected: np.ndarray) -> pd.DataFrame:
    d = df[[variable, observed]].assign(attendu=expected)
    out = d.groupby(variable, observed=True).agg(observe=(observed, "sum"), attendu=("attendu", "sum"))
    out["a_sur_e"] = out["observe"] / out["attendu"]
    return out.reset_index()
