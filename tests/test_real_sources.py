"""Données réelles : parsers et analyses testés sur des extraits au format des fichiers officiels."""

import numpy as np
import pandas as pd
import pytest

from iard_pricing.climate import catnat, storms
from iard_pricing.data.sources import opendata
from iard_pricing.features import fremtpl2 as fm
from iard_pricing.models.large_losses import GPDTail, mean_excess, shape_stability

GASPAR_CSV = """cod_nat_catnat;cod_commune;lib_commune;num_risque_jo;lib_risque_jo;dat_deb;dat_fin;dat_pub_arrete;dat_pub_jo;dat_maj
INTE9900627A;33063;Bordeaux;1;Inondations et/ou Coulées de Boue;1999-12-25 00:00:00;1999-12-29 00:00:00;1999-12-29;1999-12-30;2020-01-01
INTE9900627A;33281;Mérignac;1;Inondations et/ou Coulées de Boue;1999-12-26 00:00:00;1999-12-29 00:00:00;1999-12-29;1999-12-30;2020-01-01
INTE9900628A;17300;La Rochelle;1;Inondations, coulées de boue et chocs mécaniques liés à l'action des vagues;1999-12-25;1999-12-29;1999-12-29;1999-12-30;2020-01-01
IOCE1007000A;85092;La Faute-sur-Mer;1;Inondations par submersion marine;2010-02-27;2010-03-01;2010-03-01;2010-03-02;2020-01-01
NOR2003;33063;Bordeaux;1;Mouvements de terrain différentiels consécutifs à la sécheresse et à la réhydratation des sols;2003-07-01;2003-09-30;2004-08-25;2004-09-01;2020-01-01
"""


@pytest.fixture
def gaspar(tmp_path):
    p = tmp_path / "gaspar_catnat.csv"
    p.write_text(GASPAR_CSV, encoding="utf-8")
    return opendata.read_gaspar(p)


def test_gaspar_parsing_and_perils(gaspar):
    assert list(gaspar["peril"]) == [
        "inondation",
        "inondation",
        "submersion_marine",
        "submersion_marine",
        "secheresse",
    ]
    assert gaspar["date_debut"].dt.year.tolist()[0] == 1999


def test_catnat_events_and_zonier(gaspar):
    ev = catnat.cluster_events(gaspar, "inondation")
    assert ev["nb_communes"].iloc[0] == 2  # Bordeaux + Mérignac, débuts à 1 jour d'écart -> un événement
    com = pd.DataFrame(
        {
            "code_insee": ["33063", "33281", "33001"],
            "commune": ["a", "b", "c"],
            "departement": ["33"] * 3,
            "lat": [44.8, 44.8, 44.9],
            "lon": [-0.6, -0.65, -0.5],
            "population": [250e3, 70e3, 1e3],
        }
    )
    z = catnat.commune_frequency(gaspar, com, "inondation", 1982, 2025, n_zones=2)
    assert z.loc[z["code_insee"] == "33001", "nb_arretes"].item() == 0
    assert z["freq_credibilisee"].between(0, 1).all()
    s = catnat.annual_series(gaspar)
    assert s.query("annee == 1999 and peril == 'inondation'")["reconnaissances"].item() == 2


# Même contenu au format Géorisques diffusé depuis fin 2026 (noms de colonnes renommés)
GASPAR_CSV_2026 = GASPAR_CSV.replace(
    "cod_nat_catnat;cod_commune;lib_commune;num_risque_jo;lib_risque_jo;dat_deb;dat_fin;dat_pub_arrete;dat_pub_jo;dat_maj",
    "id_gaspar;code_commune;commune;num_risque_jo;libelle_risque;date_debut;date_fin;date_signature_arrete;"
    "date_publication_jo;date_modification",
)


def test_read_gaspar_format_2026(tmp_path):
    p = tmp_path / "gaspar_catnat.csv"
    p.write_text(GASPAR_CSV_2026, encoding="utf-8")
    df = opendata.read_gaspar(p)
    assert len(df) == 5 and df["code_insee"].iloc[0] == "33063"
    assert {"code_catnat", "date_arrete"} <= set(df.columns)
    assert (df["peril"] == "inondation").sum() == 2


def test_pick_resource():
    res = [
        {
            "title": "Q_29_previous-1950-2023_RR-T-Vent.csv.gz",
            "format": "csv.gz",
            "url": "u1",
            "last_modified": "2024",
        },
        {
            "title": "Q_29_latest-2024-2025_RR-T-Vent.csv.gz",
            "format": "csv.gz",
            "url": "u2",
            "last_modified": "2025",
        },
    ]
    assert opendata.pick_resource(res, r"Q_29_latest.*RR-T-Vent", ("csv.gz",))["url"] == "u2"
    with pytest.raises(LookupError):
        opendata.pick_resource(res, "absent")


