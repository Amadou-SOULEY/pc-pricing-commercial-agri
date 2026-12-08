"""Risques climatiques par péril.

Deux volets :
* **open data réel** : arrêtés de catastrophe naturelle (GASPAR, depuis 1982) par péril et par commune,
  rafales quotidiennes Météo-France (tempêtes) — si téléchargés via `iard data download` ;
* **chaîne cat complète** sur le portefeuille simulé : vulnérabilité calibrée, as-if du catalogue
  1990-2025 sur le portefeuille actuel, courbes de dépassement AEP / OEP et périodes de retour.

Rappel réglementaire : en France, la tempête n'est pas un péril Cat Nat ; elle est couverte par la
garantie TGN du contrat. Les inondations, sécheresses (RGA) et submersions relèvent du régime Cat Nat.
"""

# Annotations différées.
from __future__ import annotations

# Altair.
import altair as alt

# Streamlit.
import streamlit as st

# Chargement.
from outils.chargement import bandeau_run, run_reel, run_simule, table

# Formats.
from outils.formats import millions, nombre, pourcent

# Palette.
from outils.graphiques import BLEU, ORANGE, ROUGE, VERT_EAU, VIOLET

# Traduction des libellés et des tableaux (français par défaut, anglais en option).
from outils.langue import tableau, tr, valeur

# Titre.
st.title(tr("Risques climatiques"))

# Deux onglets : données réelles et chaîne cat sur le simulé.
reel_onglet, simule_onglet = st.tabs(
    [tr("Open data : Cat Nat & tempêtes (réel)"), tr("Chaîne cat du portefeuille (simulé)")]
)

# ---------------------------------------------------------------- onglet réel
with reel_onglet:
    # Dernier run réel.
    run = run_reel()
    # Série annuelle Cat Nat (présente seulement si GASPAR a été téléchargé).
    serie = table(run, "catnat_serie_annuelle")
    # Cas sans données Cat Nat.
    if serie.empty:
        # Étapes à suivre pour alimenter l'onglet.
        st.info(
            tr(
                "Données Cat Nat absentes. Étapes : `iard data download` (GASPAR + communes), puis `iard run-real`."
            )
        )
    else:
        # Traçabilité.
        bandeau_run(run, "GASPAR / Météo-France")
        # Choix des périls affichés (inondation par défaut, péril majeur en MRP).
        perils = st.multiselect(
            tr("Périls"),
            sorted(serie["peril"].unique()),
            default=[p for p in ("inondation", "secheresse") if p in set(serie["peril"])],
            format_func=valeur,
        )
        # Couleurs fixes par péril.
        couleurs = {
            "inondation": BLEU,
            "secheresse": ORANGE,
            "submersion_marine": VERT_EAU,
            "mouvement_terrain": VIOLET,
            "vent_cyclonique": ROUGE,
        }
        # Noms de périls dans la langue de l'interface (couleurs associées au nom traduit).
        couleurs = {valeur(p): c for p, c in couleurs.items()}
        affiche = serie[serie["peril"].isin(perils)].assign(peril=lambda d: d["peril"].map(valeur))
        # Courbes : nombre de reconnaissances communales par année de survenance.
        st.altair_chart(
            alt.Chart(affiche)
            .mark_line(point=True, strokeWidth=2)
            .encode(
                x=alt.X("annee:Q", title=tr("Année de survenance"), axis=alt.Axis(format="d")),
                y=alt.Y("reconnaissances:Q", title=tr("Reconnaissances communales")),
                color=alt.Color(
                    "peril:N",
                    scale=alt.Scale(domain=list(couleurs), range=list(couleurs.values())),
                    title=tr("Péril"),
                ),
                tooltip=[
                    "annee:Q",
                    "peril:N",
                    alt.Tooltip("reconnaissances:Q", format=",.0f"),
                    alt.Tooltip("communes:Q", format=",.0f"),
                ],
            )
            .properties(height=320),
            use_container_width=True,
        )
        # Lecture.
        st.caption(
            tr(
                "Les pics correspondent aux grands événements (ex. inondations de 1999, sécheresses 2003 et 2022). "
                "Les années récentes sont incomplètes : les arrêtés sont publiés avec retard."
            )
        )
        # Péril détaillé.
        peril = st.selectbox(
            tr("Péril détaillé"), ["inondation", "secheresse", "submersion_marine"], format_func=valeur
        )
        # Deux colonnes : plus grands événements et périodes de retour.
        a, b = st.columns(2)
        # Événements les plus étendus.
        with a:
            st.markdown(tr("**Événements les plus étendus**"))
            st.dataframe(
                tableau(table(run, f"catnat_{peril}_top_evenements")),
                hide_index=True,
                use_container_width=True,
            )
        # Période de retour d'un événement touchant au moins N communes.
        with b:
            st.markdown(tr("**Période de retour selon l'étendue**"))
            st.dataframe(
                tableau(table(run, f"catnat_{peril}_periodes_retour")),
                hide_index=True,
                use_container_width=True,
            )
        # Zonier inondation communal (fréquence d'arrêtés crédibilisée vers le département).
        zon = table(run, "catnat_inondation_zonier_communes")
        # Carte si disponible.
        if not zon.empty:
            # Intertitre.
            st.subheader(tr("Zonier inondation communal"))
            # Choix des zones affichées (5 = la plus exposée).
            zones = st.multiselect(tr("Zones affichées"), [1, 2, 3, 4, 5], default=[4, 5])
            # Carte des centroïdes de communes des zones choisies.
            st.map(
                zon[zon["zone_catnat"].isin(zones)].dropna(subset=["lat", "lon"]),
                latitude="lat",
                longitude="lon",
                size=300,
                color="#257de0",
            )
            # Synthèse par zone.
            st.dataframe(
                tableau(table(run, "catnat_inondation_zonier_synthese")),
                hide_index=True,
                use_container_width=True,
            )
            # Méthode.
            st.caption(
                tr(
                    "Fréquence annuelle d'arrêtés par commune, crédibilisée vers la moyenne départementale "
                    "(Z = n / (n + k)), puis classée en 5 zones. Usage : variable tarifaire ou chargement cat en MRP / Agri."
                )
            )
        # Tempêtes Météo-France si disponibles.
        tempetes = table(run, "tempete_top_evenements")
        # Affichage.
        if not tempetes.empty:
            # Intertitre.
            st.subheader(tr("Tempêtes : journées de vent généralisé"))
            # Événements classés par sévérité (part des stations > 100 km/h x rafale maximale).
            st.dataframe(tableau(tempetes), hide_index=True, use_container_width=True)
            # Niveaux de retour par station (ajustement GEV des maxima annuels).
            st.markdown(tr("**Rafales de période de retour 10, 50 et 100 ans par station (GEV)**"))
            st.dataframe(
                tableau(
                    table(run, "tempete_niveaux_retour_stations").sort_values(
                        "rafale_50ans_kmh", ascending=False
                    )
                ),
                hide_index=True,
                use_container_width=True,
            )

