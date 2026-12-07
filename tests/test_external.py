"""Connecteurs open data testés hors-ligne grâce à un transport HTTP simulé."""

import httpx
import pandas as pd

from iard_pricing.external.ban import BANGeocoder
from iard_pricing.external.georisques import GeorisquesClient
from iard_pricing.external.meteofrance import assign_to_communes, station_gust_quantile


def _handler(request: httpx.Request) -> httpx.Response:
    path = request.url.path
    if path.endswith("/search/"):
        return httpx.Response(
            200,
            json={
                "features": [
                    {
                        "geometry": {"coordinates": [2.2069, 48.8924]},
                        "properties": {"citycode": "92050", "score": 0.93},
                    }
                ]
            },
        )
    if path.endswith("/gaspar/catnat"):
        return httpx.Response(
            200,
            json={
                "data": [
                    {"libelle_risque_jo": "Inondations et/ou Coulées de Boue"},
                    {"libelle_risque_jo": "Sécheresse"},
                ],
                "total_pages": 1,
            },
        )
    if path.endswith("/gaspar/azi"):
        return httpx.Response(200, json={"data": [{"code": "AZI1"}], "total_pages": 1})
    if path.endswith("/rga"):
        return httpx.Response(200, json={"exposition": "Exposition moyenne"})
    return httpx.Response(404)


def test_ban_geocoding(tmp_path):
    geo = BANGeocoder(cache_dir=tmp_path, transport=httpx.MockTransport(_handler))
    r = geo.geocode("1 rue quelconque 92000 Nanterre")
    assert r["code_insee"] == "92050" and abs(r["lat"] - 48.89) < 0.01
    assert any(tmp_path.iterdir())  # réponse mise en cache


def test_georisques_features(tmp_path):
    client = GeorisquesClient(cache_dir=tmp_path, transport=httpx.MockTransport(_handler))
    f = client.commune_features("92050", 48.89, 2.20)
    assert f == {
        "code_insee": "92050",
        "nb_catnat_inondation": 1,
        "nb_catnat_secheresse": 1,
        "azi": 1,
        "alea_rga": "moyen",
    }


def test_meteofrance_gust_interpolation():
    daily = pd.DataFrame(
        {
            "NUM_POSTE": [1] * 4000 + [2] * 4000,
            "LAT": [48.0] * 4000 + [44.0] * 4000,
            "LON": [-3.0] * 4000 + [5.0] * 4000,
            "FXI": [30.0] * 4000 + [20.0] * 4000,
        }
    )
    st = station_gust_quantile(daily)
    assert list(st["rafale_q98_kmh"]) == [108.0, 72.0]
    com = pd.DataFrame({"lat": [48.0, 44.1], "lon": [-3.0, 5.0]})
    v = assign_to_communes(st, com, k=2)
    assert v.iloc[0] > 100 and v.iloc[1] < 80
