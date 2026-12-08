# Non-life pricing and technical steering — Commercial & Agricultural Property (P&C)

[🇫🇷 Version française](README.fr.md)

An end-to-end, production-grade project that reproduces the day-to-day work of a **P&C pricing actuary for
commercial and agricultural lines**: frequency × severity pricing (GLM, GAM, Akur8-style penalized GLM, GBM),
segmentation and geographic zoning from geocoding, enrichment with French open data (Géorisques, GASPAR natural
catastrophe decrees, Météo-France), per-peril climate risk analysis, large losses, and profitability steering
(loss ratio, automated reconciliation, adverse selection, renewal drift).

> **Data.** The project uses **real public data** wherever it exists. There is no public policy and claims database
> for commercial or agricultural property, so the profitability-steering part (premiums, market prices, renewals)
> runs on a **documented simulated portfolio** whose ground truth is known. Every result states its source.

| Building block | Data | Nature |
|---|---|---|
| Frequency × severity pricing | **freMTPL2**: 677,991 policies and 26,405 claims, France (CASdatasets) | **Real** (motor insurance: the method is the same for commercial property) |
| Commercial large losses | **frecomfire**: 9,613 commercial fire claims 1982-1996; **frebiloss**: 2,387 business interruption losses 1985-2000 (FFSA) | **Real** |
| Natural catastrophes | **GASPAR**: "Cat Nat" decrees by municipality since 1982 (data.gouv.fr); municipalities (geo.api.gouv.fr) | **Real** (downloaded, see below) |
| Windstorms | **Météo-France**: daily max wind gusts (FXI) by station since 1950 (meteo.data.gouv.fr) | **Real** (downloaded) |
| Address-level enrichment | **BAN** (geocoding), **Géorisques** API (Cat Nat, flood zones, clay shrink-swell) | **Real** (cached connectors) |
| Commercial + agricultural portfolio, premiums, market, accounting | Documented simulator (`data/simulate.py`) | **Simulated** |

---

## Mapping to the job description

The project was designed around an AXA France job offer for a *pricing actuary, commercial and agricultural P&C products*.

| Responsibility | What the project does | Where |
|---|---|---|
| **Refine pricing**, for new business and renewals | Poisson frequency and Gamma severity GLMs (exposure offset, most-exposed reference levels, confidence intervals, Type III tests); large-loss capping and loading; technical then commercial premium; renewal impact of the new tariff with ±15% capping and lapse elasticity | `models/glm.py`, `models/tariff.py` |
| **Segment portfolios**, improve the technical tariff | Geographic zoning: GLM residuals, Bühlmann-Straub credibility, spatial smoothing (haversine), classes; detection of interactions missing from the GLM using the GBM | `segmentation/zonier.py`, `models/gbm.py` |
| **Pricing modernisation tools** (rating engines), work with IT | Factor tables exported in rating-engine format, versioned quoting API, model registry (version, commit, config fingerprint), CI/CD | `models/tariff.py`, `api/`, `outputs/registry.json` |
| **New modelling techniques**, Big Data, Akur8 | GAM (splines), **Akur8-style penalized GLM** (adaptive fused lasso: automatic level grouping, λ chosen by cross-validation), LightGBM + SHAP; exact aggregation by rating cell to handle 680,000 rows | `models/penalized.py`, `models/gam.py` |
| **Geocoding, external data, data science** | BAN geocoding, Géorisques (Cat Nat, flood zones, clay), Météo-France (gusts), GASPAR decrees | `external/`, `data/sources/` |
| **Automate, reconcile, analyse** KPIs | Blocking data-quality checks, technical base vs accounting reconciliation with tolerance, KPIs (attritional / cat loss ratio, frequency, average cost) by axis, alerts | `monitoring/` |
| **Anticipate drift**, limit **adverse selection** | Price adequacy by decile (new business, lapses, loss ratio), mix PSI, frozen-model A/E by channel, CUSUM | `monitoring/antiselection.py`, `monitoring/drift.py` |
| **Climate risk** on long history, **per peril** (windstorm, flood) | Cat Nat decrees since 1982 by peril, events, return periods, municipal flood zoning; Météo-France gusts since 1950 (GEV, storm days); on the simulated book: calibrated vulnerability, as-if 1990-2025, AEP/OEP, cat loading | `climate/` |
| Excel, PowerPoint, **SAS, R, Python** | Python package; **SAS** `PROC GENMOD` replication; **R** `glm` cross-check; CSV exports | `sas/`, `r/` |
| Code, data, **good development practice** | `src/` package, YAML config validated by Pydantic, 72 tests (89% coverage), ruff, pre-commit, Linux + Windows CI, Docker, dev container | see "Engineering" |
| **Pass on knowledge**, mentor interns | Methodology notes, commented code, tests that double as examples | `docs/methodology.md` |

