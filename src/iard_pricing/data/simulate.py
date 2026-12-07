"""Simulateur de portefeuilles MRP (Multirisque Professionnelle) et Agricole.

Le simulateur produit un « monde » complet et documenté, dont la vérité terrain est connue, ce qui
permet de tester que les modèles retrouvent les bons effets :

* ``communes``     : référentiel géographique enrichi (cf. :mod:`iard_pricing.data.geo`) ;
* ``policies``     : une ligne par contrat x exercice (exposition, caractéristiques, prime, prix marché) ;
* ``claims``       : une ligne par sinistre (péril, date de survenance/déclaration, charge, événement) ;
* ``events``       : catalogue d'événements climatiques 1990-2025 (tempête, inondation, grêle) ;
* ``accounting``   : agrégats comptables (primes acquises, charges) avec écarts injectés à réconcilier.

Mécanismes métiers modélisés :

* sinistralité attritionnelle par péril (incendie, dégâts des eaux, vol, bris de glace, RC, bris de machine),
  franchise appliquée au sinistre brut (la franchise réduit donc fréquence ET coût, comme en réalité) ;
* sinistralité climatique par événement avec empreinte spatiale (rafales, hauteur d'eau, grêle) et
  vulnérabilité (type de construction, zone inondable) ;
* tarif en vigueur volontairement imparfait (ignore zone inondable, protections, effet spatial fin) ;
* concurrence : prix marché, résiliation élastique au prix et affaires nouvelles sélectionnées par le prix,
  ce qui génère une anti-sélection réaliste ;
* dérive de mix à partir de ``drift_start_year`` (canal courtier + restauration).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.stats import norm

from iard_pricing.config import Config
from iard_pricing.data.geo import REGIONS, haversine_km, simulate_communes

PRODUCTS = ("mrp", "agri")
ATTRITIONAL_PERILS = {
    "mrp": ("incendie", "degats_eaux", "vol", "bris_glace", "rc"),
    "agri": ("incendie", "bris_machine", "vol", "degats_eaux"),
}
CAT_PERILS = ("tempete_grele_neige", "inondation")

# --------------------------------------------------------------------------------------------
# Paramètres « vérité terrain »
# --------------------------------------------------------------------------------------------
MRP_SECTEURS = {
    # secteur: (proba, surface médiane m², capital €/m², multiplicateurs par péril)
    "commerce_alimentaire": (0.12, 150, 450, {"vol": 1.3, "degats_eaux": 1.2}),
    "restaurant": (0.14, 120, 550, {"incendie": 2.6, "degats_eaux": 1.3}),
    "boulangerie": (0.07, 100, 600, {"incendie": 2.0}),
    "coiffure_esthetique": (0.10, 60, 400, {"degats_eaux": 1.4, "incendie": 0.8}),
    "garage_auto": (0.07, 300, 300, {"incendie": 1.6, "rc": 1.5}),
    "artisan_btp": (0.14, 200, 250, {"rc": 2.0, "vol": 1.4}),
    "bureau_services": (0.18, 110, 350, {"incendie": 0.6, "vol": 0.8, "rc": 0.8}),
    "pharmacie": (0.04, 130, 900, {"vol": 2.2}),
    "hotel": (0.04, 600, 300, {"degats_eaux": 1.8, "rc": 1.3}),
    "commerce_non_alimentaire": (0.10, 140, 500, {"vol": 1.5, "bris_glace": 1.5}),
}
MRP_BASE_FREQ = {"incendie": 0.016, "degats_eaux": 0.060, "vol": 0.040, "bris_glace": 0.030, "rc": 0.020}
# péril: (échelle €, élasticité au capital, sigma lognormal)
MRP_SEVERITY = {
    "incendie": (9_000, 0.70, 1.35),
    "degats_eaux": (2_600, 0.30, 0.95),
    "vol": (3_600, 0.40, 1.00),
    "bris_glace": (950, 0.10, 0.60),
    "rc": (4_200, 0.20, 1.25),
}
AGRI_ORIENTATIONS = {
    # orientation: (proba, SAU médiane ha, multiplicateurs par péril)
    "grandes_cultures": (0.30, 150, {"bris_machine": 1.3}),
    "elevage_bovin": (0.22, 90, {"incendie": 1.5}),
    "viticulture": (0.14, 25, {"vol": 1.6}),
    "maraichage": (0.08, 10, {"degats_eaux": 1.5}),
    "polyculture_elevage": (0.18, 110, {"incendie": 1.2}),
    "arboriculture": (0.08, 20, {"vol": 1.2}),
}
AGRI_BASE_FREQ = {"incendie": 0.022, "bris_machine": 0.055, "vol": 0.025, "degats_eaux": 0.018}
AGRI_SEVERITY = {
    "incendie": (26_000, 0.70, 1.40),
    "bris_machine": (4_200, 0.50, 1.00),
    "vol": (3_200, 0.20, 1.00),
    "degats_eaux": (2_200, 0.20, 0.90),
}
CONSTRUCTION_VULN = {"dure": 1.0, "mixte": 1.6, "legere": 2.8}
INFLATION = 0.03


@dataclass
class SimulatedWorld:
    communes: pd.DataFrame
    policies: pd.DataFrame
    claims: pd.DataFrame
    events: pd.DataFrame
    accounting: pd.DataFrame

    def tables(self) -> dict[str, pd.DataFrame]:
        return {
            "communes": self.communes,
            "policies": self.policies,
            "claims": self.claims,
            "events": self.events,
            "accounting": self.accounting,
        }


# --------------------------------------------------------------------------------------------
# Génération des caractéristiques des risques
# --------------------------------------------------------------------------------------------
def _pick_communes(n: int, communes: pd.DataFrame, product: str, rng: np.random.Generator) -> np.ndarray:
    w_idx = 3 if product == "mrp" else 4
    region_w = communes["region"].map({r: REGIONS[r][w_idx] for r in REGIONS}).to_numpy()
    counts = communes["region"].map(communes["region"].value_counts()).to_numpy()
    dens = communes["densite"].to_numpy()
    w = region_w / counts * (np.log1p(dens) if product == "mrp" else 1 / np.log1p(dens + 5))
    return rng.choice(len(communes), size=n, p=w / w.sum())


def sample_mrp(n: int, communes: pd.DataFrame, rng: np.random.Generator, drift: bool = False) -> pd.DataFrame:
    secteurs = list(MRP_SECTEURS)
    p = np.array([MRP_SECTEURS[s][0] for s in secteurs])
    canal_p = [0.65, 0.25, 0.10]
    if drift:  # poussée commerciale courtage + restauration
        p[secteurs.index("restaurant")] *= 2.0
        canal_p = [0.45, 0.45, 0.10]
    secteur = rng.choice(secteurs, size=n, p=p / p.sum())
    surf_med = np.array([MRP_SECTEURS[s][1] for s in secteur])
    cap_m2 = np.array([MRP_SECTEURS[s][2] for s in secteur])
    surface = np.clip(surf_med * np.exp(rng.normal(0, 0.55, n)), 15, 5000).round()
    ca = np.clip(surface * cap_m2 * 3.5 / 1000 * np.exp(rng.normal(0, 0.5, n)), 20, 50_000).round(1)
    capital = np.clip(surface * cap_m2 * np.exp(rng.normal(0, 0.35, n)), 5_000, 3_000_000).round(-2)
    restau = np.isin(secteur, ["restaurant", "boulangerie", "hotel"])
    prot_p = np.where(restau[:, None], [0.25, 0.50, 0.25], [0.50, 0.38, 0.12])
    protection = (rng.random(n)[:, None] > prot_p.cumsum(axis=1)).sum(axis=1)
    alarme = rng.random(n) < np.where(secteur == "pharmacie", 0.85, 0.45)
    idx = _pick_communes(n, communes, "mrp", rng)
    c = communes.iloc[idx]
    return pd.DataFrame(
        {
            "product": "mrp",
            "commune_idx": idx,
            "secteur": secteur,
            "surface_m2": surface,
            "chiffre_affaires_k": ca,
            "nb_salaries": np.clip(rng.poisson(ca / 120) + 1, 1, 250),
            "capital_assure": capital,
            "type_construction": rng.choice(["dure", "mixte", "legere"], size=n, p=[0.75, 0.18, 0.07]),
            "protection_incendie": protection,
            "alarme_vol": alarme.astype(int),
            "age_batiment": np.clip(rng.gamma(2.2, 18, n), 1, 150).round(),
            "statut_occupant": rng.choice(["proprietaire", "locataire"], size=n, p=[0.3, 0.7]),
            "franchise": rng.choice([150, 300, 500, 1000], size=n, p=[0.30, 0.40, 0.20, 0.10]),
            "canal": rng.choice(["agent", "courtier", "direct"], size=n, p=canal_p),
            "zone_inondable": (rng.random(n) < c["part_zone_inondable"].to_numpy()).astype(int),
            "lat": (c["lat"].to_numpy() + rng.normal(0, 0.02, n)).round(5),
            "lon": (c["lon"].to_numpy() + rng.normal(0, 0.02, n)).round(5),
        }
    )


def sample_agri(
    n: int, communes: pd.DataFrame, rng: np.random.Generator, drift: bool = False
) -> pd.DataFrame:
    orients = list(AGRI_ORIENTATIONS)
    p = np.array([AGRI_ORIENTATIONS[o][0] for o in orients])
    orientation = rng.choice(orients, size=n, p=p / p.sum())
    sau = np.clip(
        np.array([AGRI_ORIENTATIONS[o][1] for o in orientation]) * np.exp(rng.normal(0, 0.6, n)), 1, 2000
    )
    nb_bat = 1 + rng.poisson(1.5 + sau / 120)
    val_bat = np.clip(nb_bat * 110_000 * np.exp(rng.normal(0, 0.45, n)), 20_000, 6_000_000).round(-3)
    val_mat = np.clip(25_000 + sau * 1_100 * np.exp(rng.normal(0, 0.5, n)), 10_000, 3_000_000).round(-3)
    elevage = np.isin(orientation, ["elevage_bovin", "polyculture_elevage"])
    idx = _pick_communes(n, communes, "agri", rng)
    c = communes.iloc[idx]
    canal_p = [0.70, 0.25, 0.05] if drift else [0.80, 0.15, 0.05]
    return pd.DataFrame(
        {
            "product": "agri",
            "commune_idx": idx,
            "orientation": orientation,
            "sau_ha": sau.round(1),
            "nb_batiments": nb_bat,
            "valeur_batiments": val_bat,
            "valeur_materiel": val_mat,
            "capital_assure": val_bat + val_mat,
            "age_materiel": np.clip(rng.gamma(3, 3.2, n), 0.5, 30).round(1),
            "stockage_fourrage": (rng.random(n) < np.where(elevage, 0.85, 0.20)).astype(int),
            "photovoltaique": (rng.random(n) < 0.22).astype(int),
            "type_construction": rng.choice(["dure", "mixte", "legere"], size=n, p=[0.45, 0.35, 0.20]),
            "franchise": rng.choice([300, 500, 1000, 2000], size=n, p=[0.25, 0.40, 0.25, 0.10]),
            "canal": rng.choice(["agent", "courtier", "direct"], size=n, p=canal_p),
            "zone_inondable": (rng.random(n) < c["part_zone_inondable"].to_numpy()).astype(int),
            "lat": (c["lat"].to_numpy() + rng.normal(0, 0.03, n)).round(5),
            "lon": (c["lon"].to_numpy() + rng.normal(0, 0.03, n)).round(5),
        }
    )


# --------------------------------------------------------------------------------------------
# Vérité terrain : fréquences et coûts attritionnels
# --------------------------------------------------------------------------------------------
def true_peril_frequency(df: pd.DataFrame, communes: pd.DataFrame, product: str, peril: str) -> np.ndarray:
    """Fréquence annuelle *brute* (avant franchise) du péril, pour chaque ligne de ``df``."""
    field = communes["champ_spatial_cache"].to_numpy()[df["commune_idx"].to_numpy()]
    dens = communes["densite"].to_numpy()[df["commune_idx"].to_numpy()]
    canal = df["canal"].map({"agent": 1.0, "courtier": 1.12, "direct": 0.95}).to_numpy()
    if product == "mrp":
        f = np.full(len(df), MRP_BASE_FREQ[peril])
        f *= df["secteur"].map(lambda s: MRP_SECTEURS[s][3].get(peril, 1.0)).to_numpy()
        f *= (df["surface_m2"].to_numpy() / 150) ** 0.30
        f *= canal
        if peril == "incendie":
            f *= df["type_construction"].map({"dure": 1.0, "mixte": 1.3, "legere": 1.8}).to_numpy()
            f *= np.array([1.0, 0.78, 0.55])[df["protection_incendie"].to_numpy().astype(int)]
        if peril == "vol":
            f *= np.where(df["alarme_vol"].to_numpy() == 1, 0.6, 1.0)
            f *= np.exp(0.55 * field) * np.where(dens > 1000, 1.4, 1.0)
        if peril == "degats_eaux":
            age = df["age_batiment"].to_numpy()
            f *= 0.8 + 0.9 / (1 + np.exp(-(age - 45) / 9))  # effet non linéaire (vétusté des réseaux)
            f *= np.exp(0.25 * field) * np.where(df["zone_inondable"].to_numpy() == 1, 1.1, 1.0)
        if peril == "bris_glace":
            f *= np.where(dens > 1000, 1.3, 1.0)
        if "annee" in df and "drift_unobserved" in df:  # risque non observé du segment en dérive
            f *= np.where(df["drift_unobserved"].to_numpy() == 1, 1.35, 1.0)
    else:
        f = np.full(len(df), AGRI_BASE_FREQ[peril])
        f *= df["orientation"].map(lambda o: AGRI_ORIENTATIONS[o][2].get(peril, 1.0)).to_numpy()
        f *= (df["sau_ha"].to_numpy() / 80) ** 0.15
        f *= canal
        if peril == "incendie":
            f *= np.where(df["stockage_fourrage"].to_numpy() == 1, 1.8, 1.0)
            f *= np.where(df["photovoltaique"].to_numpy() == 1, 1.35, 1.0)
            f *= df["type_construction"].map({"dure": 1.0, "mixte": 1.25, "legere": 1.6}).to_numpy()
        if peril == "bris_machine":
            f *= np.exp(0.045 * (df["age_materiel"].to_numpy() - 8))
            f *= (df["valeur_materiel"].to_numpy() / 150_000) ** 0.30
        if peril == "vol":
            f *= np.exp(0.4 * field)
    return f


def _severity_params(df: pd.DataFrame, product: str, peril: str) -> tuple[np.ndarray, np.ndarray]:
    table = MRP_SEVERITY if product == "mrp" else AGRI_SEVERITY
    scale, beta, sigma = table[peril]
    if product == "mrp":
        base = df["capital_assure"].to_numpy() / 50_000
        mult = np.ones(len(df))
        if peril == "incendie":
            mult *= np.array([1.0, 0.85, 0.7])[df["protection_incendie"].to_numpy().astype(int)]
            mult *= df["type_construction"].map({"dure": 1.0, "mixte": 1.2, "legere": 1.5}).to_numpy()
    else:
        ref = "valeur_materiel" if peril == "bris_machine" else "valeur_batiments"
        base = df[ref].to_numpy() / (150_000 if peril == "bris_machine" else 300_000)
        mult = np.ones(len(df))
    mu = np.log(scale * base**beta * mult) - sigma**2 / 2  # E[X] = scale * ...
    return mu, np.full(len(df), sigma)


def expected_net_cost(
    df: pd.DataFrame, communes: pd.DataFrame, product: str, year_index: int = 0
) -> np.ndarray:
    """Charge attritionnelle annuelle espérée nette de franchise (formule fermée lognormale)."""
    d = df["franchise"].to_numpy().astype(float)
    infl = (1 + INFLATION) ** year_index
    total = np.zeros(len(df))
    for peril in ATTRITIONAL_PERILS[product]:
        freq = true_peril_frequency(df, communes, product, peril)
        mu, s = _severity_params(df, product, peril)
        mu = mu + np.log(infl)
        stop_loss = np.exp(mu + s**2 / 2) * norm.cdf((mu + s**2 - np.log(d)) / s) - d * norm.cdf(
            (mu - np.log(d)) / s
        )
        total += freq * stop_loss
    return total


# --------------------------------------------------------------------------------------------
# Événements climatiques
# --------------------------------------------------------------------------------------------
def simulate_events(
    first_year: int, last_year: int, communes: pd.DataFrame, rng: np.random.Generator
) -> pd.DataFrame:
    """Catalogue d'événements avec empreinte (centre, rayon, intensité)."""
    rows = []
    flood_w = communes["part_zone_inondable"].to_numpy() ** 1.5
    hail_w = communes["indice_grele"].to_numpy() ** 2
    for year in range(first_year, last_year + 1):
        for _ in range(rng.poisson(1.5)):  # tempêtes : trajectoires atlantiques
            big = rng.random() < 0.04
            rows.append(
                {
                    "annee": year,
                    "peril": "tempete_grele_neige",
                    "type": "tempete",
                    "date": pd.Timestamp(
                        year, int(rng.choice([1, 2, 3, 10, 11, 12])), int(rng.integers(1, 28))
                    ),
                    "lat": rng.uniform(45.0, 50.5),
                    "lon": rng.uniform(-4.5, 4.0),
                    "rayon_km": rng.uniform(250, 420) if big else rng.uniform(90, 260),
                    "intensite": rng.uniform(165, 190) if big else 105 + rng.gamma(3, 9),
                }
            )
        for _ in range(rng.poisson(1.6)):  # grêle : orages convectifs localisés
            c = communes.iloc[rng.choice(len(communes), p=hail_w / hail_w.sum())]
            rows.append(
                {
                    "annee": year,
                    "peril": "tempete_grele_neige",
                    "type": "grele",
                    "date": pd.Timestamp(year, int(rng.integers(5, 9)), int(rng.integers(1, 28))),
                    "lat": c["lat"],
                    "lon": c["lon"],
                    "rayon_km": rng.uniform(15, 50),
                    "intensite": rng.uniform(0.5, 1.0) + rng.exponential(0.5),
                }
            )
        for _ in range(rng.poisson(1.3)):  # inondations : crues / ruissellement
            c = communes.iloc[rng.choice(len(communes), p=flood_w / flood_w.sum())]
            rows.append(
                {
                    "annee": year,
                    "peril": "inondation",
                    "type": "inondation",
                    "date": pd.Timestamp(
                        year, int(rng.choice([1, 2, 5, 6, 9, 10, 11, 12])), int(rng.integers(1, 28))
                    ),
                    "lat": c["lat"],
                    "lon": c["lon"],
                    "rayon_km": rng.uniform(25, 110),
                    "intensite": rng.uniform(0.8, 1.5) + rng.exponential(0.6),
                }
            )
    ev = pd.DataFrame(rows).sort_values("date").reset_index(drop=True)
    ev.insert(0, "event_id", [f"EV{y}_{i:03d}" for i, y in enumerate(ev["annee"])])
    return ev


