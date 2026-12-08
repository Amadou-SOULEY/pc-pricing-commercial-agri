"""Rentabilité technique : primes, S/P attritionnel et climatique, fréquence, coût moyen, par axe d'analyse.

Définitions (vision exercice de survenance) :
* S/P = charge des sinistres / primes acquises ;
* fréquence = nombre de sinistres attritionnels / exposition (années-polices) ;
* coût moyen = charge attritionnelle / nombre de sinistres attritionnels ;
* attritionnel = hors événements climatiques ; climatique = tempête-grêle-neige et inondation.
"""

# Annotations différées.
from __future__ import annotations

# Altair pour assembler les graphiques.
import altair as alt

# Streamlit pour l'affichage.
import streamlit as st

# Chargement des résultats et bandeau de traçabilité.
from outils.chargement import bandeau_run, message_absence, run_simule, table

# Formats français.
from outils.formats import euros, millions, points, pourcent

# Graphiques partagés.
from outils.graphiques import ligne_seuil, sp_empile

# Traduction des libellés et des tableaux (français par défaut, anglais en option).
from outils.langue import tableau, tr, valeur

# Titre de la page.
st.title(tr("Rentabilité technique"))

# Dernier run du portefeuille simulé.
run = run_simule()
# Sans résultats, on s'arrête avec la commande à lancer.
if run is None:
    message_absence("iard run --config configs/base.yaml")
    st.stop()

# Traçabilité du run affiché.
bandeau_run(run, "Portefeuille simulé")

# Table des KPI par produit et exercice (produite par monitoring/profitability.py).
kpi = table(run, "kpi_produit_exercice")
# Table des KPI par produit, exercice et canal de distribution.
kpi_canal = table(run, "kpi_canal")

# ---------------------------------------------------------------- filtres (barre latérale)
# Les filtres sont regroupés dans la barre latérale, au-dessus de tous les graphiques.
with st.sidebar:
    # Intertitre des filtres.
    st.header(tr("Filtres"))
    # Choix du produit : MRP (professionnels) ou Agri (agricole).
    produit = st.radio(
        tr("Produit"),
        ["mrp", "agri"],
        format_func=lambda p: tr({"mrp": "Multirisque Pro", "agri": "Multirisque Agricole"}[p]),
    )
    # Bornes des exercices disponibles.
    annee_min, annee_max = int(kpi["annee"].min()), int(kpi["annee"].max())
    # Plage d'exercices analysée (curseur à deux poignées).
    debut, fin = st.slider(tr("Exercices"), annee_min, annee_max, (annee_min, annee_max))
    # Seuil d'alerte de S/P : au-delà, le segment détruit de la marge (frais + marge ~ 32 % des primes).
    seuil = st.slider(tr("Seuil d'alerte S/P"), 0.50, 1.00, 0.75, 0.01, format="%.2f")

# Application des filtres à la table produit x exercice.
k = kpi[(kpi["product"] == produit) & kpi["annee"].between(debut, fin)].sort_values("annee")
# Garde-fou : plage vide.
if k.empty:
    st.warning(tr("Aucun exercice dans la plage choisie."))
    st.stop()

# ---------------------------------------------------------------- indicateurs clés
# Dernier exercice de la plage et exercice précédent (pour les variations).
dernier = k.iloc[-1]
# S'il n'y a qu'un exercice, la variation n'est pas calculable.
precedent = k.iloc[-2] if len(k) > 1 else None

# Cinq indicateurs côte à côte.
c1, c2, c3, c4, c5 = st.columns(5)
# Primes acquises de l'exercice.
c1.metric(tr("Primes acquises {annee}", annee=int(dernier["annee"])), millions(dernier["primes_acquises"]))
# S/P total et sa variation en points ; delta_color="inverse" : une hausse du S/P s'affiche en rouge.
c2.metric(
    tr("S/P total"),
    pourcent(dernier["sp_total"]),
    points(dernier["sp_total"] - precedent["sp_total"]) if precedent is not None else None,
    delta_color="inverse",
)
# S/P attritionnel (le cœur du pilotage tarifaire, hors aléa climatique).
c3.metric(
    tr("S/P attritionnel"),
    pourcent(dernier["sp_attr"]),
    points(dernier["sp_attr"] - precedent["sp_attr"]) if precedent is not None else None,
    delta_color="inverse",
)
# Fréquence attritionnelle (sinistres par année-police).
c4.metric(tr("Fréquence attritionnelle"), pourcent(dernier["frequence_attr"], 2))
# Coût moyen d'un sinistre attritionnel.
c5.metric(tr("Coût moyen"), euros(dernier["cout_moyen_attr"]))

