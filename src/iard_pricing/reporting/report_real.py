"""Rapport HTML du pipeline sur données réelles, en français ou en anglais, avec commentaires actuariels.

Deux versions :

* le **rapport publiable** (par défaut) : trois sections, A. tarification freMTPL2, B. sinistres graves FFSA,
  C. risques climatiques (open data), sans commentaires ;
* le **rapport annoté** (option ``--annotate``) : même contenu, plus une synthèse, un encadré « Lecture / Message »
  sous chaque tableau ou graphique et une conclusion. Les commentaires viennent de
  ``notes_privees/commentaires_<langue>.yaml``, dossier exclu de Git : ce sont des notes de révision personnelles.

Garde-fous :

* les commentaires chiffrés ne s'affichent que si le run reproduit le run de référence (mêmes effectifs, même
  Gini) : un commentaire ne doit jamais contredire les chiffres du tableau qu'il accompagne ;
* une section sans données (par exemple le climat quand l'open data n'est pas téléchargé) est omise, et la
  conclusion indique comment la compléter.
"""

from __future__ import annotations

import html
import logging
from pathlib import Path

import pandas as pd
import yaml

from iard_pricing.reporting.i18n import get_lang, translate_frame
from iard_pricing.reporting.report import CSS, _img

log = logging.getLogger(__name__)

# Nom du fichier produit selon la langue et la version (publiable / annotée)
REPORT_FILES = {"fr": "rapport_donnees_reelles.html", "en": "real_data_report.html"}
ANNOTATED_FILES = {"fr": "rapport_donnees_reelles_annote.html", "en": "real_data_report_annotated.html"}
NOTES_DIR = Path("notes_privees")

# Textes fixes du rapport (titres, phrases de contexte), par langue
TEXTS = {
    "fr": {
        "title": "Tarification IARD — étude sur données réelles publiques",
        "run": "Run <b>{run_id}</b> · version {version} · commit {git_sha} · {duree_s} s. Sources : {sources}.",
        "mission": "Mission de l'offre : ",
        "A": "A. Tarification fréquence × coût — freMTPL2",
        "A_mission": "Sophistiquer la tarification ; segmenter ; appliquer de nouvelles techniques de modélisation (GLM, GAM, GBM, GLM pénalisé type Akur8)",
        "A_intro": "{contrats:,} contrats, {exposition:,.0f} années-polices, {sinistres:,} sinistres. Écrêtement à {seuil:,.0f} € (quantile 99,5 %), chargement graves {chargement:.1%}. Données d'assurance automobile : la méthode est identique pour la MRP et la Multirisque Agricole.",
        "A_pen": "GLM pénalisé : regroupement automatique des modalités",
        "A_gam": "Effets non linéaires (GAM)",
        "A_inter": "Interactions suggérées par le GBM",
        "A_zon": "Zonier régional crédibilisé et lissé",
        "A_type3": "Significativité (Type III)",
        "B": "B. Sinistres graves d'entreprises — incendie et pertes d'exploitation (FFSA)",
        "B_mission": "Piloter la rentabilité technique : écrêtement des graves et chargement de mutualisation en MRP",
        "incendie_entreprises": "Incendie entreprises",
        "pertes_exploitation": "Pertes d'exploitation",
        "C": "C. Risques climatiques — open data",
        "C_mission": "Analyser la sinistralité climatique sur un historique profond, par péril (tempêtes, inondations)",
        "C_flood": "Inondation : plus grands événements et périodes de retour",
        "C_storm": "Tempêtes (rafales Météo-France)",
    },
    "en": {
        "title": "P&C pricing — study on real public data",
        "run": "Run <b>{run_id}</b> · version {version} · commit {git_sha} · {duree_s} s. Sources: {sources}.",
        "mission": "Job description requirement: ",
        "A": "A. Frequency × severity pricing — freMTPL2",
        "A_mission": "Refine pricing; segment portfolios; apply new modelling techniques (GLM, GAM, GBM, Akur8-style penalized GLM)",
        "A_intro": "{contrats:,} policies, {exposition:,.0f} policy-years, {sinistres:,} claims. Claims capped at €{seuil:,.0f} (99.5% quantile), large-loss loading {chargement:.1%}. Motor insurance data: the method is the same for commercial and agricultural property.",
        "A_pen": "Penalized GLM: automatic grouping of levels",
        "A_gam": "Non-linear effects (GAM)",
        "A_inter": "Interactions suggested by the GBM",
        "A_zon": "Credibility-weighted, smoothed regional zoning",
        "A_type3": "Significance (Type III)",
        "B": "B. Commercial large losses — fire and business interruption (FFSA)",
        "B_mission": "Steer technical profitability: large-loss capping and pooling loading for commercial property",
        "incendie_entreprises": "Commercial fire",
        "pertes_exploitation": "Business interruption",
        "C": "C. Climate risk — open data",
        "C_mission": "Analyse climate losses over a long history, by peril (windstorm, flood)",
        "C_flood": "Flood: largest events and return periods",
        "C_storm": "Windstorms (Météo-France gusts)",
    },
}

