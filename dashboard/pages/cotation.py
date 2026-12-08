"""Cotation d'un risque MRP ou agricole avec le dernier tarif publié.

Décomposition de la prime (cf. src/iard_pricing/models/tariff.py) :
    prime pure attritionnelle = fréquence x coût moyen x (1 + chargement graves)
    prime technique           = prime pure attritionnelle + chargement cat
    prime commerciale HT      = max(prime technique / (1 − frais − marge), prime minimale)
"""

# Annotations différées.
from __future__ import annotations

# Altair pour la décomposition graphique.
import altair as alt

# pandas pour la table de décomposition.
import pandas as pd

# Streamlit.
import streamlit as st

# Chargement.
from outils.chargement import DOSSIER_RESULTATS, bandeau_run, message_absence, run_simule

# Formats.
from outils.formats import euros, pourcent

# Couleurs.
from outils.graphiques import BLEU, ORANGE, VERT_EAU

# Traduction des libellés et des tableaux (français par défaut, anglais en option).
from outils.langue import tableau, tr, valeur

# Titre.
st.title(tr("Cotation d'un risque"))

# Le tarif est publié par le pipeline simulé (MRP / Agri).
run = run_simule()
# Arrêt si aucun tarif.
if run is None:
    message_absence("iard run --config configs/base.yaml")
    st.stop()

# Traçabilité.
bandeau_run(run, "Tarif publié")


# Mise en cache du service : les modèles (joblib) ne sont chargés qu'une fois par session serveur.
@st.cache_resource(show_spinner=tr("Chargement du tarif…"))
def service():
    """Charge le service de cotation du package (le même que celui de l'API REST)."""
    # Import local : le package n'est nécessaire que sur cette page.
    from iard_pricing.api.service import QuoteService

    # Le service lit outputs/LATEST et les fichiers tarif_<produit>.joblib.
    return QuoteService.from_outputs(DOSSIER_RESULTATS)


# Choix du produit.
produit = st.radio(
    tr("Produit"),
    ["mrp", "agri"],
    horizontal=True,
    format_func=lambda p: tr({"mrp": "Multirisque Professionnelle", "agri": "Multirisque Agricole"}[p]),
)

# Formulaire : les calculs ne sont lancés qu'au clic (pas à chaque frappe).
with st.form("risque"):
    # Trois colonnes de saisie.
    c1, c2, c3 = st.columns(3)
    # Localisation commune aux deux produits (issue du géocodage BAN en production).
    with c3:
        # Latitude WGS84.
        lat = st.number_input(tr("Latitude"), 41.0, 51.5, 48.89, format="%.4f")
        # Longitude WGS84.
        lon = st.number_input(tr("Longitude"), -5.5, 9.8, 2.21, format="%.4f")
        # Zone inondable (AZI / PPRI, Géorisques).
        zone_inondable = int(st.checkbox(tr("En zone inondable")))
        # Type de construction (vulnérabilité incendie et tempête).
        # format_func traduit l'affichage ; la valeur transmise au tarif reste le code français.
        construction = st.selectbox(tr("Construction"), ["dure", "mixte", "legere"], format_func=valeur)
    # Champs spécifiques à la MRP.
    if produit == "mrp":
        with c1:
            # Secteur d'activité : premier facteur de risque en MRP.
            secteur = st.selectbox(
                tr("Secteur d'activité"),
                [
                    "restaurant",
                    "boulangerie",
                    "commerce_alimentaire",
                    "commerce_non_alimentaire",
                    "bureau_services",
                    "pharmacie",
                    "garage_auto",
                    "artisan_btp",
                    "hotel",
                    "coiffure_esthetique",
                ],
                format_func=valeur,
            )
            # Surface des locaux.
            surface = st.number_input(tr("Surface (m²)"), 10, 5000, 120)
            # Chiffre d'affaires.
            ca = st.number_input(tr("Chiffre d'affaires (k€)"), 10, 50_000, 450)
        with c2:
            # Capital assuré (contenu).
            capital = st.number_input(tr("Capital assuré (€)"), 5_000, 3_000_000, 80_000, step=5_000)
            # Niveau de protection incendie : 0 aucun, 1 extincteurs, 2 sprinklers / détection.
            protection = st.select_slider(tr("Protection incendie"), [0, 1, 2], 1)
            # Alarme anti-intrusion.
            alarme = int(st.checkbox(tr("Alarme vol"), True))
            # Âge du bâtiment (vétusté des réseaux d'eau).
            age = st.number_input(tr("Âge du bâtiment (ans)"), 0, 200, 30)
            # Franchise contractuelle.
            franchise = st.selectbox(tr("Franchise (€)"), [150, 300, 500, 1000], 1)
        # Dictionnaire conforme au schéma d'entrée de l'API (api/schemas.py::MRPRisk).
        risque = {
            "lat": lat,
            "lon": lon,
            "zone_inondable": zone_inondable,
            "secteur": secteur,
            "surface_m2": surface,
            "chiffre_affaires_k": ca,
            "capital_assure": capital,
            "type_construction": construction,
            "protection_incendie": protection,
            "alarme_vol": alarme,
            "age_batiment": age,
            "franchise": franchise,
            "canal": "agent",
        }
    # Champs spécifiques à l'agricole.
    else:
        with c1:
            # Orientation technico-économique de l'exploitation.
            orientation = st.selectbox(
                tr("Orientation"),
                [
                    "grandes_cultures",
                    "elevage_bovin",
                    "viticulture",
                    "maraichage",
                    "polyculture_elevage",
                    "arboriculture",
                ],
                format_func=valeur,
            )
            # Surface agricole utile.
            sau = st.number_input(tr("SAU (ha)"), 1, 2000, 90)
            # Stockage de fourrage (risque incendie majeur).
            fourrage = int(st.checkbox(tr("Stockage de fourrage")))
            # Panneaux photovoltaïques en toiture.
            pv = int(st.checkbox(tr("Photovoltaïque")))
        with c2:
            # Valeur des bâtiments assurés.
            val_bat = st.number_input(tr("Valeur des bâtiments (€)"), 20_000, 6_000_000, 350_000, step=10_000)
            # Valeur du matériel (bris de machine).
            val_mat = st.number_input(tr("Valeur du matériel (€)"), 10_000, 3_000_000, 180_000, step=10_000)
            # Âge moyen du matériel.
            age_mat = st.number_input(tr("Âge moyen du matériel (ans)"), 0.0, 40.0, 8.0)
            # Franchise.
            franchise = st.selectbox(tr("Franchise (€)"), [300, 500, 1000, 2000], 1)
        # Dictionnaire conforme à api/schemas.py::AgriRisk.
        risque = {
            "lat": lat,
            "lon": lon,
            "zone_inondable": zone_inondable,
            "orientation": orientation,
            "sau_ha": sau,
            "valeur_batiments": val_bat,
            "valeur_materiel": val_mat,
            "age_materiel": age_mat,
            "stockage_fourrage": fourrage,
            "photovoltaique": pv,
            "type_construction": construction,
            "franchise": franchise,
            "canal": "agent",
        }
    # Bouton de validation du formulaire.
    valider = st.form_submit_button(tr("Coter"), type="primary")

