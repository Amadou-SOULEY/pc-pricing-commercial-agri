"""Lecture / écriture des tables (parquet) et validation de schéma."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

REQUIRED_COLUMNS = {
    "policies": [
        "policy_id",
        "product",
        "annee",
        "exposition",
        "prime_annuelle",
        "prime_acquise",
        "lat",
        "lon",
        "franchise",
        "canal",
    ],
    "claims": ["claim_id", "policy_id", "product", "annee", "peril", "charge", "is_cat", "date_survenance"],
    "communes": ["code_insee", "region", "lat", "lon", "part_zone_inondable", "rafale_q98_kmh"],
    "events": ["event_id", "annee", "peril", "type", "lat", "lon", "rayon_km", "intensite"],
    "accounting": ["product", "annee", "primes_acquises", "charge_sinistres", "nb_sinistres"],
}


class SchemaError(ValueError):
    """Table non conforme au contrat de données."""


def validate(name: str, df: pd.DataFrame) -> pd.DataFrame:
    """Contrôles de qualité bloquants : colonnes, unicité des clés, valeurs interdites."""
    missing = set(REQUIRED_COLUMNS.get(name, [])) - set(df.columns)
    if missing:
        raise SchemaError(f"{name}: colonnes manquantes {sorted(missing)}")
    if name == "policies":
        if df.duplicated(["policy_id", "annee"]).any():
            raise SchemaError("policies: doublons (policy_id, annee)")
        if not df["exposition"].between(0, 1).all():
            raise SchemaError("policies: exposition hors [0, 1]")
        if (df["prime_annuelle"] <= 0).any():
            raise SchemaError("policies: prime négative ou nulle")
    if name == "claims":
        if df["claim_id"].duplicated().any():
            raise SchemaError("claims: claim_id dupliqué")
        if (df["charge"] < 0).any():
            raise SchemaError("claims: charge négative")
    return df


def save_tables(tables: dict[str, pd.DataFrame], directory: str | Path) -> None:
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    for name, df in tables.items():
        validate(name, df)
        df.to_parquet(directory / f"{name}.parquet", index=False)


def load_tables(directory: str | Path) -> dict[str, pd.DataFrame]:
    directory = Path(directory)
    return {p.stem: validate(p.stem, pd.read_parquet(p)) for p in sorted(directory.glob("*.parquet"))}
