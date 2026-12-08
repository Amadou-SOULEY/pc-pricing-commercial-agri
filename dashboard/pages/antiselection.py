"""Anti-sélection et dérives du portefeuille.

Indicateur central : l'**adéquation tarifaire** = prime actuelle / prime technique du nouveau modèle.
* adéquation < 1 : le risque est sous-tarifé (il paie moins que son coût technique) ;
* sur un marché concurrentiel, les risques sous-tarifés **restent** et les nouveaux arrivent chez nous,
  les risques sur-tarifés **partent** : c'est l'anti-sélection, qui dégrade le S/P année après année.
"""

# Annotations différées.
from __future__ import annotations

# Altair pour superposer graphiques et repères.
import altair as alt

# pandas pour une petite table de repère.
import pandas as pd

# Streamlit.
import streamlit as st

# Chargement.
from outils.chargement import bandeau_run, message_absence, metriques, run_simule, table

# Formats.
from outils.formats import nombre, pourcent

# Graphiques et palette.
from outils.graphiques import BLEU, ROUGE, VERT_EAU, barres_deciles

# Traduction des libellés et des tableaux (français par défaut, anglais en option).
from outils.langue import tableau, tr, valeur

# Titre.
st.title(tr("Anti-sélection & dérives"))

# Dernier run simulé (les prix de marché n'existent que dans le simulé).
run = run_simule()
# Arrêt si absent.
if run is None:
    message_absence("iard run --config configs/base.yaml")
    st.stop()

# Traçabilité.
bandeau_run(run, "Portefeuille simulé")

# Choix du produit dans la barre latérale.
with st.sidebar:
    # Intertitre.
    st.header(tr("Filtres"))
    # Produit analysé.
    produit = st.radio(
        tr("Produit"),
        ["mrp", "agri"],
        format_func=lambda p: tr({"mrp": "Multirisque Pro", "agri": "Multirisque Agricole"}[p]),
    )

# ---------------------------------------------------------------- 1. signal d'anti-sélection
# Intertitre.
st.subheader(tr("1. Sélection par le prix"))
# Synthèse calculée par monitoring/antiselection.py::antiselection_signals.
s = metriques(run).get(f"{produit}_antiselection", {})
# Quatre indicateurs.
c1, c2, c3, c4 = st.columns(4)
# Corrélation de rang entre décile d'adéquation et part d'affaires nouvelles (négative = les AN vont aux sous-tarifés).
c1.metric(
    tr("Corr. affaires nouvelles / adéquation"), nombre(s.get("corr_affaires_nouvelles_vs_adequation"), 2)
)
# Corrélation de rang entre décile et résiliation (positive = les sur-tarifés partent).
c2.metric(tr("Corr. résiliation / adéquation"), nombre(s.get("corr_resiliation_vs_adequation"), 2))
# S/P des trois déciles les plus sous-tarifés.
c3.metric(tr("S/P déciles sous-tarifés"), pourcent(s.get("sp_deciles_sous_tarifes")))
# S/P des trois déciles les plus sur-tarifés.
c4.metric(tr("S/P déciles sur-tarifés"), pourcent(s.get("sp_deciles_sur_tarifes")))
# Verdict : alerte si les deux corrélations dépassent 0,5 en valeur absolue, dans le sens de l'anti-sélection.
if s.get("alerte_antiselection"):
    # Encadré rouge.
    st.error(
        tr(
            "Anti-sélection détectée : les affaires nouvelles se concentrent sur les risques sous-tarifés "
            "et les risques sur-tarifés résilient davantage."
        )
    )
else:
    # Encadré vert.
    st.success(tr("Pas de signal d'anti-sélection significatif."))

# Table par décile d'adéquation.
deciles = table(run, f"{produit}_antiselection_deciles")
# Deux graphiques côte à côte.
g1, g2 = st.columns(2)
# Part d'affaires nouvelles par décile.
with g1:
    st.markdown(tr("**Part d'affaires nouvelles**"))
    st.altair_chart(
        barres_deciles(deciles, "part_affaires_nouvelles", "Part d'affaires nouvelles", BLEU),
        use_container_width=True,
    )
# Taux de résiliation par décile.
with g2:
    st.markdown(tr("**Taux de résiliation à l'échéance**"))
    st.altair_chart(
        barres_deciles(deciles, "taux_resiliation", "Taux de résiliation", VERT_EAU), use_container_width=True
    )
