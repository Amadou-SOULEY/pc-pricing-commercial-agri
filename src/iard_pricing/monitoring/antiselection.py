"""Détection de l'anti-sélection et suivi de l'adéquation tarifaire.

Indicateur clé : l'**adéquation tarifaire** = prime commerciale actuelle / prime technique du nouveau modèle.
Un portefeuille sain a des affaires nouvelles et une rétention indépendantes de cette adéquation.
L'anti-sélection se manifeste quand :

* les affaires nouvelles se concentrent sur les risques sous-tarifés (adéquation < 1) ;
* la rétention est plus forte sur les risques sous-tarifés que sur les sur-tarifés ;
* le S/P des affaires nouvelles dérive au-dessus de celui du stock.
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def adequacy_deciles(
    df: pd.DataFrame, current_premium: str, technical_premium: np.ndarray, n: int = 10
) -> pd.DataFrame:
    d = df.assign(adequation=df[current_premium].to_numpy() / technical_premium)
    d["decile_adequation"] = pd.qcut(d["adequation"].rank(method="first"), n, labels=False) + 1
    return d


def antiselection_report(df: pd.DataFrame, technical_premium: np.ndarray, n: int = 10) -> pd.DataFrame:
    """Par décile d'adéquation : part d'affaires nouvelles, taux de résiliation, S/P observé."""
    d = adequacy_deciles(df, "prime_annuelle", technical_premium, n)
    d["charge_totale"] = d["charge_ecretee"]
    out = d.groupby("decile_adequation").agg(
        adequation_moyenne=("adequation", "mean"),
        nb=("policy_id", "size"),
        part_affaires_nouvelles=("affaire_nouvelle", "mean"),
        taux_resiliation=("resilie_fin_annee", "mean"),
        primes=("prime_acquise", "sum"),
        charge=("charge_totale", "sum"),
    )
    out["sp_attr_ecrete"] = out["charge"] / out["primes"]
    return out.reset_index()


def antiselection_signals(report: pd.DataFrame) -> dict:
    """Synthèse : pentes (corrélations de rang) des affaires nouvelles et de la rétention vs adéquation."""
    corr_nb = float(report["decile_adequation"].corr(report["part_affaires_nouvelles"], method="spearman"))
    corr_lapse = float(report["decile_adequation"].corr(report["taux_resiliation"], method="spearman"))
    low, high = report.iloc[:3], report.iloc[-3:]
    return {
        "corr_affaires_nouvelles_vs_adequation": corr_nb,
        "corr_resiliation_vs_adequation": corr_lapse,
        "sp_deciles_sous_tarifes": float(low["charge"].sum() / low["primes"].sum()),
        "sp_deciles_sur_tarifes": float(high["charge"].sum() / high["primes"].sum()),
        "alerte_antiselection": bool(corr_nb < -0.5 and corr_lapse > 0.5),
    }


def new_vs_renewal(kpis_by_nb: pd.DataFrame) -> pd.DataFrame:
    """Compare S/P et fréquence des affaires nouvelles vs stock par exercice (sortie de technical_kpis)."""
    cols = ["product", "annee", "affaire_nouvelle", "frequence_attr", "sp_attr", "prime_moyenne"]
    return kpis_by_nb[cols].pivot_table(
        index=["product", "annee"],
        columns="affaire_nouvelle",
        values=["frequence_attr", "sp_attr", "prime_moyenne"],
    )
