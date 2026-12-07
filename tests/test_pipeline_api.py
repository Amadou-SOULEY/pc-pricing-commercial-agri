"""Test de bout en bout : pipeline complet (config CI) puis cotation via l'API."""

import json

import pytest
from fastapi.testclient import TestClient

from iard_pricing.pipeline import run_pipeline


@pytest.fixture(scope="module")
def run(cfg, tmp_path_factory):
    out = tmp_path_factory.mktemp("outputs")
    return run_pipeline(cfg.model_copy(update={"output_dir": str(out)}), run_name="test")


@pytest.mark.slow
def test_pipeline_outputs(run):
    d = run.run_dir
    assert (d / "rapport.html").stat().st_size > 50_000
    assert (d / "models" / "tarif_mrp.joblib").exists()
    m = json.loads((d / "metrics.json").read_text())
    assert m["reconciliation_ecarts"] >= 2
    reg = json.loads((d.parent / "registry.json").read_text())
    assert reg[-1]["run_id"] == "test"
    for p in ("mrp", "agri"):
        metrics = {r["modele"]: r for r in m["produits"][p]["frequence"]}
        assert set(metrics) == {"glm", "gam", "penalise", "gbm"}
        assert all(r["gini"] > 0.03 for r in metrics.values())


@pytest.mark.slow
def test_api_quotes(run, monkeypatch):
    monkeypatch.setenv("IARD_OUTPUTS", str(run.run_dir.parent))
    from iard_pricing.api import app as app_module

    app_module.service.cache_clear()
    client = TestClient(app_module.app)
    assert client.get("/health").json()["status"] == "ok"
    assert client.get("/model-info").json()["run_id"] == "test"
    risk = {
        "lat": 48.89,
        "lon": 2.21,
        "secteur": "restaurant",
        "surface_m2": 120,
        "chiffre_affaires_k": 450,
        "capital_assure": 80_000,
        "protection_incendie": 1,
        "franchise": 300,
    }
    q = client.post("/quote/mrp", json=risk).json()
    assert q["prime_commerciale_ht"] >= q["prime_technique"] > 0
    bureau = client.post("/quote/mrp", json=risk | {"secteur": "bureau_services"}).json()
    assert (
        bureau["prime_pure_attritionnelle"] < q["prime_pure_attritionnelle"]
    )  # le restaurant est plus risqué
    flood = client.post("/quote/mrp", json=risk | {"zone_inondable": 1}).json()
    assert flood["chargement_cat"] > q["chargement_cat"]
    agri = {
        "lat": 47.4,
        "lon": -0.9,
        "orientation": "elevage_bovin",
        "sau_ha": 90,
        "valeur_batiments": 350_000,
        "valeur_materiel": 180_000,
        "stockage_fourrage": 1,
    }
    assert client.post("/quote/agri", json=agri).json()["prime_technique"] > 0
    assert client.post("/quote/mrp", json=risk | {"surface_m2": -5}).status_code == 422