# S/P écrêté par décile : la conséquence financière de la sélection.
st.markdown(tr("**S/P attritionnel écrêté par décile (charges as-if)**"))
# Ligne de repère à 68 % (= 1 - frais 28 % - marge 4 % : S/P d'équilibre du tarif).
repere = alt.Chart(pd.DataFrame({"y": [0.68]})).mark_rule(color=ROUGE, strokeDash=[6, 4]).encode(y="y:Q")
# Barres + repère.
st.altair_chart(
    barres_deciles(deciles, "sp_attr_ecrete", "S/P écrêté", BLEU) + repere, use_container_width=True
)
# Lecture.
st.caption(
    tr(
        "Repère rouge : S/P d'équilibre (1 − frais − marge = 68 %). Les déciles sous-tarifés le dépassent "
        "nettement : le nouveau tarif doit les redresser en priorité."
    )
)

# ---------------------------------------------------------------- 2. dérive du risque
# Intertitre.
st.subheader(tr("2. Dérive du risque : observé / attendu d'un modèle figé"))
# Explication de la méthode : on fige un modèle sur les premiers exercices et on suit A/E dans le temps.
st.caption(
    tr(
        "Le modèle est estimé sur les exercices antérieurs à la dérive puis figé. Un ratio A/E qui monte "
        "signale un risque qui se dégrade à caractéristiques égales."
    )
)
# Table A/E par exercice et canal.
ae = table(run, f"{produit}_ae_par_canal")
# Découpage de la clé "2023_courtier" en exercice et canal.
ae[["annee", "canal"]] = ae["seg"].str.split("_", n=1, expand=True)
# Nom du canal dans la langue de l'interface (courtier -> broker en anglais).
ae["canal"] = ae["canal"].map(valeur)
# Courbe A/E par canal, avec une couleur fixe par canal.
graphique = (
    alt.Chart(ae)
    .mark_line(point=alt.OverlayMarkDef(size=60, filled=True), strokeWidth=2)
    .encode(
        x=alt.X("annee:O", title=tr("Exercice")),
        y=alt.Y("a_sur_e:Q", title=tr("Observé / attendu"), scale=alt.Scale(zero=False)),
        color=alt.Color(
            "canal:N",
            # Domaine traduit pour que chaque canal garde sa couleur dans les deux langues.
            scale=alt.Scale(
                domain=[valeur(c) for c in ("agent", "courtier", "direct")], range=[BLEU, "#f47230", VERT_EAU]
            ),
            title=tr("Canal"),
        ),
        tooltip=[
            "annee:O",
            "canal:N",
            alt.Tooltip("a_sur_e:Q", format=".3f"),
            alt.Tooltip("observe:Q", format=",.0f"),
            alt.Tooltip("attendu:Q", format=",.0f"),
        ],
    )
    .properties(height=300)
)
# Ligne de référence A/E = 1.
reference = alt.Chart(pd.DataFrame({"y": [1.0]})).mark_rule(color="#666666").encode(y="y:Q")
# Affichage.
st.altair_chart(graphique + reference, use_container_width=True)

# Contrôle CUSUM sur le canal courtier (cumul des écarts au-delà d'une marge de tolérance).
cusum = table(run, f"{produit}_cusum_courtier")
# Volet repliable avec le détail.
with st.expander(tr("Carte de contrôle CUSUM — canal courtier")):
    # Explication du CUSUM.
    st.caption(
        tr(
            "CUSUM unilatéral : S_t = max(0, S_{t−1} + (A/E relatif − 1 − 2 %)). Alerte si S_t > 8 % : "
            "dérive persistante, pas un simple aléa d'une année."
        )
    )
    # Tableau.
    st.dataframe(tableau(cusum), hide_index=True, use_container_width=True)

# ---------------------------------------------------------------- 3. stabilité du mix
# Intertitre.
st.subheader(tr("3. Stabilité du mix des affaires nouvelles (PSI)"))
# Table PSI par exercice et variable.
psi = table(run, f"{produit}_psi_affaires_nouvelles")
# Carte de chaleur exercice x variable.
carte = (
    alt.Chart(psi)
    .mark_rect(stroke="white", strokeWidth=2)
    .encode(
        x=alt.X("annee:O", title=tr("Exercice")),
        y=alt.Y("variable:N", title=None),
        # Échelle séquentielle bleue (une seule teinte, du clair au foncé) pour une grandeur positive.
        color=alt.Color("psi:Q", scale=alt.Scale(scheme="blues"), title="PSI"),
        tooltip=["annee:O", "variable:N", alt.Tooltip("psi:Q", format=".3f"), "statut:N"],
    )
    .properties(height=320)
)
# Affichage.
st.altair_chart(carte, use_container_width=True)
# Seuils usuels du PSI.
st.caption(
    tr(
        "PSI = Σ (a − e)·ln(a/e). Repères usuels : < 0,10 stable · 0,10 à 0,25 vigilance · > 0,25 "
        "changement de population (le tarif doit être revalidé)."
    )
)
