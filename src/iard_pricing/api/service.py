"""Service de cotation : charge le dernier tarif publié et calcule une prime détaillée."""

from __future__ import annotations

import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from iard_pricing.data.geo import haversine_km
from iard_pricing.features.build import add_bins


class QuoteService:
    def __init__(self, tariffs: dict, run_dir: Path):
        self.tariffs = tariffs
        self.run_dir = run_dir
        meta = run_dir / "metrics.json"
        self.metadata = json.loads(meta.read_text()) if meta.exists() else {}

    @classmethod
    def from_outputs(cls, outputs: str | Path = "outputs") -> QuoteService:
        outputs = Path(outputs)
        run_dir = outputs / (outputs / "LATEST").read_text().strip()
        tariffs = {p: joblib.load(run_dir / "models" / f"tarif_{p}.joblib") for p in ("mrp", "agri")}
        return cls(tariffs, run_dir)

    def _risk_frame(self, product: str, risk: dict) -> pd.DataFrame:
        tariff = self.tariffs[product]
        com = tariff.zonier.communes_
        d = haversine_km(risk["lat"], risk["lon"], com["lat"].to_numpy(), com["lon"].to_numpy())
        idx = int(np.argmin(d))
        row = dict(
            risk,
            product=product,
            commune_idx=idx,
            region=com["region"].iloc[idx],
            zone=str(com["zone"].iloc[idx]),
        )
        if product == "agri":
            row["capital_assure"] = risk["valeur_batiments"] + risk["valeur_materiel"]
        df = add_bins(pd.DataFrame([row]))
        for col in (
            "franchise",
            "protection_incendie",
            "alarme_vol",
            "zone_inondable",
            "stockage_fourrage",
            "photovoltaique",
        ):
            if col in df:
                df[col] = df[col].astype(int).astype(str)
        df["zone_inondable_int"] = int(risk["zone_inondable"])
        return df

    def quote(self, product: str, risk: dict) -> dict:
        tariff = self.tariffs[product]
        df = self._risk_frame(product, risk)
        cat_df = df.assign(zone_inondable=df["zone_inondable_int"])
        freq = tariff.frequency.predict(df)
        sev = tariff.severity.predict(df)
        attr = freq * sev * (1 + tariff.large_loss_loading)
        cat = tariff.climate.cat_load(cat_df, tariff.cat_rates)
        technical = attr + cat
        commercial = max(
            float(technical[0]) / (1 - tariff.expense_ratio - tariff.target_margin), tariff.minimum_premium
        )
        rel = tariff.frequency.relativities()
        used = [(f, str(df[f].iloc[0])) for f in tariff.frequency.features]
        factors = {
            f: round(float(rel[(rel["variable"] == f) & (rel["modalite"] == v)]["relativite"].squeeze()), 3)
            for f, v in used
            if ((rel["variable"] == f) & (rel["modalite"] == v)).any()
        }
        return {
            "produit": product,
            "zone": int(df["zone"].iloc[0]),
            "region": df["region"].iloc[0],
            "frequence_attritionnelle": round(float(freq[0]), 5),
            "cout_moyen": round(float(sev[0]), 2),
            "prime_pure_attritionnelle": round(float(attr[0]), 2),
            "chargement_cat": round(float(cat[0]), 2),
            "prime_technique": round(float(technical[0]), 2),
            "prime_commerciale_ht": round(commercial, 2),
            "facteurs_frequence": factors,
            "run_id": self.metadata.get("run_id"),
        }