# ---------------------------------------------------------------- onglet simulé
with simule_onglet:
    # Dernier run simulé.
    run = run_simule()
    # Cas sans run.
    if run is None:
        st.info(tr("Lancez `iard run --config configs/base.yaml`."))
    else:
        # Traçabilité.
        bandeau_run(run, "Portefeuille simulé")
        # Table des périodes de retour (AEP / OEP) par périmètre.
        rp = table(run, "climat_periodes_retour")
        # Choix du périmètre.
        perimetre = st.radio(tr("Périmètre"), ["total", "mrp", "agri"], horizontal=True, format_func=valeur)
        # Filtre.
        r = rp[rp["perimetre"] == perimetre]
        # Perte annuelle moyenne (AAL) : base du chargement cat.
        st.metric(tr("Perte annuelle moyenne (AAL)"), millions(r["perte_annuelle_moyenne"].iloc[0]))
        # Format long : AEP et OEP en deux séries.
        long = r.melt(
            id_vars=["periode_retour"], value_vars=["AEP", "OEP"], var_name="courbe", value_name="perte"
        )
        # Courbes de dépassement.
        st.altair_chart(
            alt.Chart(long)
            .mark_line(point=alt.OverlayMarkDef(size=60, filled=True), strokeWidth=2)
            .encode(
                x=alt.X(
                    "periode_retour:Q",
                    title=tr("Période de retour (ans, échelle log)"),
                    scale=alt.Scale(type="log"),
                ),
                y=alt.Y("perte:Q", title=tr("Perte (€)"), axis=alt.Axis(format="~s")),
                color=alt.Color(
                    "courbe:N", scale=alt.Scale(domain=["AEP", "OEP"], range=[BLEU, ORANGE]), title=None
                ),
                tooltip=["courbe:N", "periode_retour:Q", alt.Tooltip("perte:Q", format=",.0f")],
            )
            .properties(height=320),
            use_container_width=True,
        )
        # Définitions.
        st.caption(
            tr(
                "AEP : probabilité que la perte cumulée de l'année dépasse un montant. OEP : idem pour le plus gros "
                "événement de l'année. L'OEP sert à dimensionner la réassurance par événement, l'AEP le capital."
            )
        )
        # Sinistralité climatique observée par péril et exercice.
        obs = table(run, "climat_sinistralite_par_peril")
        # Intertitre.
        st.subheader(tr("S/P climatique observé par péril"))
        # Tableau croisé exercice x péril, par produit.
        # Tableau croisé ; noms de périls traduits en colonnes, produits traduits en lignes.
        croise = tableau(obs).pivot_table(
            index=list(tableau(obs[["product", "annee"]]).columns), columns="peril", values="sp_cat"
        )
        st.dataframe(croise.style.format("{:.1%}"), use_container_width=True)
        # Plus gros événements observés.
        st.subheader(tr("Principaux événements observés"))
        # Tableau.
        top = table(run, "climat_top_evenements")
        st.dataframe(
            tableau(top[["event_id", "type", "date", "rayon_km", "nb_sinistres", "charge"]]),
            hide_index=True,
            use_container_width=True,
        )
        # Phrase de synthèse sur le premier événement.
        if not top.empty:
            st.caption(
                tr(
                    "Événement le plus coûteux : {type} du {date}, {nb} sinistres, {charge} ({part} de la charge "
                    "climatique 2019-2025).",
                    type=valeur(top.iloc[0]["type"]),
                    date=top.iloc[0]["date"],
                    nb=nombre(top.iloc[0]["nb_sinistres"]),
                    charge=millions(top.iloc[0]["charge"]),
                    part=pourcent(top.iloc[0]["charge"] / obs["charge"].sum()),
                )
            )
