"""Téléchargement des données publiques françaises de risques naturels et de climat.

* **GASPAR – arrêtés de catastrophe naturelle** (Ministère de la Transition écologique, data.gouv.fr) :
  un arrêté par commune et par événement depuis 1982, avec le péril reconnu.
* **Communes** (API Découpage administratif, geo.api.gouv.fr) : code INSEE, centroïde, population.
* **Météo-France – données climatologiques de base quotidiennes** (data.gouv.fr) : par département,
  rafale maximale instantanée ``FXI`` (m/s) par station et par jour, depuis 1950.

Les ressources sont résolues via l'API data.gouv.fr (``/api/1/datasets/<id>/``) plutôt que par URL
figée : les fichiers sont régulièrement renommés lors des mises à jour.
"""

from __future__ import annotations

import gzip
import logging
import re
import shutil
import zipfile
from pathlib import Path

import httpx
import pandas as pd

log = logging.getLogger(__name__)

DATAGOUV_API = "https://www.data.gouv.fr/api/1/datasets/{id}/"
GASPAR_DATASET = "536995eea3a729239d20486b"  # Base GASPAR
METEO_DATASET = "donnees-climatologiques-de-base-quotidiennes"
GEO_API = "https://geo.api.gouv.fr/communes"
METRO_DEPARTMENTS = [f"{i:02d}" for i in range(1, 96) if i != 20] + ["2A", "2B"]

# Normalisation des intitulés de colonnes GASPAR (les noms varient selon les millésimes).
# Chaque liste commence par le nom canonique, puis les variantes connues : ancien format (« cod_commune »,
# « dat_deb »...) et format Géorisques diffusé depuis fin 2026 (« code_commune », « id_gaspar »...).
GASPAR_COLUMNS = {
    "code_insee": ["code_insee", "cod_commune", "code_commune", "cod_insee", "insee"],
    "commune": ["commune", "lib_commune", "libelle_commune", "nom_commune"],
    "code_catnat": ["code_catnat", "cod_nat_catnat", "code_national_catnat", "num_catnat", "id_gaspar"],
    "libelle_risque": ["libelle_risque", "lib_risque_jo", "libelle_risque_jo", "lib_risque"],
    "date_debut": ["date_debut", "dat_deb", "date_debut_evt", "dat_debut_evt"],
    "date_fin": ["date_fin", "dat_fin", "date_fin_evt", "dat_fin_evt"],
    "date_arrete": [
        "date_arrete",
        "dat_pub_arrete",
        "date_publication_arrete",
        "dat_arrete",
        "date_signature_arrete",
    ],
}


def _client() -> httpx.Client:
    return httpx.Client(timeout=300, follow_redirects=True, headers={"User-Agent": "iard-pricing/1.0"})


def _stream_to(url: str, target: Path) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(target.suffix + ".part")
    with _client() as c, c.stream("GET", url) as r:
        r.raise_for_status()
        with tmp.open("wb") as fh:
            for chunk in r.iter_bytes():
                fh.write(chunk)
    tmp.replace(target)
    return target


def dataset_resources(dataset_id: str) -> list[dict]:
    with _client() as c:
        r = c.get(DATAGOUV_API.format(id=dataset_id))
        r.raise_for_status()
        return r.json()["resources"]


def pick_resource(
    resources: list[dict], pattern: str, formats: tuple[str, ...] = ("csv", "csv.gz", "gz", "zip")
) -> dict:
    """Choisit la ressource dont le titre/URL correspond au motif (la plus récente en cas d'égalité)."""
    rx = re.compile(pattern, re.IGNORECASE)
    cands = [
        r
        for r in resources
        if rx.search(f"{r.get('title', '')} {r.get('url', '')}")
        and (r.get("format") or "").lower() in formats
    ]
    if not cands:
        titles = [r.get("title") for r in resources][:20]
        raise LookupError(f"Aucune ressource ne correspond à {pattern!r}. Exemples : {titles}")
    return sorted(cands, key=lambda r: r.get("last_modified") or "", reverse=True)[0]


