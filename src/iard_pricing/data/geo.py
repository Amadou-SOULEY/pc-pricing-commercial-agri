"""Référentiel géographique (communes synthétiques) et outils de géocodage.

Le référentiel reproduit la structure d'un référentiel INSEE enrichi : coordonnées, densité, et
indicateurs de risques issus de sources publiques (Géorisques : AZI/PPRI, arrêtés Cat Nat (GASPAR),
retrait-gonflement des argiles ; Météo-France : rafales extrêmes). En mode « open data », ces colonnes
sont alimentées par les connecteurs de ``iard_pricing.external``.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

EARTH_RADIUS_KM = 6371.0

# Région : (lat, lon, dispersion en degrés, poids MRP, poids Agri, littoral exposé au vent, aléa grêle, aléa inondation)
REGIONS: dict[str, tuple[float, float, float, float, float, float, float, float]] = {
    "Bretagne": (48.15, -2.90, 0.55, 0.06, 0.12, 1.0, 0.2, 0.30),
    "Normandie": (49.10, 0.10, 0.55, 0.06, 0.09, 0.8, 0.2, 0.30),
    "Hauts-de-France": (50.20, 2.80, 0.55, 0.09, 0.09, 0.6, 0.3, 0.45),
    "Ile-de-France": (48.80, 2.40, 0.30, 0.20, 0.02, 0.1, 0.3, 0.35),
    "Grand Est": (48.60, 6.00, 0.70, 0.08, 0.10, 0.2, 0.5, 0.40),
    "Pays de la Loire": (47.40, -0.90, 0.55, 0.06, 0.10, 0.8, 0.3, 0.35),
    "Centre-Val de Loire": (47.50, 1.70, 0.60, 0.04, 0.09, 0.1, 0.4, 0.35),
    "Bourgogne-Franche-Comte": (47.10, 4.90, 0.65, 0.04, 0.08, 0.1, 0.6, 0.30),
    "Nouvelle-Aquitaine": (45.30, 0.00, 0.85, 0.09, 0.12, 0.7, 0.8, 0.35),
    "Auvergne-Rhone-Alpes": (45.50, 4.70, 0.75, 0.13, 0.08, 0.0, 0.8, 0.40),
    "Occitanie": (43.70, 2.20, 0.80, 0.08, 0.08, 0.3, 0.7, 0.65),
    "Provence-Alpes-Cote d'Azur": (43.80, 6.00, 0.55, 0.07, 0.03, 0.3, 0.5, 0.60),
}


def haversine_km(lat1, lon1, lat2, lon2):
    """Distance orthodromique (km), vectorisée et compatible broadcasting numpy."""
    lat1, lon1, lat2, lon2 = (np.radians(np.asarray(x, dtype=float)) for x in (lat1, lon1, lat2, lon2))
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    a = np.sin(dlat / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin(dlon / 2) ** 2
    return 2 * EARTH_RADIUS_KM * np.arcsin(np.sqrt(np.clip(a, 0, 1)))


def _hidden_spatial_field(lat: np.ndarray, lon: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Champ spatial lisse non observé (ex. criminalité locale) que le zonier doit retrouver."""
    n_bumps = 14
    centers_lat = rng.uniform(43.3, 50.8, n_bumps)
    centers_lon = rng.uniform(-4.0, 7.5, n_bumps)
    amplitudes = rng.normal(0, 0.55, n_bumps)
    scales = rng.uniform(40, 120, n_bumps)
    field = np.zeros_like(lat)
    for clat, clon, amp, sc in zip(centers_lat, centers_lon, amplitudes, scales, strict=True):
        d = haversine_km(lat, lon, clat, clon)
        field += amp * np.exp(-0.5 * (d / sc) ** 2)
    return field - field.mean()


def simulate_communes(n: int, rng: np.random.Generator) -> pd.DataFrame:
    """Génère un référentiel de communes réaliste (coordonnées, densité, indicateurs de risque)."""
    names = list(REGIONS)
    w = np.array([REGIONS[r][3] + REGIONS[r][4] for r in names])
    region = rng.choice(names, size=n, p=w / w.sum())
    lat = np.empty(n)
    lon = np.empty(n)
    for r in names:
        m = region == r
        clat, clon, disp = REGIONS[r][:3]
        lat[m] = rng.normal(clat, disp * 0.8, m.sum())
        lon[m] = rng.normal(clon, disp * 1.1, m.sum())
    wind_coast = np.array([REGIONS[r][5] for r in region])
    hail = np.array([REGIONS[r][6] for r in region])
    flood = np.array([REGIONS[r][7] for r in region])

    densite = np.exp(rng.normal(4.6, 1.4, n))  # hab/km²
    densite[region == "Ile-de-France"] *= 6
    part_zone_inondable = np.clip(rng.beta(1.2, 6, n) * (0.5 + flood * 1.5), 0, 0.95)
    nb_catnat_inondation = rng.poisson(0.8 + 14 * part_zone_inondable)
    rafale_q98 = 95 + 35 * wind_coast + rng.normal(0, 7, n) + 4 * (lat - 46.5)
    rga = rng.choice(["faible", "moyen", "fort"], size=n, p=[0.55, 0.30, 0.15])
    indice_grele = np.clip(hail + rng.normal(0, 0.15, n), 0.05, 1.2)

    dept = {r: 10 + 7 * i for i, r in enumerate(names)}
    code_insee = [f"{dept[r] + (k % 7):02d}{k:03d}" for k, r in enumerate(region)]
    return pd.DataFrame(
        {
            "code_insee": code_insee,
            "region": region,
            "lat": lat.round(5),
            "lon": lon.round(5),
            "densite": densite.round(1),
            "part_zone_inondable": part_zone_inondable.round(4),
            "nb_catnat_inondation": nb_catnat_inondation,
            "rafale_q98_kmh": rafale_q98.round(1),
            "alea_rga": rga,
            "indice_grele": indice_grele.round(3),
            "champ_spatial_cache": _hidden_spatial_field(lat, lon, rng).round(4),
        }
    )


def nearest_commune(lat: np.ndarray, lon: np.ndarray, communes: pd.DataFrame) -> np.ndarray:
    """Rattache des points géocodés à la commune la plus proche (index positionnel)."""
    lat = np.atleast_1d(np.asarray(lat, dtype=float))
    lon = np.atleast_1d(np.asarray(lon, dtype=float))
    out = np.empty(len(lat), dtype=int)
    clat = communes["lat"].to_numpy()
    clon = communes["lon"].to_numpy()
    for start in range(0, len(lat), 2000):
        sl = slice(start, start + 2000)
        d = haversine_km(lat[sl, None], lon[sl, None], clat[None, :], clon[None, :])
        out[sl] = d.argmin(axis=1)
    return out
