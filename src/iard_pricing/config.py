"""Chargement et validation de la configuration (YAML -> modèles Pydantic).

Un fichier peut en étendre un autre via la clé ``extends`` : les dictionnaires sont fusionnés
récursivement, ce qui permet une config de CI légère dérivée de la config de production.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field


class SimulationConfig(BaseModel):
    first_year: int = 2019
    last_year: int = 2025
    history_start_year: int = 1990
    n_communes: int = 800
    n_policies_mrp: int = 25_000
    n_policies_agri: int = 9_000
    new_business_rate: float = 0.14
    base_lapse_rate: float = 0.09
    price_elasticity: float = 2.5
    drift_start_year: int = 2023


class SplitConfig(BaseModel):
    train_until_year: int = 2023


class PenalizedConfig(BaseModel):
    lambdas: list[float] = Field(default_factory=lambda: [0.0, 0.001, 0.005, 0.01])
    lambdas_real: list[float] = Field(default_factory=lambda: [0.0001, 0.0003, 0.001, 0.003])
    n_folds: int = 3


class GBMConfig(BaseModel):
    n_estimators: int = 400
    learning_rate: float = 0.04
    num_leaves: int = 15
    min_child_samples: int = 200
    subsample: float = 0.8
    colsample_bytree: float = 0.8


class ModelsConfig(BaseModel):
    frequency_features_mrp: list[str]
    frequency_features_agri: list[str]
    severity_features_mrp: list[str]
    severity_features_agri: list[str]
    penalized: PenalizedConfig = PenalizedConfig()
    gbm: GBMConfig = GBMConfig()

    def features(self, product: str, kind: str) -> list[str]:
        return list(getattr(self, f"{kind}_features_{product}"))


class ZonierConfig(BaseModel):
    bandwidth_km: float = 35.0
    credibility_k: float = 40.0
    n_zones: int = 6


class ClimateConfig(BaseModel):
    inflation_rate: float = 0.035
    n_simulated_years: int = 20_000
    return_periods: list[int] = Field(default_factory=lambda: [10, 20, 50, 100, 200])


class TariffConfig(BaseModel):
    expense_ratio: float = 0.28
    target_margin: float = 0.04
    claims_inflation: float = 0.03
    minimum_premium_mrp: float = 250.0
    minimum_premium_agri: float = 400.0
    renewal_cap: float = 0.15
    renewal_floor: float = -0.10

    def minimum_premium(self, product: str) -> float:
        return float(getattr(self, f"minimum_premium_{product}"))


class MonitoringConfig(BaseModel):
    psi_warning: float = 0.10
    psi_alert: float = 0.25
    reconciliation_tolerance: float = 0.005
    sp_alert: float = 0.75


class Config(BaseModel):
    seed: int = 2026
    output_dir: str = "outputs"
    simulation: SimulationConfig = SimulationConfig()
    split: SplitConfig = SplitConfig()
    models: ModelsConfig
    zonier: ZonierConfig = ZonierConfig()
    climate: ClimateConfig = ClimateConfig()
    tariff: TariffConfig = TariffConfig()
    monitoring: MonitoringConfig = MonitoringConfig()

    def fingerprint(self) -> str:
        """Empreinte courte de la config, stockée dans le registre pour la traçabilité."""
        payload = json.dumps(self.model_dump(), sort_keys=True).encode()
        return hashlib.sha256(payload).hexdigest()[:12]


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    out = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _deep_merge(out[key], value)
        else:
            out[key] = value
    return out


def _load_raw(path: Path) -> dict[str, Any]:
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    parent = raw.pop("extends", None)
    if parent:
        raw = _deep_merge(_load_raw(path.parent / parent), raw)
    return raw


def load_config(path: str | Path = "configs/base.yaml", **overrides: Any) -> Config:
    """Charge une config YAML (avec héritage ``extends``) et applique des surcharges éventuelles."""
    raw = _load_raw(Path(path))
    if overrides:
        raw = _deep_merge(raw, overrides)
    return Config.model_validate(raw)
