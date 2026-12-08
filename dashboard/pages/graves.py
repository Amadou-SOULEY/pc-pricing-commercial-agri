"""Sinistres graves d'entreprises (données réelles FFSA) : théorie des valeurs extrêmes.

Méthode « Peaks Over Threshold » : au-delà d'un seuil u assez élevé, les excès X − u suivent une loi de
Pareto généralisée GPD(ξ, σ) (théorème de Pickands–Balkema–de Haan).
* ξ > 0 : queue lourde (Pareto) ; si ξ ≥ 1 la moyenne est infinie, si ξ ≥ 0,5 la variance est infinie ;
* niveau de retour T ans : x_T = u + σ/ξ · ((T·λ_u)^ξ − 1), où λ_u est le nombre annuel de dépassements de u.
"""

# Annotations différées.
from __future__ import annotations

# numpy pour les calculs interactifs.
import numpy as np

# pandas pour construire les tables.
import pandas as pd

# Streamlit.
import streamlit as st

# Chargement.
from outils.chargement import bandeau_run, message_absence, run_reel, sinistres_graves_bruts, table

# Formats.
from outils.formats import nombre, pourcent

# Graphiques.
from outils.graphiques import BLEU, ORANGE, VIOLET, courbe

# Traduction des libellés et des tableaux (français par défaut, anglais en option).
from outils.langue import tableau, tr

# Titre.
st.title(tr("Sinistres graves d'entreprises"))

# Dernier run sur données réelles.
run = run_reel()
# Arrêt si absent.
if run is None:
    message_absence("iard data download   puis   iard run-real")
    st.stop()

# Traçabilité.
bandeau_run(run, "Données réelles FFSA (CASdatasets)")

# Choix du jeu de données.
with st.sidebar:
    # Intertitre.
    st.header(tr("Jeu de données"))
    # Incendie d'entreprises (MRP incendie) ou pertes d'exploitation (garantie PE de la MRP).
    jeu = st.radio(
        tr("Garantie"),
        ["incendie_entreprises", "pertes_exploitation"],
        format_func=lambda j: tr(
            {
                "incendie_entreprises": "Incendie d'entreprises (1982-1996)",
                "pertes_exploitation": "Pertes d'exploitation (1985-2000)",
            }[j]
        ),
    )

# Paramètres GPD estimés par le pipeline (models/large_losses.py::GPDTail).
gpd = table(run, f"graves_{jeu}_gpd").iloc[0]
# Seuil, forme, échelle et fréquence annuelle des dépassements.
u, xi, sigma, lam = gpd["seuil"], gpd["forme_xi"], gpd["echelle_sigma"], gpd["depassements_par_an"]

# ---------------------------------------------------------------- paramètres
# Quatre indicateurs.
c1, c2, c3, c4 = st.columns(4)
# Seuil u retenu (en k€ 2007).
c1.metric(tr("Seuil u"), f"{nombre(u)} k€")
# Indice de queue ξ, avec son intervalle bootstrap à 90 %.
c2.metric(
    tr("Forme ξ"),
    nombre(xi, 2),
    help=tr(
        "IC 90 % bootstrap : [{bas} ; {haut}]",
        bas=nombre(gpd["xi_ic90_bas"], 2),
        haut=nombre(gpd["xi_ic90_haut"], 2),
    ),
)
# Échelle σ.
c3.metric(tr("Échelle σ"), f"{nombre(sigma)} k€")
# Nombre moyen de dépassements par an (marché couvert par la FFSA).
c4.metric(tr("Dépassements / an"), nombre(lam, 1))
# Interprétation de ξ.
st.caption(
    tr(
        "ξ ≈ {xi} ≥ 0,5 : queue très lourde, variance théoriquement infinie. Un sinistre isolé peut représenter "
        "plusieurs années de charge : il faut écrêter et mutualiser.",
        xi=nombre(xi, 2),
    )
)

# ---------------------------------------------------------------- diagnostics du seuil
# Intertitre.
st.subheader(tr("Choix du seuil"))
# Deux colonnes : excès moyen et stabilité de ξ.
g1, g2 = st.columns(2)
# Fonction d'excès moyen e(u) = E[X − u | X > u] : linéaire croissante pour une GPD avec ξ > 0.
with g1:
    st.markdown(tr("**Fonction d'excès moyen**"))
    st.altair_chart(
        courbe(
            table(run, f"graves_{jeu}_exces_moyen"),
            "seuil",
            "exces_moyen",
            "Seuil (k€ 2007)",
            "Excès moyen (k€)",
            BLEU,
        ),
        use_container_width=True,
    )
    st.caption(tr("Linéaire et croissante au-delà du seuil : signature d'une queue de Pareto (ξ > 0)."))
