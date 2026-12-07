"""Orchestration du pipeline de bout en bout (reproductible : config + graine -> mêmes résultats).

Étapes : données -> qualité & réconciliation -> bases de modélisation -> zonier -> modèles fréquence/coût
(GLM, GAM, GLM pénalisé, GBM) -> analyse climatique -> tarif technique -> impact renouvellement ->
pilotage (S/P, anti-sélection, dérives) -> artefacts (modèles, tables, figures, rapport, registre).
"""

from __future__ import annotations

import json
import logging
import subprocess
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from iard_pricing import __version__
from iard_pricing.climate.perils import ClimateAnalysis, observed_by_peril, top_events
from iard_pricing.config import Config
from iard_pricing.data.io import load_tables, save_tables
from iard_pricing.data.simulate import simulate_world
from iard_pricing.features.build import CONTINUOUS, build_modeling_base, split_out_of_time
from iard_pricing.models.evaluation import double_lift, gamma_deviance, gini, lift_table, poisson_deviance
from iard_pricing.models.gam import SplineGAM
from iard_pricing.models.gbm import GBMModel, interaction_scan
from iard_pricing.models.glm import TariffGLM
from iard_pricing.models.penalized import PenalizedGLM
from iard_pricing.models.tariff import (
    TechnicalTariff,
    expected_retention,
    fit_lapse_elasticity,
    relativity_export,
    renewal_impact,
)
from iard_pricing.monitoring.antiselection import antiselection_report, antiselection_signals
from iard_pricing.monitoring.drift import ae_drift, cusum, psi_report
from iard_pricing.monitoring.profitability import sp_alerts, technical_kpis
from iard_pricing.monitoring.reconciliation import data_quality_checks, reconcile
from iard_pricing.reporting import figures as fig
from iard_pricing.segmentation.zonier import Zonier

log = logging.getLogger("iard_pricing")


@dataclass
class RunArtifacts:
    run_dir: Path
    tables: dict[str, pd.DataFrame] = field(default_factory=dict)
    metrics: dict = field(default_factory=dict)
    figures: dict[str, Path] = field(default_factory=dict)

    def add(self, name: str, df: pd.DataFrame) -> pd.DataFrame:
        self.tables[name] = df
        return df


def _git_sha() -> str:
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"], stderr=subprocess.DEVNULL, text=True
        ).strip()
    except Exception:  # noqa: BLE001 - hors dépôt git
        return "n/a"


def _slim_glm(m: TariffGLM) -> TariffGLM:
    m.result_.remove_data()
    m._train = None
    return m


# --------------------------------------------------------------------------------------------
def stage_data(cfg: Config, data_dir: Path | None) -> dict[str, pd.DataFrame]:
    if data_dir and Path(data_dir).exists() and any(Path(data_dir).glob("*.parquet")):
        log.info("Lecture des données depuis %s", data_dir)
        return load_tables(data_dir)
    log.info("Simulation du portefeuille (graine %s)", cfg.seed)
    tables = simulate_world(cfg).tables()
    if data_dir:
        save_tables(tables, data_dir)
    return tables


