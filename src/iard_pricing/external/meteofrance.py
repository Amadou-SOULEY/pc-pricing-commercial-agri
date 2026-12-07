"""Rafales extrêmes à partir des données climatologiques quotidiennes Météo-France (open data).

Les fichiers départementaux ``Q_<dep>_..._RR-T-Vent.csv.gz`` sont publiés sur meteo.data.gouv.fr.
La colonne ``FXI`` (rafale maximale instantanée, m/s) permet de calculer, par station, un quantile
élevé de rafale, puis de l'affecter aux communes par plus proche station (ou krigeage simple).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from iard_pricing.data.geo import haversine_km

FILE_URL = (
    "https://object.files.data.gouv.fr/meteofrance/data/synchro_ftp/BASE/QUOT/"
    "Q_{dep}_previous-1950-2023_RR-T-Vent.csv.gz"
)


def station_gust_quantile(daily: pd.DataFrame, q: float = 0.98, min_days: int = 3650) -> pd.DataFrame:
    """Quantile de rafale (km/h) par station à partir d'un extrait quotidien Météo-France."""
    df = daily.dropna(subset=["FXI"])
    agg = (
        df.groupby(["NUM_POSTE", "LAT", "LON"])["FXI"].agg(n="size", q=lambda s: s.quantile(q)).reset_index()
    )
    agg = agg[agg["n"] >= min_days]
    return (
        agg.assign(rafale_q98_kmh=(agg["q"] * 3.6).round(1))
        .drop(columns="q")
        .rename(columns={"LAT": "lat", "LON": "lon"})
    )


def load_department(dep: str) -> pd.DataFrame:
    """Télécharge le fichier quotidien d'un département (lecture directe, séparateur ';')."""
    return pd.read_csv(
        FILE_URL.format(dep=dep), sep=";", usecols=["NUM_POSTE", "LAT", "LON", "AAAAMMJJ", "FXI"]
    )


def assign_to_communes(stations: pd.DataFrame, communes: pd.DataFrame, k: int = 3) -> pd.Series:
    """Interpolation par inverse de la distance sur les k stations les plus proches."""
    d = haversine_km(
        communes["lat"].to_numpy()[:, None],
        communes["lon"].to_numpy()[:, None],
        stations["lat"].to_numpy()[None, :],
        stations["lon"].to_numpy()[None, :],
    )
    idx = np.argsort(d, axis=1)[:, :k]
    dk = np.take_along_axis(d, idx, axis=1) + 1.0
    w = 1 / dk**2
    vals = stations["rafale_q98_kmh"].to_numpy()[idx]
    return pd.Series((w * vals).sum(axis=1) / w.sum(axis=1), index=communes.index, name="rafale_q98_kmh")
