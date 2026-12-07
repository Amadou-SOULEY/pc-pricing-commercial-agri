# Guide pas à pas : reconstruire le projet dans VS Code (Windows)

Ce guide permet de refaire le projet étape par étape, en comprenant chaque brique avant de passer à la suivante.
Chaque étape suit le même plan : **objectif**, **fichiers**, **ce qu'il faut comprendre**, **commande de contrôle**
et **critère de réussite**.

Comptez 2 à 4 heures par étape si vous réécrivez le code vous-même, ce qui est recommandé. Copier-coller ne permet
pas de maîtriser le projet en entretien.

---

## Étape 0 — Préparer le poste

**Objectif** : disposer d'un environnement Python propre et isolé.

1. Installez **Python 3.12** depuis python.org et cochez « Add python.exe to PATH ».
2. Installez **Git for Windows**, puis **VS Code**.
3. Dans VS Code, installez les extensions **Python**, **Pylance**, **Ruff** et **Jupyter**. Le fichier
   `.vscode/extensions.json` les proposera aussi automatiquement à l'ouverture du dossier.
4. Ouvrez un terminal PowerShell dans VS Code (menu **Terminal → Nouveau terminal**) et lancez :

```powershell
mkdir C:\projets ; cd C:\projets
# (a) si vous partez du zip : décompressez-le ici, puis
cd pricing-iard-pro-agri
# (b) création de l'environnement virtuel (un Python isolé, propre au projet)
python -m venv .venv
# (c) activation : le prompt affiche désormais (.venv)
.\.venv\Scripts\Activate.ps1
```

Si PowerShell refuse l'activation (« l'exécution de scripts est désactivée »), lancez une fois :
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

5. Sélectionnez l'interpréteur : `Ctrl+Shift+P`, puis **Python: Select Interpreter**, puis `.venv`.

**Critère de réussite** : `python --version` affiche 3.12 et le chemin `where python` pointe vers `.venv`.

---

## Étape 1 — Packager le projet

**Objectif** : comprendre pourquoi le projet est un *package* installable, et pas un dossier de scripts.

- **Fichiers** : `pyproject.toml`, `src/iard_pricing/__init__.py`.
- **À comprendre** :
  - La structure `src/` empêche d'importer le code « par accident » depuis le dossier courant. Les tests utilisent
    donc le package réellement installé, comme en production.
  - `pip install -e .` installe en mode « éditable » : vos modifications sont prises en compte sans réinstaller.
  - Les *extras* (`[api,dashboard,data,dev]`) séparent les dépendances par usage. L'API n'a pas besoin de Streamlit.
  - `[project.scripts]` crée la commande `iard`.

```powershell
pip install -e ".[api,dashboard,data,dev]"
iard --help
```

**Critère de réussite** : `iard --help` liste les commandes `simulate`, `run`, `run-real`, `data` et `quote`.

---

## Étape 2 — Configuration

**Objectif** : aucun paramètre métier codé en dur.

- **Fichiers** : `configs/base.yaml`, `configs/ci.yaml`, `src/iard_pricing/config.py`.
- **À comprendre** :
  - Pydantic valide les types au chargement : une faute de frappe dans le YAML provoque une erreur immédiate, et non
    un résultat faux.
  - `extends:` permet de dériver une configuration légère pour la CI.
  - `fingerprint()` calcule une empreinte de la configuration, stockée avec chaque run pour l'audit.

```powershell
python -c "from iard_pricing.config import load_config; c=load_config('configs/ci.yaml'); print(c.simulation, c.fingerprint())"
pytest tests/test_config.py
```

---

## Étape 3 — Données réelles

**Objectif** : télécharger, convertir et documenter les sources.