def stage_product(
    cfg: Config, t: dict[str, pd.DataFrame], product: str, art: RunArtifacts, models_dir: Path
) -> dict:
    sc = cfg.split
    base, sev, cap = build_modeling_base(
        t["policies"], t["claims"], t["communes"], product, inflation=cfg.tariff.claims_inflation
    )
    train, test = split_out_of_time(base, sc.train_until_year)
    sev_train, sev_test = split_out_of_time(sev, sc.train_until_year)
    feats = cfg.models.features(product, "frequency")
    sev_feats = cfg.models.features(product, "severity")

    # ---- zonier : GLM sans géographie -> résidus spatiaux crédibilisés et lissés ----
    no_geo = [f for f in feats if f not in ("region", "zone")]
    glm_ng = TariffGLM(no_geo).fit(train)
    zonier = Zonier(cfg.zonier.bandwidth_km, cfg.zonier.credibility_k, cfg.zonier.n_zones).fit(
        train, glm_ng.predict(train) * train["exposition"].to_numpy(), t["communes"]
    )
    for d in (base, train, test, sev, sev_train, sev_test):
        d["zone"] = zonier.zone_of(d["commune_idx"]).astype(str)
    art.add(f"{product}_zonier_synthese", zonier.summary())
    feats_z = [*no_geo, "zone"]

    # ---- fréquence : quatre familles de modèles, validation out-of-time ----
    cont = CONTINUOUS[product]
    freq_models = {
        "glm": TariffGLM(feats_z),
        "gam": SplineGAM([f for f in feats_z if not f.endswith("_bin")], cont),
        "penalise": PenalizedGLM(
            feats_z, lambdas=cfg.models.penalized.lambdas, n_folds=cfg.models.penalized.n_folds, seed=cfg.seed
        ),
        "gbm": GBMModel(
            [f for f in feats_z if not f.endswith("_bin")] + cont,
            params=cfg.models.gbm.model_dump(),
            seed=cfg.seed,
        ),
    }
    y, e = test["nb_sinistres"].to_numpy(), test["exposition"].to_numpy()
    rows, preds, lifts = [], {}, {}
    for name, m in freq_models.items():
        t0 = time.time()
        m.fit(train)
        p = m.predict(test)
        preds[name] = p
        lifts[name] = lift_table(y, p, e)
        rows.append(
            {
                "produit": product,
                "modele": name,
                "deviance_poisson": poisson_deviance(y, p * e),
                "gini": gini(y, p, e),
                "predit_sur_observe": float((p * e).sum() / y.sum()),
                "duree_s": round(time.time() - t0, 1),
            }
        )
        log.info("[%s] fréquence %s : %s", product, name, rows[-1])
    art.add(f"{product}_frequence_metriques", pd.DataFrame(rows))
    art.add(f"{product}_double_lift_glm_gbm", double_lift(y, preds["glm"], preds["gbm"], e))
    for name, lt in lifts.items():
        art.add(f"{product}_lift_{name}", lt)
    glm_freq, pen_freq, gam_freq, gbm_freq = (freq_models[k] for k in ("glm", "penalise", "gam", "gbm"))
    art.add(f"{product}_frequence_relativites_glm", glm_freq.relativities())
    art.add(f"{product}_frequence_relativites_penalise", pen_freq.relativities())
    art.add(f"{product}_frequence_parcimonie_penalise", pen_freq.sparsity_report())
    art.add(f"{product}_frequence_chemin_cv_penalise", pen_freq.cv_path_)
    art.add(f"{product}_frequence_type3", glm_freq.type3_tests())
    art.add(f"{product}_importance_gbm", gbm_freq.importance(test))
    ratio = np.log(preds["gbm"] / preds["glm"])
    art.add(f"{product}_interactions_candidates", interaction_scan(test, ratio, feats_z, e).head(10))

    # ---- coût moyen ----
    sev_models = {
        "glm": TariffGLM(sev_feats + ["zone"], kind="severity"),
        "penalise": PenalizedGLM(
            sev_feats + ["zone"],
            kind="severity",
            lambdas=cfg.models.penalized.lambdas,
            n_folds=cfg.models.penalized.n_folds,
            seed=cfg.seed,
        ),
        "gbm": GBMModel(
            [f for f in sev_feats if not f.endswith("_bin")] + cont + ["zone"],
            kind="severity",
            params=cfg.models.gbm.model_dump(),
            seed=cfg.seed,
        ),
    }
    srows = []
    for name, m in sev_models.items():
        m.fit(sev_train)
        p = m.predict(sev_test)
        srows.append(
            {
                "produit": product,
                "modele": name,
                "deviance_gamma": gamma_deviance(sev_test["charge_ecretee"], p),
                "gini": gini(sev_test["charge_ecretee"].to_numpy(), p),
                "predit_sur_observe": float(p.sum() / sev_test["charge_ecretee"].sum()),
            }
        )
    art.add(f"{product}_cout_metriques", pd.DataFrame(srows))
    art.add(f"{product}_cout_relativites_glm", sev_models["glm"].relativities())

    # ---- figures modèles ----
    rd = art.run_dir / "figures"
    art.figures[f"{product}_lift"] = fig.lift_chart(
        {k: lifts[k] for k in ("glm", "gbm")},
        rd / f"{product}_lift.png",
        f"{product.upper()} — lift chart fréquence (validation 2024-2025)",
    )
    art.figures[f"{product}_cv"] = fig.cv_path_chart(
        pen_freq.cv_path_,
        pen_freq.lam_,
        rd / f"{product}_cv_penalise.png",
        f"{product.upper()} — GLM pénalisé : parcimonie vs performance",
    )
    var = "age_batiment" if product == "mrp" else "age_materiel"
    art.figures[f"{product}_gam"] = fig.partial_effect_chart(
        gam_freq.partial_effect(var),
        rd / f"{product}_gam_{var}.png",
        f"{product.upper()} — effet non linéaire de {var} (GAM)",
    )
    rel_var = "surface_bin" if product == "mrp" else "sau_bin"
    art.figures[f"{product}_relativites"] = fig.relativity_chart(
        {"glm": glm_freq.relativities(), "penalise": pen_freq.relativities()},
        rel_var,
        rd / f"{product}_relativites.png",
    )
    art.figures[f"{product}_zonier"] = fig.zonier_map(
        zonier.communes_,
        rd / f"{product}_zonier.png",
        f"{product.upper()} — zonier attritionnel ({cfg.zonier.n_zones} zones)",
    )

    # ---- modèles finaux de tarif : ré-estimation sur tout l'historique ----
    final_freq = TariffGLM(feats_z).fit(base)
    final_sev = TariffGLM(sev_feats + ["zone"], kind="severity").fit(sev)
    art.add(
        f"{product}_export_facteurs",
        pd.concat(
            [
                relativity_export(final_freq.relativities(), product, "frequence"),
                relativity_export(final_sev.relativities(), product, "cout_moyen"),
            ]
        ),
    )
    frozen = TariffGLM(feats_z).fit(base[base["annee"] <= cfg.simulation.drift_start_year - 2])
    return {
        "base": base,
        "freq": final_freq,
        "sev": final_sev,
        "zonier": zonier,
        "cap": cap,
        "frozen": frozen,
        "metrics": {"frequence": rows, "cout": srows, "lambda_penalise": pen_freq.lam_},
    }