def event_hazard(event: pd.Series, lat: np.ndarray, lon: np.ndarray) -> np.ndarray:
    """Intensité locale de l'aléa (rafale km/h, ou indice hauteur d'eau / grêle)."""
    d = haversine_km(lat, lon, event["lat"], event["lon"])
    return event["intensite"] * np.exp(-0.5 * (d / event["rayon_km"]) ** 2)


def event_damage(event: pd.Series, risks: pd.DataFrame, rng: np.random.Generator | None = None):
    """Probabilité de sinistre et coût moyen d'un événement sur une liste de risques.

    Retourne (proba, cout_moyen). Les fonctions de vulnérabilité sont la vérité terrain du simulateur ;
    le module climat les *ré-estime* à partir des sinistres observés.
    """
    h = event_hazard(event, risks["lat"].to_numpy(), risks["lon"].to_numpy())
    vuln = risks["type_construction"].map(CONSTRUCTION_VULN).to_numpy()
    agri = (risks["product"] == "agri").to_numpy()
    value = risks["capital_assure"].to_numpy() * np.where(agri, 1.5, 4.0)
    if event["type"] == "tempete":
        x = np.clip((h - 85) / 60, 0, None)
        p = 1 - np.exp(-0.9 * x**2.2 * vuln * np.where(agri, 1.6, 1.0))
        cost = 0.012 * value**0.85 * (1 + 3 * x) * vuln**0.5
    elif event["type"] == "grele":
        x = np.clip(h - 0.25, 0, None)
        p = 1 - np.exp(-0.35 * x * np.where(agri, 2.2, 1.0))
        cost = 0.008 * value**0.85 * (1 + x)
    else:
        zi = risks["zone_inondable"].to_numpy()
        p = np.clip(np.where(zi == 1, 0.55, 0.012) * np.clip(h - 0.2, 0, None), 0, 0.9)
        cost = 0.06 * value**0.85 * np.clip(h, 0.3, None) * np.where(agri, 0.7, 1.0)
    return p, cost


