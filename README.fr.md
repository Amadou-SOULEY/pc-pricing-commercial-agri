# Tarification et pilotage technique IARD — Multirisque Professionnelle & Agricole

[🇬🇧 English version](README.md)

Projet de bout en bout, industrialisé, qui reproduit le quotidien d'un **actuaire produits IARD Pro & Agri** :
tarification fréquence × coût (GLM, GAM, GLM pénalisé type Akur8, GBM), segmentation et zonier issus du
géocodage, enrichissement par l'open data (Géorisques, Cat Nat GASPAR, Météo-France), analyse climatique par péril,
sinistres graves, et pilotage de la rentabilité (S/P, réconciliation automatisée, anti-sélection, dérives au renouvellement).

> **Données.** Le projet s'appuie sur des **données réelles publiques** chaque fois qu'elles existent. Aucune base publique
> de contrats et de sinistres MRP ou agricoles n'existe. Le pilotage de la rentabilité (primes, prix du marché, renouvellements)
> utilise donc un **portefeuille simulé et documenté**, dont la vérité terrain est connue. Chaque résultat indique sa source.

| Brique | Données | Nature |
|---|---|---|
| Tarification fréquence × coût | **freMTPL2** : 677 991 contrats et 26 405 sinistres, France (CASdatasets) | **Réelle** (assurance auto : la méthode est identique en MRP) |
| Sinistres graves d'entreprises | **frecomfire** : 9 613 sinistres incendie d'entreprises 1982-1996 ; **frebiloss** : 2 387 pertes d'exploitation 1985-2000 (FFSA) | **Réelle** |
| Risques naturels | **GASPAR** : arrêtés Cat Nat par commune depuis 1982 (data.gouv.fr) ; communes (geo.api.gouv.fr) | **Réelle** (à télécharger, voir plus bas) |
| Tempêtes | **Météo-France** : rafales quotidiennes FXI par station depuis 1950 (meteo.data.gouv.fr) | **Réelle** (à télécharger) |
| Enrichissement à l'adresse | **BAN** (géocodage), **Géorisques** API (Cat Nat, AZI, argiles) | **Réelle** (connecteurs avec cache) |
| Portefeuille MRP + Agri, primes, marché, comptabilité | Simulateur documenté (`data/simulate.py`) | **Simulée** |

---

## Correspondance avec l'offre

