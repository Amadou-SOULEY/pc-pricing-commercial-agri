"""Pipeline sur données réelles publiques.

A. Tarification fréquence x coût sur freMTPL2 (677 991 contrats réels) : GLM, GAM, GLM pénalisé, GBM,
   zonier régional, interactions, export des facteurs.
B. Sinistres graves d'entreprises (frecomfire : incendie ; frebiloss : pertes d'exploitation) : POT/GPD,
   périodes de retour, chargement d'écrêtement.
C. Risques climatiques (si les données open data ont été téléchargées via ``iard data download``) :
   arrêtés Cat Nat GASPAR par péril et par commune, zonier inondation ; tempêtes Météo-France (GEV).
"""

from __future__ import annotations

import json
import logging
import time
from datetime import datetime
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from iard_pricing import __version__
from iard_pricing.climate import catnat, storms
from iard_pricing.config import Config
from iard_pricing.data.sources import casdatasets, opendata
from iard_pricing.features import fremtpl2 as fm
from iard_pricing.models.evaluation import double_lift, gamma_deviance, gini, lift_table, poisson_deviance
from iard_pricing.models.gam import SplineGAM
from iard_pricing.models.gbm import GBMModel, interaction_scan
from iard_pricing.models.glm import TariffGLM
from iard_pricing.models.large_losses import GPDTail, annual_profile, mean_excess, shape_stability
from iard_pricing.models.penalized import PenalizedGLM
from iard_pricing.models.tariff import relativity_export
from iard_pricing.pipeline import RunArtifacts, _git_sha, _slim_glm
from iard_pricing.reporting import figures as fig
from iard_pricing.segmentation.zonier import Zonier

log = logging.getLogger("iard_pricing")


