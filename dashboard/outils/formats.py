"""Formats d'affichage des nombres, selon la langue de l'interface.

* français : espace fine insécable pour les milliers, virgule décimale, unité après (« 1 234 € », « 73,4 % ») ;
* anglais : virgule pour les milliers, point décimal, devise avant (« €1,234 », « 73.4% »).
"""

# Annotations différées (cohérence avec le reste du projet).
from __future__ import annotations

# math : test de valeur manquante (NaN) sans dépendre de pandas.
import math

# Langue active de l'interface (français par défaut).
from outils.langue import langue


def _anglais() -> bool:
    """Vrai si l'interface est en anglais."""
    return langue() == "en"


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
    # …conservé tel quel en anglais…
    if _anglais():
        return brut
    # …sinon permutation : virgule -> espace fine, point -> virgule.
    return brut.replace(",", _ESPACE).replace(".", ",")


def euros(x: float | None, unite: str = "€") -> str:
    """Montant arrondi à l'unité, suivi de l'unité (ex. '1 234 €')."""
    # Valeur absente : tiret.
    if _est_vide(x):
        return "—"
    # En anglais, la devise précède le montant (« €1,234 ») ; en français, elle le suit (« 1 234 € »).
    return f"{unite}{nombre(x)}" if _anglais() else f"{nombre(x)} {unite}"


def millions(x: float | None) -> str:
    """Montant en millions d'euros avec une décimale (ex. '34,1 M€')."""
    # Valeur absente : tiret.
    if _est_vide(x):
        return "—"
    # Division par 1e6 puis une décimale (« €34.1M » en anglais, « 34,1 M€ » en français).
    return f"€{nombre(x / 1e6, 1)}M" if _anglais() else f"{nombre(x / 1e6, 1)} M€"


def pourcent(x: float | None, decimales: int = 1) -> str:
    """Taux (0.734) -> '73,4 %' (espace insécable avant % selon la typographie française)."""
    # Valeur absente : tiret.
    if _est_vide(x):
        return "—"
    # Le taux est multiplié par 100 ; pas d'espace avant % en anglais.
    return f"{nombre(100 * x, decimales)}{'' if _anglais() else _ESPACE}%"


def points(x: float | None) -> str:
    """Écart de taux en points de pourcentage, signé (ex. '+2,3 pts')."""
    # Signe explicite : une hausse de S/P doit se lire immédiatement.
    if _est_vide(x):
        return "—"
    # Conversion en points (x 100) avec signe.
    signe = "+" if x >= 0 else "−"
    # Valeur absolue formatée, précédée du signe.
    return f"{signe}{nombre(abs(100 * x), 1)} pts"