| Mission de l'offre | Ce que fait le projet | Où |
|---|---|---|
| **Sophistiquer la tarification**, en affaires nouvelles et au renouvellement | GLM fréquence Poisson et coût Gamma (offset, références les plus exposées, IC, tests Type III) ; écrêtement des graves et chargement ; prime technique puis commerciale ; impact du nouveau tarif au renouvellement avec lissage ±15 % et élasticité de résiliation | `models/glm.py`, `models/tariff.py` |
| **Segmenter les portefeuilles**, améliorer le tarif technique | Zonier : résidus GLM, crédibilité de Bühlmann-Straub, lissage spatial (haversine), classes ; détection des interactions manquantes du GLM grâce au GBM | `segmentation/zonier.py`, `models/gbm.py` |
| **Outils de modernisation tarifaire** (Photon, Termostat), comités avec l'IT | Export des tables de facteurs au format « moteur de tarification », API de cotation versionnée, registre des modèles (version, commit, empreinte de config), CI/CD | `models/tariff.py`, `api/`, `outputs/registry.json` |
| **Nouvelles techniques de modélisation**, Big Data, Akur8 | GAM (splines), **GLM pénalisé type Akur8** (lasso fusionné adaptatif : regroupement automatique des modalités, choix de λ par validation croisée), GBM LightGBM + SHAP ; agrégation exacte par cellule tarifaire pour tenir 680 000 lignes | `models/penalized.py`, `models/gam.py` |
| **Géocodage, données externes, Data Science** | Géocodage BAN, Géorisques (Cat Nat, AZI, argiles), Météo-France (rafales), arrêtés GASPAR | `external/`, `data/sources/` |
| **Automatiser, réconcilier, analyser** les indicateurs | Contrôles qualité bloquants, réconciliation base technique / comptabilité avec tolérance, KPI (S/P attritionnel / cat, fréquence, coût moyen) par axe, alertes | `monitoring/` |
| **Anticiper les dérives**, limiter l'**anti-sélection** | Adéquation tarifaire par décile (affaires nouvelles, résiliations, S/P), PSI du mix, A/E d'un modèle figé par canal, CUSUM | `monitoring/antiselection.py`, `monitoring/drift.py` |
| **Risques climatiques** sur historique profond, **par péril** (tempête, inondation) | Arrêtés Cat Nat 1982+ par péril, événements, périodes de retour, zonier inondation communal ; rafales Météo-France 1950+ (GEV, journées de tempête) ; sur le simulé : vulnérabilité calibrée, as-if 1990-2025, AEP/OEP, chargement cat | `climate/` |
| Excel, PowerPoint, **SAS, R, Python** | Python (package) ; réplication **SAS** `PROC GENMOD` ; contrôle croisé **R** `glm` ; exports CSV | `sas/`, `r/` |
| Code, data, **bonnes pratiques de développement** | Package `src/`, config YAML validée par Pydantic, 72 tests (89 % de couverture), ruff, pre-commit, CI Linux + Windows, Docker, dev container | voir « Industrialisation » |
| **Transmettre**, accompagner stagiaires et alternants | Documentation de méthode, code commenté en français, tests qui servent d'exemples | `docs/methodologie.md` |

---

## Résultats clés

**freMTPL2, données réelles (échantillon de test de 20 %)**

| Modèle fréquence | Déviance Poisson | Gini | Prédit / observé |
|---|---|---|---|
| GLM (tranches + zonier) | 0,2381 | 0,301 | 1,012 |
| GAM (splines) | 0,2381 | 0,305 | 1,012 |
| GLM pénalisé type Akur8 | 0,2381 | 0,300 | 1,012 |
| GBM (LightGBM) | **0,2343** | **0,335** | 1,013 |

- Le GLM pénalisé atteint la performance du GLM avec **45 niveaux au lieu de 63 modalités** : regroupement automatique des tranches.
- L'écart avec le GBM vient surtout de l'interaction **âge du conducteur × bonus-malus** : le scan d'interactions la classe en premier, ce qui est conforme à la littérature.

**Sinistres graves d'entreprises, données réelles FFSA (k€ 2007)**

- Incendie : queue de Pareto lourde, **ξ = 0,60** (IC 90 % : 0,54 à 0,65), stable selon le seuil. Sinistre décennal du marché environ 240 M€.
- Pertes d'exploitation : ξ = 0,57. Les chargements d'écrêtement sont calculés à plusieurs plafonds, en empirique et en GPD.

**Portefeuille MRP/Agri simulé (scénario de démonstration)**

- La réconciliation automatique retrouve les **3 écarts injectés** : un lot de sinistres manquant et des annulations non répercutées.
- L'anti-sélection est détectée : les affaires nouvelles se concentrent sur les déciles sous-tarifés (corrélation de rang −0,99) et le S/P de ces déciles atteint 84 %, contre 57 % pour les déciles sur-tarifés.
- Le zonier retrouve l'effet spatial caché (corrélation de 0,84 avec la vérité terrain).

---

## Démarrage (Windows / VS Code)

```powershell
git clone https://github.com/Amadou-SOULEY/pc-pricing-commercial-agri.git ; cd pc-pricing-commercial-agri
python -m venv .venv ; .\.venv\Scripts\Activate.ps1
.\scripts\run.ps1 install          # pip install -e ".[api,dashboard,data,dev]" + pre-commit
.\scripts\run.ps1 test             # 72 tests
```