- **Fichiers** : `data/sources/casdatasets.py`, `data/sources/opendata.py`, `data/io.py`.
- **À comprendre** :
  - **freMTPL2** est la base de référence de la littérature en tarification fréquence × coût. Remarquez les
    nettoyages appliqués : exposition plafonnée à 1 an et nombre de sinistres plafonné à 4.
  - **frecomfire** et **frebiloss** sont des sinistres graves d'entreprises de la FFSA.
  - **GASPAR** contient les arrêtés Cat Nat. Les ressources sont retrouvées via l'API data.gouv, ce qui protège contre
    les renommages de fichiers.
  - `data/io.py::validate` implémente un *contrat de données* : clés uniques, exposition dans [0, 1], montants positifs.

```powershell
iard data download                    # CASdatasets + GASPAR + communes (quelques minutes)
.\scripts\run.ps1 data-meteo          # optionnel : rafales Météo-France, façade atlantique (environ 10 min)
pytest tests/test_real_sources.py tests/test_external.py
```

**Critère de réussite** : `data/raw/casdatasets/` et `data/raw/opendata/` contiennent des fichiers `.parquet` et
`gaspar_catnat.*`. Si GASPAR échoue sur un nom de colonne, l'erreur affiche les colonnes trouvées : ajoutez la
variante dans `GASPAR_COLUMNS`.

---

## Étape 4 — Portefeuille simulé (pourquoi et comment)

**Objectif** : disposer d'un « monde » dont on connaît la vérité, pour les parties sans données publiques (primes,
prix de marché, comptabilité).

- **Fichiers** : `data/geo.py`, `data/simulate.py`.
- **À comprendre** :
  - La franchise est appliquée au sinistre *brut*. Elle réduit donc la fréquence observée **et** le coût, comme en
    réalité.
  - Le tarif en vigueur ignore volontairement certaines variables (zone inondable, protections, effet spatial). Les
    risques mal tarifés deviennent ainsi visibles.
  - La résiliation et l'arrivée des affaires nouvelles dépendent du ratio prix / marché, ce qui crée l'anti-sélection.
  - Des écarts sont injectés dans la comptabilité pour tester la réconciliation.

```powershell
iard simulate --config configs/ci.yaml --out data/simule_ci
pytest tests/test_simulation.py
```

---

## Étape 5 — Modèles de tarification (le cœur du métier)

Prenez les fichiers dans cet ordre :

| Ordre | Fichier | À maîtriser |
|---|---|---|
| 5.1 | `features/build.py`, `features/fremtpl2.py` | tranches, écrêtement au quantile 99,5 %, indexation as-if |
| 5.2 | `models/glm.py` | Poisson + offset log(exposition), Gamma, référence la plus exposée, IC, Type III, **agrégation par cellule** |
| 5.3 | `models/evaluation.py` | déviance, Gini, lift, double lift |
| 5.4 | `models/gam.py` | splines et effets non linéaires |
| 5.5 | `models/penalized.py` | encodage thermomètre, lasso fusionné adaptatif, FISTA, choix de λ par validation croisée |
| 5.6 | `models/gbm.py` | LightGBM Poisson, SHAP, scan d'interactions |
| 5.7 | `segmentation/zonier.py` | crédibilité de Bühlmann-Straub, lissage spatial |
| 5.8 | `models/tariff.py` | prime pure, technique, commerciale ; lissage au renouvellement |

```powershell
pytest tests/test_models.py tests/test_segmentation_climate.py -v
iard run-real --name reel                # environ 4 min, 6 Go de RAM
start outputs\reel\rapport_donnees_reelles.html
```

**Critère de réussite** : sur freMTPL2, un Gini fréquence d'environ 0,30 pour le GLM et 0,33 pour le GBM, et un
rapport prédit / observé d'environ 1,01.

**Exercice conseillé** : ajoutez au GLM l'interaction `drivage_bin × bonusmalus_bin` (classée n° 1 par le scan
d'interactions) et mesurez la réduction de l'écart avec le GBM.

---

## Étape 6 — Sinistres graves et climat

