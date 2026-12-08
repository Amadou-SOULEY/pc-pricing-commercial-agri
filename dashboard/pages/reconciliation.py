"""Qualité des données et réconciliation base technique / comptabilité.

Règle de production : aucune étude tarifaire ne démarre tant que la base technique (contrats et
sinistres utilisés pour modéliser) n'est pas réconciliée avec la comptabilité. Un écart non expliqué
fausse directement le niveau du tarif (ex. un lot de sinistres manquant sous-estime le S/P).
"""

# Annotations différées.
from __future__ import annotations

# Streamlit pour l'affichage.
import streamlit as st

# Chargement des résultats.
from outils.chargement import bandeau_run, message_absence, run_simule, table

# Formats des nombres (selon la langue).
from outils.formats import pourcent

# Traduction des libellés et des tableaux (français par défaut, anglais en option).
from outils.langue import tableau, tr
from outils.langue import valeur as tr_valeur

# Titre de la page.
st.title(tr("Qualité des données & réconciliation"))

# Dernier run simulé (les données comptables n'existent que sur le portefeuille simulé).
run = run_simule()
# Arrêt propre si aucun run.
if run is None:
    message_absence("iard run --config configs/base.yaml")
    st.stop()

# Traçabilité.
bandeau_run(run, "Portefeuille simulé")

# ---------------------------------------------------------------- contrôles unitaires
# Intertitre.
st.subheader(tr("1. Contrôles de cohérence ligne à ligne"))
# Table produite par monitoring/reconciliation.py::data_quality_checks.
controles = table(run, "controles_qualite")
# Nombre de contrôles en échec.
nb_ko = int((controles["statut"] == "KO").sum())
# Bandeau vert si tout est conforme, rouge sinon.
(st.success if nb_ko == 0 else st.error)(
    tr("{ok} contrôle(s) conforme(s) sur {total}.", ok=len(controles) - nb_ko, total=len(controles))
)
# Détail des contrôles (sinistres orphelins, dates incohérentes, doublons, expositions hors [0, 1]…).
st.dataframe(tableau(controles), hide_index=True, use_container_width=True)

# ---------------------------------------------------------------- réconciliation
# Intertitre.
st.subheader(tr("2. Réconciliation base technique / comptabilité"))
# Table des écarts par produit, exercice et indicateur.
rec = table(run, "reconciliation")
# Tolérance réglable : 0,5 % par défaut (valeur de configs/base.yaml) ; on la rend interactive pour tester la sensibilité.
tolerance = st.slider(
    tr("Tolérance d'écart relatif"),
    0.0,
    0.03,
    0.005,
    0.001,
    format="%.3f",
    help=tr("|comptabilité - base technique| / comptabilité"),
)
# Recalcul du statut avec la tolérance choisie (le pipeline l'avait calculé avec la valeur de la config).
rec["statut"] = rec["ecart_relatif"].abs().gt(tolerance).map({True: "ÉCART", False: "OK"})
# Sélection des seules lignes en écart.
ecarts = rec[rec["statut"] == "ÉCART"]

# Trois indicateurs : nombre de contrôles, nombre d'écarts, plus gros écart relatif.
c1, c2, c3 = st.columns(3)
# Nombre total de comparaisons (produit x exercice x indicateur).
c1.metric(tr("Comparaisons"), len(rec))
# Nombre d'écarts au-delà de la tolérance.
c2.metric(tr("Écarts au-delà de la tolérance"), len(ecarts))
# Écart relatif maximal en valeur absolue.
c3.metric(tr("Écart relatif maximal"), pourcent(rec["ecart_relatif"].abs().max(), 2))

# Affichage des écarts à investiguer.
if ecarts.empty:
    # Rien à signaler.
    st.success(tr("Base technique et comptabilité réconciliées à la tolérance choisie."))
else:
    # Tableau des écarts, avec formats lisibles.
    st.dataframe(
        # Les valeurs textuelles (indicateur, statut) sont traduites ; les colonnes chiffrées sont
        # renommées par column_config ci-dessous.
        ecarts.assign(**{c: ecarts[c].map(tr_valeur) for c in ("indicateur", "statut") if c in ecarts}),
        column_config={
            "base_technique": st.column_config.NumberColumn(tr("Base technique"), format="%.0f"),
            "comptabilite": st.column_config.NumberColumn(tr("Comptabilité"), format="%.0f"),
            "ecart": st.column_config.NumberColumn(tr("Écart"), format="%.0f"),
            "ecart_relatif": st.column_config.NumberColumn(tr("Écart relatif"), format="percent"),
        },
        hide_index=True,
        use_container_width=True,
    )
    # Aide à l'interprétation, par type d'indicateur.
    AIDE_FR = (
        "- **Charge de sinistres** plus élevée en comptabilité : lot de sinistres comptabilisé mais absent de la base technique.\n"
        "- **Primes acquises** plus faibles en comptabilité : annulations ou ristournes non répercutées dans la base technique.\n"
        "- Écarts d'arrondi inférieurs à 0,1 % : taxes, arrondis, décalages de date d'arrêté (non bloquants)."
    )
    # En anglais, le texte traduit est rangé sous la clé AIDE_ECARTS.
    st.markdown(AIDE_FR if tr("AIDE_ECARTS") == "AIDE_ECARTS" else tr("AIDE_ECARTS"))

# ---------------------------------------------------------------- vue complète
# Volet repliable avec l'intégralité des comparaisons, pour l'audit.
with st.expander(tr("Voir toutes les comparaisons")):
    # Tableau complet.
    st.dataframe(tableau(rec), hide_index=True, use_container_width=True)
