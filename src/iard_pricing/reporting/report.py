"""Rapport HTML autoportant (figures embarquées) : la restitution d'une étude tarifaire."""

from __future__ import annotations

import base64
import html

import pandas as pd

CSS = """
body{font-family:-apple-system,Segoe UI,Roboto,sans-serif;max-width:1100px;margin:32px auto;padding:0 20px;color:#191919;background:#f9f9f9}
h1{font-size:26px}h2{font-size:20px;margin-top:40px;border-bottom:1px solid #e6e6e6;padding-bottom:6px}h3{font-size:15px;color:#444}
table{border-collapse:collapse;font-size:12px;margin:8px 0 16px;background:#fff}td,th{border:1px solid #e6e6e6;padding:4px 8px;text-align:right}
th{background:#f1f1f1}td:first-child,th:first-child{text-align:left}.mission{background:#eef5fe;border-left:4px solid #257de0;padding:8px 12px;margin:10px 0;font-size:13px}
img{max-width:100%;background:#fff;border:1px solid #e6e6e6;margin:6px 0}.kpi{display:inline-block;background:#fff;border:1px solid #e6e6e6;padding:10px 16px;margin:4px;border-radius:6px}
.kpi b{display:block;font-size:20px}.ok{color:#008a17}.ko{color:#dc3c3d}
"""


def _img(path) -> str:
    data = base64.b64encode(path.read_bytes()).decode()
    return f'<img src="data:image/png;base64,{data}"/>'


def _table(df: pd.DataFrame, n: int = 30) -> str:
    return df.head(n).to_html(index=False, float_format=lambda x: f"{x:,.4g}", border=0)


def _mission(text: str) -> str:
    return f'<div class="mission">Mission de l\'offre : {html.escape(text)}</div>'


