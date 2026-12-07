"""Rapport HTML du pipeline sur données réelles."""

from __future__ import annotations

from iard_pricing.reporting.report import CSS, _img, _mission, _table


def write_report_real(art) -> None:
    t, f, m = art.tables, art.figures, art.metrics
    p = [
        f"<html><head><meta charset='utf-8'><title>Données réelles — {m['run_id']}</title><style>{CSS}</style></head><body>",
        "<h1>Tarification IARD — étude sur données réelles publiques</h1>",
        f"<p>Run <b>{m['run_id']}</b> · version {m['version']} · commit {m['git_sha']} · {m['duree_s']} s. Sources : CASdatasets "
        "(freMTPL2, frecomfire, frebiloss — FFSA), data.gouv.fr (GASPAR), geo.api.gouv.fr, Météo-France.</p>",
    ]
    if "auto_frequence_metriques" in t:
        fr = m["fremtpl2"]
        p += [
            "<h2>A. Tarification fréquence x coût — freMTPL2</h2>",
            _mission(
                "Sophistiquer la tarification ; segmenter ; appliquer de nouvelles techniques de modélisation (GLM, GAM, GBM, GLM pénalisé type Akur8)"
            ),
            f"<p>{fr['contrats']:,} contrats, {fr['exposition']:,.0f} années-polices, {fr['sinistres']:,} sinistres. "
            f"Écrêtement à {fr['seuil_ecretement']:,.0f} € (quantile 99,5 %), chargement graves {fr['chargement_graves']:.1%}. "
            "Données d'assurance automobile : la méthode est identique pour la MRP et la Multirisque Agricole.</p>",
            _table(t["auto_frequence_metriques"]),
            _img(f["auto_lift"]),
            _table(t["auto_cout_metriques"]),
            "<h3>GLM pénalisé : regroupement automatique des modalités</h3>",
            _img(f["auto_cv"]),
            _table(t["auto_parcimonie_penalise"]),
            _img(f["auto_relativites"]),
            "<h3>Effets non linéaires (GAM)</h3>",
            _img(f["auto_gam_bm"]),
            _img(f["auto_gam_age"]),
            "<h3>Interactions suggérées par le GBM</h3>",
            _table(t["auto_interactions_candidates"], 6),
            "<h3>Zonier régional crédibilisé et lissé</h3>",
            _table(t["auto_zonier_regional"].sort_values("zone"), 22),
            "<h3>Significativité (Type III)</h3>",
            _table(t["auto_type3"]),
        ]
    p += [
        "<h2>B. Sinistres graves d'entreprises — incendie et pertes d'exploitation (FFSA)</h2>",
        _mission(
            "Piloter la rentabilité technique : écrêtement des graves et chargement de mutualisation en MRP"
        ),
    ]
    for name in ("incendie_entreprises", "pertes_exploitation"):
        p += [
            f"<h3>{name.replace('_', ' ').capitalize()}</h3>",
            _img(f[f"graves_{name}"]),
            _table(t[f"graves_{name}_gpd"]),
            _table(t[f"graves_{name}_ecretement"]),
        ]
    p += [
        "<h2>C. Risques climatiques — open data</h2>",
        _mission(
            "Analyser la sinistralité climatique sur un historique profond, par péril (tempêtes, inondations)"
        ),
    ]
    if "catnat_serie_annuelle" in t:
        p += [
            _img(f["catnat_serie"]),
            "<h3>Inondation : plus grands événements et périodes de retour</h3>",
            _table(t["catnat_inondation_top_evenements"], 10),
            _table(t["catnat_inondation_periodes_retour"]),
            _img(f["catnat_carte"]),
            _table(t["catnat_inondation_zonier_synthese"]),
        ]
    else:
        p += [
            "<p><b>Données GASPAR non téléchargées</b> : lancez <code>iard data download</code> puis relancez <code>iard run-real</code>.</p>"
        ]
    if "tempete_top_evenements" in t:
        p += [
            "<h3>Tempêtes (rafales Météo-France)</h3>",
            _table(t["tempete_top_evenements"], 10),
            _table(t["tempete_niveaux_retour_stations"].sort_values("rafale_50ans_kmh", ascending=False), 15),
        ]
    p.append("</body></html>")
    (art.run_dir / "rapport_donnees_reelles.html").write_text("\n".join(p), encoding="utf-8")
