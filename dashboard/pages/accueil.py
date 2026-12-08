"""Page d'accueil : objectif du tableau de bord, sources de données et état des résultats disponibles."""

# Annotations différées.
from __future__ import annotations

# Streamlit pour l'affichage.
import streamlit as st

# Fonctions de chargement partagées (dernier run réel / simulé, métriques).
from outils.chargement import DOSSIER_RESULTATS, metriques, run_reel, run_simule

# Formats des nombres (selon la langue).
from outils.formats import nombre

# Traduction des libellés (français par défaut, anglais en option).
from outils.langue import tr

# Titre principal de la page.
st.title(tr("Pilotage technique — Multirisque Professionnelle & Agricole"))

# Phrase d'introduction : ce que l'outil permet de faire, en une ligne.
st.markdown(
    tr(
        "Tableau de bord de l'actuaire produits : **tarification**, **rentabilité**, **anti-sélection**, "
        "**sinistres graves** et **risques climatiques**, alimenté par les pipelines du projet."
    )
)

# Recherche des derniers runs disponibles.
reel, simule = run_reel(), run_simule()

# Deux colonnes : état des résultats « données réelles » à gauche, « portefeuille simulé » à droite.
gauche, droite = st.columns(2)

# Colonne de gauche : résultats sur données réelles.
with gauche:
    # Sous-titre de la colonne.
    st.subheader(tr("Données réelles publiques"))
    # Cas où le pipeline réel a été exécuté.
    if reel is not None:
        # Lecture des métriques du run.
        m = metriques(reel)
        # Bloc freMTPL2 (présent sauf si le run a été lancé avec --skip-pricing).
        f = m.get("fremtpl2", {})
        # Indicateur : volume de contrats et de sinistres réellement modélisés.
        st.metric(
            tr("Contrats freMTPL2 modélisés"),
            nombre(f.get("contrats")),
            help=tr("RC automobile France, CASdatasets"),
        )
        # Indicateur : nombre de sinistres.
        st.metric(tr("Sinistres"), nombre(f.get("sinistres")))
        # Indicateur : présence des données Cat Nat (étape de téléchargement faite ou non).
        st.metric(
            tr("Arrêtés Cat Nat analysés"),
            nombre(m.get("catnat", {}).get("arretes")),
            help=tr("GASPAR, depuis 1982"),
        )
        # Traçabilité.
        st.caption(f"Run {m.get('run_id')} — {m.get('date')}")
    else:
        # Aucun run réel : on indique la marche à suivre.
        st.info(tr("Lancez `iard data download` puis `iard run-real`."))

# Colonne de droite : portefeuille simulé.
with droite:
    # Sous-titre.
    st.subheader(tr("Portefeuille MRP / Agri simulé"))
    # Cas où le pipeline simulé a été exécuté.
    if simule is not None:
        # Métriques du run.
        m = metriques(simule)
        # Volume de lignes contrat x exercice.
        st.metric(tr("Contrats x exercices"), nombre(m.get("nb_contrats_exercices")))
        # Volume de sinistres simulés.
        st.metric(tr("Sinistres"), nombre(m.get("nb_sinistres")))
        # Nombre d'écarts de réconciliation détectés (doivent être investigués).
        st.metric(tr("Écarts de réconciliation"), nombre(m.get("reconciliation_ecarts")))
        # Traçabilité.
        st.caption(f"Run {m.get('run_id')} — {m.get('date')}")
    else:
        # Aucun run simulé : marche à suivre.
        st.info(tr("Lancez `iard run --config configs/base.yaml`."))

# Séparateur visuel.
st.divider()

# Tableau de correspondance pages / sources / nature des données : la transparence sur les données est essentielle.
st.subheader(tr("Sources par page"))
# Tableau Markdown (lisible, et copiable dans une présentation) ; en anglais, version traduite
# rangée sous la clé TABLEAU_SOURCES du dictionnaire de traductions.
TABLEAU_SOURCES_FR = """
| Page | Source | Nature |
|---|---|---|
| Rentabilité, Réconciliation, Anti-sélection | Portefeuille MRP / Agri simulé | **Simulée** : aucune base publique de primes et de prix de marché n'existe |
| Modèles tarifaires | freMTPL2 (677 991 contrats) et portefeuille simulé | **Réelle** et simulée, au choix |
| Cotation | Tarif publié par le dernier run simulé | Simulée |
| Sinistres graves | frecomfire (incendie d'entreprises) et frebiloss (pertes d'exploitation), FFSA | **Réelle** |
| Risques climatiques | Arrêtés Cat Nat GASPAR, Météo-France ; chaîne cat complète sur le simulé | **Réelle** et simulée |
"""
# Affichage du tableau dans la langue choisie.
st.markdown(TABLEAU_SOURCES_FR if tr("TABLEAU_SOURCES") == "TABLEAU_SOURCES" else tr("TABLEAU_SOURCES"))

# Rappel de l'emplacement lu (utile pour diagnostiquer un dashboard vide).
st.caption(
    tr(
        "Dossier de résultats lu : `{dossier}` (modifiable via la variable d'environnement IARD_OUTPUTS).",
        dossier=DOSSIER_RESULTATS.resolve(),
    )
)
