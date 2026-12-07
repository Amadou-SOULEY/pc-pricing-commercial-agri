"""Analyse des risques climatiques par péril (tempête-grêle-neige, inondation).

Chaîne d'analyse, de l'historique observé au chargement cat du tarif :

1. **Sinistralité observée par péril** : fréquence, coût, S/P cat par exercice, principaux événements ;
2. **Calibrage des fonctions de vulnérabilité** sur les couples (risque, événement) observés :
   GLM binomial (probabilité de sinistre selon l'intensité locale de l'aléa, la construction, la zone
   inondable) et GLM Gamma (coût selon capital et intensité) ;
3. **As-if sur historique profond** : rejeu des événements du catalogue 1990-2025 sur le portefeuille
   actuel (coûts indexés) -> table de pertes par événement (ELT) et perte annuelle moyenne (AAL) ;
4. **Modèle stochastique** fréquence (Poisson) x sévérité (lognormale ajustée) -> courbe AEP / OEP,
   pertes à 10, 20, 50, 100, 200 ans ;
5. **Chargement cat** par commune, produit et zone inondable, intégré au tarif technique.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats

from iard_pricing.data.simulate import event_hazard

HAZARD_BINS = {
    "tempete": [70, 90, 105, 120, 140, np.inf],
    "grele": [0.2, 0.4, 0.7, 1.0, np.inf],
    "inondation": [0.15, 0.4, 0.8, 1.2, np.inf],
}


def observed_by_peril(policies: pd.DataFrame, claims: pd.DataFrame) -> pd.DataFrame:
    prem = policies.groupby(["product", "annee"])["prime_acquise"].sum()
    c = (
        claims[claims["is_cat"] == 1]
        .groupby(["product", "annee", "peril"])
        .agg(nb_sinistres=("claim_id", "count"), charge=("charge", "sum"))
        .reset_index()
    )
    c["prime_acquise"] = c.set_index(["product", "annee"]).index.map(prem)
    c["sp_cat"] = c["charge"] / c["prime_acquise"]
    return c


def top_events(claims: pd.DataFrame, events: pd.DataFrame, n: int = 10) -> pd.DataFrame:
    c = (
        claims[claims["is_cat"] == 1]
        .groupby("event_id")
        .agg(nb_sinistres=("claim_id", "count"), charge=("charge", "sum"))
    )
    return (
        events.set_index("event_id")
        .join(c, how="inner")
        .sort_values("charge", ascending=False)
        .head(n)
        .reset_index()
    )


def _exposure_pairs(
    policies: pd.DataFrame,
    claims: pd.DataFrame,
    events: pd.DataFrame,
    ev_type: str,
    last_year: int,
    inflation: float,
) -> pd.DataFrame:
    """Couples (risque, événement) exposés à un aléa significatif, avec indicateur et coût de sinistre."""
    rows = []
    hit = claims[claims["event_id"].notna()].set_index(["policy_id", "event_id"])["charge"]
    for _, ev in events[
        (events["type"] == ev_type) & events["annee"].isin(policies["annee"].unique())
    ].iterrows():
        act = policies[policies["annee"] == ev["annee"]]
        h = event_hazard(ev, act["lat"].to_numpy(), act["lon"].to_numpy())
        m = h >= HAZARD_BINS[ev_type][0]
        if not m.any():
            continue
        sub = act.loc[
            m, ["policy_id", "product", "type_construction", "zone_inondable", "capital_assure", "exposition"]
        ].copy()
        sub["hazard"] = h[m]
        sub["event_id"] = ev["event_id"]
        keys = pd.MultiIndex.from_arrays([sub["policy_id"], sub["event_id"]])
        sub["charge"] = hit.reindex(keys).to_numpy() * (1 + inflation) ** (last_year - ev["annee"])
        rows.append(sub)
    out = pd.concat(rows, ignore_index=True) if rows else pd.DataFrame()
    if not out.empty:
        out["sinistre"] = out["charge"].notna().astype(int)
    return out


def _design(df: pd.DataFrame, ev_type: str, columns: list[str] | None = None) -> pd.DataFrame:
    hb = pd.cut(df["hazard"], HAZARD_BINS[ev_type], labels=False, right=False).fillna(0).astype(int)
    X = pd.get_dummies(
        pd.Categorical(hb, categories=range(len(HAZARD_BINS[ev_type]) - 1)),
        prefix="alea",
        drop_first=True,
        dtype=float,
    )
    X["agri"] = (df["product"].to_numpy() == "agri").astype(float)
    X["mixte"] = (df["type_construction"].to_numpy() == "mixte").astype(float)
    X["legere"] = (df["type_construction"].to_numpy() == "legere").astype(float)
    if ev_type == "inondation":
        X["zone_inondable"] = df["zone_inondable"].astype(float).to_numpy()
    X["log_capital"] = np.log(df["capital_assure"].to_numpy())
    X.index = df.index
    X = sm.add_constant(X, has_constant="add")
    return X if columns is None else X.reindex(columns=columns, fill_value=0.0)


@dataclass
class VulnerabilityModel:
    """Fonctions de dommage calibrées sur l'historique observé, pour un type d'événement."""

    ev_type: str
    freq_: object = None
    cost_: object = None
    cols_: list[str] = field(default_factory=list)

    def fit(self, pairs: pd.DataFrame) -> VulnerabilityModel:
        X = _design(pairs, self.ev_type)
        X = X.loc[:, (X != 0).any()]  # modalités d'aléa absentes de l'historique observé
        self.cols_ = list(X.columns)
        Xf = X.drop(columns=["log_capital"])
        self.freq_ = sm.GLM(
            pairs["sinistre"], Xf, family=sm.families.Binomial(), var_weights=pairs["exposition"]
        ).fit()
        hit = pairs["sinistre"] == 1
        self.cost_ = sm.GLM(
            pairs.loc[hit, "charge"], X.loc[hit], family=sm.families.Gamma(sm.families.links.Log())
        ).fit()
        return self

    def expected_loss(self, risks: pd.DataFrame) -> np.ndarray:
        X = _design(risks, self.ev_type, self.cols_)
        p = self.freq_.predict(X.drop(columns=["log_capital"]))
        return np.asarray(p * self.cost_.predict(X))


@dataclass
class ClimateAnalysis:
    inflation: float = 0.035
    n_sim_years: int = 20_000
    return_periods: list[int] = field(default_factory=lambda: [10, 20, 50, 100, 200])
    seed: int = 0

    def fit(self, policies: pd.DataFrame, claims: pd.DataFrame, events: pd.DataFrame) -> ClimateAnalysis:
        self.last_year_ = int(policies["annee"].max())
        self.models_ = {}
        for ev_type in ("tempete", "grele", "inondation"):
            pairs = _exposure_pairs(policies, claims, events, ev_type, self.last_year_, self.inflation)
            if not pairs.empty and pairs["sinistre"].sum() >= 30:
                self.models_[ev_type] = VulnerabilityModel(ev_type).fit(pairs)
        self.portfolio_ = policies[policies["annee"] == self.last_year_].reset_index(drop=True)
        self.elt_, self.aal_ = self._as_if(events)
        self.catalog_years_ = int(events["annee"].max() - events["annee"].min() + 1)
        return self

    def _as_if(self, events: pd.DataFrame) -> tuple[pd.DataFrame, np.ndarray]:
        """Rejoue chaque événement historique sur le portefeuille actuel."""
        pf = self.portfolio_
        aal = np.zeros(len(pf))
        rows = []
        for _, ev in events.iterrows():
            model = self.models_.get(ev["type"])
            if model is None:
                continue
            h = event_hazard(ev, pf["lat"].to_numpy(), pf["lon"].to_numpy())
            m = h >= HAZARD_BINS[ev["type"]][0]
            loss = np.zeros(len(pf))
            if m.any():
                risks = pf.loc[m].assign(hazard=h[m])
                loss[m] = model.expected_loss(risks)
            aal += loss
            rows.append(
                {
                    "event_id": ev["event_id"],
                    "annee": ev["annee"],
                    "type": ev["type"],
                    "peril": ev["peril"],
                    "perte_as_if": loss.sum(),
                    "perte_mrp": loss[(pf["product"] == "mrp").to_numpy()].sum(),
                    "perte_agri": loss[(pf["product"] == "agri").to_numpy()].sum(),
                    "nb_risques_touches": int(m.sum()),
                }
            )
        n_years = events["annee"].max() - events["annee"].min() + 1
        return pd.DataFrame(rows), aal / n_years

    def simulate_annual_losses(self, product: str | None = None) -> pd.DataFrame:
        """Simulation fréquence x sévérité : renvoie les pertes annuelles agrégées et maximales."""
        rng = np.random.default_rng(self.seed)
        col = "perte_as_if" if product is None else f"perte_{product}"
        total = np.zeros(self.n_sim_years)
        occ = np.zeros(self.n_sim_years)
        for _ev_type, g in self.elt_.groupby("type"):
            losses = g[col].to_numpy()
            losses = losses[losses > 0]
            if len(losses) < 3:
                continue
            lam = len(g) / self.catalog_years_
            shape, loc, scale = stats.lognorm.fit(losses, floc=0)
            n = rng.poisson(lam, self.n_sim_years)
            draws = stats.lognorm.rvs(shape, loc=0, scale=scale, size=n.sum(), random_state=rng)
            year_idx = np.repeat(np.arange(self.n_sim_years), n)
            total += np.bincount(year_idx, weights=draws, minlength=self.n_sim_years)
            mx = np.zeros(self.n_sim_years)
            np.maximum.at(mx, year_idx, draws)
            occ = np.maximum(occ, mx)
        return pd.DataFrame({"perte_annuelle": total, "perte_max_evenement": occ})

    def return_period_table(self, product: str | None = None) -> pd.DataFrame:
        sim = self.simulate_annual_losses(product)
        rows = [
            {
                "periode_retour": rp,
                "AEP": float(np.quantile(sim["perte_annuelle"], 1 - 1 / rp)),
                "OEP": float(np.quantile(sim["perte_max_evenement"], 1 - 1 / rp)),
            }
            for rp in self.return_periods
        ]
        out = pd.DataFrame(rows)
        out.attrs["perte_annuelle_moyenne"] = float(sim["perte_annuelle"].mean())
        return out

    def cat_rate_table(self) -> pd.DataFrame:
        """Taux de chargement cat (AAL / capital) par commune, produit et zone inondable, crédibilisé vers la région."""
        pf = self.portfolio_.assign(aal=self.aal_)
        keys = ["commune_idx", "region", "product", "zone_inondable"]
        g = pf.groupby(keys, as_index=False).agg(
            aal=("aal", "sum"), capital=("capital_assure", "sum"), n=("policy_id", "size")
        )
        reg = (
            pf.groupby(["region", "product", "zone_inondable"])
            .apply(lambda d: d["aal"].sum() / d["capital_assure"].sum(), include_groups=False)
            .rename("taux_region")
        )
        g = g.join(reg, on=["region", "product", "zone_inondable"])
        z = g["n"] / (g["n"] + 10)
        g["taux_cat"] = z * g["aal"] / g["capital"] + (1 - z) * g["taux_region"]
        self.region_rates_ = reg
        return g

    def cat_load(self, risks: pd.DataFrame, rate_table: pd.DataFrame) -> np.ndarray:
        """Chargement cat (€) d'une liste de risques ; repli sur le taux régional si commune absente."""
        key = ["commune_idx", "product", "zone_inondable"]
        r = risks[key + ["region", "capital_assure"]].copy()
        r["zone_inondable"] = r["zone_inondable"].astype(int)
        t = rate_table.assign(zone_inondable=rate_table["zone_inondable"].astype(int))[key + ["taux_cat"]]
        m = r.merge(t, on=key, how="left")
        fallback = m.set_index(["region", "product", "zone_inondable"]).index.map(self.region_rates_)
        rate = (
            m["taux_cat"]
            .fillna(pd.Series(np.asarray(fallback, dtype=float)))
            .fillna(self.region_rates_.mean())
        )
        return (rate * m["capital_assure"]).to_numpy()