# Encadrés : synthèse / conclusion (bleu) et commentaires (vert), en styles intégrés pour un fichier autoportant
BOX_MAIN = (
    "background:#fff;border:1px solid #c9d3f0;border-left:5px solid #257de0;padding:12px 18px;"
    "margin:18px 0;font-size:14px;line-height:1.55"
)
BOX_NOTE = (
    "background:#f3faf4;border-left:4px solid #2e8b57;padding:8px 12px;margin:4px 0 22px;"
    "font-size:13px;line-height:1.5"
)


def load_commentary(lang: str, notes_dir: str | Path = NOTES_DIR) -> dict:
    """Charge les commentaires privés de la langue demandée (``notes_privees/commentaires_<langue>.yaml``)."""
    path = Path(notes_dir) / f"commentaires_{lang}.yaml"
    if not path.exists():
        raise FileNotFoundError(f"Commentaires introuvables : {path} (nécessaires pour --annotate)")
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _matches_reference(metrics: dict, ref: dict) -> dict[str, bool]:
    """Indique, section par section, si le run reproduit le run de référence des commentaires chiffrés."""
    fr = metrics.get("fremtpl2", {})
    glm = next((r for r in fr.get("frequence", []) if r.get("modele") == "glm"), {})
    inc = metrics.get("graves_incendie_entreprises", {})
    pe = metrics.get("graves_pertes_exploitation", {})
    return {
        "A": fr.get("contrats") == ref["fremtpl2_contrats"]
        and round(glm.get("gini", 0.0), 3) == ref["gini_glm_frequence"],
        "B": inc.get("n_depassements") == ref["incendie_n_depassements"]
        and pe.get("n_depassements") == ref["pertes_n_depassements"],
    }


def _table(df: pd.DataFrame, n: int = 30) -> str:
    """Tableau HTML dans la langue du rapport ; les dates sont affichées sans l'heure."""
    out = translate_frame(df.head(n))
    for col in out.columns:
        if pd.api.types.is_datetime64_any_dtype(out[col]):
            out[col] = out[col].dt.strftime("%Y-%m-%d")
    return out.to_html(index=False, float_format=_fmt, border=0)


def _fmt(x: float) -> str:
    """Nombres lisibles : séparateur de milliers au-delà de 1 000 (pas de notation scientifique)."""
    return f"{x:,.0f}" if abs(x) >= 1000 else f"{x:.4g}"


