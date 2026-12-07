"""Contrats d'entrée de l'API de cotation (validation Pydantic)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class Location(BaseModel):
    lat: float = Field(..., ge=41.0, le=51.5, description="Latitude (WGS84), issue du géocodage")
    lon: float = Field(..., ge=-5.5, le=9.8, description="Longitude (WGS84)")
    zone_inondable: Literal[0, 1] = 0


class MRPRisk(Location):
    secteur: Literal[
        "commerce_alimentaire",
        "restaurant",
        "boulangerie",
        "coiffure_esthetique",
        "garage_auto",
        "artisan_btp",
        "bureau_services",
        "pharmacie",
        "hotel",
        "commerce_non_alimentaire",
    ]
    surface_m2: float = Field(..., gt=0, le=20_000)
    chiffre_affaires_k: float = Field(..., gt=0)
    capital_assure: float = Field(..., gt=0)
    type_construction: Literal["dure", "mixte", "legere"] = "dure"
    protection_incendie: Literal[0, 1, 2] = 0
    alarme_vol: Literal[0, 1] = 0
    age_batiment: float = Field(30, ge=0, le=300)
    franchise: Literal[150, 300, 500, 1000] = 300
    canal: Literal["agent", "courtier", "direct"] = "agent"


class AgriRisk(Location):
    orientation: Literal[
        "grandes_cultures",
        "elevage_bovin",
        "viticulture",
        "maraichage",
        "polyculture_elevage",
        "arboriculture",
    ]
    sau_ha: float = Field(..., gt=0)
    valeur_batiments: float = Field(..., gt=0)
    valeur_materiel: float = Field(..., gt=0)
    age_materiel: float = Field(8, ge=0, le=60)
    stockage_fourrage: Literal[0, 1] = 0
    photovoltaique: Literal[0, 1] = 0
    type_construction: Literal["dure", "mixte", "legere"] = "dure"
    franchise: Literal[300, 500, 1000, 2000] = 500
    canal: Literal["agent", "courtier", "direct"] = "agent"
