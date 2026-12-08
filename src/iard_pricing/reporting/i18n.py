"""Langue des rapports et des graphiques (français par défaut, anglais en option).

Le code, les tables CSV et les métriques restent en français : seule la *restitution* est traduite
(titres, libellés des graphiques, en-têtes et valeurs des tableaux du rapport). Les chaînes françaises
servent de clés : une chaîne absente du dictionnaire est affichée telle quelle, ce qui évite qu'un
oubli de traduction fasse échouer un run.
"""

from __future__ import annotations

from contextlib import contextmanager

import pandas as pd

LANGUAGES = ("fr", "en")
_state = {"lang": "fr"}

# Libellés des graphiques (figures.py) et titres passés par les pipelines
TEXT_EN = {
    # graphiques communs
    "Observé": "Observed",
    "penalise": "penalized",
    "Prédit": "Predicted",
    "Empirique": "Empirical",
    "Relativité": "Relativity",
    "Relativités": "Relativities",
    "base = 1re modalité": "base = first level",
    "Relativité (GAM)": "Relativity (GAM)",
    "Zone": "Zone",
    "Longitude": "Longitude",
    "Latitude": "Latitude",
    "Année": "Year",
    "Exercice": "Underwriting year",
    "S/P": "Loss ratio",
    # tarification freMTPL2
    "Décile de prédit (exposition égale)": "Predicted decile (equal exposure)",
    "Fréquence annuelle": "Annual frequency",
    "freMTPL2 — lift chart fréquence (échantillon test 20 %)": "freMTPL2 — frequency lift chart (20% test sample)",
    "freMTPL2 — GLM pénalisé : parcimonie vs performance": "freMTPL2 — penalized GLM: parsimony vs performance",
    "freMTPL2 — effet du bonus-malus (GAM)": "freMTPL2 — bonus-malus effect (GAM)",
    "freMTPL2 — effet de l'âge du conducteur (GAM)": "freMTPL2 — driver age effect (GAM)",
    "Nombre de coefficients non nuls": "Number of non-zero coefficients",
    "Déviance de validation croisée": "Cross-validation deviance",
    # sinistres graves
    "Fonction d'excès moyen": "Mean excess function",
    "Seuil (k€ 2007)": "Threshold (2007 k€)",
    "Excès moyen (k€)": "Mean excess (k€)",
    "Stabilité de la forme ξ (GPD)": "Stability of the shape ξ (GPD)",
    "Queue : survie empirique vs GPD": "Tail: empirical survival vs GPD",
    "Montant (k€ 2007, log)": "Amount (2007 k€, log)",
    "Sinistres graves": "Large losses",
    "données FFSA, CASdatasets": "FFSA data, CASdatasets",
    "incendie entreprises": "commercial fire",
    "pertes exploitation": "business interruption",
    # climat
    "Reconnaissances Cat Nat communales par année de survenance (GASPAR)": (
        "Municipal Cat Nat recognitions by year of occurrence (GASPAR)"
    ),
    "Nombre de reconnaissances": "Number of recognitions",
    "Zonier inondation — arrêtés Cat Nat crédibilisés": "Flood zoning — credibility-weighted Cat Nat decrees",
    "inondation": "flood",
    "secheresse": "drought",
    "submersion marine": "coastal flooding",
    "mouvement terrain": "landslide",
    "Période de retour (années, échelle log)": "Return period (years, log scale)",
    "Perte (M€)": "Loss (€M)",
    "AEP (perte annuelle)": "AEP (annual loss)",
    "OEP (pire événement)": "OEP (worst event)",
    # portefeuille simulé
    "S/P attritionnel": "Attritional loss ratio",
    "S/P climatique": "Cat loss ratio",
    "Part d'affaires nouvelles": "Share of new business",
    "Taux de résiliation": "Lapse rate",
    "Décile d'adéquation (1 = le plus sous-tarifé)": "Adequacy decile (1 = most under-priced)",
    "Évolution cible": "Target change",
    "Évolution appliquée (lissée)": "Applied change (capped)",
    "Évolution de prime au renouvellement": "Premium change at renewal",
    "Nombre de contrats": "Number of policies",
}