# --------------------------------------------------------------------------------------------
# Tarif en vigueur, prix marché, dynamique du portefeuille
# --------------------------------------------------------------------------------------------
def _dummies(values, categories) -> np.ndarray:
    cat = pd.Categorical(values, categories=categories)
    return np.eye(len(categories))[cat.codes]


def _legacy_design(df: pd.DataFrame, product: str) -> np.ndarray:
    """Variables du tarif en vigueur (structure ancienne et simplifiée, modalités figées)."""
    regions = list(REGIONS)
    if product == "mrp":
        surf = np.digitize(df["surface_m2"].to_numpy(), [80, 200, 500])
        cols = [
            _dummies(df["secteur"], list(MRP_SECTEURS)),
            np.eye(4)[surf],
            _dummies(df["franchise"], [150, 300, 500, 1000]),
            _dummies(df["region"], regions),
        ]
    else:
        cols = [
            _dummies(df["orientation"], list(AGRI_ORIENTATIONS)),
            _dummies(df["franchise"], [300, 500, 1000, 2000]),
            _dummies(df["region"], regions),
        ]
    lv = np.log(df["capital_assure"].to_numpy())
    return np.column_stack([np.ones(len(df)), lv, *cols])


def _cat_proxy(df: pd.DataFrame, communes: pd.DataFrame) -> np.ndarray:
    """Coût cat espéré approché (utilisé par le marché et pour calibrer le tarif en vigueur)."""
    c = communes.iloc[df["commune_idx"].to_numpy()]
    vuln = df["type_construction"].map(CONSTRUCTION_VULN).to_numpy()
    value = df["capital_assure"].to_numpy() ** 0.85
    wind = np.clip((c["rafale_q98_kmh"].to_numpy() - 95) / 40, 0.05, None)
    agri = (df["product"] == "agri").to_numpy()
    return (
        value
        * np.where(agri, 1.6, 3.4)
        * (
            0.0010 * wind * vuln * np.where(agri, 1.6, 1.0)
            + 0.0030 * df["zone_inondable"].to_numpy()
            + 0.0005 * c["indice_grele"].to_numpy() * np.where(agri, 2.2, 1.0)
        )
    )