Dans VS Code : **Terminal → Exécuter la tâche** propose toutes les commandes. Les configurations de **débogage**
(`.vscode/launch.json`) lancent le pipeline, l'API ou les tests pas à pas.

### 1. Télécharger les données réelles

```powershell
iard data download                 # CASdatasets (freMTPL2, frecomfire, frebiloss) + GASPAR Cat Nat + communes
.\scripts\run.ps1 data-meteo       # rafales Météo-France, façade atlantique (16 départements, environ 10 min)
iard data download --skip-gaspar --meteo all   # ou toute la métropole (plusieurs Go)
```

Les fichiers sont écrits dans `data/raw/` et convertis en parquet. Les ressources data.gouv.fr sont résolues **par l'API**,
pas par des URL figées. Si un nom de colonne GASPAR change, le message d'erreur liste les colonnes trouvées. Il suffit alors
d'ajouter la variante dans `GASPAR_COLUMNS` (`data/sources/opendata.py`).

### 2. Lancer les pipelines

```powershell
iard run-real                      # données réelles -> outputs/reel-*/rapport_donnees_reelles.html (environ 4 min, 6 Go de RAM)
iard run-real --lang en            # même étude, rapport et graphiques en anglais -> real_data_report.html
iard run --config configs/base.yaml   # portefeuille simulé -> outputs/<run>/rapport.html
iard run-real --export-bases       # + bases CSV pour le contrôle croisé SAS / R
```

### 3. Servir et explorer

```powershell
.\scripts\run.ps1 api              # http://localhost:8000/docs : cotation MRP / Agri
.\scripts\run.ps1 dashboard        # tableau de bord Streamlit
docker compose up --build          # API + dashboard conteneurisés
```

Exemple de cotation :

```bash
curl -X POST localhost:8000/quote/mrp -H "Content-Type: application/json" -d '{"lat":48.89,"lon":2.21,"secteur":"restaurant","surface_m2":120,"chiffre_affaires_k":450,"capital_assure":80000,"zone_inondable":1}'
```

La réponse détaille la fréquence, le coût moyen, la prime pure, le chargement cat, la prime technique, la prime
commerciale et les facteurs appliqués.

---

## Tableau de bord Streamlit

Le dashboard lit les résultats des pipelines (`outputs/`) et les présente comme un comité de pilotage technique.
Chaque ligne de code est commentée. Un sélecteur **Français / English** en haut de la barre latérale bascule toute l'interface (titres,
graphiques, tableaux, formats de nombres) ; `IARD_LANG=en` la lance directement en anglais.

| Section | Page | Ce qu'elle montre |
|---|---|---|
| Pilotage | Rentabilité | S/P attritionnel, graves et cat par exercice, fréquence et coût moyen, S/P par canal, alertes |
| Pilotage | Réconciliation | contrôles de qualité, écarts comptabilité / base d'étude avec tolérance réglable |
| Pilotage | Anti-sélection | S/P par décile de prime, A/E du modèle figé, CUSUM, PSI des variables |
| Tarification | Modèles | Gini et lift (GLM, GAM, GLM pénalisé, GBM), relativités avec IC, SHAP, export du tarif |
| Tarification | Cotation | devis MRP / Agri en direct, décomposition de la prime de la prime pure à la prime commerciale |
| Risques extrêmes | Graves | GPD sur incendie et pertes d'exploitation réelles, niveaux de retour, écrêtement interactif |
| Risques extrêmes | Climat | arrêtés Cat Nat réels, tempêtes Météo-France, courbes AEP / OEP |

```powershell
iard run --config configs/ci.yaml     # au moins un run doit exister
streamlit run dashboard/app.py        # http://localhost:8501
```

| | |
|---|---|
| ![Accueil](docs/images/dashboard_accueil.png) | ![Rentabilité](docs/images/dashboard_rentabilite.png) |
| ![Anti-sélection](docs/images/dashboard_antiselection.png) | ![Modèles](docs/images/dashboard_modeles.png) |
| ![Cotation](docs/images/dashboard_cotation.png) | ![Graves](docs/images/dashboard_graves.png) |