# Motifs essayés dans l'ordre pour trouver la ressource GASPAR sur data.gouv.fr. Les intitulés changent
# au fil des mises à jour : une ressource « catnat » dédiée existait, elle a été remplacée fin 2026 par
# une archive unique intitulée « GASPAR » (déclarée « csv » mais qui est en réalité un zip).
GASPAR_PATTERNS = (r"cat.?nat", r"gaspar")
GASPAR_FORMATS = ("csv", "csv.gz", "gz", "zip", "")  # "" : format non renseigné par le producteur


def pick_gaspar_resource(resources: list[dict]) -> dict:
    """Choisit la ressource GASPAR en essayant chaque motif, en écartant la documentation (pages HTML)."""
    data = [r for r in resources if not re.search(r"documentation", r.get("title") or "", re.IGNORECASE)]
    for pattern in GASPAR_PATTERNS:
        try:
            return pick_resource(data, pattern, GASPAR_FORMATS)
        except LookupError:
            continue  # motif suivant
    titles = [r.get("title") for r in resources][:20]
    raise LookupError(f"Aucune ressource GASPAR exploitable. Ressources publiées : {titles}")


def extract_catnat(archive: Path, target: Path) -> Path:
    """Extrait d'une archive GASPAR le fichier des arrêtés Cat Nat (``catnat_gaspar.csv``).

    L'archive contient plusieurs tables (risques, PPR, DICRIM...) : on prend le membre dont le nom
    contient « catnat », à défaut le seul CSV présent.
    """
    with zipfile.ZipFile(archive) as zf:
        csvs = [n for n in zf.namelist() if n.lower().endswith(".csv")]
        catnat_members = [n for n in csvs if re.search(r"cat.?nat", Path(n).name, re.IGNORECASE)]
        if catnat_members:
            member = catnat_members[0]
        elif len(csvs) == 1:
            member = csvs[0]
        else:
            raise LookupError(f"Pas de fichier Cat Nat dans {archive.name} : {zf.namelist()}")
        log.info("GASPAR : extraction de %s", member)
        with zf.open(member) as src, target.open("wb") as dst:
            shutil.copyfileobj(src, dst)
    return target


def download_gaspar(out_dir: str | Path = "data/raw/opendata") -> Path:
    """Télécharge les arrêtés Cat Nat GASPAR et les écrit dans ``gaspar_catnat.csv``.

    Le type réel du fichier est lu dans ses premiers octets (« PK » = zip) plutôt que dans le format
    déclaré sur data.gouv.fr, qui n'est pas fiable.
    """
    out = Path(out_dir)
    res = pick_gaspar_resource(dataset_resources(GASPAR_DATASET))
    log.info("GASPAR : %s (%s)", res.get("title"), res["url"])
    raw = _stream_to(res["url"], out / "gaspar_brut.download")
    target = out / "gaspar_catnat.csv"
    with raw.open("rb") as fh:
        is_zip = fh.read(2) == b"PK"
    if is_zip:
        extract_catnat(raw, target)
        raw.unlink()
    else:
        raw.replace(target)
    for old in out.glob("gaspar_catnat.zip"):  # ancien format de sortie, évite un doublon
        old.unlink()
    return target


def read_gaspar(path: str | Path) -> pd.DataFrame:
    """Lit le fichier GASPAR (csv ou zip, séparateur auto) et normalise les colonnes."""
    df = pd.read_csv(path, sep=None, engine="python", dtype=str, encoding_errors="replace")
    lower = {c.lower().strip(): c for c in df.columns}
    rename = {}
    for canon, variants in GASPAR_COLUMNS.items():
        for v in variants:
            if v in lower:
                rename[lower[v]] = canon
                break
    df = df.rename(columns=rename)
    missing = {"code_insee", "libelle_risque", "date_debut"} - set(df.columns)
    if missing:
        raise ValueError(f"Colonnes GASPAR introuvables {missing} ; colonnes présentes : {list(df.columns)}")
    for c in ("date_debut", "date_fin", "date_arrete"):
        if c in df:
            df[c] = pd.to_datetime(df[c].str[:10], errors="coerce")
    df["code_insee"] = df["code_insee"].str.zfill(5)
    df["peril"] = classify_peril(df["libelle_risque"])
    return df.dropna(subset=["date_debut"])


