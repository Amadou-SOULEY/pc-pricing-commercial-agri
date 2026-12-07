"""Données Géorisques (API publique v1) : arrêtés Cat Nat (GASPAR), AZI, retrait-gonflement des argiles.

Documentation : https://www.georisques.gouv.fr/doc-api . Les résultats sont convertis dans le même
schéma que le référentiel de communes du simulateur, ce qui rend le pipeline indifférent à la source.
"""

from __future__ import annotations

import pandas as pd

from iard_pricing.external.base import CachedClient

DEFAULT_URL = "https://georisques.gouv.fr/api/v1"


class GeorisquesClient:
    def __init__(self, base_url: str = DEFAULT_URL, **kwargs) -> None:
        self.client = CachedClient(base_url, **kwargs)

    def _paginate(self, path: str, params: dict) -> list[dict]:
        rows, page = [], 1
        while True:
            data = self.client.get_json(path, {**params, "page": page, "page_size": 100})
            rows.extend(data.get("data", []))
            if not data.get("next") or page >= data.get("total_pages", page):
                return rows
            page += 1

    def catnat(self, code_insee: str) -> pd.DataFrame:
        """Historique des arrêtés de catastrophe naturelle d'une commune."""
        df = pd.DataFrame(self._paginate("/gaspar/catnat", {"code_insee": code_insee}))
        if df.empty:
            return pd.DataFrame(columns=["code_insee", "libelle_risque_jo", "date_debut_evt"])
        df["code_insee"] = code_insee
        return df

    def has_azi(self, code_insee: str) -> bool:
        """La commune est-elle couverte par un Atlas des Zones Inondables ?"""
        return len(self._paginate("/gaspar/azi", {"code_insee": code_insee})) > 0

    def rga_exposure(self, lat: float, lon: float) -> str | None:
        """Exposition au retrait-gonflement des argiles au point (faible / moyen / fort)."""
        data = self.client.get_json("/rga", {"latlon": f"{lon},{lat}"})
        label = (data or {}).get("exposition", "") or ""
        for level in ("fort", "moyen", "faible"):
            if level in label.lower():
                return level
        return None

    def commune_features(self, code_insee: str, lat: float, lon: float) -> dict:
        cat = self.catnat(code_insee)
        lib = cat.get("libelle_risque_jo", pd.Series(dtype=str)).fillna("").str.lower()
        return {
            "code_insee": code_insee,
            "nb_catnat_inondation": int(lib.str.contains("inondation").sum()),
            "nb_catnat_secheresse": int(lib.str.contains("sécheresse|secheresse").sum()),
            "azi": int(self.has_azi(code_insee)),
            "alea_rga": self.rga_exposure(lat, lon),
        }
