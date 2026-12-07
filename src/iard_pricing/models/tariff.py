"""Tarif technique, tarif commercial et impact au renouvellement.

Prime technique = fréquence x coût moyen x (1 + chargement graves) + chargement cat
Prime commerciale = max(prime technique / (1 - frais - marge), prime minimale)

Au renouvellement, l'évolution de prime est lissée (plafond / plancher) et l'impact est mesuré sur la
rétention attendue et le S/P projeté (élasticité estimée sur l'historique de résiliations).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
import statsmodels.api as sm


@dataclass
class TechnicalTariff:
    product: str
    frequency: object
    severity: object
    large_loss_loading: float
    expense_ratio: float
    target_margin: float
    minimum_premium: float
    zonier: object | None = None
    climate: object | None = None
    cat_rates: pd.DataFrame | None = None

    def components(self, risks: pd.DataFrame) -> pd.DataFrame:
        r = risks.copy()
        if self.zonier is not None and "zone" not in r:
            r["zone"] = self.zonier.zone_of(r["commune_idx"]).astype(str)
        freq = self.frequency.predict(r)
        sev = self.severity.predict(r)
        attr = freq * sev * (1 + self.large_loss_loading)
        cat = self.climate.cat_load(r, self.cat_rates) if self.climate is not None else np.zeros(len(r))
        technical = attr + cat
        commercial = np.maximum(
            technical / (1 - self.expense_ratio - self.target_margin), self.minimum_premium
        )
        return pd.DataFrame(
            {
                "frequence": freq,
                "cout_moyen": sev,
                "prime_pure_attritionnelle": attr,
                "chargement_cat": cat,
                "prime_technique": technical,
                "prime_commerciale": commercial,
            },
            index=risks.index,
        )


def renewal_impact(current: pd.Series, proposed: pd.Series, cap: float, floor: float) -> pd.DataFrame:
    """Applique le lissage au renouvellement et renvoie la distribution des évolutions."""
    change = proposed / current - 1
    capped = change.clip(lower=floor, upper=cap)
    return pd.DataFrame(
        {
            "prime_actuelle": current,
            "prime_cible": proposed,
            "evolution_cible": change,
            "evolution_appliquee": capped,
            "prime_renouvellement": current * (1 + capped),
        }
    )


def fit_lapse_elasticity(policies: pd.DataFrame) -> sm.regression.linear_model.RegressionResultsWrapper:
    """Modèle logistique de résiliation : log(prix / marché), ancienneté, canal, produit."""
    d = policies[policies["annee"] < policies["annee"].max()].copy()
    X = pd.DataFrame(
        {
            "log_ecart_prix": np.log(d["prime_annuelle"] / d["prix_marche"]),
            "anciennete": np.log1p(d["anciennete"]),
            "courtier": (d["canal"] == "courtier").astype(float),
            "agri": (d["product"] == "agri").astype(float),
        }
    )
    return sm.GLM(d["resilie_fin_annee"], sm.add_constant(X), family=sm.families.Binomial()).fit()


def expected_retention(model, risks: pd.DataFrame, new_premium: np.ndarray) -> np.ndarray:
    X = pd.DataFrame(
        {
            "const": 1.0,
            "log_ecart_prix": np.log(new_premium / risks["prix_marche"].to_numpy()),
            "anciennete": np.log1p(risks["anciennete"].to_numpy()),
            "courtier": (risks["canal"].to_numpy() == "courtier").astype(float),
            "agri": (risks["product"].to_numpy() == "agri").astype(float),
        }
    )
    return 1 - np.asarray(model.predict(X))


def relativity_export(glm_rel: pd.DataFrame, product: str, kind: str) -> pd.DataFrame:
    """Export des tables de facteurs au format « moteur de tarification » (variable, modalité, facteur)."""
    out = glm_rel[["variable", "modalite", "relativite"]].copy()
    out.insert(0, "garantie", "attritionnel")
    out.insert(0, "composante", kind)
    out.insert(0, "produit", product)
    out["relativite"] = out["relativite"].round(4)
    base = pd.DataFrame(
        [
            {
                "produit": product,
                "composante": kind,
                "garantie": "attritionnel",
                "variable": "_base",
                "modalite": "_",
                "relativite": round(glm_rel.attrs.get("base", 1.0), 6),
            }
        ]
    )
    return pd.concat([base, out], ignore_index=True)
