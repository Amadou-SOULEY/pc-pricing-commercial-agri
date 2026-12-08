"""Graphiques interactifs (Altair) : infobulles au survol, palette fixe et accessible.

Règles appliquées partout :
* une couleur suit toujours la même entité (ex. GLM = bleu sur toutes les pages) ;
* un seul axe vertical par graphique (jamais de double échelle) ;
* chaque marque a une infobulle avec les valeurs exactes.
"""

# Annotations différées.
from __future__ import annotations

# Altair : grammaire de graphiques déclarative, intégrée nativement à Streamlit.
import altair as alt

# pandas : les données arrivent en DataFrame.
import pandas as pd

# Traduction des titres d'axes, légendes et infobulles.
from outils.langue import tr

# Palette catégorielle dans un ordre fixe (vérifiée pour les daltonismes courants).
BLEU, ORANGE, VERT_EAU, JAUNE, ROSE, VERT, VIOLET, ROUGE = (
    "#257de0",
    "#f47230",
    "#00b894",
    "#f2a600",
    "#ee7fac",
    "#008a17",
    "#6a4ce2",
    "#ec4647",
)
# Encre principale (texte, série « observé ») et gris secondaire (axes, références).
ENCRE, GRIS = "#191919", "#666666"
# Couleur attribuée à chaque modèle, identique sur toutes les pages.
COULEURS_MODELES = {"observe": ENCRE, "glm": BLEU, "gam": VERT_EAU, "penalise": ORANGE, "gbm": VIOLET}
# Libellés lisibles des modèles pour les légendes (traduits au moment de l'affichage par nom_modele).
NOMS_MODELES = {"observe": "Observé", "glm": "GLM", "gam": "GAM", "penalise": "GLM pénalisé", "gbm": "GBM"}


def nom_modele(code: str) -> str:
    """Libellé d'un modèle dans la langue de l'interface (ex. « penalise » -> « Penalized GLM »)."""
    return tr(NOMS_MODELES.get(code, code))


def _echelle(domaine: list[str], couleurs: list[str]) -> alt.Scale:
    """Échelle de couleurs explicite (domaine -> couleur), pour que la couleur suive l'entité."""
    # Associer explicitement chaque modalité à une couleur évite qu'un filtre ne repeigne les séries.
    return alt.Scale(domain=domaine, range=couleurs)


def sp_empile(df: pd.DataFrame, x: str = "annee") -> alt.Chart:
    """Barres empilées S/P attritionnel + S/P climatique par exercice, avec infobulle."""
    # Passage au format long : une ligne par (exercice, composante), attendu par Altair pour empiler.
    long = df.melt(id_vars=[x], value_vars=["sp_attr", "sp_cat"], var_name="composante", value_name="sp")
    # Libellés métier des composantes.
    attr, cat = tr("Attritionnel"), tr("Climatique")
    long["composante"] = long["composante"].map({"sp_attr": attr, "sp_cat": cat})
    # Barres : x = exercice (ordinal), y = S/P empilé, couleur = composante.
    return (
        alt.Chart(long)
        .mark_bar(size=28, cornerRadiusTopLeft=3, cornerRadiusTopRight=3)
        .encode(
            # Exercice en ordinal pour avoir une barre par année, sans années fractionnaires.
            x=alt.X(f"{x}:O", title=tr("Exercice")),
            # S/P en pourcentage ; stack=True empile attritionnel et climatique.
            y=alt.Y("sp:Q", title=tr("S/P"), axis=alt.Axis(format="%"), stack=True),
            # Couleurs fixes : bleu = attritionnel, orange = climatique.
            color=alt.Color("composante:N", scale=_echelle([attr, cat], [BLEU, ORANGE]), title=None),
            # Infobulle : exercice, composante, valeur au dixième de point.
            tooltip=[
                alt.Tooltip(f"{x}:O", title=tr("Exercice")),
                alt.Tooltip("composante:N", title=" "),
                alt.Tooltip("sp:Q", title=tr("S/P"), format=".1%"),
            ],
        )
        .properties(height=320)
    )