> Code comments are in French, the working language of the target team. The dashboard and the real-data report are
> available in English and French (`iard run-real --lang en`, language switch in the dashboard).

---

## Key results

**freMTPL2, real data (20% hold-out sample)**

| Frequency model | Poisson deviance | Gini | Predicted / observed |
|---|---|---|---|
| GLM (bands + zoning) | 0.2381 | 0.301 | 1.012 |
| GAM (splines) | 0.2381 | 0.305 | 1.012 |
| Akur8-style penalized GLM | 0.2381 | 0.300 | 1.012 |
| GBM (LightGBM) | **0.2343** | **0.335** | 1.013 |

- The penalized GLM matches the GLM with **45 levels instead of 63**: bands are grouped automatically.
- The gap to the GBM comes mainly from the **driver age × bonus-malus** interaction, which the interaction scan ranks
  first, in line with the literature.

**Commercial large losses, real FFSA data (2007 k€)**

- Fire: heavy Pareto tail, **ξ = 0.60** (90% CI: 0.54 to 0.65), stable across thresholds. 10-year market loss about €240M.
- Business interruption: ξ = 0.57. Capping loadings are computed at several caps, empirically and with the GPD.

**Simulated commercial/agricultural portfolio (demo scenario)**

- Automated reconciliation finds the **3 injected gaps**: a missing claims batch and cancellations not passed through.
- Adverse selection is detected: new business concentrates in under-priced deciles (rank correlation −0.99), whose loss
  ratio reaches 84% against 57% for over-priced deciles.
- The zoning recovers the hidden spatial effect (0.84 correlation with the ground truth).

---

## Getting started (Windows / VS Code)

```powershell
git clone https://github.com/Amadou-SOULEY/pc-pricing-commercial-agri.git ; cd pc-pricing-commercial-agri
python -m venv .venv ; .\.venv\Scripts\Activate.ps1
.\scripts\run.ps1 install          # pip install -e ".[api,dashboard,data,dev]" + pre-commit
.\scripts\run.ps1 test             # 72 tests
```

In VS Code, **Terminal → Run Task** lists every command, and the **debug** configurations (`.vscode/launch.json`)
run the pipeline, the API, the dashboard or the tests step by step.

### 1. Download the real data

```powershell
iard data download                 # CASdatasets (freMTPL2, frecomfire, frebiloss) + GASPAR Cat Nat + municipalities
.\scripts\run.ps1 data-meteo       # Météo-France gusts, Atlantic coast (16 departments, about 10 min)
iard data download --skip-gaspar --meteo all   # or all of mainland France (several GB)
```

Files are written to `data/raw/` and converted to parquet. data.gouv.fr resources are resolved **through the API**, not
hard-coded URLs, and the GASPAR reader accepts both the historical and the current Géorisques column names. If an open
data source fails, the download logs a warning and carries on.

### 2. Run the pipelines

```powershell
iard run-real --lang en            # real data -> outputs/reel-*/real_data_report.html (about 4-15 min, 6 GB RAM)
iard run --config configs/base.yaml   # simulated portfolio -> outputs/<run>/rapport.html
iard run-real --export-bases       # + CSV bases for the SAS / R cross-check
```

### 3. Serve and explore

```powershell
.\scripts\run.ps1 api              # http://localhost:8000/docs : commercial / agricultural quotes
.\scripts\run.ps1 dashboard        # Streamlit dashboard
docker compose up --build          # containerised API + dashboard
```

Example quote:

```bash
curl -X POST localhost:8000/quote/mrp -H "Content-Type: application/json" -d '{"lat":48.89,"lon":2.21,"secteur":"restaurant","surface_m2":120,"chiffre_affaires_k":450,"capital_assure":80000,"zone_inondable":1}'
```

The response details frequency, average cost, pure premium, cat loading, technical premium, commercial premium and
the factors applied.

---

## Streamlit dashboard

The dashboard reads the pipeline outputs (`outputs/`) and presents them like a technical steering committee pack.
Every line of code is commented. A **Français / English** switch at the top of the sidebar changes the whole interface
(titles, charts, tables, number formats); `IARD_LANG=en` starts it directly in English.

