"""Chargement des résultats produits par les pipelines (`iard run` et `iard run-real`).

Principe : le tableau de bord ne recalcule aucun modèle. Il lit les artefacts versionnés
(tables CSV, metrics.json) écrits par les pipelines dans ``outputs/<run>/``. Cette séparation
« calcul / restitution » est celle d'une chaîne de production : le dashboard affiche toujours
un run identifié (version, commit, empreinte de config), donc auditable.
"""

# Annotations de type différées : permet d'écrire `Path | None` sur toutes les versions de Python >= 3.8.
from __future__ import annotations

# json : lecture du fichier metrics.json (métriques et métadonnées du run).
import json

# os : lecture de la variable d'environnement IARD_OUTPUTS (dossier des résultats, utile en Docker).
import os

# Path : manipulation des chemins indépendante du système (Windows / Linux).
from pathlib import Path

# pandas : les tables de résultats sont des CSV lus en DataFrame.
import pandas as pd

# streamlit : on utilise son cache pour ne pas relire les fichiers à chaque interaction.
import streamlit as st

# Traduction des libellés (français par défaut, anglais en option).
from outils.langue import tr

# Dossier racine des résultats : variable d'environnement si définie, sinon "outputs" (relatif au lancement).
DOSSIER_RESULTATS = Path(os.environ.get("IARD_OUTPUTS", "outputs"))

# Dossier des données brutes téléchargées par `iard data download` (utilisé pour les calculs interactifs).
DOSSIER_DONNEES = Path(os.environ.get("IARD_DATA", "data/raw"))


def liste_runs(prefixe: str = "") -> list[Path]:
    """Renvoie les runs terminés (ceux qui ont un metrics.json), du plus ancien au plus récent."""
    # Si le dossier de résultats n'existe pas encore (aucun pipeline lancé), on renvoie une liste vide.
    if not DOSSIER_RESULTATS.exists():
        return []
    # On garde les sous-dossiers dont le nom commence par le préfixe ET qui contiennent metrics.json :
    # un run interrompu n'a pas de metrics.json et ne doit jamais être affiché.
    runs = [
        p
        for p in DOSSIER_RESULTATS.iterdir()
        if p.is_dir() and p.name.startswith(prefixe) and (p / "metrics.json").exists()
    ]
    # Tri par date de modification du fichier de métriques : le dernier élément est le run le plus récent.
    return sorted(runs, key=lambda p: (p / "metrics.json").stat().st_mtime)


def run_simule() -> Path | None:
    """Dernier run du pipeline sur portefeuille MRP/Agri simulé (contient le fichier kpi_produit_exercice)."""
    # Un run simulé se reconnaît à sa table de KPI par produit et exercice.
    runs = [r for r in liste_runs() if (r / "tables" / "kpi_produit_exercice.csv").exists()]
    # On renvoie le plus récent, ou None si aucun run simulé n'existe.
    return runs[-1] if runs else None


def run_reel() -> Path | None:
    """Dernier run du pipeline sur données réelles (contient le profil annuel des sinistres graves)."""
    # Un run réel se reconnaît à la table des sinistres graves incendie (frecomfire).
    runs = [r for r in liste_runs() if (r / "tables" / "graves_incendie_entreprises_gpd.csv").exists()]
    # Plus récent ou None.
    return runs[-1] if runs else None


# st.cache_data : le résultat est mis en cache selon les arguments (chemin + nom) ; relu seulement si ceux-ci changent.
@st.cache_data(show_spinner=False)
def table(run: Path | None, nom: str) -> pd.DataFrame:
    """Lit une table de résultats ; renvoie un DataFrame vide si le run ou la table n'existe pas."""
    # Aucun run disponible : DataFrame vide, chaque page affiche alors un message explicatif.
    if run is None:
        return pd.DataFrame()
    # Chemin complet du CSV dans le dossier tables/ du run.
    chemin = Path(run) / "tables" / f"{nom}.csv"
    # Lecture si le fichier existe, sinon DataFrame vide (table non produite par cette version du pipeline).
    return pd.read_csv(chemin) if chemin.exists() else pd.DataFrame()


@st.cache_data(show_spinner=False)
def metriques(run: Path | None) -> dict:
    """Lit metrics.json (métriques de performance et traçabilité du run)."""
    # Pas de run : dictionnaire vide.
    if run is None:
        return {}
    # Lecture et décodage JSON (encodage UTF-8 explicite pour les accents sous Windows).
    return json.loads((Path(run) / "metrics.json").read_text(encoding="utf-8"))


@st.cache_data(show_spinner=False)
def sinistres_graves_bruts(nom: str) -> pd.DataFrame:
    """Charge les montants individuels frecomfire / frebiloss (pour les calculs interactifs d'écrêtement)."""
    # Correspondance entre le nom fonctionnel et le fichier parquet téléchargé.
    fichiers = {"incendie_entreprises": "frecomfire.parquet", "pertes_exploitation": "frebiloss.parquet"}
    # Chemin du fichier brut.
    chemin = DOSSIER_DONNEES / "casdatasets" / fichiers[nom]
    # Si les données brutes n'ont pas été téléchargées, on renvoie un DataFrame vide.
    if not chemin.exists():
        return pd.DataFrame()
    # Lecture du parquet (format colonne, rapide et typé).
    brut = pd.read_parquet(chemin)
    # On ne garde que l'année et le coût normé en k€ 2007 (comparables d'une année sur l'autre).
    return pd.DataFrame(
        {"annee": brut["Year"].astype(int), "charge_keur_2007": brut["ClaimCost2007"].astype(float)}
    )


def bandeau_run(run: Path | None, libelle: str) -> None:
    """Affiche la traçabilité du run lu : identifiant, version, commit et empreinte de configuration."""
    # Sans run, on n'affiche rien (la page affichera son propre message).
    if run is None:
        return
    # Lecture des métadonnées du run.
    m = metriques(run)
    # Légende discrète sous le titre : un résultat chiffré n'a de valeur que si l'on sait d'où il vient.
    st.caption(
        tr(
            "{libelle} · run **{run}** · version {version} · commit {commit} · config {config} · exécuté le {date}",
            libelle=tr(libelle),
            run=m.get("run_id", run.name),
            version=m.get("version", "?"),
            commit=m.get("git_sha", "?"),
            config=m.get("config_hash", "?"),
            date=m.get("date", "?"),
        )
    )


def message_absence(commande: str) -> None:
    """Message standard quand un résultat n'existe pas encore, avec la commande qui le produit."""
    # st.info : encadré bleu informatif (ce n'est pas une erreur, simplement une étape non faite).
    st.info(
        tr(
            "Résultats introuvables dans `{dossier}`. Lancez d'abord : `{commande}`",
            dossier=DOSSIER_RESULTATS,
            commande=commande,
        )
    )