def ligne_seuil(seuil: float, titre: str) -> alt.Chart:
    """Ligne horizontale de référence (seuil d'alerte), à superposer à un graphique."""
    # Un DataFrame d'une ligne suffit à tracer une règle horizontale.
    return (
        alt.Chart(pd.DataFrame({"seuil": [seuil], "libelle": [titre]}))
        .mark_rule(color=ROUGE, strokeDash=[6, 4], size=1.5)
        .encode(
            y="seuil:Q",
            tooltip=[alt.Tooltip("libelle:N", title=tr("Repère")), alt.Tooltip("seuil:Q", format=".0%")],
        )
    )


def lift(df_lifts: dict[str, pd.DataFrame]) -> alt.Chart:
    """Lift chart : par décile de prédit, fréquence observée vs prédite, un panneau par modèle."""
    # On empile les tables de lift de chaque modèle en une seule table longue.
    morceaux = []
    # Pour chaque modèle disponible…
    for modele, t in df_lifts.items():
        # …on prend la fréquence observée et la fréquence prédite par décile.
        for col, serie in (("freq_observee", tr("Observé")), ("freq_predite", tr("Prédit"))):
            # Une ligne par décile, avec le modèle et la série (observé / prédit).
            morceaux.append(
                pd.DataFrame(
                    {
                        "decile": t["decile"],
                        "frequence": t[col],
                        "serie": serie,
                        "modele": nom_modele(modele),
                    }
                )
            )
    # Concaténation verticale de tous les morceaux.
    long = pd.concat(morceaux, ignore_index=True)
    # Courbes avec points : observé en noir, prédit en bleu.
    base = alt.Chart(long).encode(
        # Décile 1 = 10 % des expositions les moins risquées selon le modèle.
        x=alt.X("decile:O", title=tr("Décile de risque prédit (exposition égale)")),
        # Fréquence annuelle de sinistres.
        y=alt.Y("frequence:Q", title=tr("Fréquence annuelle"), axis=alt.Axis(format=".1%")),
        # Couleur selon la série.
        color=alt.Color("serie:N", scale=_echelle([tr("Observé"), tr("Prédit")], [ENCRE, BLEU]), title=None),
        # Infobulle complète.
        tooltip=["modele:N", "decile:O", "serie:N", alt.Tooltip("frequence:Q", format=".2%")],
    )
    # Ligne + points (taille 60 pour une cible de survol confortable), un panneau (facet) par modèle,
    # deux panneaux par ligne pour rester lisible sur un écran portable.
    return (
        (base.mark_line(strokeWidth=2) + base.mark_point(filled=True, size=60))
        .properties(width=330, height=240)
        .facet(facet=alt.Facet("modele:N", title=None), columns=2)
    )


def relativites(df: pd.DataFrame, avec_ic: bool = True) -> alt.Chart:
    """Relativités par modalité (référence = 1), avec intervalle de confiance à 95 % si disponible."""
    # Ordre d'affichage = ordre des modalités dans la table (ordre naturel des tranches).
    ordre = list(df["modalite"])
    # Barres de relativité.
    barres = (
        alt.Chart(df)
        .mark_bar(color=BLEU, size=22, cornerRadiusTopLeft=3, cornerRadiusTopRight=3)
        .encode(
            # Modalités dans l'ordre naturel (pas l'ordre alphabétique, faux pour des tranches numériques).
            x=alt.X("modalite:N", sort=ordre, title=None, axis=alt.Axis(labelAngle=-30)),
            # Relativité multiplicative ; la base 0 rend les écarts comparables visuellement.
            y=alt.Y("relativite:Q", title=tr("Relativité (référence = 1)")),
            # Infobulle : modalité, relativité, et poids de la modalité dans l'exposition si présent.
            tooltip=["modalite:N", alt.Tooltip("relativite:Q", format=".3f")]
            + ([alt.Tooltip("poids:Q", title=tr("Poids exposition"), format=".1%")] if "poids" in df else []),
        )
    )
    # Ligne de référence à 1 (modalité de référence).
    reference = alt.Chart(pd.DataFrame({"y": [1.0]})).mark_rule(color=GRIS).encode(y="y:Q")
    # Assemblage barres + référence.
    graphique = barres + reference
    # Ajout des intervalles de confiance (barres d'erreur) si la table les contient.
    if avec_ic and {"ic_bas", "ic_haut"} <= set(df.columns):
        # Barre d'erreur verticale entre ic_bas et ic_haut.
        ic = (
            alt.Chart(df)
            .mark_errorbar(color=ENCRE, ticks=True)
            .encode(x=alt.X("modalite:N", sort=ordre), y=alt.Y("ic_bas:Q", title=""), y2="ic_haut:Q")
        )
        # Superposition.
        graphique = graphique + ic
    # Hauteur fixe.
    return graphique.properties(height=300)


