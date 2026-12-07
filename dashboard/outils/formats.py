"""Formats d'affichage à la française (espace insécable pour les milliers, virgule décimale)."""

# Annotations différées (cohérence avec le reste du projet).
from __future__ import annotations

# math : test de valeur manquante (NaN) sans dépendre de pandas.
import math

# Espace fine insécable : séparateur de milliers typographique français.
_ESPACE = " "


def _est_vide(x: float | None) -> bool:
    """Vrai si la valeur est absente (None) ou non numérique (NaN)."""
    # None ou NaN sont affichés par un tiret plutôt que par « nan ».
    return x is None or (isinstance(x, float) and math.isnan(x))


def nombre(x: float | None, decimales: int = 0) -> str:
    """12345.6 -> '12 346' ; avec decimales=2 -> '12 345,60'."""
    # Valeur absente : tiret cadratin.
    if _est_vide(x):
        return "—"
    # Format anglo-saxon d'abord (virgule = milliers, point = décimales)…
    brut = f"{x:,.{decimales}f}"
    # …puis permutation : virgule -> espace fine, point -> virgule.
    return brut.replace(",", _ESPACE).replace(".", ",")


def euros(x: float | None, unite: str = "€") -> str:
    """Montant arrondi à l'unité, suivi de l'unité (ex. '1 234 €')."""
    # Délègue le formatage du nombre puis ajoute l'unité.
    return "—" if _est_vide(x) else f"{nombre(x)} {unite}"


def millions(x: float | None) -> str:
    """Montant en millions d'euros avec une décimale (ex. '34,1 M€')."""
    # Division par 1e6 puis une décimale.
    return "—" if _est_vide(x) else f"{nombre(x / 1e6, 1)} M€"


def pourcent(x: float | None, decimales: int = 1) -> str:
    """Taux (0.734) -> '73,4 %' (espace insécable avant % selon la typographie française)."""
    # Le taux est multiplié par 100 avant formatage.
    return "—" if _est_vide(x) else f"{nombre(100 * x, decimales)}{_ESPACE}%"


def points(x: float | None) -> str:
    """Écart de taux en points de pourcentage, signé (ex. '+2,3 pts')."""
    # Signe explicite : une hausse de S/P doit se lire immédiatement.
    if _est_vide(x):
        return "—"
    # Conversion en points (x 100) avec signe.
    signe = "+" if x >= 0 else "−"
    # Valeur absolue formatée, précédée du signe.
    return f"{signe}{nombre(abs(100 * x), 1)} pts"
