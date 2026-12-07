"""GLM pénalisé « à la Akur8 » : lasso fusionné pour des tarifs parcimonieux et lisses.

Principe (cf. travaux sur les GLM pénalisés pour la tarification, et l'approche popularisée par Akur8) :

* variables **ordonnées** (tranches de surface, d'âge, de capital, franchises…) encodées en
  « thermomètre » : le coefficient de la colonne k est l'écart entre les modalités k-1 et k.
  Une pénalité L1 sur ces écarts (*fused lasso*) **fusionne automatiquement les modalités voisines**
  et lisse la courbe de relativités ;
* variables **nominales** (secteur, canal…) en one-hot avec pénalité L1 : les modalités peu
  crédibles sont ramenées vers le niveau moyen (effet de crédibilité) ;
* un seul hyperparamètre ``lambda`` piloté par validation croisée : on trace le compromis
  parcimonie / performance (nombre de coefficients vs déviance), comme dans les outils du marché.

L'optimisation utilise FISTA (gradient proximal accéléré, pas par recherche linéaire), implémenté en
numpy pour rester transparent et sans dépendance lourde.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from iard_pricing.models.glm import _natural_key


def _ordered_levels(series: pd.Series) -> list[str]:
    return sorted(series.astype(str).unique(), key=_natural_key)


def is_ordinal(name: str) -> bool:
    return name.endswith("_bin") or name in {"franchise", "protection_incendie"}


@dataclass
class Encoder:
    features: list[str]
    levels_: dict[str, list[str]] = field(default_factory=dict)
    columns_: list[tuple[str, str]] = field(default_factory=list)

    def fit(self, df: pd.DataFrame) -> Encoder:
        self.columns_ = []
        for f in self.features:
            lv = _ordered_levels(df[f])
            self.levels_[f] = lv
            # ordinal : colonnes "niveau >= k" pour k >= 1 ; nominal : une colonne par modalité
            cols = lv[1:] if is_ordinal(f) else lv
            self.columns_ += [(f, level) for level in cols]
        return self

    def transform(self, df: pd.DataFrame) -> np.ndarray:
        blocks = []
        for f in self.features:
            lv = self.levels_[f]
            pos = pd.Categorical(df[f].astype(str), categories=lv).codes
            if is_ordinal(f):
                pos = np.where(pos < 0, 0, pos)
                blocks.append((pos[:, None] >= np.arange(1, len(lv))[None, :]).astype(float))
            else:
                blocks.append((pos[:, None] == np.arange(len(lv))[None, :]).astype(float))
        return np.hstack(blocks) if blocks else np.zeros((len(df), 0))


def _loss_grad(beta0, beta, X, y, offset, w, family, n=None):
    eta = np.clip(beta0 + X @ beta + offset, -30, 30)
    mu = np.exp(eta)
    n = w.sum() if n is None else n
    if family == "poisson":
        loss = np.sum(w * (mu - y * eta)) / n
        r = w * (mu - y) / n
    else:  # gamma, lien log (à constante près, déviance / 2)
        loss = np.sum(w * (y / mu + eta)) / n
        r = w * (1 - y / mu) / n
    return loss, r.sum(), X.T @ r


def fista(
    X,
    y,
    offset,
    w,
    lam,
    family="poisson",
    max_iter=2000,
    tol=1e-7,
    beta_init=None,
    penalty_weights=None,
    n_obs=None,
):
    """Minimise perte(beta) + lam * sum_j pw_j |beta_j| (intercept non pénalisé).

    ``n_obs`` : nombre d'observations d'origine quand les données sont agrégées en cellules
    (la perte reste une moyenne par contrat, donc lambda garde la même échelle).

    FISTA avec recherche linéaire et redémarrage adaptatif du moment (O'Donoghue & Candès) ;
    arrêt sur la variation des paramètres, ce qui garantit des zéros exacts (modalités fusionnées).
    """
    p = X.shape[1]
    pw = np.ones(p) if penalty_weights is None else np.asarray(penalty_weights, float)
    if beta_init is None:
        beta = np.zeros(p)
        b0 = (
            np.log(np.sum(w * y) / np.sum(w * np.exp(offset)))
            if family == "poisson"
            else np.log(np.average(y, weights=w))
        )
    else:
        b0, beta = beta_init[0], beta_init[1].copy()
    z0, z, t, step = b0, beta.copy(), 1.0, 1.0
    prev_obj = np.inf
    for _ in range(max_iter):
        loss_z, g0, g = _loss_grad(z0, z, X, y, offset, w, family, n_obs)
        while True:  # recherche linéaire
            nb0 = z0 - step * g0
            nb = z - step * g
            nb = np.sign(nb) * np.maximum(np.abs(nb) - step * lam * pw, 0.0)
            loss_n, *_ = _loss_grad(nb0, nb, X, y, offset, w, family, n_obs)
            d0, d = nb0 - z0, nb - z
            if loss_n <= loss_z + g0 * d0 + g @ d + (d0**2 + d @ d) / (2 * step) + 1e-12:
                break
            step *= 0.5
        obj = loss_n + lam * (pw * np.abs(nb)).sum()
        if obj > prev_obj:  # redémarrage : on coupe le moment
            t = 1.0
        t_new = (1 + np.sqrt(1 + 4 * t * t)) / 2
        delta = max(abs(nb0 - b0), np.max(np.abs(nb - beta)) if p else 0.0)
        z0 = nb0 + (t - 1) / t_new * (nb0 - b0)
        z = nb + (t - 1) / t_new * (nb - beta)
        b0, beta, t, prev_obj = nb0, nb, t_new, obj
        if delta < tol:
            break
    return b0, beta


@dataclass
class PenalizedGLM:
    """GLM pénalisé (fréquence Poisson ou coût Gamma) avec choix de lambda par validation croisée."""

    features: list[str]
    kind: str = "frequency"
    lambdas: list[float] = field(default_factory=lambda: [0.0, 0.001, 0.005, 0.01])
    n_folds: int = 3
    adaptive: bool = True
    lam_: float | None = None
    cv_path_: pd.DataFrame | None = None
    seed: int = 0

    @property
    def family(self):
        return "poisson" if self.kind == "frequency" else "gamma"

    def _xyow(self, df):
        X = self.enc_.transform(df)
        if self.kind == "frequency":
            return (
                X,
                df["nb_sinistres"].to_numpy(float),
                np.log(df["exposition"].clip(lower=1e-6).to_numpy()),
                np.ones(len(df)),
            )
        y = df["charge_ecretee"].to_numpy(float) / self.y_scale_
        return X, y, np.zeros(len(df)), np.ones(len(df))

    def _deviance(self, b, X, y, off, w):
        mu = np.exp(np.clip(b[0] + X @ b[1] + off, -30, 30))
        if self.family == "poisson":
            dev = 2 * (np.where(y > 0, y * np.log(np.where(y > 0, y, 1) / mu), 0) - (y - mu))
        else:
            dev = 2 * (-np.log(y / mu) + (y - mu) / mu)
        return float(np.sum(w * dev) / w.sum())

    def _aggregate(self, df: pd.DataFrame, folds: np.ndarray) -> tuple[pd.DataFrame, np.ndarray]:
        """Poisson : agrégation exacte par cellule tarifaire (statistiques suffisantes), par pli de CV.

        Divise le volume par 10 à 100 sur de grandes bases (ex. 680 000 contrats freMTPL2)."""
        keys = [df[f].astype(str).to_numpy() for f in self.features]
        g = pd.DataFrame({f: k for f, k in zip(self.features, keys, strict=True)})
        g["fold"] = folds
        g["nb_sinistres"] = df["nb_sinistres"].to_numpy(float)
        g["exposition"] = df["exposition"].clip(lower=1e-6).to_numpy(float)
        g["_rows"] = 1
        agg = g.groupby([*self.features, "fold"], sort=False).sum().reset_index()
        return agg, agg["fold"].to_numpy()

    def fit(self, df: pd.DataFrame) -> PenalizedGLM:
        self.enc_ = Encoder(self.features).fit(df)
        self.y_scale_ = float(df["charge_ecretee"].mean()) if self.kind == "severity" else 1.0
        rng = np.random.default_rng(self.seed)
        folds = rng.integers(0, self.n_folds, len(df))
        if self.kind == "frequency":
            df, folds = self._aggregate(df, folds)
        X, y, off, w = self._xyow(df)
        rows_n = df["_rows"].to_numpy(float) if "_rows" in df else np.ones(len(df))
        # lasso adaptatif (Zou, 2006) : poids de pénalité inversement proportionnels aux coefficients
        # non pénalisés -> les vrais sauts sont peu biaisés, les écarts nuls sont mis exactement à zéro
        if self.adaptive:
            _, b_ols = fista(X, y, off, w, 0.0, self.family, max_iter=1000, n_obs=rows_n.sum())
            self.penalty_weights_ = 1 / (np.abs(b_ols) + 1e-2)
            self.penalty_weights_ /= self.penalty_weights_.mean()
        else:
            self.penalty_weights_ = np.ones(X.shape[1])
        pw = self.penalty_weights_
        rows = []
        lams = sorted(self.lambdas, reverse=True)  # chemin de régularisation, démarrage à chaud
        for k in range(self.n_folds):
            tr, te = folds != k, folds == k
            warm = None
            for lam in lams:
                b = fista(
                    X[tr],
                    y[tr],
                    off[tr],
                    w[tr],
                    lam,
                    self.family,
                    beta_init=warm,
                    penalty_weights=pw,
                    n_obs=rows_n[tr].sum(),
                )
                warm = b
                rows.append(
                    {
                        "lambda": lam,
                        "fold": k,
                        "deviance": self._deviance(b, X[te], y[te], off[te], w[te]),
                        "n_coef_non_nuls": int((np.abs(b[1]) > 1e-8).sum()),
                    }
                )
        folds_df = pd.DataFrame(rows)
        path = (
            folds_df.groupby("lambda")
            .agg(deviance=("deviance", "mean"), n_coef_non_nuls=("n_coef_non_nuls", "mean"))
            .reset_index()
        )
        # règle « 1 écart-type » appariée par pli : le modèle le plus parcimonieux dont l'écart de déviance
        # au meilleur modèle n'est pas significatif
        best_lam = path.loc[path["deviance"].idxmin(), "lambda"]
        piv = folds_df.pivot(index="fold", columns="lambda", values="deviance")
        diff = piv.sub(piv[best_lam], axis=0)
        path["ecart_au_meilleur"] = path["lambda"].map(diff.mean())
        path["erreur_type_ecart"] = path["lambda"].map(diff.std(ddof=1) / np.sqrt(self.n_folds)).fillna(0)
        eligible = path[path["ecart_au_meilleur"] <= path["erreur_type_ecart"]]
        self.lam_ = float(eligible["lambda"].max())
        self.cv_path_ = path
        self.b0_, self.beta_ = fista(
            X, y, off, w, self.lam_, self.family, penalty_weights=pw, n_obs=rows_n.sum()
        )
        return self

    def predict(self, df: pd.DataFrame) -> np.ndarray:
        X = self.enc_.transform(df)
        return np.exp(self.b0_ + X @ self.beta_) * self.y_scale_

    def relativities(self) -> pd.DataFrame:
        """Relativités par modalité (normalisées sur la première modalité / la moyenne pour les nominales)."""
        rows, j = [], 0
        for f in self.features:
            lv = self.enc_.levels_[f]
            if is_ordinal(f):
                k = len(lv) - 1
                log_rel = np.concatenate([[0.0], np.cumsum(self.beta_[j : j + k])])
            else:
                k = len(lv)
                log_rel = self.beta_[j : j + k]
            j += k
            rel = np.exp(log_rel - log_rel[0])
            groups = np.cumsum(np.r_[1, np.abs(np.diff(log_rel)) > 1e-8])
            rows += [
                {"variable": f, "modalite": lv[i], "relativite": rel[i], "groupe": int(groups[i])}
                for i in range(len(lv))
            ]
        return pd.DataFrame(rows)

    def sparsity_report(self) -> pd.DataFrame:
        rel = self.relativities()
        return (
            rel.groupby("variable")
            .agg(n_modalites=("modalite", "size"), n_niveaux_distincts=("groupe", "nunique"))
            .reset_index()
        )
