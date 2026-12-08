"""Langue de l'interface : français (par défaut) ou anglais.

Ordre de priorité :
1. le choix fait dans la barre latérale (sélecteur affiché par ``app.py``, mémorisé dans la session) ;
2. la variable d'environnement ``IARD_LANG`` (``fr`` ou ``en``), utile pour lancer directement en anglais :
   ``$env:IARD_LANG="en"; streamlit run dashboard/app.py`` ;
3. le français.

Les calculs ne dépendent jamais de la langue : seuls les textes affichés changent.
"""

# Annotations différées.
from __future__ import annotations

# os : lecture de la variable d'environnement IARD_LANG.
import os

# pandas : traduction des en-têtes et des valeurs des tableaux affichés.
import pandas as pd

# streamlit : la langue choisie est conservée dans st.session_state (mémoire de la session navigateur).
import streamlit as st

# Dictionnaires de traduction (textes, colonnes, valeurs).
from outils.traductions import COLONNES_EN, EN, VALEURS_EN

# Langues proposées : code -> libellé affiché dans le sélecteur.
LANGUES = {"fr": "Français", "en": "English"}


def langue_par_defaut() -> str:
    """Langue de départ : variable d'environnement IARD_LANG si elle est valide, sinon le français."""
    # Valeur de la variable, en minuscules (« EN » est accepté).
    choix = os.environ.get("IARD_LANG", "fr").lower()
    # Une valeur inconnue retombe sur le français plutôt que de provoquer une erreur.
    return choix if choix in LANGUES else "fr"


def langue() -> str:
    """Langue active : celle choisie dans la barre latérale, sinon la langue par défaut."""
    # st.session_state n'existe que pendant l'exécution d'une page : hors Streamlit (tests unitaires des
    # formats, par exemple), on retombe sur la langue par défaut.
    try:
        choix = st.session_state.get("langue")
    except Exception:
        choix = None
    # Choix de la session s'il existe, sinon la langue par défaut.
    return choix or langue_par_defaut()


def tr(texte: str, **valeurs) -> str:
    """Traduit un texte français si l'interface est en anglais, puis remplit les emplacements {x}."""
    # En anglais, on cherche la traduction ; un texte absent du dictionnaire reste en français.
    modele = EN.get(texte, texte) if langue() == "en" else texte
    # Remplissage des emplacements nommés (ex. tr("Primes acquises {annee}", annee=2025)).
    return modele.format(**valeurs) if valeurs else modele


def valeur(v):
    """Traduit une valeur affichée (statut, canal, péril, secteur…) ; les nombres sont inchangés."""
    # Seules les chaînes connues sont traduites, et seulement en anglais.
    if langue() == "en" and isinstance(v, str):
        return VALEURS_EN.get(v, v)
    # Tout le reste est renvoyé tel quel.
    return v


def tableau(df: pd.DataFrame) -> pd.DataFrame:
    """Copie d'un tableau prête à l'affichage : en anglais, en-têtes et valeurs textuelles traduits."""
    # En français, le tableau est affiché tel quel (aucune copie inutile).
    if langue() != "en":
        return df
    # Renommage des colonnes connues.
    out = df.rename(columns=COLONNES_EN)
    # Traduction des cellules textuelles (statuts, canaux, périls…).
    for col in out.columns:
        # Colonnes de texte uniquement (type objet ou chaîne).
        if out[col].dtype == object or pd.api.types.is_string_dtype(out[col]):
            out[col] = out[col].map(valeur)
    # Tableau traduit.
    return out


def selecteur_langue() -> None:
    """Sélecteur de langue en haut de la barre latérale (appelé une seule fois, par app.py)."""
    # Codes de langue dans l'ordre d'affichage.
    codes = list(LANGUES)
    # Bouton radio horizontal ; key="langue" range la valeur choisie dans st.session_state["langue"].
    st.sidebar.radio(
        "Langue / Language",
        codes,
        index=codes.index(langue_par_defaut()),
        format_func=LANGUES.get,
        key="langue",
        horizontal=True,
    )
