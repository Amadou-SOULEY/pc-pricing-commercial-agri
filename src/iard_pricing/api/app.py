"""API REST de cotation (FastAPI). Lancement : ``uvicorn iard_pricing.api.app:app``."""

from __future__ import annotations

import os
from functools import lru_cache

from fastapi import FastAPI, HTTPException

from iard_pricing import __version__
from iard_pricing.api.schemas import AgriRisk, MRPRisk
from iard_pricing.api.service import QuoteService

app = FastAPI(
    title="Tarification IARD Pro & Agri",
    version=__version__,
    description="Cotation MRP et Multirisque Agricole : prime pure, chargement cat, prime commerciale.",
)


@lru_cache(maxsize=1)
def service() -> QuoteService:
    return QuoteService.from_outputs(os.environ.get("IARD_OUTPUTS", "outputs"))


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "version": __version__}


@app.get("/model-info")
def model_info() -> dict:
    try:
        m = service().metadata
    except FileNotFoundError as exc:
        raise HTTPException(503, "Aucun tarif publié : lancez `iard run`") from exc
    return {k: m.get(k) for k in ("run_id", "version", "git_sha", "config_hash", "date")}


@app.post("/quote/mrp")
def quote_mrp(risk: MRPRisk) -> dict:
    return service().quote("mrp", risk.model_dump())


@app.post("/quote/agri")
def quote_agri(risk: AgriRisk) -> dict:
    return service().quote("agri", risk.model_dump())
