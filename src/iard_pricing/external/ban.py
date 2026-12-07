"""Géocodage d'adresses via la Base Adresse Nationale (API publique, sans clé).

Point d'accès historique : https://api-adresse.data.gouv.fr ; le service est repris par l'IGN
(https://data.geopf.fr/geocodage) avec le même format de réponse : l'URL est donc paramétrable.
"""

from __future__ import annotations

import pandas as pd

from iard_pricing.external.base import CachedClient

DEFAULT_URL = "https://api-adresse.data.gouv.fr"


class BANGeocoder:
    def __init__(self, base_url: str = DEFAULT_URL, **kwargs) -> None:
        self.client = CachedClient(base_url, **kwargs)

    def geocode(self, address: str, min_score: float = 0.5) -> dict:
        data = self.client.get_json("/search/", {"q": address, "limit": 1})
        features = data.get("features", [])
        if not features or features[0]["properties"].get("score", 0) < min_score:
            return {"adresse": address, "lat": None, "lon": None, "code_insee": None, "score": 0.0}
        f = features[0]
        lon, lat = f["geometry"]["coordinates"]
        props = f["properties"]
        return {
            "adresse": address,
            "lat": lat,
            "lon": lon,
            "code_insee": props.get("citycode"),
            "score": props.get("score"),
        }

    def geocode_many(self, addresses: list[str]) -> pd.DataFrame:
        return pd.DataFrame([self.geocode(a) for a in addresses])
