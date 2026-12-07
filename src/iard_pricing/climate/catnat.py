"""Analyse des arrêtés de catastrophe naturelle (GASPAR) : inondation, sécheresse, submersion…

Un arrêté Cat Nat est une *reconnaissance administrative* par commune et par événement : c'est le
meilleur proxy public et exhaustif de la sinistralité climatique en France depuis 1982 (le coût,
lui, n'est publié qu'en agrégé par la CCR et France Assureurs).

Sorties :
* série nationale par péril et par année (nombre de reconnaissances communales, nombre d'événements) ;
* regroupement des arrêtés en **événements** (même péril, dates de début proches, communes voisines) ;
* fréquence annuelle par commune, **crédibilisée** vers la moyenne départementale (Bühlmann) puis
  classée en zones -> zonier Cat Nat utilisable en tarification MRP / Agricole.
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def annual_series(arretes: pd.DataFrame) -> pd.DataFrame:
    d = arretes.assign(annee=arretes["date_debut"].dt.year)
    d = d.drop_duplicates(["code_insee", "peril", "date_debut"])
    out = d.groupby(["annee", "peril"]).agg(
        reconnaissances=("code_insee", "size"), communes=("code_insee", "nunique")
    )
    return out.reset_index()


def cluster_events(arretes: pd.DataFrame, peril: str, gap_days: int = 3) -> pd.DataFrame:
    """Regroupe les reconnaissances d'un péril en événements : dates de début à moins de ``gap_days`` jours.

    (Simplification temporelle ; un regroupement spatio-temporel affinerait les événements simultanés
    dans des régions éloignées.)
    """
    d = (
        arretes[arretes["peril"] == peril]
        .drop_duplicates(["code_insee", "date_debut"])
        .sort_values("date_debut")
    )
    if d.empty:
        return pd.DataFrame(columns=["event_id", "date_debut", "date_fin", "nb_communes", "nb_departements"])
    new = d["date_debut"].diff().dt.days.fillna(gap_days + 1) > gap_days
    d = d.assign(event_id=new.cumsum())
    dep = d["code_insee"].str[:2]
    out = (
        d.assign(dep=dep)
        .groupby("event_id")
        .agg(
            date_debut=("date_debut", "min"),
            date_fin=("date_debut", "max"),
            nb_communes=("code_insee", "nunique"),
            nb_departements=("dep", "nunique"),
        )
    )
    return out.reset_index().sort_values("nb_communes", ascending=False)


def event_size_return_periods(
    events: pd.DataFrame, n_years: float, sizes: list[int] | None = None
) -> pd.DataFrame:
    """Période de retour empirique d'un événement touchant au moins N communes."""
    sizes = sizes or [50, 100, 250, 500, 1000, 2000]
    rows = [{"nb_communes_min": s, "evenements": int((events["nb_communes"] >= s).sum())} for s in sizes]
    out = pd.DataFrame(rows)
    out["periode_retour_ans"] = n_years / out["evenements"].replace(0, np.nan)
    return out


def commune_frequency(
    arretes: pd.DataFrame,
    communes: pd.DataFrame,
    peril: str,
    first_year: int,
    last_year: int,
    credibility_k: float = 2.0,
    n_zones: int = 5,
) -> pd.DataFrame:
    """Fréquence annuelle de reconnaissance par commune, crédibilisée vers le département, et zonage.

    ``credibility_k`` s'exprime en nombre d'arrêtés : Z = n / (n + k) avec n le nombre observé.
    Toutes les communes (y compris sans arrêté) sont incluses, ce qui est indispensable pour un taux non biaisé.
    """
    n_years = last_year - first_year + 1
    d = arretes[(arretes["peril"] == peril) & arretes["date_debut"].dt.year.between(first_year, last_year)]
    counts = d.drop_duplicates(["code_insee", "date_debut"]).groupby("code_insee").size()
    c = communes[["code_insee", "commune", "departement", "lat", "lon", "population"]].copy()
    c["nb_arretes"] = c["code_insee"].map(counts).fillna(0).astype(int)
    c["freq_brute"] = c["nb_arretes"] / n_years
    dep_rate = c.groupby("departement")["freq_brute"].transform("mean")
    # crédibilité : variance inter-communes de la fréquence vs variance de Poisson
    z = c["nb_arretes"] / (c["nb_arretes"] + credibility_k) if credibility_k > 0 else 1.0
    c["freq_credibilisee"] = z * c["freq_brute"] + (1 - z) * dep_rate
    c["relativite"] = c["freq_credibilisee"] / np.average(
        c["freq_credibilisee"], weights=c["population"].fillna(0) + 1
    )
    q = np.quantile(c["relativite"], np.linspace(0, 1, n_zones + 1)[1:-1])
    c["zone_catnat"] = np.digitize(c["relativite"], q) + 1
    return c


def commune_summary(arretes: pd.DataFrame) -> pd.DataFrame:
    """Nombre d'arrêtés par commune et par péril (table large)."""
    d = arretes.drop_duplicates(["code_insee", "peril", "date_debut"])
    return d.pivot_table(
        index="code_insee", columns="peril", values="date_debut", aggfunc="count", fill_value=0
    ).reset_index()
