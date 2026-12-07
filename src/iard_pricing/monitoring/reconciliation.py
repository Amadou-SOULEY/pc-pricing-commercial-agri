"""Réconciliation automatisée base technique <-> comptabilité, et contrôles de cohérence ligne à ligne."""

from __future__ import annotations

import pandas as pd


def reconcile(
    policies: pd.DataFrame, claims: pd.DataFrame, accounting: pd.DataFrame, tolerance: float
) -> pd.DataFrame:
    """Compare primes, charges et nombres de sinistres par produit x exercice.

    Statut ``ECART`` si l'écart relatif dépasse la tolérance : à investiguer avant toute étude tarifaire
    (lot de sinistres manquant, annulations non répercutées, périmètre…).
    """
    tech = (
        policies.groupby(["product", "annee"])
        .agg(primes_acquises=("prime_acquise", "sum"))
        .join(
            claims.groupby(["product", "annee"]).agg(
                charge_sinistres=("charge", "sum"), nb_sinistres=("claim_id", "count")
            )
        )
    )
    acc = accounting.set_index(["product", "annee"])[["primes_acquises", "charge_sinistres", "nb_sinistres"]]
    rows = []
    for metric in ("primes_acquises", "charge_sinistres", "nb_sinistres"):
        d = pd.DataFrame({"base_technique": tech[metric], "comptabilite": acc[metric]})
        d["ecart"] = d["comptabilite"] - d["base_technique"]
        d["ecart_relatif"] = d["ecart"] / d["comptabilite"]
        d["indicateur"] = metric
        rows.append(d.reset_index())
    out = pd.concat(rows, ignore_index=True)
    out["statut"] = out["ecart_relatif"].abs().gt(tolerance).map({True: "ECART", False: "OK"})
    return out[
        [
            "product",
            "annee",
            "indicateur",
            "base_technique",
            "comptabilite",
            "ecart",
            "ecart_relatif",
            "statut",
        ]
    ]


def data_quality_checks(policies: pd.DataFrame, claims: pd.DataFrame) -> pd.DataFrame:
    """Contrôles unitaires : sinistres orphelins, survenance hors période de garantie, doublons, montants."""
    keys = set(zip(policies["policy_id"], policies["annee"], strict=True))
    orphan = ~pd.Series(
        [(p, a) in keys for p, a in zip(claims["policy_id"], claims["annee"], strict=True)],
        index=claims.index,
    )
    checks = {
        "sinistres_sans_contrat": int(orphan.sum()),
        "sinistres_survenance_hors_exercice": int(
            (claims["date_survenance"].dt.year != claims["annee"]).sum()
        ),
        "declaration_avant_survenance": int((claims["date_declaration"] < claims["date_survenance"]).sum()),
        "charges_negatives": int((claims["charge"] < 0).sum()),
        "doublons_contrat_exercice": int(policies.duplicated(["policy_id", "annee"]).sum()),
        "expositions_invalides": int((~policies["exposition"].between(0, 1)).sum()),
    }
    return pd.DataFrame({"controle": list(checks), "nb_anomalies": list(checks.values())}).assign(
        statut=lambda d: d["nb_anomalies"].gt(0).map({True: "KO", False: "OK"})
    )
