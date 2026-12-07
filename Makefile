# Raccourcis (Linux / macOS / WSL). Sous Windows PowerShell : scripts/run.ps1 <cible>
.PHONY: install data data-meteo real simulated test lint api dashboard docker clean

install:
	pip install -e ".[api,dashboard,data,dev]"
	pre-commit install

data:                ## CASdatasets + GASPAR Cat Nat + communes
	iard data download

data-meteo:          ## + rafales Météo-France (départements atlantiques par défaut)
	iard data download --skip-gaspar --meteo 29 22 56 35 44 85 17 33 40 64 50 14 76 80 62 59

real:                ## pipeline données réelles -> outputs/reel-*/rapport_donnees_reelles.html
	iard run-real

simulated:           ## pipeline portefeuille MRP/Agri simulé -> outputs/<run>/rapport.html
	iard run --config configs/base.yaml

test:
	pytest --cov --cov-report=term-missing

lint:
	ruff check src tests && ruff format --check src tests

api:
	uvicorn iard_pricing.api.app:app --reload --port 8000

dashboard:
	streamlit run dashboard/app.py

docker:
	docker compose up --build

clean:
	rm -rf outputs .cache .pytest_cache .ruff_cache