def test_gaspar_resource_and_zip(tmp_path, monkeypatch):
    # Situation constatée fin 2026 : une archive « GASPAR » déclarée csv + une page de documentation
    res = [
        {"title": "Documentation des données GASPAR sur Géorisques", "format": "html", "url": "doc"},
        {"title": "GASPAR", "format": "csv", "url": "https://x/gaspar", "last_modified": "2026"},
    ]
    assert opendata.pick_gaspar_resource(res)["url"] == "https://x/gaspar"
    with pytest.raises(LookupError):
        opendata.pick_gaspar_resource(res[:1])

    import zipfile

    archive = tmp_path / "gaspar.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("risq_gaspar.csv", "a;b\n1;2\n")
        zf.writestr("catnat_gaspar.csv", GASPAR_CSV)

    def fake_stream(url, target):
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(archive.read_bytes())
        return target

    monkeypatch.setattr(opendata, "dataset_resources", lambda _id: res)
    monkeypatch.setattr(opendata, "_stream_to", fake_stream)
    path = opendata.download_gaspar(tmp_path / "od")
    assert path.name == "gaspar_catnat.csv"
    assert len(opendata.read_gaspar(path)) == 5
    assert not (tmp_path / "od" / "gaspar_brut.download").exists()


def test_storm_analysis():
    rng = np.random.default_rng(0)
    dates = pd.date_range("1990-01-01", "2019-12-31", freq="D")
    rows = []
    for st in range(25):
        g = rng.gumbel(60, 12, len(dates))
        g[dates == pd.Timestamp("1999-12-26")] = 150  # journée de tempête généralisée
        rows.append(
            pd.DataFrame(
                {"station": str(st), "lat": 45 + st * 0.1, "lon": 0.0, "date": dates, "rafale_kmh": g}
            )
        )
    daily = pd.concat(rows)
    rl = storms.gev_return_levels(storms.annual_maxima(daily))
    assert (rl["rafale_50ans_kmh"] > rl["rafale_10ans_kmh"]).all()
    ev = storms.storm_events(storms.storm_days(daily, min_share=0.5))
    assert ev.iloc[0]["debut"] == pd.Timestamp("1999-12-26")


def test_gpd_recovers_shape():
    rng = np.random.default_rng(0)
    from scipy import stats

    x = 100 + stats.genpareto.rvs(0.5, scale=50, size=20_000, random_state=rng)
    tail = GPDTail(150).fit(x, n_years=20)
    assert tail.xi == pytest.approx(0.5, abs=0.06)
    assert tail.return_level(100) > tail.return_level(10)
    assert 0 < tail.capping_loading(np.quantile(x, 0.99)) < 0.5
    assert len(mean_excess(x, np.quantile(x, [0.5, 0.9]))) == 2
    assert len(shape_stability(x, np.quantile(x, [0.5, 0.9]))) == 2


def test_fremtpl2_preparation():
    freq = pd.DataFrame(
        {
            "policy_id": [1, 2, 3],
            "exposition": [1.0, 0.5, 0.2],
            "nb_sinistres": [1, 0, 2],
            "charge": [5000.0, 0.0, 300.0],
            "vehpower": [5, 7, 12],
            "vehage": [0, 3, 20],
            "drivage": [19, 45, 80],
            "bonusmalus": [100, 50, 60],
            "density": [30, 1000, 5000],
            "vehbrand": ["B1"] * 3,
            "vehgas": ["Diesel"] * 3,
            "area": ["A", "C", "F"],
            "region": ["Bretagne", "Centre", "Ile-de-France"],
        }
    )
    sev = pd.DataFrame({"policy_id": [1, 3, 3], "charge": [5000.0, 100.0, 200.0]})
    f, s = fm.prepare(freq, sev, cap=1000)
    assert f.loc[0, "charge_ecretee"] == 1000 and f.loc[2, "charge_ecretee"] == 300
    assert f.loc[1, "bonusmalus_bin"] == "50-51"
    assert len(s) == 3 and "drivage_bin" in s
    m = fm.random_split(f, 0.34, seed=1)
    assert m.sum() == 2


def test_stage_climate_end_to_end(tmp_path):
    from iard_pricing.pipeline import RunArtifacts
    from iard_pricing.pipeline_real import stage_climate

    od = tmp_path / "opendata"
    (od / "meteofrance").mkdir(parents=True)
    (od / "gaspar_catnat.csv").write_text(GASPAR_CSV, encoding="utf-8")
    pd.DataFrame(
        {
            "code_insee": ["33063", "33281", "17300", "85092"],
            "commune": list("abcd"),
            "departement": ["33", "33", "17", "85"],
            "code_region": ["75"] * 4,
            "population": [1e5, 5e4, 7e4, 1e3],
            "surface_ha": [1e3] * 4,
            "lat": [44.8, 44.8, 46.2, 46.3],
            "lon": [-0.6, -0.65, -1.15, -1.3],
        }
    ).to_parquet(od / "communes.parquet")
    dates = pd.date_range("1995-01-01", "2020-12-31", freq="D")
    rng = np.random.default_rng(1)
    fxi = pd.concat(
        [
            pd.DataFrame(
                {
                    "NUM_POSTE": f"33{s:03d}",
                    "NOM_USUEL": "X",
                    "LAT": 44.8,
                    "LON": -0.6 + s / 10,
                    "AAAAMMJJ": dates.strftime("%Y%m%d").astype(int),
                    "FXI": rng.gumbel(17, 3, len(dates)),
                }
            )
            for s in range(25)
        ]
    )
    fxi.to_parquet(od / "meteofrance" / "fxi_33_previous.parquet")
    run_dir = tmp_path / "run"
    (run_dir / "figures").mkdir(parents=True)
    art = RunArtifacts(run_dir)
    stage_climate(art, od)
    assert {
        "catnat_serie_annuelle",
        "catnat_inondation_zonier_communes",
        "tempete_niveaux_retour_stations",
    } <= set(art.tables)
    assert art.metrics["catnat"]["arretes"] == 5
