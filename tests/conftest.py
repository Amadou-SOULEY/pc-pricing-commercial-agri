from __future__ import annotations

from pathlib import Path

import pytest

from iard_pricing.config import load_config
from iard_pricing.data.simulate import simulate_world
from iard_pricing.features.build import build_modeling_base

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def cfg():
    return load_config(ROOT / "configs" / "ci.yaml")


@pytest.fixture(scope="session")
def world(cfg):
    return simulate_world(cfg)


@pytest.fixture(scope="session")
def mrp_base(world):
    return build_modeling_base(world.policies, world.claims, world.communes, "mrp")