| Section | Page | What it shows |
|---|---|---|
| Steering | Profitability | Attritional, large and cat loss ratio by underwriting year, frequency and average cost, loss ratio by channel, alerts |
| Steering | Reconciliation | Data-quality checks, accounting vs study base gaps with adjustable tolerance |
| Steering | Adverse selection | Loss ratio by premium decile, frozen-model A/E, CUSUM, variable PSI |
| Pricing | Models | Gini and lift (GLM, GAM, penalized GLM, GBM), relativities with CIs, SHAP, tariff export |
| Pricing | Quote | Live commercial / agricultural quote, premium breakdown from pure to commercial premium |
| Extreme risks | Large losses | GPD on real fire and business interruption losses, return levels, interactive capping |
| Extreme risks | Climate | Real Cat Nat decrees, Météo-France storms, AEP / OEP curves |

```powershell
iard run --config configs/ci.yaml     # at least one run must exist
streamlit run dashboard/app.py        # http://localhost:8501
```

| | |
|---|---|
| ![Home](docs/images/dashboard_accueil_en.png) | ![Profitability](docs/images/dashboard_rentabilite_en.png) |
| ![Adverse selection](docs/images/dashboard_antiselection_en.png) | ![Models](docs/images/dashboard_modeles_en.png) |
| ![Quote](docs/images/dashboard_cotation_en.png) | ![Large losses](docs/images/dashboard_graves_en.png) |

---

## Architecture

```
src/iard_pricing/
├── config.py                 YAML config (extends inheritance) validated by Pydantic, fingerprint tracked
├── data/
│   ├── sources/casdatasets.py  freMTPL2, frecomfire, frebiloss (real)
│   ├── sources/opendata.py     GASPAR, municipalities, Météo-France (real, via the data.gouv API)
│   ├── simulate.py             simulated commercial/agricultural portfolio, known ground truth
│   ├── geo.py, io.py           geographic reference, data contracts
├── external/                 BAN / Géorisques / Météo-France connectors (disk cache, retries)
├── features/                 modelling bases, banding, capping, as-if indexation
├── models/                   glm, gam, penalized (Akur8-like), gbm, evaluation, large_losses, tariff
├── segmentation/zonier.py    credibility-weighted, smoothed geographic zoning
├── climate/                  catnat (GASPAR), storms (Météo-France), perils (vulnerability, as-if, AEP/OEP)
├── monitoring/               profitability, reconciliation, adverse selection, drift
├── reporting/                figures and self-contained HTML reports
├── api/                      FastAPI: /quote/mrp, /quote/agri, /model-info
├── pipeline.py               simulated-portfolio pipeline
├── pipeline_real.py          real-data pipeline
└── cli.py                    `iard` command
tests/        72 tests: ground-truth recovery, official-format parsers, mocked HTTP connectors, end-to-end pipeline, API and dashboard
sas/ r/       SAS (PROC GENMOD) and R (glm) cross-checks
dashboard/
├── app.py                    entry point: 4 sections, 8 pages
├── outils/                   result loading (cached), French number formats, Altair charts
└── pages/                    home, profitability, reconciliation, adverse selection, models, quote, large losses, climate
docs/         methodology, dashboard screenshots
```

## Engineering

- **Reproducibility**: config + seed give identical results. Each run writes `metrics.json`, `config.json`, tables
  and figures, and is recorded in `outputs/registry.json` (version, commit, config fingerprint).
- **Quality**: blocking data checks (`data/io.py`), reconciliation before any study, tests that recover known
  parameters (GLM, fused lasso, GPD, zoning).
- **GitHub Actions CI**: ruff, tests on Linux and Windows with Python 3.11 and 3.12, coverage, real-data pipeline on
  CASdatasets, Docker build and API smoke test.
- **Performance**: exact aggregation by rating cell (Poisson sufficient statistics, Gamma weights). On freMTPL2 a GLM's
  memory footprint drops from 5 GB to 2 GB.

## Limitations and next steps

- freMTPL2 is motor insurance. On a real commercial/agricultural book you plug in the internal bases: the chain is generic.
- Cat Nat decrees are an administrative recognition, not a cost. Crossing them with CCR and ONRN indicators would
  convert them into euros.
- Next steps: spatio-temporal clustering of Cat Nat events, development triangles (IBNR) for an ultimate loss ratio,
  experiment tracking with MLflow.

## Sources and licences

- Dutang C., Charpentier A., *CASdatasets: Insurance datasets* (GPL ≥ 2). freMTPL2: Noll, Salzmann & Wüthrich (2018). frecomfire and frebiloss: FFSA.
- GASPAR natural catastrophe decrees, French Ministry for Ecological Transition, Licence Ouverte 2.0 (data.gouv.fr).
- Météo-France, daily basic climatological data, Licence Ouverte 2.0.
- Administrative boundaries API (geo.api.gouv.fr), BAN, Géorisques.

Released under the MIT licence (see `LICENSE`).
