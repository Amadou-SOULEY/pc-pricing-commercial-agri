"""Rapport sur données réelles : langue, commentaires et section climat (sur extraits au format officiel)."""

import numpy as np
import pandas as pd
import pytest
from scipy import stats

from iard_pricing.data.sources import casdatasets
from iard_pricing.pipeline_real import run_real
from iard_pricing.reporting import i18n
from iard_pricing.reporting.report_real import NOTES_DIR, load_commentary, write_report_real
from tests.test_real_sources import GASPAR_CSV


@pytest.fixture()
def raw(tmp_path, monkeypatch):
    """Extraits frecomfire / frebiloss (montants GPD) ; pas de téléchargement réseau."""
    monkeypatch.setattr(casdatasets, "download", lambda **kw: [])
    cas = tmp_path / "raw" / "casdatasets"
    cas.mkdir(parents=True)
    rng = np.random.default_rng(0)
    for name, n in (("frecomfire", 3000), ("frebiloss", 800)):
        x = 200 + stats.genpareto.rvs(0.5, scale=500, size=n, random_state=rng)
        years = rng.integers(1985, 2000, n)
        pd.DataFrame(
            {
                "Year": years,
                "OccurDate": [f"{y}-01-01" for y in years],
                "ClaimCost2007": x,
                "TotalCost2007": x,
            }
        ).to_parquet(cas / f"{name}.parquet")
    return tmp_path / "raw"


def _add_opendata(raw):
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


def test_report_english_with_climate(cfg, raw, tmp_path):
    _add_opendata(raw)
    c = cfg.model_copy(update={"output_dir": str(tmp_path / "out")})
    art = run_real(c, raw, "en", skip_pricing=True, lang="en")
    html = (art.run_dir / "real_data_report.html").read_text(encoding="utf-8")
    assert art.metrics["rapport"] == "real_data_report.html"
    assert "C. Climate risk" in html and "Commercial fire" in html and "shape_xi" in html and "flood" in html
    # rapport publiable : aucun commentaire, et pas de rapport annoté sans --annotate
    assert "How to read." not in html and "Takeaway." not in html and "Summary" not in html
    assert not (art.run_dir / "real_data_report_annotated.html").exists()
    assert i18n.get_lang() == "fr"  # la langue est restaurée après le run


NOTES_TEST = """
references: {fremtpl2_contrats: 1, gini_glm_frequence: 0.3, incendie_n_depassements: 1, pertes_n_depassements: 1}
labels: {lecture: "Reading.", message: "Takeaway.", methode: "How to read.", synthese: "Summary", conclusion: "End"}
synthese: {A: [], B: [], C: "{arretes} decrees, {communes} municipalities, {debut}-{fin}"}
blocs: {}
methode: {catnat_serie: "Private method note."}
conclusion: []
prochaines_etapes: {base: "", sans_climat: "", avec_climat: ""}
"""


def test_annotated_report_is_separate(cfg, raw, tmp_path):
    _add_opendata(raw)
    notes = tmp_path / "notes"
    notes.mkdir()
    (notes / "commentaires_en.yaml").write_text(NOTES_TEST, encoding="utf-8")
    c = cfg.model_copy(update={"output_dir": str(tmp_path / "out")})
    art = run_real(c, raw, "en", skip_pricing=True, lang="en")
    with i18n.use_lang("en"):
        name = write_report_real(art, "en", annotate=True, notes_dir=notes)
    assert name == "real_data_report_annotated.html"
    annotated = (art.run_dir / name).read_text(encoding="utf-8")
    public = (art.run_dir / "real_data_report.html").read_text(encoding="utf-8")
    assert "Private method note." in annotated and "Summary" in annotated
    assert "Private method note." not in public
    with pytest.raises(FileNotFoundError):
        load_commentary("en", tmp_path / "absent")


def test_report_french_without_climate(cfg, raw, tmp_path):
    c = cfg.model_copy(update={"output_dir": str(tmp_path / "out")})
    art = run_real(c, raw, "fr", skip_pricing=True)
    html = (art.run_dir / "rapport_donnees_reelles.html").read_text(encoding="utf-8")
    assert "Incendie entreprises" in html and "forme_xi" in html
    # sans open data, la section climat est omise et les sources ne la mentionnent pas
    assert "Risques climatiques" not in html and "GASPAR" not in html


@pytest.mark.skipif(
    not (NOTES_DIR / "commentaires_fr.yaml").exists(), reason="notes privées absentes (non publiées)"
)
def test_commentary_files_have_same_structure():
    fr, en = load_commentary("fr"), load_commentary("en")
    assert fr["references"] == en["references"]
    for key in ("blocs", "methode", "labels", "prochaines_etapes"):
        assert set(fr[key]) == set(en[key]), key
    assert len(fr["conclusion"]) == len(en["conclusion"])


def test_translate_frame_and_lang_guard():
    df = pd.DataFrame({"modele": ["glm", "penalise"], "gini": [0.3, 0.31]})
    with i18n.use_lang("en"):
        out = i18n.translate_frame(df)
        assert list(out.columns) == ["model", "gini"] and out["model"].tolist() == ["glm", "penalized"]
        assert i18n.t("Observé") == "Observed" and i18n.t("libellé inconnu") == "libellé inconnu"
    assert i18n.translate_frame(df) is df  # en français, le tableau est inchangé
    with pytest.raises(ValueError):
        i18n.set_lang("de")