class _Pricer:
    """Tarif en vigueur = projection log-linéaire du coût vrai sur des variables simplifiées."""

    def __init__(self, base: pd.DataFrame, communes: pd.DataFrame, product: str, target_lr: float = 0.66):
        self.product = product
        self.communes = communes
        x = _legacy_design(base, product)
        expected = expected_net_cost(base, communes, product) + self._legacy_cat(base)
        self.coef_, *_ = np.linalg.lstsq(x, np.log(expected), rcond=None)
        raw = np.exp(x @ self.coef_)
        self.scale_ = expected.sum() / raw.sum() / target_lr

    def _legacy_cat(self, df: pd.DataFrame) -> np.ndarray:
        # le tarif en vigueur charge le cat au niveau régional moyen (sans zone inondable)
        proxy = _cat_proxy(df, self.communes)
        reg_mean = pd.Series(proxy).groupby(df["region"].to_numpy()).transform("mean").to_numpy()
        return reg_mean

    def price(self, df: pd.DataFrame, year_index: int) -> np.ndarray:
        x = _legacy_design(df, self.product)
        return self.scale_ * np.exp(x @ self.coef_) * (1.025**year_index)


def simulate_world(config: Config) -> SimulatedWorld:
    """Simule l'ensemble des tables du monde fictif (déterministe pour une graine donnée)."""
    sc = config.simulation
    rng = np.random.default_rng(config.seed)
    communes = simulate_communes(sc.n_communes, rng)
    events = simulate_events(sc.history_start_year, sc.last_year, communes, rng)
    years = list(range(sc.first_year, sc.last_year + 1))

    samplers = {"mrp": sample_mrp, "agri": sample_agri}
    n0 = {"mrp": sc.n_policies_mrp, "agri": sc.n_policies_agri}
    all_rows: list[pd.DataFrame] = []
    next_id = {"mrp": 0, "agri": 0}

    def _new(product: str, n: int, drift: bool) -> pd.DataFrame:
        df = samplers[product](n, communes, rng, drift=drift)
        df["region"] = communes["region"].to_numpy()[df["commune_idx"].to_numpy()]
        df["policy_id"] = [f"{product.upper()}{next_id[product] + i:07d}" for i in range(n)]
        next_id[product] += n
        df["date_souscription"] = pd.NaT
        df["drift_unobserved"] = 0
        return df

    for product in PRODUCTS:
        book = _new(product, n0[product], drift=False)
        book["anciennete"] = rng.integers(1, 15, len(book))
        pricer = _Pricer(book, communes, product)
        market_noise = {}
        for yi, year in enumerate(years):
            drift = year >= sc.drift_start_year
            # --- affaires nouvelles : candidats sélectionnés par le prix (anti-sélection) ---
            if yi > 0:
                target_nb = int(sc.new_business_rate * n0[product])
                cand = _new(product, target_nb * 3, drift=drift)
                cand["anciennete"] = 0
                if product == "mrp" and drift:
                    seg = (cand["canal"] == "courtier") & (cand["secteur"] == "restaurant")
                    cand.loc[seg, "drift_unobserved"] = 1
                our = pricer.price(cand, yi) * np.where((cand["canal"] == "courtier") & drift, 0.92, 1.0)
                mkt = _market_price(cand, communes, product, yi, rng)
                p_accept = 1 / (1 + np.exp(4.0 * sc.price_elasticity * np.log(our / mkt) + 0.4))
                keep = rng.random(len(cand)) < p_accept
                cand = cand[keep].head(target_nb)
                cand["date_souscription"] = pd.to_datetime(
                    [
                        pd.Timestamp(year, 1, 1) + pd.Timedelta(days=int(d))
                        for d in rng.integers(0, 365, len(cand))
                    ]
                )
                book = pd.concat([book, cand], ignore_index=True)

            book = book.copy()
            book["annee"] = year
            book["affaire_nouvelle"] = (book["anciennete"] == 0).astype(int)
            new_mask = book["date_souscription"].dt.year == year
            exposure = np.ones(len(book))
            exposure[new_mask.to_numpy()] = (
                1 - book.loc[new_mask, "date_souscription"].dt.day_of_year.to_numpy() / 366
            ).clip(0.02, 1)
            cancel = rng.random(len(book)) < 0.03
            exposure[cancel] *= rng.uniform(0.05, 0.95, cancel.sum())
            book["exposition"] = exposure.round(4)
            book["prime_annuelle"] = (pricer.price(book, yi) * rng.lognormal(0, 0.06, len(book))).round(2)
            book.loc[(book["canal"] == "courtier") & drift, "prime_annuelle"] *= 0.92
            pid = book["policy_id"].to_numpy()
            noise = np.array([market_noise.setdefault(p, rng.lognormal(0, 0.10)) for p in pid])
            book["prix_marche"] = (_market_price(book, communes, product, yi, None) * noise).round(2)
            book["prime_acquise"] = (book["prime_annuelle"] * book["exposition"]).round(2)
            all_rows.append(book.copy())

            # --- résiliations à l'échéance (élastiques au prix relatif) ---
            ratio = book["prime_annuelle"] / book["prix_marche"]
            p_lapse = np.clip(sc.base_lapse_rate * np.exp(sc.price_elasticity * np.log(ratio)), 0.01, 0.8)
            lapse = (rng.random(len(book)) < p_lapse) | cancel
            book = book[~lapse].copy()
            book["anciennete"] += 1

    policies = pd.concat(all_rows, ignore_index=True)
    policies["date_souscription"] = policies["date_souscription"].fillna(
        pd.Timestamp(sc.first_year - 1, 1, 1)
    )
    policies["resilie_fin_annee"] = _lapse_flag(policies)
    claims = _simulate_claims(policies, communes, events, years, rng)
    accounting = _accounting(policies, claims, rng)
    policies = policies.drop(columns=["drift_unobserved"])
    return SimulatedWorld(communes, policies, claims, events, accounting)