- **Fichiers** : `models/large_losses.py`, `climate/catnat.py`, `climate/storms.py`, `climate/perils.py`.
- **À comprendre** :
  - Choix du seuil d'une GPD grâce à l'excès moyen et à la stabilité de ξ.
  - Niveau de retour.
  - Chargement d'écrêtement.
  - Arrêtés Cat Nat regroupés en événements.
  - Ajustement GEV des rafales.
  - As-if d'un catalogue d'événements sur le portefeuille actuel, et courbes AEP / OEP.

```powershell
pytest tests/test_real_sources.py -v
```

---

## Étape 7 — Pilotage de la rentabilité

- **Fichiers** : `monitoring/profitability.py`, `monitoring/reconciliation.py`, `monitoring/antiselection.py`,
  `monitoring/drift.py`.

```powershell
iard run --config configs/base.yaml --name portefeuille-simule    # environ 3 à 8 min
start outputs\portefeuille-simule\rapport.html
pytest tests/test_monitoring.py
```

**Critère de réussite** : 3 écarts de réconciliation détectés et une alerte d'anti-sélection sur MRP et Agri.

---

## Étape 8 — Le tableau de bord Streamlit

**Objectif** : restituer les résultats aux décideurs (direction technique, comité de pilotage).

### 8.1 Comprendre l'architecture

```
dashboard/
├── app.py                 point d'entrée : configuration et navigation (st.navigation)
├── outils/
│   ├── chargement.py      lecture des runs (cache), bandeau de traçabilité
│   ├── formats.py         formats français : 1 234 €, 73,4 %, +2,3 pts
│   └── graphiques.py      graphiques Altair : palette fixe, infobulles
└── pages/                 une page = un script exécuté de haut en bas à chaque interaction
    ├── accueil.py   rentabilite.py   reconciliation.py   antiselection.py
    └── modeles.py   cotation.py      graves.py           climat.py
.streamlit/config.toml     thème
```

Trois principes sont à retenir et à savoir expliquer en entretien :

1. **Séparer le calcul et la restitution.** Le dashboard ne réestime aucun modèle. Il lit les artefacts d'un run
   identifié (version, commit, empreinte de configuration). Un chiffre affiché est donc toujours traçable.
2. **Mettre en cache.** `@st.cache_data` s'applique aux tables (relues seulement si elles changent) et
   `@st.cache_resource` au tarif chargé une seule fois. Streamlit réexécute le script à chaque clic : sans cache,
   chaque clic relirait tout.
3. **Rester transparent sur les données.** Chaque page indique si elle utilise des données réelles ou simulées.

### 8.2 Reconstruire dans l'ordre

| Ordre | Fichier | Notions Streamlit |
|---|---|---|
| 1 | `outils/formats.py` | aucune (Python pur), puis lancez `pytest tests/test_dashboard.py -k formats` |
| 2 | `outils/chargement.py` | `st.cache_data`, `st.caption`, `st.info` |
| 3 | `app.py` + `pages/accueil.py` | `st.set_page_config`, `st.navigation`, `st.Page`, `st.columns`, `st.metric` |
| 4 | `outils/graphiques.py` + `pages/rentabilite.py` | `st.sidebar`, `st.slider`, `st.radio`, `st.altair_chart`, `st.dataframe` + `column_config` |
| 5 | `pages/reconciliation.py` | recalcul interactif d'un statut avec un curseur de tolérance |
| 6 | `pages/antiselection.py` | superposition de graphiques Altair, carte de chaleur |
| 7 | `pages/modeles.py` | `st.tabs`, `st.selectbox`, `st.download_button` |
| 8 | `pages/cotation.py` | `st.form` (calcul au clic), `st.cache_resource`, réutilisation du service de l'API |
| 9 | `pages/graves.py`, `pages/climat.py` | calculs interactifs (niveaux de retour, écrêtement), `st.map`, `st.multiselect` |

À chaque fichier, relancez l'application et vérifiez la page :

```powershell
streamlit run dashboard/app.py          # http://localhost:8501 ; la page se recharge à chaque sauvegarde
```

### 8.3 Tester

```powershell
pytest tests/test_dashboard.py -v       # chaque page s'exécute avec et sans résultats (AppTest, sans navigateur)
```

