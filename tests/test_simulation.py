import numpy as np
import pytest

from iard_pricing.data.io import SchemaError, validate
from iard_pricing.data.simulate import expected_net_cost, simulate_world


def test_tables_are_valid(world):
    for name, df in world.tables().items():
        validate(name, df)
    assert set(world.policies["product"]) == {"mrp", "agri"}
    assert world.policies["annee"].nunique() == 7


def test_simulation_is_deterministic(cfg, world):
    again = simulate_world(cfg)
    assert again.claims["charge"].sum() == pytest.approx(world.claims["charge"].sum())


def test_loss_ratio_is_realistic(world):
    sp = world.claims["charge"].sum() / world.policies["prime_acquise"].sum()
    assert 0.45 < sp < 1.1


def test_expected_cost_matches_simulated_attritional(world):
    pol = world.policies[world.policies["product"] == "mrp"]
    pol = pol[pol["annee"] == pol["annee"].min()]
    expected = (expected_net_cost(pol, world.communes, "mrp") * pol["exposition"]).sum()
    obs = world.claims.query("product == 'mrp' and is_cat == 0 and annee == @pol.annee.min()")["charge"].sum()
    assert obs / expected == pytest.approx(1.0, abs=0.25)


def test_schema_error_on_negative_claim(world):
    bad = world.claims.head(3).copy()
    bad.loc[bad.index[0], "charge"] = -1
    with pytest.raises(SchemaError):
        validate("claims", bad)


def test_new_business_is_selected_by_price(world):
    p = world.policies.assign(r=np.log(world.policies["prime_annuelle"] / world.policies["prix_marche"]))
    assert p.loc[p["affaire_nouvelle"] == 1, "r"].mean() < p.loc[p["affaire_nouvelle"] == 0, "r"].mean()
