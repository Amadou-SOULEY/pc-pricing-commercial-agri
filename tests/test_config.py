from iard_pricing.config import load_config


def test_extends_merges_parent(cfg):
    assert cfg.simulation.n_policies_mrp == 3000  # surchargé par ci.yaml
    assert cfg.simulation.first_year == 2019  # hérité de base.yaml
    assert "secteur" in cfg.models.frequency_features_mrp


def test_overrides_and_fingerprint(tmp_path):
    base = load_config("configs/base.yaml")
    other = load_config("configs/base.yaml", seed=1)
    assert other.seed == 1
    assert base.fingerprint() != other.fingerprint()