def _market_price(df, communes, product, yi, rng) -> np.ndarray:
    expected = expected_net_cost(df, communes, product, yi) + _cat_proxy(df, communes) * (1 + INFLATION) ** yi
    price = expected / 0.66
    if rng is not None:
        price = price * rng.lognormal(0, 0.10, len(df))
    return price


def _lapse_flag(policies: pd.DataFrame) -> np.ndarray:
    nxt = policies[["policy_id", "annee"]].assign(annee=policies["annee"] - 1, present=1)
    merged = policies[["policy_id", "annee"]].merge(nxt, on=["policy_id", "annee"], how="left")
    last_year = policies["annee"].max()
    flag = merged["present"].isna().to_numpy() & (policies["annee"].to_numpy() < last_year)
    return flag.astype(int)


def _simulate_claims(policies, communes, events, years, rng) -> pd.DataFrame:
    out = []
    for product in PRODUCTS:
        pol = policies[policies["product"] == product].reset_index(drop=True)
        yi = (pol["annee"] - years[0]).to_numpy()
        infl = (1 + INFLATION) ** yi
        expo = pol["exposition"].to_numpy()
        d = pol["franchise"].to_numpy()
        for peril in ATTRITIONAL_PERILS[product]:
            freq = true_peril_frequency(pol, communes, product, peril)
            n = rng.poisson(freq * expo)
            idx = np.repeat(np.arange(len(pol)), n)
            if len(idx) == 0:
                continue
            mu, s = _severity_params(pol.iloc[idx], product, peril)
            gross = np.exp(mu + s * rng.standard_normal(len(idx))) * infl[idx]
            net = gross - d[idx]
            ok = net > 0
            out.append(
                pd.DataFrame(
                    {
                        "policy_id": pol["policy_id"].to_numpy()[idx][ok],
                        "product": product,
                        "annee": pol["annee"].to_numpy()[idx][ok],
                        "peril": peril,
                        "event_id": None,
                        "charge": net[ok].round(2),
                    }
                )
            )
        # sinistres climatiques
        for _, ev in events[events["annee"].isin(years)].iterrows():
            active = pol[pol["annee"] == ev["annee"]]
            p, cost = event_damage(ev, active)
            hit = rng.random(len(active)) < p * active["exposition"].to_numpy()
            if not hit.any():
                continue
            amount = (
                cost[hit] * rng.lognormal(-0.32, 0.8, hit.sum()) * (1 + INFLATION) ** (ev["annee"] - years[0])
            )
            amount = amount - active["franchise"].to_numpy()[hit]
            ok = amount > 0
            out.append(
                pd.DataFrame(
                    {
                        "policy_id": active["policy_id"].to_numpy()[hit][ok],
                        "product": product,
                        "annee": ev["annee"],
                        "peril": ev["peril"],
                        "event_id": ev["event_id"],
                        "charge": amount[ok].round(2),
                    }
                )
            )
    claims = pd.concat(out, ignore_index=True)
    ev_date = events.set_index("event_id")["date"]
    rand_date = pd.to_datetime(claims["annee"].astype(str) + "-01-01") + pd.to_timedelta(
        rng.integers(0, 365, len(claims)), unit="D"
    )
    claims["date_survenance"] = claims["event_id"].map(ev_date).fillna(rand_date)
    claims["date_declaration"] = claims["date_survenance"] + pd.to_timedelta(
        rng.exponential(25, len(claims)).astype(int), unit="D"
    )
    claims["is_cat"] = claims["event_id"].notna().astype(int)
    claims = claims.sort_values("date_survenance").reset_index(drop=True)
    claims.insert(0, "claim_id", [f"SIN{i:08d}" for i in range(len(claims))])
    return claims


