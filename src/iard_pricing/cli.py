"""Interface en ligne de commande : ``iard <commande>``.

Exemples ::

    iard simulate --config configs/base.yaml --out data/simulated
    iard run --config configs/base.yaml --data data/simulated
    iard quote --product mrp --json exemple.json
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

log = logging.getLogger("iard")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="iard", description="Tarification IARD Pro & Agri")
    sub = parser.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("simulate", help="Génère le portefeuille simulé (parquet)")
    s.add_argument("--config", default="configs/base.yaml")
    s.add_argument("--out", default="data/simulated")
    r = sub.add_parser("run", help="Exécute le pipeline complet")
    r.add_argument("--config", default="configs/base.yaml")
    r.add_argument("--data", default=None, help="Répertoire de données parquet (sinon simulation)")
    r.add_argument("--name", default=None, help="Identifiant du run")
    rr = sub.add_parser("run-real", help="Pipeline sur données réelles (freMTPL2, FFSA, open data)")
    rr.add_argument("--config", default="configs/base.yaml")
    rr.add_argument("--raw", default="data/raw")
    rr.add_argument("--name", default=None)
    rr.add_argument("--skip-pricing", action="store_true", help="Ne refait pas la partie freMTPL2 (longue)")
    rr.add_argument("--export-bases", action="store_true", help="Exporte les bases en CSV pour SAS / R")
    rr.add_argument(
        "--lang",
        choices=["fr", "en"],
        default="fr",
        help="Langue du rapport et des graphiques (fr par défaut)",
    )
    rr.add_argument(
        "--annotate",
        action="store_true",
        help="Produit aussi un rapport annoté privé (commentaires de notes_privees/, non publiés)",
    )
    dl = sub.add_parser("data", help="Téléchargement des données réelles")
    dl.add_argument("action", choices=["download"])
    dl.add_argument("--raw", default="data/raw")
    dl.add_argument(
        "--meteo",
        nargs="*",
        default=None,
        help="Départements Météo-France (ex. 29 33 44 85) ; 'all' = métropole (plusieurs Go)",
    )
    dl.add_argument("--skip-gaspar", action="store_true")
    q = sub.add_parser("quote", help="Cote un risque avec le dernier tarif")
    q.add_argument("--product", choices=["mrp", "agri"], required=True)
    q.add_argument("--json", required=True, help="Fichier JSON décrivant le risque")
    q.add_argument("--outputs", default="outputs")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO, format="%(asctime)s %(levelname)s %(message)s"
    )

    from iard_pricing.config import load_config

    if args.cmd == "simulate":
        from iard_pricing.data.io import save_tables
        from iard_pricing.data.simulate import simulate_world

        save_tables(simulate_world(load_config(args.config)).tables(), args.out)
        print(f"Tables écrites dans {args.out}")
    elif args.cmd == "run":
        from iard_pricing.pipeline import run_pipeline

        art = run_pipeline(load_config(args.config), args.data, args.name)
        print(f"Rapport : {art.run_dir / 'rapport.html'}")
    elif args.cmd == "run-real":
        from iard_pricing.pipeline_real import run_real

        art = run_real(
            load_config(args.config),
            args.raw,
            args.name,
            args.skip_pricing,
            args.export_bases,
            args.lang,
            args.annotate,
        )
        print(f"Rapport : {art.run_dir / art.metrics['rapport']}")
        if args.annotate:
            print(f"Rapport annoté (privé) : {art.run_dir / art.metrics['rapport_annote']}")
    elif args.cmd == "data":
        from iard_pricing.data.sources import casdatasets, opendata

        raw = Path(args.raw)
        print("CASdatasets :", [p.name for p in casdatasets.download(raw_dir=raw / "casdatasets")])
        if not args.skip_gaspar:
            # Les sources open data changent sans préavis : un échec est signalé mais n'interrompt pas
            # le reste du téléchargement (le pipeline réel saute simplement l'analyse correspondante).
            for label, fetch in (
                ("GASPAR", opendata.download_gaspar),
                ("Communes", opendata.download_communes),
            ):
                try:
                    print(f"{label} :", fetch(raw / "opendata"))
                except Exception as exc:  # noqa: BLE001 - toute erreur réseau ou de format
                    log.warning("%s non téléchargé : %s", label, exc)
        if args.meteo is not None:
            deps = opendata.METRO_DEPARTMENTS if args.meteo in (["all"], []) else args.meteo
            try:
                files = opendata.download_meteo(deps, raw / "opendata" / "meteofrance")
                print("Météo-France :", len(files), "fichiers")
            except Exception as exc:  # noqa: BLE001
                log.warning("Météo-France non téléchargé : %s", exc)
    elif args.cmd == "quote":
        from iard_pricing.api.service import QuoteService

        svc = QuoteService.from_outputs(args.outputs)
        print(
            json.dumps(
                svc.quote(args.product, json.loads(Path(args.json).read_text())), indent=2, ensure_ascii=False
            )
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
