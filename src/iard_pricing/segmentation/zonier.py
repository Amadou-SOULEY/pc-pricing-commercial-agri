"""Zonier géographique : résidus GLM -> crédibilité -> lissage spatial -> classes de zones.

Démarche classique d'un zonier IARD, appliquée sur données géocodées :

1. GLM *sans variable géographique* : l'écart observé / attendu par commune isole l'effet du lieu ;
2. crédibilité de Bühlmann-Straub : ``Z = E / (E + k)`` (E = sinistres attendus), pour ne pas sur-réagir
   aux petites communes ;
3. lissage spatial par noyau gaussien (distance de haversine, largeur de bande ``bandwidth_km``) :
   la sinistralité d'une commune emprunte l'information de ses voisines ;
4. découpage en ``n_zones`` classes de poids égal (quantiles pondérés) -> variable ``zone`` du tarif.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from iard_pricing.data.geo import haversine_km


@dataclass
class Zonier:
    bandwidth_km: float = 35.0
    credibility_k: float = 40.0
    n_zones: int = 6

    def fit(self, base: pd.DataFrame, expected_claims: np.ndarray, communes: pd.DataFrame) -> Zonier:
        d = pd.DataFrame(
            {
                "commune_idx": base["commune_idx"].to_numpy(),
                "obs": base["nb_sinistres"].to_numpy(),
                "exp": expected_claims,
            }
        )
        g = d.groupby("commune_idx").sum()
        com = communes.reset_index(drop=True).copy()
        com["obs"] = g["obs"].reindex(com.index).fillna(0).to_numpy()
        com["exp"] = g["exp"].reindex(com.index).fillna(0).to_numpy()
        z = com["exp"] / (com["exp"] + self.credibility_k)
        raw = np.where(com["exp"] > 0, com["obs"] / com["exp"].where(com["exp"] > 0, 1), 1.0)
        com["ratio_credibilise"] = z * raw + (1 - z) * 1.0

        dist = haversine_km(
            com["lat"].to_numpy()[:, None],
            com["lon"].to_numpy()[:, None],
            com["lat"].to_numpy()[None, :],
            com["lon"].to_numpy()[None, :],
        )
        kernel = np.exp(-0.5 * (dist / self.bandwidth_km) ** 2) * (com["exp"].to_numpy()[None, :] + 1e-3)
        log_r = np.log(com["ratio_credibilise"].clip(lower=0.05).to_numpy())
        smoothed = np.exp(kernel @ log_r / kernel.sum(axis=1))
        smoothed /= np.average(smoothed, weights=com["exp"] + 1e-3)
        com["relativite_lissee"] = smoothed

        # bornes de zones : quantiles pondérés par les sinistres attendus
        order = np.argsort(smoothed)
        cw = np.cumsum((com["exp"].to_numpy() + 1e-3)[order])
        cw /= cw[-1]
        cuts = [smoothed[order][np.searchsorted(cw, q)] for q in np.linspace(0, 1, self.n_zones + 1)[1:-1]]
        self.cuts_ = np.array(cuts)
        com["zone"] = np.digitize(smoothed, self.cuts_) + 1
        self.communes_ = com[
            [
                "code_insee",
                "region",
                "lat",
                "lon",
                "obs",
                "exp",
                "ratio_credibilise",
                "relativite_lissee",
                "zone",
            ]
        ]
        return self

    def zone_of(self, commune_idx: np.ndarray) -> np.ndarray:
        return self.communes_["zone"].to_numpy()[np.asarray(commune_idx, dtype=int)]

    def zone_for_location(self, lat: float, lon: float) -> int:
        """Zone d'un risque géocodé (commune la plus proche) — utilisé par l'API de cotation."""
        d = haversine_km(lat, lon, self.communes_["lat"].to_numpy(), self.communes_["lon"].to_numpy())
        return int(self.communes_["zone"].to_numpy()[int(np.argmin(d))])

    def summary(self) -> pd.DataFrame:
        c = self.communes_
        return (
            c.groupby("zone")
            .agg(
                n_communes=("code_insee", "size"),
                sinistres_observes=("obs", "sum"),
                sinistres_attendus=("exp", "sum"),
                relativite_moyenne=("relativite_lissee", "mean"),
            )
            .assign(o_sur_e=lambda x: x["sinistres_observes"] / x["sinistres_attendus"])
            .reset_index()
        )