def stage_pricing(cfg: Config, art: RunArtifacts, raw_dir: Path, export_bases: bool = False) -> None:
    freq, sev = casdatasets.load_fremtpl2(raw_dir)
    # seuil d'écrêtement : quantile 99,5 % des sinistres, la charge au-delà est mutualisée
    cap = float(np.quantile(sev["charge"], 0.995))
    loading = float(
        (sev["charge"] - sev["charge"].clip(upper=cap)).sum() / sev["charge"].clip(upper=cap).sum()
    )
    base, sev = fm.prepare(freq, sev, cap)
    train_mask = fm.random_split(base, 0.2, cfg.seed)
    train, test = base[train_mask].copy(), base[~train_mask].copy()
    sev_train = sev[sev["policy_id"].isin(train["policy_id"])]
    sev_test = sev[sev["policy_id"].isin(test["policy_id"])]
    art.metrics["fremtpl2"] = {
        "contrats": len(base),
        "sinistres": int(base["nb_sinistres"].sum()),
        "exposition": float(base["exposition"].sum()),
        "seuil_ecretement": cap,
        "chargement_graves": loading,
    }

    # zonier régional : GLM sans région -> résidus crédibilisés et lissés entre régions voisines
    feats = fm.FREQ_FEATURES
    regions = fm.region_communes(base)
    idx = {r: i for i, r in enumerate(regions["region"])}
    for d in (base, train, test, sev, sev_train, sev_test):
        d["commune_idx"] = d["region"].map(idx).to_numpy()
    glm_ng = TariffGLM(feats).fit(train)
    zon = Zonier(bandwidth_km=150, credibility_k=cfg.zonier.credibility_k * 5, n_zones=5).fit(
        train, glm_ng.predict(train) * train["exposition"].to_numpy(), regions
    )
    for d in (base, train, test, sev, sev_train, sev_test):
        d["zone"] = zon.zone_of(d["commune_idx"]).astype(str)
    art.add("auto_zonier_regional", zon.communes_.drop(columns=["code_insee"]))
    feats_z = [*feats, "zone"]
    if export_bases:  # pour le contrôle croisé SAS / R
        cols = [
            "policy_id",
            "exposition",
            "nb_sinistres",
            "charge_ecretee",
            *feats_z,
            *fm.CONTINUOUS,
            "region",
        ]
        base[cols].to_csv(art.run_dir / "base_fremtpl2.csv", index=False)
        sev[["policy_id", "charge", "charge_ecretee", *fm.SEV_FEATURES, "zone"]].to_csv(
            art.run_dir / "sinistres_fremtpl2.csv", index=False
        )
    nominal = ["vehbrand", "vehgas", "area", "zone"]

    pen = cfg.models.penalized
    models = {
        "glm": TariffGLM(feats_z),
        "gam": SplineGAM(nominal, fm.CONTINUOUS),
        "penalise": PenalizedGLM(feats_z, lambdas=pen.lambdas_real, n_folds=pen.n_folds, seed=cfg.seed),
        "gbm": GBMModel(nominal + fm.CONTINUOUS, params=cfg.models.gbm.model_dump(), seed=cfg.seed),
    }
    y, e = test["nb_sinistres"].to_numpy(), test["exposition"].to_numpy()
    rows, preds, lifts = [], {}, {}
    for name, m in models.items():
        t0 = time.time()
        m.fit(train)
        p = m.predict(test)
        preds[name], lifts[name] = p, lift_table(y, p, e)
        rows.append(
            {
                "modele": name,
                "deviance_poisson": poisson_deviance(y, p * e),
                "gini": gini(y, p, e),
                "predit_sur_observe": float((p * e).sum() / y.sum()),
                "duree_s": round(time.time() - t0, 1),
            }
        )
        log.info("[freMTPL2] fréquence %s : %s", name, rows[-1])
    art.add("auto_frequence_metriques", pd.DataFrame(rows))
    art.add("auto_double_lift_glm_gbm", double_lift(y, preds["glm"], preds["gbm"], e))
    for name, lt in lifts.items():
        art.add(f"auto_lift_{name}", lt)
    glm, penm, gam, gbm = (models[k] for k in ("glm", "penalise", "gam", "gbm"))
    art.add("auto_frequence_relativites_glm", glm.relativities())
    art.add("auto_frequence_relativites_penalise", penm.relativities())
    art.add("auto_parcimonie_penalise", penm.sparsity_report())
    art.add("auto_chemin_cv_penalise", penm.cv_path_)
    art.add("auto_type3", glm.type3_tests())
    art.add("auto_importance_gbm", gbm.importance(test))
    art.add(
        "auto_interactions_candidates",
        interaction_scan(test, np.log(preds["gbm"] / preds["glm"]), feats_z, e).head(10),
    )

    sev_feats = [*fm.SEV_FEATURES, "zone"]
    srows = []
    for name, m in {
        "glm": TariffGLM(sev_feats, kind="severity"),
        "penalise": PenalizedGLM(
            sev_feats, kind="severity", lambdas=pen.lambdas_real, n_folds=pen.n_folds, seed=cfg.seed
        ),
        "gbm": GBMModel(
            ["vehgas", "zone", "vehage", "drivage", "bonusmalus"],
            kind="severity",
            params=cfg.models.gbm.model_dump() | {"n_estimators": 150},
            seed=cfg.seed,
        ),
    }.items():
        m.fit(sev_train)
        p = m.predict(sev_test)
        srows.append(
            {
                "modele": name,
                "deviance_gamma": gamma_deviance(sev_test["charge_ecretee"], p),
                "gini": gini(sev_test["charge_ecretee"].to_numpy(), p),
                "predit_sur_observe": float(p.sum() / sev_test["charge_ecretee"].sum()),
            }
        )
    art.add("auto_cout_metriques", pd.DataFrame(srows))

    rd = art.run_dir / "figures"
    art.figures["auto_lift"] = fig.lift_chart(
        {k: lifts[k] for k in ("glm", "gbm")},
        rd / "auto_lift.png",
        "freMTPL2 — lift chart fréquence (échantillon test 20 %)",
    )
    art.figures["auto_cv"] = fig.cv_path_chart(
        penm.cv_path_, penm.lam_, rd / "auto_cv.png", "freMTPL2 — GLM pénalisé : parcimonie vs performance"
    )
    art.figures["auto_gam_bm"] = fig.partial_effect_chart(
        gam.partial_effect("bonusmalus"),
        rd / "auto_gam_bonusmalus.png",
        "freMTPL2 — effet du bonus-malus (GAM)",
    )
    art.figures["auto_gam_age"] = fig.partial_effect_chart(
        gam.partial_effect("drivage"),
        rd / "auto_gam_drivage.png",
        "freMTPL2 — effet de l'âge du conducteur (GAM)",
    )
    art.figures["auto_relativites"] = fig.relativity_chart(
        {"glm": glm.relativities(), "penalise": penm.relativities()},
        "drivage_bin",
        rd / "auto_relativites.png",
    )
    final = TariffGLM(feats_z).fit(base)
    final_sev = TariffGLM(sev_feats, kind="severity").fit(sev)
    art.add(
        "auto_export_facteurs",
        pd.concat(
            [
                relativity_export(final.relativities(), "auto_fremtpl2", "frequence"),
                relativity_export(final_sev.relativities(), "auto_fremtpl2", "cout_moyen"),
            ]
        ),
    )
    joblib.dump(
        {
            "frequence": _slim_glm(final),
            "cout": _slim_glm(final_sev),
            "zonier": zon,
            "chargement_graves": loading,
        },
        art.run_dir / "models" / "tarif_fremtpl2.joblib",
        compress=3,
    )
    art.metrics["fremtpl2"]["frequence"] = rows
    art.metrics["fremtpl2"]["cout"] = srows
    art.metrics["fremtpl2"]["lambda_penalise"] = penm.lam_


