"""GLM de tarification (statsmodels) : fréquence Poisson et coût moyen Gamma, lien log.

Pratiques actuarielles intégrées :

* modalité de référence = modalité la plus exposée (relativités lisibles, intervalles serrés) ;
* fréquence avec ``offset = log(exposition)`` ; coût moyen au niveau sinistre (charge écrêtée) ;
* table de relativités avec intervalles de confiance à 95 % et poids d'exposition ;
* tests de significativité par variable (rapport de vraisemblance, « Type III »).
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd
import statsmodels.api as sm
import statsmodels.formula.api as smf
from scipy import stats

FAMILIES = {"poisson": sm.families.Poisson, "gamma": lambda: sm.families.Gamma(sm.families.links.Log())}


def reference_levels(df: pd.DataFrame, features: list[str], weight: str | None) -> dict[str, str]:
    w = df[weight] if weight else pd.Series(1.0, index=df.index)
    return {f: str(w.groupby(df[f].astype(str)).sum().idxmax()) for f in features}


@dataclass
class TariffGLM:
    """GLM multiplicatif ; ``kind='frequency'`` (Poisson + offset) ou ``'severity'`` (Gamma)."""

    features: list[str]
    kind: str = "frequency"
    target: str = "nb_sinistres"
    exposure: str = "exposition"
    severity_target: str = "charge_ecretee"
    refs_: dict[str, str] = field(default_factory=dict)
    result_: object = None

    @property
    def family(self) -> str:
        return "poisson" if self.kind == "frequency" else "gamma"

    def _formula(self, features: list[str]) -> str:
        y = self.target if self.kind == "frequency" else self.severity_target
        terms = [f"C({f}, Treatment(reference='{self.refs_[f]}'))" for f in features]
        return f"{y} ~ " + (" + ".join(terms) if terms else "1")

    def _prep(self, df: pd.DataFrame) -> pd.DataFrame:
        out = df.copy()
        for f in self.features:
            out[f] = out[f].astype(str)
        return out

    def _aggregate(self, df: pd.DataFrame) -> pd.DataFrame:
        """Agrégation exacte par cellule tarifaire (statistiques suffisantes).

        Poisson : somme des sinistres et des expositions (offset = log exposition de la cellule).
        Gamma : coût moyen de la cellule avec poids = nombre de sinistres (mêmes estimateurs).
        Indispensable sur de grandes bases : 680 000 lignes -> quelques dizaines de milliers de cellules,
        mémoire divisée par plus de 10.
        """
        g = df.groupby(self.features, observed=True, sort=False)
        if self.kind == "frequency":
            return g.agg(
                **{self.target: (self.target, "sum"), self.exposure: (self.exposure, "sum")}
            ).reset_index()
        out = g.agg(
            **{self.severity_target: (self.severity_target, "mean"), "_n": (self.severity_target, "size")}
        )
        return out.reset_index()

    def _fit(self, df: pd.DataFrame, features: list[str]):
        kwargs = {}
        if self.kind == "frequency":
            kwargs["offset"] = np.log(df[self.exposure].clip(lower=1e-6))
        elif "_n" in df:
            kwargs["var_weights"] = df["_n"]
        return smf.glm(self._formula(features), data=df, family=FAMILIES[self.family](), **kwargs).fit()

    def fit(self, df: pd.DataFrame) -> TariffGLM:
        df = self._prep(df)
        self.refs_ = reference_levels(df, self.features, self.exposure if self.kind == "frequency" else None)
        self._levels = {f: set(df[f].unique()) for f in self.features}
        w = df[self.exposure] if self.kind == "frequency" else pd.Series(1.0, index=df.index)
        self._shares = {f: (w.groupby(df[f]).sum() / w.sum()).to_dict() for f in self.features}
        agg = self._aggregate(df)
        self.result_ = self._fit(agg, self.features)
        self._train = agg
        return self

    def predict(self, df: pd.DataFrame) -> np.ndarray:
        """Fréquence annuelle (exposition = 1) ou coût moyen par sinistre."""
        df = self._prep(df)
        for f in self.features:  # modalité inconnue -> référence
            df.loc[~df[f].isin(self._levels[f]), f] = self.refs_[f]
        if self.kind == "frequency":
            return np.asarray(self.result_.predict(df, offset=np.zeros(len(df))))
        return np.asarray(self.result_.predict(df))

    def relativities(self) -> pd.DataFrame:
        """Table des coefficients multiplicatifs par variable et modalité (référence = 1)."""
        res = self.result_
        ci = res.conf_int()
        rows = []
        for f in self.features:
            share = self._shares[f]
            for level in sorted(self._levels[f], key=_natural_key):
                name = f"C({f}, Treatment(reference='{self.refs_[f]}'))[T.{level}]"
                coef = res.params.get(name, 0.0)
                lo, hi = ci.loc[name] if name in ci.index else (0.0, 0.0)
                rows.append(
                    {
                        "variable": f,
                        "modalite": level,
                        "relativite": np.exp(coef),
                        "ic_bas": np.exp(lo),
                        "ic_haut": np.exp(hi),
                        "p_value": res.pvalues.get(name, np.nan),
                        "poids": float(share.get(level, 0.0)),
                        "reference": level == self.refs_[f],
                    }
                )
        out = pd.DataFrame(rows)
        base = np.exp(res.params["Intercept"])
        out.attrs["base"] = float(base)
        return out

    def type3_tests(self) -> pd.DataFrame:
        """Test du rapport de vraisemblance pour le retrait de chaque variable."""
        full = self.result_
        rows = []
        for f in self.features:
            reduced = self._fit(self._train, [g for g in self.features if g != f])
            lr = reduced.deviance / max(full.scale, 1e-12) - full.deviance / max(full.scale, 1e-12)
            ddf = reduced.df_resid - full.df_resid
            rows.append({"variable": f, "delta_deviance": lr, "ddl": ddf, "p_value": stats.chi2.sf(lr, ddf)})
        return pd.DataFrame(rows).sort_values("delta_deviance", ascending=False)

    def summary_metrics(self) -> dict:
        r = self.result_
        return {"aic": float(r.aic), "deviance": float(r.deviance), "n_params": int(len(r.params))}


def _natural_key(level: str):
    head = level.split("-")[0].replace("k", "")
    try:
        return (0, float(head) * (1000 if "k" in level.split("-")[0] else 1), level)
    except ValueError:
        return (1, 0.0, level)