---

## Architecture

```
src/iard_pricing/
├── config.py                 configuration YAML (héritage extends) validée par Pydantic, empreinte tracée
├── data/
│   ├── sources/casdatasets.py  freMTPL2, frecomfire, frebiloss (réel)
│   ├── sources/opendata.py     GASPAR, communes, Météo-France (réel, via l'API data.gouv)
│   ├── simulate.py             portefeuille MRP/Agri simulé, vérité terrain connue
│   ├── geo.py, io.py           référentiel géographique, contrats de données
├── external/                 connecteurs BAN / Géorisques / Météo-France (cache disque, reprises)
├── features/                 bases de modélisation, tranches, écrêtement, indexation as-if
├── models/                   glm, gam, penalized (Akur8-like), gbm, evaluation, large_losses, tariff
├── segmentation/zonier.py    zonier crédibilisé et lissé
├── climate/                  catnat (GASPAR), storms (Météo-France), perils (vulnérabilité, as-if, AEP/OEP)
├── monitoring/               rentabilité, réconciliation, anti-sélection, dérives
├── reporting/                figures et rapports HTML autoportants
├── api/                      FastAPI : /quote/mrp, /quote/agri, /model-info
├── pipeline.py               pipeline du portefeuille simulé
├── pipeline_real.py          pipeline sur données réelles
└── cli.py                    commande `iard`
tests/        72 tests : vérité terrain, parsers au format officiel, connecteurs HTTP simulés, pipeline, API et dashboard de bout en bout
sas/ r/       contrôles croisés SAS (PROC GENMOD) et R (glm)
dashboard/
├── app.py                    point d'entrée : navigation en 4 sections, 8 pages
├── outils/                   chargement des résultats (cache), formats français, graphiques Altair
└── pages/                    accueil, rentabilité, réconciliation, anti-sélection, modèles, cotation, graves, climat
docs/         méthodologie, captures du dashboard
```

## Industrialisation

- **Reproductibilité** : config + graine donnent les mêmes résultats. Chaque run écrit `metrics.json`, `config.json`, les tables
  et les figures, et s'inscrit dans `outputs/registry.json` (version, commit, empreinte de config).
- **Qualité** : contrôles bloquants sur les données (`data/io.py`), réconciliation avant étude, tests de récupération des vrais
  paramètres (GLM, lasso fusionné, GPD, zonier).
- **CI GitHub Actions** : ruff, tests sur Linux et Windows en Python 3.11 et 3.12, couverture, pipeline réel sur les données
  CASdatasets, build Docker et test de fumée de l'API.
- **Performance** : agrégation exacte par cellule tarifaire, que ce soit en statistiques suffisantes Poisson ou en poids Gamma. Sur
  freMTPL2, la mémoire d'un GLM passe de 5 Go à 2 Go.

## Limites et pistes

- freMTPL2 couvre l'auto. Sur un vrai portefeuille MRP/Agri, il suffit de brancher les bases internes : la chaîne est générique.
- Les arrêtés Cat Nat sont une reconnaissance administrative, pas un coût. On peut les croiser avec les indicateurs CCR et ONRN
  pour passer en euros.
- Pistes : clustering spatio-temporel des événements Cat Nat, triangles de développement (IBNR) pour un S/P ultime, suivi des
  expériences de modèles avec MLflow.

## Sources et licences

- Dutang C., Charpentier A., *CASdatasets: Insurance datasets* (GPL ≥ 2). freMTPL2 : Noll, Salzmann & Wüthrich (2018). frecomfire et frebiloss : FFSA.
- GASPAR, arrêtés de catastrophe naturelle, MTECT, Licence Ouverte 2.0 (data.gouv.fr).
- Météo-France, données climatologiques de base quotidiennes, Licence Ouverte 2.0.
- API Découpage administratif (geo.api.gouv.fr), BAN, Géorisques.
