"""Tempêtes à partir des rafales quotidiennes Météo-France (FXI).

* maxima annuels de rafale par station, ajustement d'une loi GEV -> niveaux de retour 10/50/100 ans ;
* détection des **journées de tempête** : part des stations dépassant 100 km/h le même jour ;
  regroupement en événements et classement (Lothar/Martin 1999, Klaus 2009, Xynthia 2010, Ciarán 2023…).
"""

from __future__ import annotations

import pandas as pd
from scipy import stats


def annual_maxima(daily: pd.DataFrame, min_days: int = 300) -> pd.DataFrame:
    d = daily.assign(annee=daily["date"].dt.year)
    g = d.groupby(["station", "annee"]).agg(
        rafale_max=("rafale_kmh", "max"), n=("rafale_kmh", "size"), lat=("lat", "first"), lon=("lon", "first")
    )
    return g[g["n"] >= min_days].reset_index()


def gev_return_levels(maxima: pd.DataFrame, periods=(10, 50, 100), min_years: int = 20) -> pd.DataFrame:
    rows = []
    for station, g in maxima.groupby("station"):
        if len(g) < min_years:
            continue
        c, loc, scale = stats.genextreme.fit(g["rafale_max"].to_numpy())
        row = {
            "station": station,
            "lat": g["lat"].iloc[0],
            "lon": g["lon"].iloc[0],
            "n_annees": len(g),
            "forme_gev": -c,
        }
        for p in periods:
            row[f"rafale_{p}ans_kmh"] = float(stats.genextreme.ppf(1 - 1 / p, c, loc, scale))
        rows.append(row)
    return pd.DataFrame(rows)


def storm_days(
    daily: pd.DataFrame, threshold_kmh: float = 100.0, min_share: float = 0.05, min_stations: int = 20
) -> pd.DataFrame:
    """Jours où au moins ``min_share`` des stations actives dépassent le seuil de rafale."""
    g = daily.groupby("date").agg(
        stations=("station", "nunique"),
        depassements=("rafale_kmh", lambda s: int((s >= threshold_kmh).sum())),
        rafale_max=("rafale_kmh", "max"),
    )
    g = g[g["stations"] >= min_stations]
    g["part_stations"] = g["depassements"] / g["stations"]
    return g[g["part_stations"] >= min_share].reset_index()


def storm_events(days: pd.DataFrame, gap_days: int = 2) -> pd.DataFrame:
    if days.empty:
        return days
    d = days.sort_values("date")
    eid = (d["date"].diff().dt.days.fillna(gap_days + 1) > gap_days).cumsum()
    out = (
        d.assign(event_id=eid)
        .groupby("event_id")
        .agg(
            debut=("date", "min"),
            fin=("date", "max"),
            part_stations_max=("part_stations", "max"),
            rafale_max=("rafale_max", "max"),
        )
    )
    out["indice_severite"] = out["part_stations_max"] * out["rafale_max"]
    return out.reset_index().sort_values("indice_severite", ascending=False)
