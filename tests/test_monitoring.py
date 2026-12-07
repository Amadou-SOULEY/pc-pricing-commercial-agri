import numpy as np
import pandas as pd

from iard_pricing.monitoring.antiselection import antiselection_signals
from iard_pricing.monitoring.drift import cusum, psi
from iard_pricing.monitoring.profitability import technical_kpis
from iard_pricing.monitoring.reconciliation import data_quality_checks, reconcile


def test_reconciliation_flags_injected_gaps(world, cfg):
    rec = reconcile(world.policies, world.claims, world.accounting, cfg.monitoring.reconciliation_tolerance)
    gaps = rec[rec["statut"] == "ECART"]
    last = world.policies["annee"].max()
    assert (
        (gaps["product"] == "mrp") & (gaps["annee"] == last - 1) & (gaps["indicateur"] == "charge_sinistres")
    ).any()
    assert (
        (gaps["product"] == "agri") & (gaps["annee"] == last - 3) & (gaps["indicateur"] == "primes_acquises")
    ).any()
    assert len(gaps) <= 4


def test_data_quality_detects_orphans(world):
    clm = world.claims.copy()
    clm.loc[clm.index[0], "policy_id"] = "INCONNU"
    dq = data_quality_checks(world.policies, clm).set_index("controle")
    assert dq.loc["sinistres_sans_contrat", "nb_anomalies"] == 1


def test_kpis_sum_to_totals(world):
    k = technical_kpis(world.policies, world.claims, ["product", "annee"])
    assert np.isclose(k["primes_acquises"].sum(), world.policies["prime_acquise"].sum())
    assert np.isclose(k["charge_attr"].sum() + k["charge_cat"].sum(), world.claims["charge"].sum())


def test_psi():
    rng = np.random.default_rng(0)
    a = pd.Series(rng.normal(0, 1, 10_000))
    assert psi(a, pd.Series(rng.normal(0, 1, 10_000))) < 0.02
    assert psi(a, pd.Series(rng.normal(1, 1, 10_000))) > 0.25
    assert psi(pd.Series(["a"] * 50 + ["b"] * 50), pd.Series(["a"] * 90 + ["b"] * 10)) > 0.25


def test_cusum_alerts_on_persistent_drift():
    out = cusum(pd.Series([1.0, 1.01, 1.06, 1.07, 1.08]))
    assert not out["alerte"].iloc[1] and out["alerte"].iloc[-1]


def test_antiselection_signal():
    rep = pd.DataFrame(
        {
            "decile_adequation": range(1, 11),
            "part_affaires_nouvelles": np.linspace(0.3, 0.05, 10),
            "taux_resiliation": np.linspace(0.04, 0.2, 10),
            "charge": np.linspace(90, 50, 10),
            "primes": 100.0,
        }
    )
    s = antiselection_signals(rep)
    assert s["alerte_antiselection"] and s["sp_deciles_sous_tarifes"] > s["sp_deciles_sur_tarifes"]