def stage_large_losses(art: RunArtifacts, raw_dir: Path) -> None:
    rd = art.run_dir / "figures"
    for name, loader, n_years, u in (
        ("incendie_entreprises", casdatasets.load_frecomfire, 15, 2000.0),
        ("pertes_exploitation", casdatasets.load_frebiloss, 16, 300.0),
    ):
        df = loader(raw_dir)
        x = df["charge_keur_2007"].to_numpy()
        art.add(f"graves_{name}_profil_annuel", annual_profile(df))
        grid = np.quantile(x, np.linspace(0.5, 0.98, 25))
        me = art.add(f"graves_{name}_exces_moyen", mean_excess(x, grid))
        st = art.add(f"graves_{name}_stabilite_forme", shape_stability(x, grid))
        tail = GPDTail(u).fit(x, n_years)
        lo, hi = tail.bootstrap_xi()
        summary = tail.summary() | {"xi_ic90_bas": lo, "xi_ic90_haut": hi}
        summary |= {f"sinistre_{rp}ans_keur": tail.return_level(rp) for rp in (5, 10, 50, 100)}
        art.add(f"graves_{name}_gpd", pd.DataFrame([summary]))
        caps = np.quantile(x, [0.90, 0.95, 0.99, 0.995])
        art.add(
            f"graves_{name}_ecretement",
            pd.DataFrame(
                {
                    "plafond_keur": caps,
                    "chargement_empirique": [
                        np.clip(x - c, 0, None).sum() / np.minimum(x, c).sum() for c in caps
                    ],
                    "chargement_gpd": [tail.capping_loading(c) for c in caps],
                }
            ),
        )
        art.figures[f"graves_{name}"] = fig.tail_chart(
            x, tail, me, st, rd / f"graves_{name}.png", name.replace("_", " ")
        )
        art.metrics[f"graves_{name}"] = summary


