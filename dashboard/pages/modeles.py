"""Modèles tarifaires : comparaison GLM / GAM / GLM pénalisé (type Akur8) / GBM, relativités et diagnostics.

Critères de choix d'un modèle de tarification :
* **déviance** de validation (plus basse = meilleure adéquation, à comparer entre modèles d'une même base) ;
* **Gini** : capacité à classer les risques (0 = aléatoire) ; c'est ce qui crée l'avantage concurrentiel ;
* **prédit / observé** proche de 1 : le niveau global est juste ;
* **lisibilité** : un tarif doit être explicable (relativités) et implémentable dans le moteur de tarification.
"""

# Annotations différées.
from __future__ import annotations

# Altair.
import altair as alt

# Streamlit.
import streamlit as st

# Chargement.
from outils.chargement import bandeau_run, message_absence, run_reel, run_simule, table

# Graphiques.
from outils.graphiques import ORANGE, comparaison_relativites, courbe, lift, relativites

# Traduction des libellés et des tableaux (français par défaut, anglais en option).
from outils.langue import tableau, tr, valeur

# Titre.
st.title(tr("Modèles tarifaires"))

# Sources disponibles : données réelles freMTPL2 et portefeuille simulé (MRP, Agri).
sources = {}
# Run réel : préfixe des tables « auto » (freMTPL2 est une base RC automobile).
if run_reel() is not None and not table(run_reel(), "auto_frequence_metriques").empty:
    sources[tr("freMTPL2 — données réelles (677 991 contrats)")] = (run_reel(), "auto")
# Run simulé : un préfixe par produit.
if run_simule() is not None:
    sources[tr("MRP — portefeuille simulé")] = (run_simule(), "mrp")
    sources[tr("Agri — portefeuille simulé")] = (run_simule(), "agri")
# Aucun résultat : arrêt.
if not sources:
    message_absence("iard run-real   (ou)   iard run --config configs/base.yaml")
    st.stop()

# Choix de la base dans la barre latérale.
with st.sidebar:
    # Intertitre.
    st.header(tr("Base de modélisation"))
    # Sélecteur de source.
    choix = st.radio(tr("Source"), list(sources))
# Run et préfixe de tables correspondant.
run, p = sources[choix]
# Traçabilité.
bandeau_run(run, choix)

# Les noms de tables diffèrent légèrement entre pipeline réel et simulé : table de correspondance.
noms = {
    "freq": f"{p}_frequence_metriques",
    "cout": f"{p}_cout_metriques",
    "rel_glm": f"{p}_frequence_relativites_glm",
    "rel_pen": f"{p}_frequence_relativites_penalise",
    "parcimonie": "auto_parcimonie_penalise" if p == "auto" else f"{p}_frequence_parcimonie_penalise",
    "cv": "auto_chemin_cv_penalise" if p == "auto" else f"{p}_frequence_chemin_cv_penalise",
    "type3": "auto_type3" if p == "auto" else f"{p}_frequence_type3",
    "interactions": f"{p}_interactions_candidates",
    "importance": f"{p}_importance_gbm",
    "export": f"{p}_export_facteurs",
}

# Cinq onglets pour structurer la lecture, du plus synthétique au plus technique.
o1, o2, o3, o4, o5 = st.tabs(
    [tr(o) for o in ("Performance", "Relativités", "GLM pénalisé", "Diagnostics GBM", "Export tarif")]
)

# ---------------------------------------------------------------- onglet 1 : performance
with o1:
    # Intertitre.
    st.subheader(tr("Fréquence : comparaison sur l'échantillon de validation"))
    # Table des métriques de fréquence.
    freq = table(run, noms["freq"])
    # Affichage formaté ; la colonne produit (simulé) est masquée car redondante avec le filtre.
    st.dataframe(
        # Les noms de modèles sont traduits (penalise -> penalized) ; les en-têtes par column_config.
        freq.drop(columns=[c for c in ("produit",) if c in freq]).assign(
            modele=lambda d: d["modele"].map(valeur)
        ),
        column_config={
            "modele": tr("Modèle"),
            "deviance_poisson": st.column_config.NumberColumn(tr("Déviance Poisson"), format="%.4f"),
            "gini": st.column_config.NumberColumn("Gini", format="%.3f"),
            "predit_sur_observe": st.column_config.NumberColumn(tr("Prédit / observé"), format="%.3f"),
            "duree_s": st.column_config.NumberColumn(tr("Durée (s)"), format="%.1f"),
        },
        hide_index=True,
        use_container_width=True,
    )
    # Nature de la validation selon la base.
    st.caption(
        tr(
            "Validation : échantillon de 20 % tiré par contrat (freMTPL2, une seule année) · out-of-time "
            "2024-2025 (simulé, apprentissage jusqu'en 2023)."
        )
    )
    # Tables de lift de chaque modèle (si produites par le pipeline).
    lifts = {m: table(run, f"{p}_lift_{m}") for m in ("glm", "gam", "penalise", "gbm")}
    # On ne garde que les tables non vides.
    lifts = {m: t for m, t in lifts.items() if not t.empty}
    # Lift chart si disponible.
    if lifts:
        # Intertitre.
        st.markdown(
            tr(
                "**Lift chart** — un bon modèle a une courbe prédite qui suit l'observé et qui s'étale (forte pente) "
                "entre les déciles 1 et 10."
            )
        )
        # Graphique en panneaux.
        st.altair_chart(lift(lifts), use_container_width=False)
    # Intertitre coût moyen.
    st.subheader(tr("Coût moyen (charge écrêtée)"))
    # Table des métriques de coût moyen.
    st.dataframe(tableau(table(run, noms["cout"])), hide_index=True, use_container_width=True)
    # Lecture : le coût moyen est beaucoup moins segmentant que la fréquence.
    st.caption(
        tr(
            "Le Gini du coût moyen est faible : la sévérité est peu prévisible ; l'essentiel de la segmentation "
            "passe par la fréquence."
        )
    )