def write_report(art, cfg) -> None:
    t, f, m = art.tables, art.figures, art.metrics
    rec_ko = int((t["reconciliation"]["statut"] == "ECART").sum())
    parts = [
        f"<html><head><meta charset='utf-8'><title>Étude tarifaire IARD Pro & Agri — {m['run_id']}</title><style>{CSS}</style></head><body>",
        "<h1>Étude tarifaire et pilotage technique — MRP & Multirisque Agricole</h1>",
        f"<p>Run <b>{m['run_id']}</b> · version {m['version']} · commit {m['git_sha']} · config {m['config_hash']} · graine {m['seed']} · {m['duree_s']} s. "
        "Données simulées (portefeuille fictif documenté), aucune donnée réelle d'assuré.</p>",
    ]
    kpi = t["kpi_produit_exercice"]
    last = kpi[kpi["annee"] == kpi["annee"].max()]
    parts.append(
        "".join(
            f"<span class='kpi'>{r['product'].upper()} {int(r['annee'])}<b>S/P {r['sp_total']:.0%}</b>{r['primes_acquises'] / 1e6:.1f} M€ de primes</span>"
            for _, r in last.iterrows()
        )
    )
    parts.append(
        f"<span class='kpi'>Réconciliation<b class='{'ko' if rec_ko else 'ok'}'>{rec_ko} écart(s)</b>tolérance {cfg.monitoring.reconciliation_tolerance:.1%}</span>"
    )

    parts += [
        "<h2>1. Qualité des données et réconciliation</h2>",
        _mission(
            "Automatiser, réconcilier et analyser les indicateurs de sinistralité et de rentabilité technique"
        ),
        _table(t["controles_qualite"]),
        _table(t["reconciliation"][t["reconciliation"]["statut"] == "ECART"]),
    ]

    for p in ("mrp", "agri"):
        P = p.upper()
        parts += [
            f"<h2>2.{'1' if p == 'mrp' else '2'} Tarification {P} — fréquence x coût moyen</h2>",
            _mission(
                "Sophistiquer la tarification, segmenter les portefeuilles et améliorer le tarif technique ; appliquer de nouvelles techniques de modélisation"
            ),
            "<h3>Comparaison des modèles de fréquence (validation out-of-time)</h3>",
            _table(t[f"{p}_frequence_metriques"]),
            _img(f[f"{p}_lift"]),
            "<h3>Coût moyen (charge écrêtée)</h3>",
            _table(t[f"{p}_cout_metriques"]),
            "<h3>GLM pénalisé (lasso fusionné) : regroupement automatique des modalités</h3>",
            _img(f[f"{p}_cv"]),
            _table(t[f"{p}_frequence_parcimonie_penalise"]),
            _img(f[f"{p}_relativites"]),
            "<h3>Effets non linéaires (GAM)</h3>",
            _img(f[f"{p}_gam"]),
            "<h3>Interactions suggérées par le GBM (absentes du GLM)</h3>",
            _table(t[f"{p}_interactions_candidates"], 5),
            "<h3>Significativité des variables (Type III)</h3>",
            _table(t[f"{p}_frequence_type3"]),
            "<h3>Zonier issu du géocodage</h3>",
            _mission("Exploiter le géocodage, les données externes et les méthodes de Data Science"),
            _img(f[f"{p}_zonier"]),
            _table(t[f"{p}_zonier_synthese"]),
        ]

    parts += [
        "<h2>3. Risques climatiques par péril</h2>",
        _mission(
            "Analyser la sinistralité climatique sur un historique profond ; étudier les résultats par péril (tempêtes, inondations)"
        ),
        _table(t["climat_sinistralite_par_peril"].sort_values(["product", "annee"]), 40),
        "<h3>Principaux événements observés</h3>",
        _table(
            t["climat_top_evenements"][
                ["event_id", "type", "date", "rayon_km", "intensite", "nb_sinistres", "charge"]
            ],
            10,
        ),
        "<h3>As-if 1990-2025 sur le portefeuille actuel et périodes de retour</h3>",
        _img(f["climat_ep"]),
        _table(t["climat_periodes_retour"]),
    ]

    parts += [
        "<h2>4. Pilotage de la rentabilité</h2>",
        _mission(
            "Piloter la rentabilité technique ; anticiper les dérives de marché et limiter l'anti-sélection"
        ),
    ]
    for p in ("mrp", "agri"):
        a = m[f"{p}_antiselection"]
        parts += [
            f"<h3>{p.upper()}</h3>",
            _img(f[f"{p}_sp"]),
            _img(f[f"{p}_antiselection"]),
            f"<p>Corrélation affaires nouvelles / adéquation : <b>{a['corr_affaires_nouvelles_vs_adequation']:.2f}</b> · "
            f"résiliation / adéquation : <b>{a['corr_resiliation_vs_adequation']:.2f}</b> · S/P écrêté des 3 déciles sous-tarifés : "
            f"<b>{a['sp_deciles_sous_tarifes']:.0%}</b> vs sur-tarifés : <b>{a['sp_deciles_sur_tarifes']:.0%}</b> · alerte : <b class='{'ko' if a['alerte_antiselection'] else 'ok'}'>{'OUI' if a['alerte_antiselection'] else 'non'}</b></p>",
            "<p>Dérive du risque — A/E d'un modèle figé, par canal :</p>",
            _table(t[f"{p}_ae_par_canal"], 30),
            "<p>Stabilité du mix d'affaires nouvelles (PSI, variables en vigilance/alerte) :</p>",
            _table(t[f"{p}_psi_affaires_nouvelles"].query("statut != 'OK'")),
        ]
    parts += [
        "<h3>Alertes S/P par canal</h3>",
        _table(t["alertes_sp"][["product", "annee", "canal", "primes_acquises", "sp_attr", "sp_total"]]),
    ]

    parts += [
        "<h2>5. Nouveau tarif et impact au renouvellement</h2>",
        _mission("Sophistication tarifaire en affaires nouvelles comme au renouvellement"),
        _table(t["renouvellement_synthese"]),
        _img(f["mrp_renouvellement"]),
        _img(f["agri_renouvellement"]),
        "<p>Tables de facteurs exportées pour le moteur de tarification : <code>tables/*_export_facteurs.csv</code>.</p></body></html>",
    ]
    (art.run_dir / "rapport.html").write_text("\n".join(parts), encoding="utf-8")