def comparaison_relativites(glm: pd.DataFrame, pen: pd.DataFrame, variable: str) -> alt.Chart:
    """Barres groupées GLM vs GLM pénalisé pour une variable (base = première modalité)."""
    # Morceaux à concaténer (un par modèle).
    morceaux = []
    # Pour chaque modèle et sa table de relativités…
    for nom, t in (("GLM", glm), (tr("GLM pénalisé"), pen)):
        # …on filtre la variable choisie…
        sous = t[t["variable"] == variable][["modalite", "relativite"]].copy()
        # …et on renormalise sur la première modalité pour que les deux modèles aient la même base.
        sous["relativite"] = sous["relativite"] / sous["relativite"].iloc[0]
        # Nom du modèle pour la couleur.
        sous["modele"] = nom
        # Ajout à la liste.
        morceaux.append(sous)
    # Table longue.
    long = pd.concat(morceaux, ignore_index=True)
    # Ordre naturel des modalités, repris du GLM.
    ordre = list(glm[glm["variable"] == variable]["modalite"])
    # Barres groupées (xOffset) : une barre par modèle dans chaque modalité.
    return (
        alt.Chart(long)
        .mark_bar(size=14)
        .encode(
            x=alt.X("modalite:N", sort=ordre, title=None, axis=alt.Axis(labelAngle=-30)),
            xOffset=alt.XOffset("modele:N"),
            y=alt.Y("relativite:Q", title=tr("Relativité (base = 1re modalité)")),
            color=alt.Color(
                "modele:N", scale=_echelle(["GLM", tr("GLM pénalisé")], [BLEU, ORANGE]), title=None
            ),
            tooltip=["modele:N", "modalite:N", alt.Tooltip("relativite:Q", format=".3f")],
        )
        .properties(height=300)
    )


def courbe(
    df: pd.DataFrame,
    x: str,
    y: str,
    titre_x: str,
    titre_y: str,
    couleur: str = BLEU,
    format_y: str = ",.0f",
    echelle_log_x: bool = False,
) -> alt.Chart:
    """Courbe simple avec points et infobulle (excès moyen, stabilité de xi, niveaux de retour…)."""
    # Échelle logarithmique optionnelle (périodes de retour, montants de sinistres graves).
    echelle = alt.Scale(type="log") if echelle_log_x else alt.Scale(zero=False)
    # Encodage commun à la ligne et aux points.
    base = alt.Chart(df).encode(
        x=alt.X(f"{x}:Q", title=tr(titre_x), scale=echelle),
        y=alt.Y(f"{y}:Q", title=tr(titre_y), scale=alt.Scale(zero=False)),
        tooltip=[
            alt.Tooltip(f"{x}:Q", title=tr(titre_x), format=",.0f"),
            alt.Tooltip(f"{y}:Q", title=tr(titre_y), format=format_y),
        ],
    )
    # Ligne de 2 px + points pleins.
    return (
        base.mark_line(color=couleur, strokeWidth=2) + base.mark_point(color=couleur, filled=True, size=50)
    ).properties(height=280)


def barres_deciles(
    df: pd.DataFrame, y: str, titre_y: str, couleur: str = BLEU, format_y: str = ".1%"
) -> alt.Chart:
    """Barres par décile d'adéquation tarifaire (décile 1 = risques les plus sous-tarifés)."""
    # Barres simples avec infobulle.
    return (
        alt.Chart(df)
        .mark_bar(color=couleur, size=22, cornerRadiusTopLeft=3, cornerRadiusTopRight=3)
        .encode(
            x=alt.X("decile_adequation:O", title=tr("Décile d'adéquation (1 = le plus sous-tarifé)")),
            y=alt.Y(f"{y}:Q", title=tr(titre_y), axis=alt.Axis(format=format_y)),
            tooltip=[
                alt.Tooltip("decile_adequation:O", title=tr("Décile")),
                alt.Tooltip("adequation_moyenne:Q", title=tr("Prime / prime technique"), format=".2f"),
                alt.Tooltip(f"{y}:Q", title=tr(titre_y), format=format_y),
            ],
        )
        .properties(height=280)
    )