def _accounting(policies: pd.DataFrame, claims: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    """Vision comptable agrégée, avec écarts volontaires (lot manquant, annulations tardives, arrondis)."""
    prem = policies.groupby(["product", "annee"], as_index=False)["prime_acquise"].sum()
    clm = claims.groupby(["product", "annee"], as_index=False).agg(
        charge_sinistres=("charge", "sum"), nb_sinistres=("claim_id", "count")
    )
    acc = prem.merge(clm, on=["product", "annee"], how="left").rename(
        columns={"prime_acquise": "primes_acquises"}
    )
    acc["primes_acquises"] *= 1 + rng.normal(0, 0.0005, len(acc))  # arrondis / taxes
    last = acc["annee"].max()
    m1 = (acc["product"] == "mrp") & (acc["annee"] == last - 1)
    acc.loc[m1, "charge_sinistres"] *= (
        1.018  # lot de sinistres comptabilisé non remonté dans la base technique
    )
    acc.loc[m1, "nb_sinistres"] = (acc.loc[m1, "nb_sinistres"] * 1.015).round()
    m2 = (acc["product"] == "agri") & (acc["annee"] == last - 3)
    acc.loc[m2, "primes_acquises"] *= 0.988  # annulations tardives non répercutées
    return acc.round(2)
