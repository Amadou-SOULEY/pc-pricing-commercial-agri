import numpy as np
import pytest

from iard_pricing.climate.perils import ClimateAnalysis, observed_by_peril
from iard_pricing.data.geo import haversine_km, nearest_commune
from iard_pricing.models.glm import TariffGLM
from iard_pricing.segmentation.zonier import Zonier


def test_haversine_paris_lyon():
    assert haversine_km(48.8566, 2.3522, 45.7640, 4.8357) == pytest.approx(392, abs=5)


def test_nearest_commune(world):
    c = world.communes
    idx = nearest_commune(c["lat"].iloc[:5] + 1e-4, c["lon"].iloc[:5], c)
    assert list(idx) == [0, 1, 2, 3, 4]


def test_zonier_recovers_hidden_spatial_effect(mrp_base, world):
    base, _, _ = mrp_base
    glm = TariffGLM(["secteur", "surface_bin", "alarme_vol"]).fit(base)
    z = Zonier(bandwidth_km=50, credibility_k=20, n_zones=5).fit(
        base, glm.predict(base) * base["exposition"].to_numpy(), world.communes
    )
    corr = np.corrcoef(np.log(z.communes_["relativite_lissee"]), world.communes["champ_spatial_cache"])[0, 1]
    assert corr > 0.4
    s = z.summary()
    assert s["zone"].nunique() == 5
    assert s["o_sur_e"].iloc[-1] > s["o_sur_e"].iloc[0]
    assert 1 <= z.zone_for_location(48.85, 2.35) <= 5


def test_climate_analysis(world):
    ca = ClimateAnalysis(n_sim_years=2000).fit(world.policies, world.claims, world.events)
    assert {"tempete", "inondation"} <= set(ca.models_)
    # la zone inondable doit être un facteur aggravant majeur de la probabilité de sinistre inondation
    assert ca.models_["inondation"].freq_.params["zone_inondable"] > 1.0
    rp = ca.return_period_table()
    assert rp["AEP"].is_monotonic_increasing
    rates = ca.cat_rate_table()
    load = ca.cat_load(world.policies.head(50), rates)
    assert np.all(load >= 0) and np.isfinite(load).all()
    obs = observed_by_peril(world.policies, world.claims)
    assert set(obs["peril"]) <= {"tempete_grele_neige", "inondation"}