# En-têtes des tableaux (noms de colonnes des tables produites par les pipelines)
COLUMNS_EN = {
    "modele": "model",
    "deviance_poisson": "poisson_deviance",
    "deviance_gamma": "gamma_deviance",
    "predit_sur_observe": "predicted_over_observed",
    "duree_s": "duration_s",
    "n_modalites": "n_levels",
    "n_niveaux_distincts": "n_distinct_levels",
    "force_interaction": "interaction_strength",
    "ratio_credibilise": "credibility_weighted_ratio",
    "relativite_lissee": "smoothed_relativity",
    "ddl": "df",
    "seuil": "threshold_keur",
    "forme_xi": "shape_xi",
    "echelle_sigma": "scale_sigma",
    "depassements_par_an": "exceedances_per_year",
    "n_depassements": "n_exceedances",
    "xi_ic90_bas": "xi_ci90_low",
    "xi_ic90_haut": "xi_ci90_high",
    "sinistre_5ans_keur": "loss_5y_keur",
    "sinistre_10ans_keur": "loss_10y_keur",
    "sinistre_50ans_keur": "loss_50y_keur",
    "sinistre_100ans_keur": "loss_100y_keur",
    "plafond_keur": "cap_keur",
    "chargement_empirique": "empirical_loading",
    "chargement_gpd": "gpd_loading",
    "annee": "year",
    "reconnaissances": "recognitions",
    "communes": "municipalities",
    "date_debut": "start_date",
    "date_fin": "end_date",
    "nb_communes": "n_municipalities",
    "nb_departements": "n_departments",
    "nb_communes_min": "min_municipalities",
    "evenements": "events",
    "periode_retour_ans": "return_period_years",
    "zone_catnat": "catnat_zone",
    "freq_moyenne": "mean_frequency",
    "n_annees": "n_years",
    "forme_gev": "gev_shape",
    "rafale_10ans_kmh": "gust_10y_kmh",
    "rafale_50ans_kmh": "gust_50y_kmh",
    "rafale_100ans_kmh": "gust_100y_kmh",
    "debut": "start",
    "fin": "end",
    "part_stations_max": "max_share_of_stations",
    "rafale_max": "max_gust",
    "indice_severite": "severity_index",
}

# Valeurs textuelles des tableaux (noms de modèles, périls)
VALUES_EN = {
    "penalise": "penalized",
    "inondation": "flood",
    "secheresse": "drought",
    "submersion_marine": "coastal_flooding",
    "mouvement_terrain": "landslide",
    "vent_cyclonique": "cyclonic_wind",
    "seisme": "earthquake",
    "autre": "other",
}


def set_lang(lang: str) -> None:
    """Fixe la langue des rapports et des graphiques produits ensuite."""
    if lang not in LANGUAGES:
        raise ValueError(f"Langue inconnue {lang!r} : choisir parmi {LANGUAGES}")
    _state["lang"] = lang


def get_lang() -> str:
    return _state["lang"]


@contextmanager
def use_lang(lang: str):
    """Change la langue le temps d'un bloc, puis restaure la précédente (même en cas d'erreur)."""
    previous = get_lang()
    set_lang(lang)
    try:
        yield
    finally:
        set_lang(previous)


def t(text: str) -> str:
    """Traduit un libellé français ; le renvoie inchangé en français ou s'il n'est pas répertorié."""
    if get_lang() == "fr" or not text:
        return text
    return TEXT_EN.get(text, text)


def translate_frame(df: pd.DataFrame) -> pd.DataFrame:
    """Copie d'un tableau prête à l'affichage : en-têtes et valeurs textuelles traduits."""
    if get_lang() == "fr":
        return df
    out = df.rename(columns=COLUMNS_EN)
    for col in out.columns:
        if out[col].dtype == object or pd.api.types.is_string_dtype(out[col]):
            out[col] = out[col].map(lambda v: VALUES_EN.get(v, v) if isinstance(v, str) else v)
    return out