def write_report_real(
    art, lang: str | None = None, annotate: bool = False, notes_dir: str | Path = NOTES_DIR
) -> str:
    """Écrit le rapport HTML dans le dossier du run et renvoie le nom du fichier produit.

    ``annotate=False`` : rapport publiable, sans aucun commentaire. ``annotate=True`` : rapport annoté (privé).
    """
    lang = lang or get_lang()
    tx = TEXTS[lang]
    t, f, m = art.tables, art.figures, art.metrics
    if annotate:
        com = load_commentary(lang, notes_dir)
        ok = _matches_reference(m, com["references"])
        for section, valid in ok.items():
            if not valid and (section != "A" or "auto_frequence_metriques" in t):
                log.warning("Section %s : run différent de la référence, commentaires chiffrés omis", section)
    else:
        # rapport publiable : aucune section n'est commentée
        com = {"labels": {}, "blocs": {}, "methode": {}}
        ok = {"A": False, "B": False}
    labels = com["labels"]

    def note(key: str, section: str) -> str:
        """Encadré « Lecture / Message » sous un tableau ou un graphique (si le run est celui de référence)."""
        bloc = com["blocs"].get(key)
        if not bloc or not ok.get(section, False):
            return ""
        return (
            f'<div style="{BOX_NOTE}"><b>{labels["lecture"]}</b> {bloc["lecture"]}<br>'
            f"<b>{labels['message']}</b> {bloc['message']}</div>"
        )

    def method(key: str) -> str:
        """Encadré « Comment lire » (commentaire de méthode, sans chiffres)."""
        text = com["methode"].get(key) if annotate else None
        return f'<div style="{BOX_NOTE}"><b>{labels["methode"]}</b> {text}</div>' if text else ""

    def mission(text: str) -> str:
        return f'<div class="mission">{tx["mission"]}{html.escape(text)}</div>'

    has_pricing = "auto_frequence_metriques" in t
    has_catnat = "catnat_serie_annuelle" in t
    has_storms = "tempete_top_evenements" in t
    sources = ["CASdatasets (freMTPL2, frecomfire, frebiloss — FFSA)"]
    if has_catnat:
        sources.append("data.gouv.fr (GASPAR), geo.api.gouv.fr")
    if has_storms:
        sources.append("Météo-France")

    p = [
        f"<html><head><meta charset='utf-8'><title>{tx['title']} — {m['run_id']}</title><style>{CSS}</style></head><body>",
        f"<h1>{tx['title']}</h1>",
        "<p>" + tx["run"].format(**m, sources=", ".join(sources)) + "</p>",
    ]

    # --- Synthèse : une puce par section disponible et vérifiée
    bullets = []
    if annotate and has_pricing and ok["A"]:
        bullets += com["synthese"]["A"]
    if annotate and ok["B"]:
        bullets += com["synthese"]["B"]
    if annotate and has_catnat:
        c = m["catnat"]
        bullets.append(
            com["synthese"]["C"].format(
                arretes=f"{c['arretes']:,}",
                communes=f"{c['communes']:,}",
                debut=c["periode"][0],
                fin=c["periode"][1],
            )
        )
    if annotate and bullets:
        items = "".join(f"<li>{b}</li>" for b in bullets)
        p.append(
            f'<div style="{BOX_MAIN}"><h2 style="margin-top:0;border:none">{labels["synthese"]}</h2><ul>{items}</ul></div>'
        )

    # --- A. Tarification freMTPL2
    if has_pricing:
        fr = m["fremtpl2"]
        intro = tx["A_intro"].format(
            contrats=fr["contrats"],
            exposition=fr["exposition"],
            sinistres=fr["sinistres"],
            seuil=fr["seuil_ecretement"],
            chargement=fr["chargement_graves"],
        )
        p += [
            f"<h2>{tx['A']}</h2>",
            mission(tx["A_mission"]),
            f"<p>{intro}</p>",
            _table(t["auto_frequence_metriques"]),
            note("auto_frequence_metriques", "A"),
            _img(f["auto_lift"]),
            note("auto_lift", "A"),
            _table(t["auto_cout_metriques"]),
            note("auto_cout_metriques", "A"),
            f"<h3>{tx['A_pen']}</h3>",
            _img(f["auto_cv"]),
            note("auto_cv", "A"),
            _table(t["auto_parcimonie_penalise"]),
            note("auto_parcimonie_penalise", "A"),
            _img(f["auto_relativites"]),
            note("auto_relativites", "A"),
            f"<h3>{tx['A_gam']}</h3>",
            _img(f["auto_gam_bm"]),
            note("auto_gam_bm", "A"),
            _img(f["auto_gam_age"]),
            note("auto_gam_age", "A"),
            f"<h3>{tx['A_inter']}</h3>",
            _table(t["auto_interactions_candidates"], 6),
            note("auto_interactions_candidates", "A"),
            f"<h3>{tx['A_zon']}</h3>",
            _table(t["auto_zonier_regional"].sort_values("zone"), 22),
            note("auto_zonier_regional", "A"),
            f"<h3>{tx['A_type3']}</h3>",
            _table(t["auto_type3"]),
            note("auto_type3", "A"),
        ]

    # --- B. Sinistres graves
    p += [f"<h2>{tx['B']}</h2>", mission(tx["B_mission"])]
    for name in ("incendie_entreprises", "pertes_exploitation"):
        p += [
            f"<h3>{tx[name]}</h3>",
            _img(f[f"graves_{name}"]),
            note(f"graves_{name}", "B"),
            _table(t[f"graves_{name}_gpd"]),
            note(f"graves_{name}_gpd", "B"),
            _table(t[f"graves_{name}_ecretement"]),
            note(f"graves_{name}_ecretement", "B"),
        ]

    # --- C. Climat : section omise si aucune donnée open data n'a été téléchargée
    if has_catnat or has_storms:
        p += [f"<h2>{tx['C']}</h2>", mission(tx["C_mission"])]
    if has_catnat:
        p += [
            _img(f["catnat_serie"]),
            method("catnat_serie"),
            f"<h3>{tx['C_flood']}</h3>",
            _table(t["catnat_inondation_top_evenements"], 10),
            method("catnat_inondation_top_evenements"),
            _table(t["catnat_inondation_periodes_retour"]),
            method("catnat_inondation_periodes_retour"),
            _img(f["catnat_carte"]),
            _table(t["catnat_inondation_zonier_synthese"]),
            method("catnat_carte"),
        ]
    if has_storms:
        p += [
            f"<h3>{tx['C_storm']}</h3>",
            _table(t["tempete_top_evenements"], 10),
            method("tempete_top_evenements"),
            _table(t["tempete_niveaux_retour_stations"].sort_values("rafale_50ans_kmh", ascending=False), 15),
            method("tempete_niveaux_retour_stations"),
        ]

    # --- Conclusion (seulement si les commentaires chiffrés sont valides pour ce run)
    if annotate and has_pricing and ok["A"] and ok["B"]:
        steps = com["prochaines_etapes"]
        last = steps["base"] + (steps["avec_climat"] if has_catnat else steps["sans_climat"])
        paras = "".join(f"<p>{x}</p>" for x in [*com["conclusion"], last])
        p.append(
            f'<div style="{BOX_MAIN}"><h2 style="margin-top:0;border:none">{labels["conclusion"]}</h2>{paras}</div>'
        )

    p.append("</body></html>")
    filename = (ANNOTATED_FILES if annotate else REPORT_FILES)[lang]
    (art.run_dir / filename).write_text("\n".join(x for x in p if x), encoding="utf-8")
    return filename
