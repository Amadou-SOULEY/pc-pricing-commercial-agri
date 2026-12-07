"""Construction des bases de modélisation (une ligne par contrat x exercice).

* agrégation des sinistres *attritionnels* (les sinistres climatiques sont traités par le module climat) ;
* écrêtement des sinistres graves au seuil ``cap`` : la charge au-delà est mutualisée via un chargement ;
* enrichissement géographique (référentiel communes / open data) ;
* discrétisation des variables continues pour le GLM « tarif » (les GAM/GBM utilisent le continu).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

BINS: dict[str, tuple[str, list[float]]] = {
    # variable discrétisée : (variable source, bornes)
    "surface_bin": ("surface_m2", [0, 60, 100, 150, 250, 400, 800, np.inf]),
    "ca_bin": ("chiffre_affaires_k", [0, 150, 300, 600, 1200, np.inf]),
    "capital_bin": ("capital_assure", [0, 25e3, 50e3, 100e3, 200e3, 400e3, np.inf]),
    "age_batiment_bin": ("age_batiment", [0, 15, 30, 45, 60, 80, np.inf]),
    "sau_bin": ("sau_ha", [0, 15, 40, 80, 150, 300, np.inf]),
    "valeur_materiel_bin": ("valeur_materiel", [0, 50e3, 100e3, 200e3, 400e3, np.inf]),
    "valeur_batiments_bin": ("valeur_batiments", [0, 150e3, 300e3, 600e3, 1.2e6, np.inf]),
    "age_materiel_bin": ("age_materiel", [0, 4, 8, 12, 16, np.inf]),
}
CONTINUOUS = {
    "mrp": ["surface_m2", "chiffre_affaires_k", "capital_assure", "age_batiment"],
    "agri": ["sau_ha", "valeur_materiel", "valeur_batiments", "age_materiel"],
}
COMMUNE_FEATURES = [
    "densite",
    "part_zone_inondable",
    "nb_catnat_inondation",
    "rafale_q98_kmh",
    "alea_rga",
    "indice_grele",
]


@dataclass
class LargeLossCap:
    threshold: float
    loading: float  # charge écrêtée / charge sous seuil sur la période d'apprentissage


def fit_large_loss_cap(claims: pd.DataFrame, quantile: float = 0.995) -> LargeLossCap:
    threshold = float(claims["charge"].quantile(quantile))
    capped = claims["charge"].clip(upper=threshold)
    loading = float((claims["charge"] - capped).sum() / capped.sum())
    return LargeLossCap(threshold, loading)


def add_bins(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    for name, (src, edges) in BINS.items():
        if src in df:
            labels = [f"{_fmt(edges[i])}-{_fmt(edges[i + 1])}" for i in range(len(edges) - 1)]
            df[name] = pd.cut(df[src], edges, labels=labels, right=False).astype(str)
    return df


def _fmt(x: float) -> str:
    if np.isinf(x):
        return "inf"
    return f"{x / 1000:g}k" if x >= 1000 else f"{x:g}"


def build_modeling_base(
    policies: pd.DataFrame,
    claims: pd.DataFrame,
    communes: pd.DataFrame,
    product: str,
    cap: LargeLossCap | None = None,
    inflation: float = 0.0,
) -> tuple[pd.DataFrame, pd.DataFrame, LargeLossCap]:
    """Retourne (base contrats, base sinistres attritionnels enrichie, paramètres d'écrêtement).

    Les charges sont indexées en euros de la dernière année (``inflation`` annuelle) : vision as-if,
    indispensable pour ne pas sous-estimer le coût moyen projeté.
    """
    pol = policies[policies["product"] == product].copy()
    pol = pol.dropna(axis=1, how="all")
    clm = claims[(claims["product"] == product) & (claims["is_cat"] == 0)].copy()
    clm["charge"] = clm["charge"] * (1 + inflation) ** (policies["annee"].max() - clm["annee"])
    cap = cap or fit_large_loss_cap(clm)
    clm["charge_ecretee"] = clm["charge"].clip(upper=cap.threshold)

    agg = clm.groupby(["policy_id", "annee"]).agg(
        nb_sinistres=("claim_id", "count"), charge=("charge", "sum"), charge_ecretee=("charge_ecretee", "sum")
    )
    pol = pol.merge(agg, left_on=["policy_id", "annee"], right_index=True, how="left")
    pol[["nb_sinistres", "charge", "charge_ecretee"]] = pol[
        ["nb_sinistres", "charge", "charge_ecretee"]
    ].fillna(0)

    com = communes.reset_index(drop=True)[COMMUNE_FEATURES + ["code_insee"]]
    pol = pol.join(com, on="commune_idx")
    pol = add_bins(pol)
    for col in (
        "franchise",
        "protection_incendie",
        "alarme_vol",
        "zone_inondable",
        "stockage_fourrage",
        "photovoltaique",
    ):
        if col in pol:
            pol[col] = pol[col].astype(int).astype(str)

    sev = clm.merge(
        pol.drop(columns=["charge", "charge_ecretee", "nb_sinistres"]), on=["policy_id", "annee", "product"]
    )
    return pol.reset_index(drop=True), sev.reset_index(drop=True), cap


def split_out_of_time(df: pd.DataFrame, train_until: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Découpage temporel : on valide sur les exercices postérieurs (comme en production)."""
    return df[df["annee"] <= train_until].copy(), df[df["annee"] > train_until].copy()