# ---------------------------------------------------------------- onglet 2 : relativités
with o2:
    # Table des relativités du GLM.
    rel = table(run, noms["rel_glm"])
    # Choix de la variable tarifaire.
    variable = st.selectbox(tr("Variable tarifaire"), list(dict.fromkeys(rel["variable"])))
    # Sous-table de la variable.
    sous = rel[rel["variable"] == variable]
    # Intertitre.
    st.subheader(tr("Relativités GLM — {variable}", variable=variable))
    # Barres + intervalles de confiance à 95 %.
    st.altair_chart(relativites(sous), use_container_width=True)
    # Lecture : intervalle qui contient 1 = modalité non significativement différente de la référence.
    st.caption(
        tr(
            "Barres d'erreur : IC à 95 %. Un intervalle qui contient 1 indique une modalité non distincte de la "
            "référence : candidate au regroupement."
        )
    )
    # Tests de significativité par variable (Type III).
    with st.expander(tr("Significativité des variables (tests du rapport de vraisemblance, Type III)")):
        # Tableau.
        st.dataframe(tableau(table(run, noms["type3"])), hide_index=True, use_container_width=True)

# ---------------------------------------------------------------- onglet 3 : GLM pénalisé
with o3:
    # Intertitre.
    st.subheader(tr("GLM pénalisé (lasso fusionné adaptatif) : regroupement automatique des modalités"))
    # Explication de la méthode en deux phrases.
    st.markdown(
        tr(
            "Pour une variable ordonnée, chaque coefficient mesure l'écart entre deux tranches voisines ; la "
            "pénalité L1 met à zéro les écarts non significatifs, ce qui **fusionne** les tranches. λ règle le "
            "compromis parcimonie / performance ; il est choisi par validation croisée (règle « 1 écart-type »)."
        )
    )
    # Chemin de validation croisée.
    cv = table(run, noms["cv"])
    # Deux colonnes : chemin et parcimonie.
    a, b = st.columns(2)
    # Graphique : déviance de CV en fonction du nombre de coefficients non nuls.
    with a:
        st.altair_chart(
            courbe(
                cv,
                "n_coef_non_nuls",
                "deviance",
                "Coefficients non nuls",
                "Déviance de validation croisée",
                ORANGE,
                ".5f",
            ),
            use_container_width=True,
        )
    # Tableau : nombre de niveaux distincts par variable après fusion.
    with b:
        st.dataframe(tableau(table(run, noms["parcimonie"])), hide_index=True, use_container_width=True)
    # Comparaison visuelle GLM vs pénalisé sur une variable.
    pen = table(run, noms["rel_pen"])
    # Variables communes aux deux modèles.
    communes = [v for v in dict.fromkeys(pen["variable"]) if v in set(rel["variable"])]
    # Sélecteur.
    v = st.selectbox(tr("Comparer GLM et GLM pénalisé sur"), communes, key="cmp")
    # Graphique groupé.
    st.altair_chart(comparaison_relativites(rel, pen, v), use_container_width=True)

# ---------------------------------------------------------------- onglet 4 : GBM
with o4:
    # Deux colonnes.
    a, b = st.columns(2)
    # Importance SHAP des variables.
    with a:
        # Intertitre.
        st.markdown(tr("**Importance des variables (SHAP moyen, échelle log)**"))
        # Table d'importance.
        imp = table(run, noms["importance"])
        # Barres horizontales triées.
        st.altair_chart(
            alt.Chart(imp)
            .mark_bar(color="#6a4ce2", size=14)
            .encode(
                x=alt.X("shap_moyen:Q", title=tr("|contribution SHAP| moyenne")),
                y=alt.Y("variable:N", sort="-x", title=None),
                tooltip=["variable:N", alt.Tooltip("shap_moyen:Q", format=".4f")],
            )
            .properties(height=320),
            use_container_width=True,
        )
    # Interactions candidates.
    with b:
        # Intertitre.
        st.markdown(tr("**Interactions que le GLM n'a pas captées**"))
        # Explication.
        st.caption(
            tr(
                "Part de la variance de log(GBM / GLM) expliquée par chaque couple de variables au-delà de leurs "
                "effets séparés. Un score élevé suggère d'ajouter l'interaction au GLM."
            )
        )
        # Tableau.
        st.dataframe(tableau(table(run, noms["interactions"])), hide_index=True, use_container_width=True)

# ---------------------------------------------------------------- onglet 5 : export
with o5:
    # Intertitre.
    st.subheader(tr("Tables de facteurs exportées pour le moteur de tarification"))
    # Table d'export (produit, composante, variable, modalité, facteur).
    export = table(run, noms["export"])
    # Aperçu.
    st.dataframe(tableau(export), hide_index=True, use_container_width=True, height=360)
    # Bouton de téléchargement CSV (séparateur ';' et décimale ',' : ouverture directe dans Excel en français).
    st.download_button(
        tr("Télécharger les facteurs (CSV pour Excel)"),
        export.to_csv(index=False, sep=";", decimal=",").encode("utf-8-sig"),
        file_name=f"facteurs_{p}.csv",
        mime="text/csv",
    )
