"""Données actuarielles réelles du package R CASdatasets (Dutang & Charpentier).

Les fichiers ``.rda`` sont téléchargés depuis le dépôt GitHub public du package, puis convertis en
parquet. Jeux utilisés :

* ``freMTPL2freq`` / ``freMTPL2sev`` : 677 991 contrats RC automobile français (une année d'observation),
  nombre de sinistres, exposition, variables tarifaires, et montants des sinistres. Référence de la
  littérature pour la tarification fréquence x coût (Noll, Salzmann & Wüthrich, 2018 ; Wüthrich & Merz).
* ``frecomfire`` : 9 613 sinistres **incendie de risques d'entreprises** en France, 1982-1996 (source FFSA),
  coûts normés en k€ 2007 -> sinistres graves de la MRP.
* ``frebiloss`` : 2 387 sinistres **pertes d'exploitation** en France, 1985-2000 (source FFSA), k€ 2007.

Licence : GPL (>= 2). Citer : Dutang C., Charpentier A. (2024). CASdatasets: Insurance datasets.
"""

from __future__ import annotations

import logging
from pathlib import Path

import httpx
import pandas as pd

log = logging.getLogger(__name__)
RAW_URL = "https://raw.githubusercontent.com/dutangc/CASdatasets/master/data/{name}.rda"
DATASETS = ("freMTPL2freq", "freMTPL2sev", "frecomfire", "frebiloss")


def download(
    names: tuple[str, ...] = DATASETS, raw_dir: str | Path = "data/raw/casdatasets", force: bool = False
) -> list[Path]:
    """Télécharge les .rda et les convertit en parquet (idempotent)."""
    import pyreadr  # dépendance optionnelle (extra "data")

    raw_dir = Path(raw_dir)
    raw_dir.mkdir(parents=True, exist_ok=True)
    out = []
    for name in names:
        target = raw_dir / f"{name}.parquet"
        if target.exists() and not force:
            out.append(target)
            continue
        rda = raw_dir / f"{name}.rda"
        log.info("Téléchargement CASdatasets/%s", name)
        with httpx.stream("GET", RAW_URL.format(name=name), timeout=300, follow_redirects=True) as r:
            r.raise_for_status()
            with rda.open("wb") as fh:
                for chunk in r.iter_bytes():
                    fh.write(chunk)
        df = next(iter(pyreadr.read_r(str(rda)).values()))
        for c in df.columns:  # facteurs R -> chaînes
            if isinstance(df[c].dtype, pd.CategoricalDtype):
                df[c] = df[c].astype(str)
        df.reset_index(drop=True).to_parquet(target, index=False)
        rda.unlink()
        out.append(target)
    return out


def load_fremtpl2(raw_dir: str | Path = "data/raw/casdatasets") -> tuple[pd.DataFrame, pd.DataFrame]:
    """Retourne (base contrats, base sinistres) aux noms de colonnes canoniques du package.

    Nettoyages standards de la littérature : exposition plafonnée à 1 an, nombre de sinistres plafonné à 4
    (quelques lignes aberrantes à 11-16 sinistres), sinistres rattachés à leur contrat.
    """
    raw_dir = Path(raw_dir)
    freq = pd.read_parquet(raw_dir / "freMTPL2freq.parquet")
    sev = pd.read_parquet(raw_dir / "freMTPL2sev.parquet")
    freq["IDpol"] = freq["IDpol"].astype(float).astype("int64")
    sev["IDpol"] = sev["IDpol"].astype(float).astype("int64")
    freq = freq.rename(columns={"ClaimNb": "nb_sinistres_declares", "Exposure": "exposition"})
    freq["exposition"] = freq["exposition"].clip(upper=1.0)
    agg = sev.groupby("IDpol").agg(nb_sinistres=("ClaimAmount", "size"), charge=("ClaimAmount", "sum"))
    freq = freq.join(agg, on="IDpol")
    # la base fréquence et la base coût ne sont pas parfaitement cohérentes (contrats sans montant) :
    # on retient les sinistres ayant un montant, pour que fréquence x coût = charge totale
    freq["nb_sinistres"] = freq["nb_sinistres"].fillna(0).clip(upper=4)
    freq["charge"] = freq["charge"].fillna(0.0)
    freq = freq.rename(columns=str.lower).rename(columns={"idpol": "policy_id"})
    sev = sev.rename(columns={"IDpol": "policy_id", "ClaimAmount": "charge"})
    sev = sev[sev["policy_id"].isin(freq["policy_id"])]
    return freq, sev


def load_frecomfire(raw_dir: str | Path = "data/raw/casdatasets") -> pd.DataFrame:
    df = pd.read_parquet(Path(raw_dir) / "frecomfire.parquet")
    return pd.DataFrame(
        {
            "annee": df["Year"].astype(int),
            "date_survenance": pd.to_datetime(df["OccurDate"]),
            "charge_keur_2007": df["ClaimCost2007"].astype(float),
        }
    )


def load_frebiloss(raw_dir: str | Path = "data/raw/casdatasets") -> pd.DataFrame:
    df = pd.read_parquet(Path(raw_dir) / "frebiloss.parquet")
    return pd.DataFrame(
        {
            "annee": df["Year"].astype(int),
            "date_survenance": pd.to_datetime(df["OccurDate"]),
            "charge_keur_2007": df["ClaimCost2007"].astype(float),
            "cout_total_keur_2007": df["TotalCost2007"].astype(float),
        }
    )
