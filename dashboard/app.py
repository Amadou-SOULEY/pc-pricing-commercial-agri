"""Point d'entrée du tableau de bord : configuration générale et navigation entre les pages.

Lancement (depuis la racine du projet, environnement virtuel activé) :

    streamlit run dashboard/app.py

Chaque page est un script indépendant du dossier ``dashboard/pages/`` ; ce fichier ne fait que
déclarer la navigation (API ``st.navigation``, Streamlit >= 1.36).
"""

# Annotations différées.
from __future__ import annotations

# streamlit : framework web Python, une page = un script exécuté de haut en bas à chaque interaction.
import streamlit as st

# Configuration de la page : DOIT être le premier appel Streamlit du script.
st.set_page_config(
    # Titre de l'onglet du navigateur.
    page_title="Pilotage technique IARD Pro & Agri",
    # Icône de l'onglet.
    page_icon="📊",
    # Mise en page pleine largeur : les tableaux actuariels sont larges.
    layout="wide",
    # Barre latérale ouverte au démarrage (elle contient la navigation et les filtres).
    initial_sidebar_state="expanded",
)

# Déclaration des pages, regroupées par thème métier (les clés deviennent des intertitres du menu).
navigation = st.navigation(
    {
        # Page d'accueil : présentation, sources, état des résultats.
        "Présentation": [st.Page("pages/accueil.py", title="Accueil", icon="🏠", default=True)],
        # Missions « Piloter la rentabilité technique ».
        "Pilotage de la rentabilité": [
            st.Page("pages/rentabilite.py", title="Rentabilité technique (S/P)", icon="📈"),
            st.Page("pages/reconciliation.py", title="Qualité & réconciliation", icon="🧮"),
            st.Page("pages/antiselection.py", title="Anti-sélection & dérives", icon="🧭"),
        ],
        # Missions « Sophistiquer la tarification » et « Innover grâce à la data ».
        "Tarification": [
            st.Page("pages/modeles.py", title="Modèles tarifaires", icon="🧠"),
            st.Page("pages/cotation.py", title="Cotation d'un risque", icon="🧾"),
        ],
        # Missions « Analyser les risques climatiques » et sinistres graves.
        "Risques extrêmes": [
            st.Page("pages/graves.py", title="Sinistres graves (EVT)", icon="🔥"),
            st.Page("pages/climat.py", title="Risques climatiques", icon="🌪️"),
        ],
    }
)

# Exécution de la page choisie par l'utilisateur dans le menu.
navigation.run()
