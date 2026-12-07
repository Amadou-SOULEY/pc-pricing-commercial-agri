# Equivalent Windows (PowerShell) du Makefile.  Usage : .\scripts\run.ps1 install | data | data-meteo | real | simulated | test | lint | api | dashboard | docker
param([Parameter(Mandatory = $true)][string]$Target)
$ErrorActionPreference = "Stop"
switch ($Target) {
  "install"    { python -m pip install -e ".[api,dashboard,data,dev]"; pre-commit install }
  "data"       { iard data download }
  "data-meteo" { iard data download --skip-gaspar --meteo 29 22 56 35 44 85 17 33 40 64 50 14 76 80 62 59 }
  "real"       { iard run-real }
  "simulated"  { iard run --config configs/base.yaml }
  "test"       { pytest --cov --cov-report=term-missing }
  "lint"       { ruff check src tests; ruff format --check src tests }
  "api"        { uvicorn iard_pricing.api.app:app --reload --port 8000 }
  "dashboard"  { streamlit run dashboard/app.py }
  "docker"     { docker compose up --build }
  default      { Write-Error "Cible inconnue : $Target" }
}
