import numpy as np
import pandas as pd
import pytest

from iard_pricing.features.build import split_out_of_time
from iard_pricing.models.evaluation import double_lift, gini, lift_table, poisson_deviance
from iard_pricing.models.gbm import GBMModel, interaction_scan
from iard_pricing.models.glm import TariffGLM
from iard_pricing.models.penalized import Encoder, PenalizedGLM, fista

FEATS = ["secteur", "type_construction", "protection_incendie", "alarme_vol", "franchise"]


def _synthetic(n=40_000, seed=0):
    """Données où la vérité est connue : relativités 1 / 1.5 / 1.5 / 3 sur une variable ordinale."""
    rng = np.random.default_rng(seed)
    lvl = rng.choice(["0-10", "10-20", "20-30", "30-40"], n)
    nom = rng.choice(["a", "b", "c"], n)
    rel = pd.Series(lvl).map({"0-10": 1.0, "10-20": 1.5, "20-30": 1.5, "30-40": 3.0}).to_numpy()
    rel = rel * pd.Series(nom).map({"a": 1.0, "b": 1.0, "c": 0.7}).to_numpy()
    expo = rng.uniform(0.5, 1, n)
    return pd.DataFrame(
        {"x_bin": lvl, "nom": nom, "exposition": expo, "nb_sinistres": rng.poisson(0.2 * rel * expo)}
    )


def test_glm_recovers_true_relativities():
    df = _synthetic()
    m = TariffGLM(["x_bin", "nom"]).fit(df)
    rel = m.relativities().set_index(["variable", "modalite"])["relativite"]
    base = rel[("x_bin", "0-10")]
    assert rel[("x_bin", "30-40")] / base == pytest.approx(3.0, rel=0.08)
    assert rel[("nom", "c")] / rel[("nom", "a")] == pytest.approx(0.7, rel=0.08)


def test_fused_lasso_merges_equal_adjacent_levels():
    df = _synthetic()
    m = PenalizedGLM(["x_bin", "nom"], lambdas=[0.002], n_folds=2).fit(df)
    rel = m.relativities().query("variable == 'x_bin'").set_index("modalite")["relativite"]
    assert rel["10-20"] == pytest.approx(rel["20-30"], rel=1e-6)  # niveaux fusionnés
    assert rel["30-40"] > 2.3
    assert m.sparsity_report().set_index("variable").loc["x_bin", "n_niveaux_distincts"] == 3


def test_fista_without_penalty_matches_glm():
    df = _synthetic(20_000)
    enc = Encoder(["x_bin", "nom"]).fit(df)
    X = enc.transform(df)
    b0, beta = fista(
        X,
        df["nb_sinistres"].to_numpy(float),
        np.log(df["exposition"].to_numpy()),
        np.ones(len(df)),
        0.0,
        max_iter=3000,
        tol=1e-12,
    )
    glm = TariffGLM(["x_bin", "nom"]).fit(df)
    pred_f = np.exp(b0 + X @ beta)
    np.testing.assert_allclose(pred_f, glm.predict(df), rtol=0.03)


def test_gini_and_deviance_properties():
    rng = np.random.default_rng(1)
    mu = rng.gamma(2, 0.1, 50_000)
    y = rng.poisson(mu)
    assert gini(y, mu) > gini(y, rng.permutation(mu)) + 0.1
    assert poisson_deviance(y, mu) < poisson_deviance(y, np.full_like(mu, mu.mean()))
    lt = lift_table(y, mu, np.ones_like(mu))
    assert (
        lt["freq_observee"].is_monotonic_increasing
        or lt["freq_observee"].iloc[-1] > lt["freq_observee"].iloc[0]
    )
    dl = double_lift(y, mu, np.full_like(mu, mu.mean()), np.ones_like(mu))
    assert len(dl) == 10


def test_models_on_simulated_portfolio(mrp_base, cfg):
    base, sev, _ = mrp_base
    train, test = split_out_of_time(base, cfg.split.train_until_year)
    glm = TariffGLM(FEATS).fit(train)
    gbm = GBMModel(FEATS + ["surface_m2"], params={"n_estimators": 60}).fit(train)
    for m in (glm, gbm):
        p = m.predict(test)
        assert np.all(p > 0)
        ratio = (p * test["exposition"]).sum() / test["nb_sinistres"].sum()
        assert 0.7 < ratio < 1.3
    sev_glm = TariffGLM(["secteur", "capital_bin"], kind="severity").fit(sev)
    assert sev_glm.predict(sev.head(10)).min() > 0
    t3 = glm.type3_tests()
    assert set(t3["variable"]) == set(FEATS)


def test_glm_handles_unknown_level(mrp_base):
    base, _, _ = mrp_base
    glm = TariffGLM(["secteur"]).fit(base)
    new = base.head(2).assign(secteur="inconnu")
    assert np.isfinite(glm.predict(new)).all()


def test_interaction_scan_finds_planted_interaction():
    rng = np.random.default_rng(0)
    n = 20_000
    df = pd.DataFrame(
        {"a": rng.choice(["x", "y"], n), "b": rng.choice(["u", "v"], n), "c": rng.choice(["p", "q"], n)}
    )
    ratio = np.where((df["a"] == "x") & (df["b"] == "u"), 0.4, 0.0) + rng.normal(0, 0.05, n)
    out = interaction_scan(df, ratio, ["a", "b", "c"], np.ones(n))
    assert tuple(out.iloc[0][["variable_a", "variable_b"]]) == ("a", "b")