def classify_peril(label: pd.Series) -> pd.Series:
    """Regroupe les libellés du Journal officiel en périls d'analyse."""
    s = label.fillna("").str.lower()
    rules = [
        ("secheresse", r"s[ée]cheresse|r[ée]hydratation"),
        ("submersion_marine", r"submersion|chocs m[ée]caniques li[ée]s [àa] l.action des vagues"),
        ("inondation", r"inondation|coul[ée]e|remont[ée]e de nappe|crue|ruissellement"),
        ("mouvement_terrain", r"mouvement|glissement|[ée]boulement|effondrement|affaissement"),
        ("vent_cyclonique", r"vent|cyclon|temp[êe]te"),
        ("seisme", r"s[ée]isme"),
    ]
    out = pd.Series("autre", index=label.index)
    for name, rx in reversed(rules):
        out = out.mask(s.str.contains(rx, regex=True), name)
    return out


def download_communes(out_dir: str | Path = "data/raw/opendata") -> Path:
    params = {
        "fields": "code,nom,centre,population,codeDepartement,codeRegion,surface",
        "format": "json",
        "geometry": "centre",
    }
    with _client() as c:
        r = c.get(GEO_API, params=params)
        r.raise_for_status()
        data = r.json()
    df = pd.DataFrame(
        [
            {
                "code_insee": d["code"],
                "commune": d["nom"],
                "departement": d.get("codeDepartement"),
                "code_region": d.get("codeRegion"),
                "population": d.get("population"),
                "surface_ha": d.get("surface"),
                "lon": (d.get("centre") or {}).get("coordinates", [None, None])[0],
                "lat": (d.get("centre") or {}).get("coordinates", [None, None])[1],
            }
            for d in data
        ]
    )
    path = Path(out_dir) / "communes.parquet"
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(path, index=False)
    return path


def download_meteo(
    departments: list[str], out_dir: str | Path = "data/raw/opendata/meteofrance"
) -> list[Path]:
    """Télécharge les fichiers quotidiens RR-T-Vent (historique + période récente) des départements demandés
    et n'en garde que les colonnes utiles (station, coordonnées, date, rafale FXI)."""
    resources = dataset_resources(METEO_DATASET)
    out = []
    for dep in departments:
        for period in ("previous", "latest"):
            try:
                res = pick_resource(
                    resources, rf"Q_{dep}_{period}.*RR-T-Vent", formats=("csv.gz", "gz", "csv")
                )
            except LookupError as exc:
                log.warning("Météo-France %s %s : %s", dep, period, exc)
                continue
            gz = _stream_to(res["url"], Path(out_dir) / f"Q_{dep}_{period}.csv.gz")
            df = pd.read_csv(
                gz,
                sep=";",
                usecols=["NUM_POSTE", "NOM_USUEL", "LAT", "LON", "AAAAMMJJ", "FXI"],
                dtype={"NUM_POSTE": str},
            )
            target = Path(out_dir) / f"fxi_{dep}_{period}.parquet"
            df.dropna(subset=["FXI"]).to_parquet(target, index=False)
            gz.unlink()
            out.append(target)
    return out


def read_meteo(directory: str | Path = "data/raw/opendata/meteofrance") -> pd.DataFrame:
    files = sorted(Path(directory).glob("fxi_*.parquet"))
    if not files:
        return pd.DataFrame()
    df = pd.concat([pd.read_parquet(f) for f in files], ignore_index=True).drop_duplicates(
        ["NUM_POSTE", "AAAAMMJJ"]
    )
    df["date"] = pd.to_datetime(df["AAAAMMJJ"].astype(str), format="%Y%m%d")
    df["rafale_kmh"] = df["FXI"] * 3.6
    return df.rename(columns={"NUM_POSTE": "station", "NOM_USUEL": "nom", "LAT": "lat", "LON": "lon"})[
        ["station", "nom", "lat", "lon", "date", "rafale_kmh"]
    ]


def unzip_if_needed(path: Path) -> Path:
    if path.suffix == ".gz":
        target = path.with_suffix("")
        with gzip.open(path, "rb") as src, target.open("wb") as dst:
            shutil.copyfileobj(src, dst)
        return target
    return path