# Stabilité de ξ estimé sur une grille de seuils.
with g2:
    st.markdown(tr("**Stabilité de ξ selon le seuil**"))
    st.altair_chart(
        courbe(
            table(run, f"graves_{jeu}_stabilite_forme"),
            "seuil",
            "forme_xi",
            "Seuil (k€ 2007)",
            "ξ estimé",
            ORANGE,
            ".3f",
        ),
        use_container_width=True,
    )
    st.caption(
        tr(
            "On retient un seuil à partir duquel ξ est stable : plus haut, la variance d'estimation augmente "
            "(moins de points)."
        )
    )

# ---------------------------------------------------------------- niveaux de retour
# Intertitre.
st.subheader(tr("Niveaux de retour"))
# Grille de périodes de retour de 2 à 200 ans.
periodes = np.array([2, 5, 10, 20, 50, 100, 200])
# Formule POT : x_T = u + σ/ξ · ((T·λ)^ξ − 1).
niveaux = u + sigma / xi * ((periodes * lam) ** xi - 1)
# Table pour le graphique.
rl = pd.DataFrame({"periode": periodes, "niveau_keur": niveaux})
# Courbe en abscisse logarithmique.
st.altair_chart(
    courbe(
        rl,
        "periode",
        "niveau_keur",
        "Période de retour (ans)",
        "Sinistre (k€ 2007)",
        VIOLET,
        ",.0f",
        echelle_log_x=True,
    ),
    use_container_width=True,
)
# Calculateur : période de retour choisie par l'utilisateur.
T = st.slider(tr("Période de retour (ans)"), 2, 500, 100)
# Niveau correspondant.
x_T = u + sigma / xi * ((T * lam) ** xi - 1)
# Résultat en M€.
st.metric(
    tr("Sinistre de période de retour {T} ans (échelle du marché)", T=T),
    tr("{montant} M€ (2007)", montant=nombre(x_T / 1000, 1)),
)
# Avertissement méthodologique.
st.caption(
    tr(
        "Échelle marché (toutes sociétés FFSA) : pour un assureur, λ est proportionnel à sa part de marché ; "
        "l'extrapolation au-delà de 2 à 3 fois la durée d'observation est très incertaine."
    )
)

# ---------------------------------------------------------------- écrêtement interactif
# Intertitre.
st.subheader(tr("Écrêtement et chargement de mutualisation"))
# Montants individuels (si les données brutes sont présentes localement).
x = (
    sinistres_graves_bruts(jeu)["charge_keur_2007"].to_numpy()
    if not sinistres_graves_bruts(jeu).empty
    else None
)
# Sans données brutes : on affiche la table pré-calculée.
if x is None:
    st.dataframe(tableau(table(run, f"graves_{jeu}_ecretement")), hide_index=True, use_container_width=True)
else:
    # Plafond choisi par quantile (plus parlant qu'un montant).
    q = st.slider(
        tr("Plafond d'écrêtement (quantile des sinistres)"), 0.80, 0.999, 0.99, 0.001, format="%.3f"
    )
    # Montant du plafond.
    plafond = float(np.quantile(x, q))
    # Charge au-delà du plafond rapportée à la charge écrêtée : E[(X − c)+] / E[min(X, c)].
    chargement = float(np.clip(x - plafond, 0, None).sum() / np.minimum(x, plafond).sum())
    # Part de la charge totale portée par les sinistres au-delà du plafond.
    part = float(np.clip(x - plafond, 0, None).sum() / x.sum())
    # Trois indicateurs.
    e1, e2, e3 = st.columns(3)
    # Plafond.
    e1.metric(tr("Plafond"), f"{nombre(plafond)} k€")
    # Chargement à appliquer à la prime pure écrêtée.
    e2.metric(tr("Chargement graves"), pourcent(chargement))
    # Concentration de la charge.
    e3.metric(tr("Part de la charge au-delà du plafond"), pourcent(part))
    # Lecture.
    st.caption(
        tr(
            "Les {part_sinistres} de sinistres les plus graves portent {part} de la charge : on modélise la prime "
            "pure sur les charges écrêtées (segmentation stable) et on mutualise l'excédent par un chargement "
            "uniforme de {chargement}.",
            part_sinistres=pourcent(1 - q, 1),
            part=pourcent(part),
            chargement=pourcent(chargement),
        )
    )

# Profil annuel (nombre, charge, maximum) : contrôle de cohérence des données.
with st.expander(tr("Profil annuel des sinistres")):
    st.dataframe(
        tableau(table(run, f"graves_{jeu}_profil_annuel")), hide_index=True, use_container_width=True
    )