# Cotation (au premier affichage aussi, pour montrer un exemple).
devis = service().quote(produit, risque)

# Indicateurs principaux.
k1, k2, k3, k4 = st.columns(4)
# Prime commerciale hors taxes : ce que paie le client (avant taxe d'assurance).
k1.metric(tr("Prime commerciale HT"), euros(devis["prime_commerciale_ht"]))
# Prime technique : coût du risque.
k2.metric(tr("Prime technique"), euros(devis["prime_technique"]))
# Fréquence annuelle attendue de sinistres attritionnels.
k3.metric(tr("Fréquence attritionnelle"), pourcent(devis["frequence_attritionnelle"], 2))
# Zone du zonier attritionnel (1 = la moins risquée).
k4.metric(tr("Zone tarifaire"), devis["zone"], help=tr("Région : {region}", region=devis.get("region", "?")))

# Décomposition de la prime commerciale en composantes.
chargements = devis["prime_commerciale_ht"] - devis["prime_technique"]
# Table des composantes.
decomposition = pd.DataFrame(
    {
        "composante": [
            tr("Prime pure attritionnelle"),
            tr("Chargement cat (climat)"),
            tr("Frais, marge et minimum"),
        ],
        "montant": [devis["prime_pure_attritionnelle"], devis["chargement_cat"], chargements],
        # Rang d'empilement : coût du risque d'abord, puis climat, puis chargements commerciaux.
        "rang": [1, 2, 3],
    }
)
# Barre horizontale empilée unique : lecture immédiate de la structure de prix.
st.altair_chart(
    # stroke blanc : fin liseré entre segments pour bien les distinguer.
    alt.Chart(decomposition)
    .mark_bar(size=40, stroke="white", strokeWidth=2)
    .encode(
        x=alt.X("sum(montant):Q", title=tr("€ HT"), stack=True),
        color=alt.Color(
            "composante:N",
            scale=alt.Scale(domain=list(decomposition["composante"]), range=[BLEU, ORANGE, VERT_EAU]),
            title=None,
        ),
        # Ordre d'empilement explicite (sinon Altair trie par ordre alphabétique).
        order=alt.Order("rang:Q"),
        tooltip=["composante:N", alt.Tooltip("montant:Q", format=",.2f", title=tr("€ HT"))],
    )
    .properties(height=110),
    use_container_width=True,
)

# Facteurs multiplicatifs de fréquence appliqués : l'explicabilité du prix pour le réseau commercial.
st.subheader(tr("Facteurs de fréquence appliqués (relativités GLM)"))
# Conversion du dictionnaire en table triée par effet décroissant.
facteurs = pd.DataFrame(
    list(devis["facteurs_frequence"].items()), columns=["variable", "relativite"]
).sort_values("relativite", ascending=False)
# Tableau.
st.dataframe(tableau(facteurs), hide_index=True, use_container_width=True)
# Réponse brute (identique à l'API POST /quote/<produit>), utile pour les échanges avec l'IT.
with st.expander(tr("Réponse brute du service (identique à l'API REST)")):
    st.json(devis)