def run_pipeline(
    cfg: Config, data_dir: str | Path | None = None, run_name: str | None = None
) -> RunArtifacts:
    t_start = time.time()
    run_id = run_name or datetime.now().strftime("%Y%m%d-%H%M%S")
    root = Path(cfg.output_dir)
    run_dir = root / run_id
    for sub in ("tables", "figures", "models"):
        (run_dir / sub).mkdir(parents=True, exist_ok=True)
    art = RunArtifacts(run_dir)

    t = stage_data(cfg, Path(data_dir) if data_dir else None)
    pol, clm, acc = t["policies"], t["claims"], t["accounting"]

    # ---- qualité & réconciliation (bloquant en production si KO) ----
    art.add("controles_qualite", data_quality_checks(pol, clm))
    rec = art.add("reconciliation", reconcile(pol, clm, acc, cfg.monitoring.reconciliation_tolerance))

    # ---- climat (portefeuille global) ----
    clim = ClimateAnalysis(
        cfg.climate.inflation_rate, cfg.climate.n_simulated_years, cfg.climate.return_periods, cfg.seed
    )
    clim.fit(pol, clm, t["events"])
    cat_rates = clim.cat_rate_table()
    art.add("climat_sinistralite_par_peril", observed_by_peril(pol, clm))
    art.add("climat_top_evenements", top_events(clm, t["events"]))
    art.add("climat_elt_as_if", clim.elt_)
    rp_tables = {}
    for prod in (None, "mrp", "agri"):
        rp = clim.return_period_table(prod)
        rp.insert(0, "perimetre", prod or "total")
        rp["perte_annuelle_moyenne"] = rp.attrs["perte_annuelle_moyenne"]
        rp_tables[prod or "total"] = rp
    art.add("climat_periodes_retour", pd.concat(rp_tables.values(), ignore_index=True))
    art.figures["climat_ep"] = fig.ep_curve(
        clim.simulate_annual_losses(),
        run_dir / "figures" / "climat_courbe_ep.png",
        "Courbes de dépassement — portefeuille actuel, catalogue 1990-2025 as-if",
    )

    # ---- modèles par produit ----
    results = {p: stage_product(cfg, t, p, art, run_dir / "models") for p in ("mrp", "agri")}

    # ---- tarif technique, impact renouvellement, anti-sélection ----
    lapse_model = fit_lapse_elasticity(pol)
    art.add(
        "elasticite_resiliation",
        pd.DataFrame({"coef": lapse_model.params, "p_value": lapse_model.pvalues}).reset_index(
            names="variable"
        ),
    )
    clim_slim = clim
    clim_slim.portfolio_, clim_slim.aal_ = None, None
    all_kpis, renew_rows = [], []
    for product, r in results.items():
        tariff = TechnicalTariff(
            product,
            r["freq"],
            r["sev"],
            r["cap"].loading,
            cfg.tariff.expense_ratio,
            cfg.tariff.target_margin,
            cfg.tariff.minimum_premium(product),
            r["zonier"],
            clim_slim,
            cat_rates,
        )
        base = r["base"]
        comp = tariff.components(base)
        last = base["annee"].max()
        cur = base[base["annee"] == last]
        # projection des primes à l'exercice suivant (indexation sur l'inflation sinistres)
        target = comp.loc[cur.index, "prime_commerciale"] * (1 + cfg.tariff.claims_inflation)
        imp = renewal_impact(cur["prime_annuelle"], target, cfg.tariff.renewal_cap, cfg.tariff.renewal_floor)
        ret_old = expected_retention(lapse_model, cur, cur["prime_annuelle"].to_numpy())
        ret_new = expected_retention(lapse_model, cur, imp["prime_renouvellement"].to_numpy())
        tech = comp.loc[cur.index, "prime_technique"] * (1 + cfg.tariff.claims_inflation)
        renew_rows.append(
            {
                "produit": product,
                "nb_contrats": len(cur),
                "evolution_moyenne_cible": float(imp["evolution_cible"].mean()),
                "evolution_moyenne_appliquee": float(imp["evolution_appliquee"].mean()),
                "part_contrats_plafonnes": float((imp["evolution_cible"] > cfg.tariff.renewal_cap).mean()),
                "retention_attendue_avant": float(ret_old.mean()),
                "retention_attendue_apres": float(ret_new.mean()),
                "sp_technique_projete_avant": float(
                    (tech * ret_old).sum() / (cur["prime_annuelle"] * ret_old).sum()
                ),
                "sp_technique_projete_apres": float(
                    (tech * ret_new).sum() / (imp["prime_renouvellement"] * ret_new).sum()
                ),
            }
        )
        art.figures[f"{product}_renouvellement"] = fig.renewal_chart(
            imp,
            run_dir / "figures" / f"{product}_renouvellement.png",
            f"{product.upper()} — impact du nouveau tarif au renouvellement",
        )
        # anti-sélection : sur les exercices de dérive
        recent = base[base["annee"] >= cfg.simulation.drift_start_year]
        rep = antiselection_report(recent, comp.loc[recent.index, "prime_commerciale"].to_numpy())
        art.add(f"{product}_antiselection_deciles", rep)
        art.metrics[f"{product}_antiselection"] = antiselection_signals(rep)
        art.figures[f"{product}_antiselection"] = fig.antiselection_chart(
            rep,
            run_dir / "figures" / f"{product}_antiselection.png",
            f"{product.upper()} — sélection par le prix (exercices {cfg.simulation.drift_start_year}+)",
        )
        # dérives : PSI du mix d'affaires nouvelles, A/E d'un modèle figé
        feats = [f for f in cfg.models.features(product, "frequency") if f != "region"]
        nb_pop = base["affaire_nouvelle"] == 1
        art.add(
            f"{product}_psi_affaires_nouvelles",
            psi_report(
                base,
                feats,
                int(base.loc[nb_pop, "annee"].min()),
                cfg.monitoring.psi_warning,
                cfg.monitoring.psi_alert,
                nb_pop,
            ),
        )
        frozen_pred = r["frozen"].predict(base) * base["exposition"].to_numpy()
        ae = ae_drift(base, frozen_pred)
        art.add(f"{product}_ae_modele_fige", ae)
        ae_canal = ae_drift(
            base.assign(seg=base["annee"].astype(str) + "_" + base["canal"]), frozen_pred, by="seg"
        )
        art.add(f"{product}_ae_par_canal", ae_canal)
        court = ae_canal[ae_canal["seg"].str.endswith("courtier")].set_index("seg")["a_sur_e"]
        art.add(
            f"{product}_cusum_courtier",
            cusum(
                court
                / ae.set_index(ae["annee"].astype(str))["a_sur_e"].reindex(court.index.str[:4]).to_numpy()
            ),
        )
        # sauvegarde du tarif (objet complet servi par l'API)
        _slim_glm(tariff.frequency)
        _slim_glm(tariff.severity)
        joblib.dump(tariff, run_dir / "models" / f"tarif_{product}.joblib", compress=3)
        all_kpis.append(product)
    art.add("renouvellement_synthese", pd.DataFrame(renew_rows))

    # ---- pilotage de la rentabilité ----
    k_year = art.add("kpi_produit_exercice", technical_kpis(pol, clm, ["product", "annee"]))
    art.add("kpi_canal", technical_kpis(pol, clm, ["product", "annee", "canal"]))
    art.add(
        "kpi_affaires_nouvelles_vs_stock", technical_kpis(pol, clm, ["product", "annee", "affaire_nouvelle"])
    )
    art.add("alertes_sp", sp_alerts(art.tables["kpi_canal"], cfg.monitoring.sp_alert))
    for product in ("mrp", "agri"):
        art.figures[f"{product}_sp"] = fig.sp_chart(
            k_year[k_year["product"] == product],
            run_dir / "figures" / f"{product}_sp.png",
            f"{product.upper()} — S/P par exercice",
        )

    # ---- métriques & registre ----
    art.metrics.update(
        {
            "run_id": run_id,
            "version": __version__,
            "git_sha": _git_sha(),
            "config_hash": cfg.fingerprint(),
            "seed": cfg.seed,
            "date": datetime.now().isoformat(timespec="seconds"),
            "duree_s": round(time.time() - t_start, 1),
            "nb_contrats_exercices": int(len(pol)),
            "nb_sinistres": int(len(clm)),
            "reconciliation_ecarts": int((rec["statut"] == "ECART").sum()),
            "produits": {p: r["metrics"] for p, r in results.items()},
            "renouvellement": renew_rows,
        }
    )
    for name, df in art.tables.items():
        df.to_csv(run_dir / "tables" / f"{name}.csv", index=False)
    (run_dir / "metrics.json").write_text(
        json.dumps(art.metrics, indent=2, default=float, ensure_ascii=False), encoding="utf-8"
    )
    (run_dir / "config.json").write_text(cfg.model_dump_json(indent=2), encoding="utf-8")
    from iard_pricing.reporting.report import write_report

    write_report(art, cfg)
    _register(root, art)
    log.info("Run %s terminé en %.0f s -> %s", run_id, time.time() - t_start, run_dir)
    return art


def _register(root: Path, art: RunArtifacts) -> None:
    reg_path = root / "registry.json"
    reg = json.loads(reg_path.read_text()) if reg_path.exists() else []
    m = art.metrics
    reg.append(
        {k: m[k] for k in ("run_id", "version", "git_sha", "config_hash", "seed", "date", "duree_s")}
        | {
            "gini_freq_glm": {
                p: next(r["gini"] for r in v["frequence"] if r["modele"] == "glm")
                for p, v in m["produits"].items()
            },
            "chemin": str(art.run_dir),
        }
    )
    reg_path.write_text(json.dumps(reg, indent=2, ensure_ascii=False), encoding="utf-8")
    (root / "LATEST").write_text(art.run_dir.name, encoding="utf-8")