Pour déboguer pas à pas : placez un point d'arrêt dans une page, puis lancez la configuration **« Dashboard Streamlit »** de
`.vscode/launch.json` (touche F5).

---

## Étape 9 — Industrialisation

| Brique | Fichier | Commande |
|---|---|---|
| Qualité du code | `pyproject.toml` (ruff), `.pre-commit-config.yaml` | `ruff check src tests dashboard` ; `pre-commit run --all-files` |
| Tests + couverture | `tests/` | `pytest --cov` |
| API | `src/iard_pricing/api/` | `.\scripts\run.ps1 api`, puis http://localhost:8000/docs |
| Docker | `Dockerfile`, `docker-compose.yml` | `docker compose up --build` (API sur :8000, dashboard sur :8501) |
| CI | `.github/workflows/ci.yml` | se déclenche à chaque `git push` |

---

## Étape 10 — Publier sur GitHub

```powershell
git init
git add .
git status                                  # vérifiez : ni data/, ni outputs/, ni .venv/ (exclus par .gitignore)
git commit -m "Tarification IARD Pro & Agri : modèles, climat, pilotage, dashboard"
# Créez un dépôt vide « pricing-iard-pro-agri » sur github.com (sans README), puis :
git branch -M main
git remote add origin https://github.com/<votre-compte>/pricing-iard-pro-agri.git
git push -u origin main
```

Ensuite :

1. Vérifiez l'onglet **Actions** : la CI doit être verte.
2. Ajoutez le badge en tête du README :
   `![CI](https://github.com/<votre-compte>/pricing-iard-pro-agri/actions/workflows/ci.yml/badge.svg)`.
3. Épinglez le dépôt sur votre profil (**Customize your pins**) et renseignez la description et les *topics* :
   `actuarial-science`, `insurance-pricing`, `glm`, `streamlit`, `extreme-value-theory`.
4. Optionnel : déployez le dashboard sur **Streamlit Community Cloud** (share.streamlit.io, avec le fichier
   `dashboard/app.py`). Comme `outputs/` n'est pas versionné, il faut soit publier un run de démonstration dans une
   branche dédiée, soit lancer le pipeline au démarrage.

---

## Préparer l'entretien : 6 questions probables

1. **« Pourquoi un GLM si le GBM est meilleur ? »** Le GLM est lisible (relativités), implémentable dans un moteur de
   tarification et défendable devant le réseau et le régulateur. Le GBM sert de *benchmark* et de détecteur
   d'interactions : ici, il désigne l'interaction âge × bonus-malus, que l'on peut ensuite réintégrer au GLM.
2. **« Qu'apporte un GLM pénalisé type Akur8 ? »** Il regroupe automatiquement les modalités et lisse les courbes,
   avec un seul paramètre (λ) choisi par validation croisée. On obtient le même Gini avec 45 niveaux au lieu de 63.
3. **« Comment traitez-vous les sinistres graves ? »** On écrête au seuil, on modélise la prime pure sur les charges
   écrêtées et on mutualise l'excédent par un chargement. La GPD sert à dimensionner le plafond et les périodes de
   retour (ξ ≈ 0,6 sur l'incendie d'entreprises).
4. **« Comment détectez-vous l'anti-sélection ? »** Par l'adéquation tarifaire (prime / prime technique) découpée en
   déciles : on y suit la part d'affaires nouvelles, la résiliation et le S/P. On complète par le ratio A/E d'un
   modèle figé, par canal, avec une alerte CUSUM.
5. **« Comment intégrez-vous le climat au tarif ? »** Les arrêtés Cat Nat et les données de Géorisques alimentent un
   zonier communal. Sur le portefeuille, on calibre la vulnérabilité, on rejoue l'historique en as-if, et la perte
   annuelle moyenne donne le chargement cat. L'OEP sert à la réassurance.
6. **« Qu'est-ce qui est réel et qu'est-ce qui est simulé ? »** Répondez précisément, comme dans le README. Cette
   transparence est un argument en soi.