# ---------------------------------------------------------------- S/P par exercice
# Intertitre.
st.subheader(tr("S/P par exercice : attritionnel et climatique"))
# Barres empilées + ligne d'alerte, superposées (alt.layer).
st.altair_chart(alt.layer(sp_empile(k), ligne_seuil(seuil, tr("Seuil d'alerte"))), use_container_width=True)
# Lecture actuarielle : rappel de ce qu'il faut regarder.
st.caption(
    tr(
        "Lecture : la part climatique est volatile (événements) et se pilote par un chargement cat ; "
        "une hausse durable du S/P attritionnel signale une dérive du risque ou une inadéquation du tarif."
    )
)

# ---------------------------------------------------------------- décomposition fréquence x coût
# Deux colonnes : fréquence et coût moyen.
g1, g2 = st.columns(2)
# Fréquence par exercice (courbe).
with g1:
    # Intertitre.
    st.markdown(tr("**Fréquence attritionnelle**"))
    # Courbe simple ; la décomposition S/P = fréquence x coût / prime moyenne aide à diagnostiquer.
    st.line_chart(k.set_index("annee")["frequence_attr"], height=240)
# Coût moyen par exercice.
with g2:
    # Intertitre.
    st.markdown(tr("**Coût moyen attritionnel (€)**"))
    # Le coût moyen intègre l'inflation des sinistres (environ 3 % par an dans le simulé).
    st.line_chart(k.set_index("annee")["cout_moyen_attr"], height=240)

# ---------------------------------------------------------------- vision par canal
# Intertitre.
st.subheader(tr("S/P attritionnel par canal de distribution"))
# Filtre produit et exercices sur la table par canal.
kc = kpi_canal[(kpi_canal["product"] == produit) & kpi_canal["annee"].between(debut, fin)]
# Tableau croisé exercice x canal du S/P attritionnel.
pivot = kc.pivot_table(index="annee", columns="canal", values="sp_attr")
# Noms de canaux et d'axes dans la langue de l'interface (agent, courtier -> broker, direct).
pivot = pivot.rename(columns=valeur).rename_axis(index=tr("Exercice"), columns=tr("Canal"))
# Mise en forme conditionnelle : fond rouge pâle au-delà du seuil d'alerte.
st.dataframe(
    pivot.style.format("{:.1%}").map(lambda v: "background-color: #fde2e2" if v > seuil else ""),
    use_container_width=True,
)
# Commentaire : comment exploiter la vue canal.
st.caption(
    tr(
        "Un canal qui dérive seul (ex. le courtage) oriente vers une cause commerciale (mix, remises), "
        "pas vers le tarif dans son ensemble."
    )
)

# ---------------------------------------------------------------- alertes
# Intertitre.
st.subheader(tr("Segments en alerte"))
# Segments produit x exercice x canal au-dessus du seuil, avec un volume de primes significatif (crédibilité).
alertes = kc[(kc["sp_attr"] > seuil) & (kc["primes_acquises"] >= 250_000)]
# Affichage des alertes ou message de succès.
if alertes.empty:
    # Aucun segment au-dessus du seuil.
    st.success(tr("Aucun segment au-dessus du seuil sur la période."))
else:
    # Colonnes utiles, triées par S/P décroissant.
    st.dataframe(
        # tableau() traduit les en-têtes et les valeurs (canal) si l'interface est en anglais.
        tableau(
            alertes[["annee", "canal", "primes_acquises", "sp_attr", "sp_total"]].sort_values(
                "sp_attr", ascending=False
            )
        ),
        column_config={
            # Formats des colonnes : montants en euros, taux en pourcentage.
            "primes_acquises": st.column_config.NumberColumn(tr("Primes acquises"), format="%.0f €"),
            "sp_attr": st.column_config.NumberColumn(tr("S/P attritionnel"), format="percent"),
            "sp_total": st.column_config.NumberColumn(tr("S/P total"), format="percent"),
        },
        hide_index=True,
        use_container_width=True,
    )
