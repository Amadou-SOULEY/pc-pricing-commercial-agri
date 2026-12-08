"""Tests du tableau de bord : chaque page s'exécute sans exception, avec et sans résultats disponibles.

On utilise ``streamlit.testing.v1.AppTest``, qui exécute un script Streamlit sans navigateur.
Les résultats sont produits par les vrais pipelines (configuration CI, rapide) dans un dossier temporaire.
"""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from iard_pricing.pipeline import RunArtifacts, run_pipeline
from iard_pricing.pipeline_real import stage_climate, stage_large_losses

DASH = Path(__file__).resolve().parents[1] / "dashboard"
PAGES = [
    "accueil",
    "rentabilite",
    "reconciliation",
    "antiselection",
    "modeles",
    "cotation",
    "graves",
    "climat",
]


@pytest.fixture(scope="module")
def outputs(cfg, tmp_path_factory):
    """Un run simulé (pipeline réel, config CI) + un run « réel » construit sur des extraits au format officiel."""
    out = tmp_path_factory.mktemp("outputs")
    run_pipeline(cfg.model_copy(update={"output_dir": str(out)}), run_name="simule")
    # extraits frecomfire / frebiloss au format CASdatasets (montants GPD) pour la partie sinistres graves
    raw = tmp_path_factory.mktemp("raw")
    cas = raw / "casdatasets"
    cas.mkdir()
    rng = np.random.default_rng(0)
    from scipy import stats

    for name, n in (("frecomfire", 3000), ("frebiloss", 800)):
        x = 200 + stats.genpareto.rvs(0.5, scale=500, size=n, random_state=rng)
        years = rng.integers(1985, 2000, n)
        pd.DataFrame(
            {
                "Year": years,
                "OccurDate": [f"{y}-01-01" for y in years],
                "ClaimCost2007": x,
                "TotalCost2007": x * 1.1,
            }
        ).to_parquet(cas / f"{name}.parquet")
    run_dir = out / "reel-test"
    (run_dir / "figures").mkdir(parents=True)
    (run_dir / "tables").mkdir()
    art = RunArtifacts(run_dir)
    stage_large_losses(art, cas)
    from tests.test_real_sources import GASPAR_CSV  # extrait au format GASPAR

    od = raw / "opendata"
    od.mkdir()
    (od / "gaspar_catnat.csv").write_text(GASPAR_CSV, encoding="utf-8")
    pd.DataFrame(
        {
            "code_insee": ["33063", "33281", "17300", "85092"],
            "commune": list("abcd"),
            "departement": ["33", "33", "17", "85"],
            "population": [1e5, 5e4, 7e4, 1e3],
            "lat": [44.8, 44.8, 46.2, 46.3],
            "lon": [-0.6, -0.65, -1.15, -1.3],
        }
    ).to_parquet(od / "communes.parquet")
    stage_climate(art, od)
    for k, df in art.tables.items():
        df.to_csv(run_dir / "tables" / f"{k}.csv", index=False)
    (run_dir / "metrics.json").write_text(
        json.dumps(art.metrics | {"run_id": "reel-test"}, default=float), encoding="utf-8"
    )
    return out, raw


def _run_page(
    page: str, monkeypatch, outputs_dir: Path, raw_dir: Path | None = None, lang: str = "fr"
) -> AppTest:
    monkeypatch.setenv("IARD_OUTPUTS", str(outputs_dir))
    monkeypatch.setenv("IARD_LANG", lang)
    if raw_dir is not None:
        monkeypatch.setenv("IARD_DATA", str(raw_dir))
    monkeypatch.syspath_prepend(str(DASH))
    # les modules outils.* lisent les variables d'environnement à l'import : on force leur rechargement
    for mod in [m for m in sys.modules if m.startswith("outils")]:
        del sys.modules[mod]
    at = AppTest.from_file(str(DASH / "pages" / f"{page}.py"), default_timeout=120)
    return at.run()


@pytest.mark.slow
@pytest.mark.parametrize("page", PAGES)
def test_pages_with_results(page, outputs, monkeypatch):
    out, raw = outputs
    at = _run_page(page, monkeypatch, out, raw)
    assert not at.exception, at.exception
    assert at.title, "chaque page doit avoir un titre"


@pytest.mark.parametrize("page", PAGES)
def test_pages_without_results(page, tmp_path, monkeypatch):
    at = _run_page(page, monkeypatch, tmp_path / "vide")
    assert not at.exception, at.exception


@pytest.mark.slow
def test_rentabilite_filters_and_alerts(outputs, monkeypatch):
    out, _ = outputs
    at = _run_page("rentabilite", monkeypatch, out)
    at.sidebar.radio[0].set_value("agri").run()
    assert not at.exception
    assert any("S/P" in m.label for m in at.metric)


@pytest.mark.slow
def test_reconciliation_tolerance_slider(outputs, monkeypatch):
    out, _ = outputs
    at = _run_page("reconciliation", monkeypatch, out)
    ecarts_defaut = int(at.metric[1].value)
    at.slider[0].set_value(0.03).run()
    assert int(at.metric[1].value) < ecarts_defaut  # tolérance plus large -> moins d'écarts


def test_formats_francais():
    sys.path.insert(0, str(DASH))
    from outils.formats import euros, millions, points, pourcent

    assert euros(1234.4) == "1 234 €"
    assert pourcent(0.7345) == "73,5 %"
    assert millions(34_123_456) == "34,1 M€"
    assert points(-0.023) == "−2,3 pts"
    assert euros(float("nan")) == "—"


ANGLAIS = {
    "accueil": "Technical steering — Commercial & Agricultural Property",
    "rentabilite": "Technical profitability",
    "reconciliation": "Data quality & reconciliation",
    "antiselection": "Adverse selection & drift",
    "modeles": "Pricing models",
    "cotation": "Risk quote",
    "graves": "Commercial large losses",
    "climat": "Climate risk",
}


@pytest.mark.slow
@pytest.mark.parametrize("page", PAGES)
def test_pages_in_english(page, outputs, monkeypatch):
    out, raw = outputs
    at = _run_page(page, monkeypatch, out, raw, lang="en")
    assert not at.exception, at.exception
    assert at.title[0].value == ANGLAIS[page]


def test_formats_anglais(monkeypatch):
    sys.path.insert(0, str(DASH))
    monkeypatch.setenv("IARD_LANG", "en")
    from outils.formats import euros, millions, points, pourcent

    assert euros(1234.4) == "€1,234"
    assert pourcent(0.7345) == "73.5%"
    assert millions(34_123_456) == "€34.1M"
    assert points(-0.023) == "−2.3 pts"