def stage_climate(art: RunArtifacts, open_dir: Path) -> None:
    rd = art.run_dir / "figures"
    gaspar = sorted(open_dir.glob("gaspar_catnat.*"))
    communes_path = open_dir / "communes.parquet"
    if gaspar and communes_path.exists():
        arr = opendata.read_gaspar(gaspar[0])
        com = pd.read_parquet(communes_path)
        first, last = 1982, int(arr["date_debut"].dt.year.max())
        series = art.add("catnat_serie_annuelle", catnat.annual_series(arr))
        art.figures["catnat_serie"] = fig.catnat_series_chart(series, rd / "catnat_serie.png")
        for peril in ("inondation", "secheresse", "submersion_marine"):
            ev = catnat.cluster_events(arr, peril)
            art.add(f"catnat_{peril}_top_evenements", ev.head(20))
            art.add(f"catnat_{peril}_periodes_retour", catnat.event_size_return_periods(ev, last - first + 1))
        zon = art.add(
            "catnat_inondation_zonier_communes", catnat.commune_frequency(arr, com, "inondation", first, last)
        )
        art.add(
            "catnat_inondation_zonier_synthese",
            zon.groupby("zone_catnat")
            .agg(
                communes=("code_insee", "size"),
                population=("population", "sum"),
                freq_moyenne=("freq_credibilisee", "mean"),
            )
            .reset_index(),
        )
        art.figures["catnat_carte"] = fig.zonier_map(
            zon.rename(columns={"zone_catnat": "zone"}).dropna(subset=["lat"]),
            rd / "catnat_inondation_zonier.png",
            "Zonier inondation — arrêtés Cat Nat crédibilisés",
        )
        art.metrics["catnat"] = {
            "arretes": len(arr),
            "communes": int(arr["code_insee"].nunique()),
            "periode": [first, last],
        }
    else:
        log.warning(
            "Données GASPAR absentes de %s : lancez `iard data download` (partie C ignorée)", open_dir
        )
    daily = opendata.read_meteo(open_dir / "meteofrance")
    if not daily.empty:
        mx = storms.annual_maxima(daily)
        art.add("tempete_niveaux_retour_stations", storms.gev_return_levels(mx))
        ev = storms.storm_events(storms.storm_days(daily))
        art.add("tempete_top_evenements", ev.head(20))
        art.metrics["tempetes"] = {
            "stations": int(daily["station"].nunique()),
            "jours": int(daily["date"].nunique()),
        }
    else:
        log.warning("Données Météo-France absentes : lancez `iard data download --meteo` (tempêtes ignorées)")


def run_real(
    cfg: Config,
    raw_dir: str | Path = "data/raw",
    run_name: str | None = None,
    skip_pricing: bool = False,
    export_bases: bool = False,
    lang: str = "fr",
    annotate: bool = False,
) -> RunArtifacts:
    """Exécute le pipeline réel. ``lang`` ("fr" ou "en") fixe la langue du rapport et des graphiques ;
    les tables CSV et les métriques restent identiques quelle que soit la langue. ``annotate`` produit en plus
    un rapport annoté privé (commentaires de ``notes_privees/``)."""
    from iard_pricing.reporting.i18n import use_lang

    with use_lang(lang):
        return _run_real(cfg, raw_dir, run_name, skip_pricing, export_bases, lang, annotate)


def _run_real(
    cfg: Config,
    raw_dir: str | Path,
    run_name: str | None,
    skip_pricing: bool,
    export_bases: bool,
    lang: str,
    annotate: bool = False,
) -> RunArtifacts:
    t0 = time.time()
    raw_dir = Path(raw_dir)
    run_id = run_name or "reel-" + datetime.now().strftime("%Y%m%d-%H%M%S")
    run_dir = Path(cfg.output_dir) / run_id
    for sub in ("tables", "figures", "models"):
        (run_dir / sub).mkdir(parents=True, exist_ok=True)
    art = RunArtifacts(run_dir)
    cas = raw_dir / "casdatasets"
    casdatasets.download(raw_dir=cas)
    if not skip_pricing:
        stage_pricing(cfg, art, cas, export_bases)
    stage_large_losses(art, cas)
    stage_climate(art, raw_dir / "opendata")
    art.metrics.update(
        {
            "run_id": run_id,
            "version": __version__,
            "git_sha": _git_sha(),
            "config_hash": cfg.fingerprint(),
            "seed": cfg.seed,
            "date": datetime.now().isoformat(timespec="seconds"),
            "duree_s": round(time.time() - t0, 1),
        }
    )
    for name, df in art.tables.items():
        df.to_csv(run_dir / "tables" / f"{name}.csv", index=False)
    from iard_pricing.reporting.report_real import write_report_real

    art.metrics["rapport"] = write_report_real(art, lang)
    if annotate:
        art.metrics["rapport_annote"] = write_report_real(art, lang, annotate=True)
    (run_dir / "metrics.json").write_text(
        json.dumps(art.metrics, indent=2, default=float, ensure_ascii=False), encoding="utf-8"
    )
    log.info("Run réel %s terminé en %.0f s -> %s", run_id, time.time() - t0, run_dir)
    return art
