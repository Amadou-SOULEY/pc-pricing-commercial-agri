"""Indicateurs de rentabilité technique : S/P, fréquence, coût moyen, prime moyenne, par axe d'analyse."""

from __future__ import annotations

import pandas as pd


def technical_kpis(policies: pd.DataFrame, claims: pd.DataFrame, by: list[str]) -> pd.DataFrame:
    """KPI techniques par axe (ex. ['product', 'annee'] ou ['product', 'annee', 'canal']).

    S/P = charge sinistres / primes acquises ; séparé entre attritionnel et climatique (cat).
    """
    pol = policies.copy()
    keys = [k for k in by if k in pol.columns]
    clm = claims.merge(
        pol[["policy_id", "annee", *[k for k in keys if k not in ("product", "annee")]]],
        on=["policy_id", "annee"],
        how="left",
    )
    p = pol.groupby(keys).agg(
        nb_contrats=("policy_id", "nunique"),
        exposition=("exposition", "sum"),
        primes_acquises=("prime_acquise", "sum"),
    )
    c = (
        clm.assign(
            charge_attr=clm["charge"].where(clm["is_cat"] == 0, 0),
            charge_cat=clm["charge"].where(clm["is_cat"] == 1, 0),
            nb_attr=(clm["is_cat"] == 0).astype(int),
        )
        .groupby(keys)
        .agg(
            nb_sinistres_attr=("nb_attr", "sum"),
            charge_attr=("charge_attr", "sum"),
            charge_cat=("charge_cat", "sum"),
        )
    )
    k = p.join(c, how="left").fillna(0)
    k["frequence_attr"] = k["nb_sinistres_attr"] / k["exposition"]
    k["cout_moyen_attr"] = k["charge_attr"] / k["nb_sinistres_attr"].where(k["nb_sinistres_attr"] > 0)
    k["prime_moyenne"] = k["primes_acquises"] / k["exposition"]
    k["sp_attr"] = k["charge_attr"] / k["primes_acquises"]
    k["sp_cat"] = k["charge_cat"] / k["primes_acquises"]
    k["sp_total"] = k["sp_attr"] + k["sp_cat"]
    return k.reset_index()


def sp_alerts(kpis: pd.DataFrame, threshold: float, min_premium: float = 250_000) -> pd.DataFrame:
    """Segments dont le S/P attritionnel dépasse le seuil d'alerte (avec volume de primes significatif)."""
    m = (kpis["sp_attr"] > threshold) & (kpis["primes_acquises"] >= min_premium)
    return kpis[m].sort_values("sp_attr", ascending=False)
