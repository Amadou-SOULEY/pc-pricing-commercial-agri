"""Dictionnaires de traduction français -> anglais de l'interface.

Les textes français du code servent de clés : la version française s'affiche telle quelle, la version
anglaise est cherchée ici. Un texte absent reste en français (aucune erreur), ce qui permet d'ajouter une
page sans casser l'interface anglaise. Les accolades {x} sont des emplacements remplis par ``tr(..., x=...)``.
"""

# Textes de l'interface (titres, libellés, aides, messages, légendes de graphiques).
EN = {
    # ------------------------------------------------------------ application et navigation
    "Pilotage technique IARD Pro & Agri": "P&C technical steering — Commercial & Agricultural",
    "Présentation": "Overview",
    "Accueil": "Home",
    "Pilotage de la rentabilité": "Profitability steering",
    "Rentabilité technique (S/P)": "Technical profitability (loss ratio)",
    "Qualité & réconciliation": "Data quality & reconciliation",
    "Anti-sélection & dérives": "Adverse selection & drift",
    "Tarification": "Pricing",
    "Modèles tarifaires": "Pricing models",
    "Cotation d'un risque": "Risk quote",
    "Risques extrêmes": "Extreme risks",
    "Sinistres graves (EVT)": "Large losses (EVT)",
    "Risques climatiques": "Climate risk",
    # ------------------------------------------------------------ outils communs
    "{libelle} · run **{run}** · version {version} · commit {commit} · config {config} · exécuté le {date}": (
        "{libelle} · run **{run}** · version {version} · commit {commit} · config {config} · run on {date}"
    ),
    "Résultats introuvables dans `{dossier}`. Lancez d'abord : `{commande}`": (
        "No results found in `{dossier}`. Run first: `{commande}`"
    ),
    "Portefeuille simulé": "Simulated portfolio",
    "Filtres": "Filters",
    "Produit": "Product",
    "Multirisque Pro": "Commercial property",
    "Multirisque Agricole": "Agricultural property",
    "Multirisque Professionnelle": "Commercial property",
    "Exercice": "Underwriting year",
    "Observé": "Observed",
    "Prédit": "Predicted",
    "GLM pénalisé": "Penalized GLM",
    "Attritionnel": "Attritional",
    "Climatique": "Cat",
    "Repère": "Reference",
    "S/P": "Loss ratio",
    "Décile de risque prédit (exposition égale)": "Predicted risk decile (equal exposure)",
    "Fréquence annuelle": "Annual frequency",
    "Relativité (référence = 1)": "Relativity (reference = 1)",
    "Poids exposition": "Exposure weight",
    "Relativité (base = 1re modalité)": "Relativity (base = first level)",
    "Décile d'adéquation (1 = le plus sous-tarifé)": "Adequacy decile (1 = most under-priced)",
    "Décile": "Decile",
    "Prime / prime technique": "Premium / technical premium",
    # ------------------------------------------------------------ accueil
    "Pilotage technique — Multirisque Professionnelle & Agricole": (
        "Technical steering — Commercial & Agricultural Property"
    ),
    "Tableau de bord de l'actuaire produits : **tarification**, **rentabilité**, **anti-sélection**, "
    "**sinistres graves** et **risques climatiques**, alimenté par les pipelines du projet.": (
        "Pricing actuary dashboard: **pricing**, **profitability**, **adverse selection**, "
        "**large losses** and **climate risk**, fed by the project's pipelines."
    ),
    "Données réelles publiques": "Real public data",
    "Contrats freMTPL2 modélisés": "freMTPL2 policies modelled",
    "RC automobile France, CASdatasets": "French motor liability, CASdatasets",
    "Sinistres": "Claims",
    "Arrêtés Cat Nat analysés": "Cat Nat decrees analysed",
    "GASPAR, depuis 1982": "GASPAR, since 1982",
    "Lancez `iard data download` puis `iard run-real`.": "Run `iard data download` then `iard run-real`.",
    "Portefeuille MRP / Agri simulé": "Simulated commercial / agricultural portfolio",
    "Contrats x exercices": "Policies x years",
    "Écarts de réconciliation": "Reconciliation gaps",
    "Lancez `iard run --config configs/base.yaml`.": "Run `iard run --config configs/base.yaml`.",
    "Sources par page": "Sources by page",
    "TABLEAU_SOURCES": """
| Page | Source | Nature |
|---|---|---|
| Profitability, Reconciliation, Adverse selection | Simulated commercial / agricultural portfolio | **Simulated**: no public premium or market price data exists |
| Pricing models | freMTPL2 (677,991 policies) and simulated portfolio | **Real** or simulated, selectable |
| Quote | Tariff published by the latest simulated run | Simulated |
| Large losses | frecomfire (commercial fire) and frebiloss (business interruption), FFSA | **Real** |
| Climate risk | GASPAR Cat Nat decrees, Météo-France; full cat chain on the simulated book | **Real** and simulated |
""",
    "Dossier de résultats lu : `{dossier}` (modifiable via la variable d'environnement IARD_OUTPUTS).": (
        "Results folder: `{dossier}` (can be changed with the IARD_OUTPUTS environment variable)."
    ),
    # ------------------------------------------------------------ rentabilité
    "Rentabilité technique": "Technical profitability",
    "Exercices": "Underwriting years",
    "Seuil d'alerte S/P": "Loss ratio alert threshold",
    "Aucun exercice dans la plage choisie.": "No underwriting year in the selected range.",
    "Primes acquises {annee}": "Earned premium {annee}",
    "S/P total": "Total loss ratio",
    "S/P attritionnel": "Attritional loss ratio",
    "Fréquence attritionnelle": "Attritional frequency",
    "Coût moyen": "Average cost",
    "S/P par exercice : attritionnel et climatique": "Loss ratio by underwriting year: attritional and cat",
    "Seuil d'alerte": "Alert threshold",
    "Lecture : la part climatique est volatile (événements) et se pilote par un chargement cat ; "
    "une hausse durable du S/P attritionnel signale une dérive du risque ou une inadéquation du tarif.": (
        "Reading: the cat share is volatile (events) and is managed through a cat loading; "
        "a lasting rise in the attritional loss ratio signals risk drift or an inadequate tariff."
    ),
    "**Fréquence attritionnelle**": "**Attritional frequency**",
    "**Coût moyen attritionnel (€)**": "**Attritional average cost (€)**",
    "S/P attritionnel par canal de distribution": "Attritional loss ratio by distribution channel",
    "Un canal qui dérive seul (ex. le courtage) oriente vers une cause commerciale (mix, remises), "
    "pas vers le tarif dans son ensemble.": (
        "A channel drifting on its own (e.g. brokers) points to a commercial cause (mix, discounts), "
        "not to the tariff as a whole."
    ),
    "Segments en alerte": "Segments on alert",
    "Aucun segment au-dessus du seuil sur la période.": "No segment above the threshold over the period.",
    "Primes acquises": "Earned premium",
    # ------------------------------------------------------------ réconciliation
    "Qualité des données & réconciliation": "Data quality & reconciliation",
    "1. Contrôles de cohérence ligne à ligne": "1. Row-level consistency checks",
    "{ok} contrôle(s) conforme(s) sur {total}.": "{ok} of {total} check(s) passed.",
    "2. Réconciliation base technique / comptabilité": "2. Technical base vs accounting reconciliation",
    "Tolérance d'écart relatif": "Relative gap tolerance",
    "|comptabilité - base technique| / comptabilité": "|accounting - technical base| / accounting",
    "Comparaisons": "Comparisons",
    "Écarts au-delà de la tolérance": "Gaps above tolerance",
    "Écart relatif maximal": "Largest relative gap",
    "Base technique et comptabilité réconciliées à la tolérance choisie.": (
        "Technical base and accounting reconciled at the selected tolerance."
    ),
    "Base technique": "Technical base",
    "Comptabilité": "Accounting",
    "Écart": "Gap",
    "Écart relatif": "Relative gap",
    "AIDE_ECARTS": (
        "- **Incurred losses** higher in accounting: a claims batch booked but missing from the technical base.\n"
        "- **Earned premium** lower in accounting: cancellations or refunds not passed through to the technical base.\n"
        "- Rounding gaps below 0.1%: taxes, rounding, cut-off date differences (non-blocking)."
    ),
    "Voir toutes les comparaisons": "Show all comparisons",
    # ------------------------------------------------------------ anti-sélection
    "1. Sélection par le prix": "1. Selection through price",
    "Corr. affaires nouvelles / adéquation": "Corr. new business / adequacy",
    "Corr. résiliation / adéquation": "Corr. lapses / adequacy",
    "S/P déciles sous-tarifés": "Loss ratio, under-priced deciles",
    "S/P déciles sur-tarifés": "Loss ratio, over-priced deciles",
    "Anti-sélection détectée : les affaires nouvelles se concentrent sur les risques sous-tarifés "
    "et les risques sur-tarifés résilient davantage.": (
        "Adverse selection detected: new business concentrates on under-priced risks "
        "and over-priced risks lapse more."
    ),
    "Pas de signal d'anti-sélection significatif.": "No significant adverse-selection signal.",
    "**Part d'affaires nouvelles**": "**Share of new business**",
    "Part d'affaires nouvelles": "Share of new business",
    "**Taux de résiliation à l'échéance**": "**Lapse rate at renewal**",
    "Taux de résiliation": "Lapse rate",
    "**S/P attritionnel écrêté par décile (charges as-if)**": (
        "**Capped attritional loss ratio by decile (as-if losses)**"
    ),
    "S/P écrêté": "Capped loss ratio",
    "Repère rouge : S/P d'équilibre (1 − frais − marge = 68 %). Les déciles sous-tarifés le dépassent "
    "nettement : le nouveau tarif doit les redresser en priorité.": (
        "Red line: break-even loss ratio (1 − expenses − margin = 68%). Under-priced deciles clearly exceed "
        "it: the new tariff must correct them first."
    ),
    "2. Dérive du risque : observé / attendu d'un modèle figé": "2. Risk drift: actual / expected of a frozen model",
    "Le modèle est estimé sur les exercices antérieurs à la dérive puis figé. Un ratio A/E qui monte "
    "signale un risque qui se dégrade à caractéristiques égales.": (
        "The model is fitted on the years before the drift, then frozen. A rising A/E ratio "
        "signals a risk that worsens for the same characteristics."
    ),
    "Observé / attendu": "Actual / expected",
    "Canal": "Channel",
    "Carte de contrôle CUSUM — canal courtier": "CUSUM control chart — broker channel",
    "CUSUM unilatéral : S_t = max(0, S_{t−1} + (A/E relatif − 1 − 2 %)). Alerte si S_t > 8 % : "
    "dérive persistante, pas un simple aléa d'une année.": (
        "One-sided CUSUM: S_t = max(0, S_{t−1} + (relative A/E − 1 − 2%)). Alert if S_t > 8%: "
        "persistent drift, not a one-year fluctuation."
    ),
    "3. Stabilité du mix des affaires nouvelles (PSI)": "3. Stability of the new-business mix (PSI)",
    "PSI = Σ (a − e)·ln(a/e). Repères usuels : < 0,10 stable · 0,10 à 0,25 vigilance · > 0,25 "
    "changement de population (le tarif doit être revalidé).": (
        "PSI = Σ (a − e)·ln(a/e). Usual thresholds: < 0.10 stable · 0.10 to 0.25 watch · > 0.25 "
        "population shift (the tariff must be revalidated)."
    ),
    # ------------------------------------------------------------ modèles
    "freMTPL2 — données réelles (677 991 contrats)": "freMTPL2 — real data (677,991 policies)",
    "MRP — portefeuille simulé": "Commercial — simulated portfolio",
    "Agri — portefeuille simulé": "Agricultural — simulated portfolio",
    "Base de modélisation": "Modelling dataset",
    "Source": "Source",
    "Performance": "Performance",
    "Relativités": "Relativities",
    "Diagnostics GBM": "GBM diagnostics",
    "Export tarif": "Tariff export",
    "Fréquence : comparaison sur l'échantillon de validation": "Frequency: comparison on the validation sample",
    "Modèle": "Model",
    "Déviance Poisson": "Poisson deviance",
    "Prédit / observé": "Predicted / observed",
    "Durée (s)": "Duration (s)",
    "Validation : échantillon de 20 % tiré par contrat (freMTPL2, une seule année) · out-of-time "
    "2024-2025 (simulé, apprentissage jusqu'en 2023).": (
        "Validation: 20% sample drawn by policy (freMTPL2, single year) · out-of-time "
        "2024-2025 (simulated, trained up to 2023)."
    ),
    "**Lift chart** — un bon modèle a une courbe prédite qui suit l'observé et qui s'étale (forte pente) "
    "entre les déciles 1 et 10.": (
        "**Lift chart** — a good model has a predicted curve that tracks the observed one and spreads out "
        "(steep slope) between deciles 1 and 10."
    ),
    "Coût moyen (charge écrêtée)": "Average cost (capped losses)",
    "Le Gini du coût moyen est faible : la sévérité est peu prévisible ; l'essentiel de la segmentation "
    "passe par la fréquence.": (
        "The average-cost Gini is low: severity is hard to predict; most of the segmentation comes "
        "from frequency."
    ),
    "Variable tarifaire": "Rating factor",
    "Relativités GLM — {variable}": "GLM relativities — {variable}",
    "Barres d'erreur : IC à 95 %. Un intervalle qui contient 1 indique une modalité non distincte de la "
    "référence : candidate au regroupement.": (
        "Error bars: 95% CI. An interval containing 1 means the level is not distinct from the "
        "reference: a candidate for grouping."
    ),
    "Significativité des variables (tests du rapport de vraisemblance, Type III)": (
        "Variable significance (likelihood-ratio tests, Type III)"
    ),
    "GLM pénalisé (lasso fusionné adaptatif) : regroupement automatique des modalités": (
        "Penalized GLM (adaptive fused lasso): automatic grouping of levels"
    ),
    "Pour une variable ordonnée, chaque coefficient mesure l'écart entre deux tranches voisines ; la "
    "pénalité L1 met à zéro les écarts non significatifs, ce qui **fusionne** les tranches. λ règle le "
    "compromis parcimonie / performance ; il est choisi par validation croisée (règle « 1 écart-type »).": (
        "For an ordered variable, each coefficient measures the step between two neighbouring bands; the "
        "L1 penalty sets non-significant steps to zero, which **merges** the bands. λ sets the "
        "parsimony / performance trade-off; it is chosen by cross-validation (one-standard-error rule)."
    ),
    "Coefficients non nuls": "Non-zero coefficients",
    "Déviance de validation croisée": "Cross-validation deviance",
    "Comparer GLM et GLM pénalisé sur": "Compare GLM and penalized GLM on",
    "**Importance des variables (SHAP moyen, échelle log)**": "**Variable importance (mean SHAP, log scale)**",
    "|contribution SHAP| moyenne": "mean |SHAP contribution|",
    "**Interactions que le GLM n'a pas captées**": "**Interactions the GLM did not capture**",
    "Part de la variance de log(GBM / GLM) expliquée par chaque couple de variables au-delà de leurs "
    "effets séparés. Un score élevé suggère d'ajouter l'interaction au GLM.": (
        "Share of the variance of log(GBM / GLM) explained by each pair of variables beyond their "
        "separate effects. A high score suggests adding the interaction to the GLM."
    ),
    "Tables de facteurs exportées pour le moteur de tarification": "Factor tables exported for the rating engine",
    "Télécharger les facteurs (CSV pour Excel)": "Download the factors (CSV for Excel)",
    # ------------------------------------------------------------ cotation
    "Tarif publié": "Published tariff",
    "Chargement du tarif…": "Loading the tariff…",
    "Latitude": "Latitude",
    "Longitude": "Longitude",
    "En zone inondable": "In a flood zone",
    "Construction": "Construction",
    "Secteur d'activité": "Business sector",
    "Surface (m²)": "Floor area (m²)",
    "Chiffre d'affaires (k€)": "Turnover (k€)",
    "Capital assuré (€)": "Sum insured (€)",
    "Protection incendie": "Fire protection",
    "Alarme vol": "Burglar alarm",
    "Âge du bâtiment (ans)": "Building age (years)",
    "Franchise (€)": "Deductible (€)",
    "Orientation": "Farm type",
    "SAU (ha)": "Farmed area (ha)",
    "Stockage de fourrage": "Fodder storage",
    "Photovoltaïque": "Solar panels",
    "Valeur des bâtiments (€)": "Building value (€)",
    "Valeur du matériel (€)": "Equipment value (€)",
    "Âge moyen du matériel (ans)": "Average equipment age (years)",
    "Coter": "Quote",
    "Prime commerciale HT": "Commercial premium (excl. tax)",
    "Prime technique": "Technical premium",
    "Zone tarifaire": "Rating zone",
    "Région : {region}": "Region: {region}",
    "Prime pure attritionnelle": "Attritional pure premium",
    "Chargement cat (climat)": "Cat loading (climate)",
    "Frais, marge et minimum": "Expenses, margin and minimum",
    "€ HT": "€ excl. tax",
    "Facteurs de fréquence appliqués (relativités GLM)": "Frequency factors applied (GLM relativities)",
    "Réponse brute du service (identique à l'API REST)": "Raw service response (same as the REST API)",
    # ------------------------------------------------------------ sinistres graves
    "Sinistres graves d'entreprises": "Commercial large losses",
    "Données réelles FFSA (CASdatasets)": "Real FFSA data (CASdatasets)",
    "Jeu de données": "Dataset",
    "Garantie": "Cover",
    "Incendie d'entreprises (1982-1996)": "Commercial fire (1982-1996)",
    "Pertes d'exploitation (1985-2000)": "Business interruption (1985-2000)",
    "Seuil u": "Threshold u",
    "Forme ξ": "Shape ξ",
    "IC 90 % bootstrap : [{bas} ; {haut}]": "90% bootstrap CI: [{bas}; {haut}]",
    "Échelle σ": "Scale σ",
    "Dépassements / an": "Exceedances / year",
    "ξ ≈ {xi} ≥ 0,5 : queue très lourde, variance théoriquement infinie. Un sinistre isolé peut représenter "
    "plusieurs années de charge : il faut écrêter et mutualiser.": (
        "ξ ≈ {xi} ≥ 0.5: very heavy tail, theoretically infinite variance. A single claim can represent "
        "several years of losses: cap it and pool the excess."
    ),
    "Choix du seuil": "Threshold choice",
    "**Fonction d'excès moyen**": "**Mean excess function**",
    "Seuil (k€ 2007)": "Threshold (2007 k€)",
    "Excès moyen (k€)": "Mean excess (k€)",
    "Linéaire et croissante au-delà du seuil : signature d'une queue de Pareto (ξ > 0).": (
        "Linear and increasing above the threshold: the signature of a Pareto tail (ξ > 0)."
    ),
    "**Stabilité de ξ selon le seuil**": "**Stability of ξ across thresholds**",
    "ξ estimé": "Estimated ξ",
    "On retient un seuil à partir duquel ξ est stable : plus haut, la variance d'estimation augmente "
    "(moins de points).": (
        "We pick a threshold from which ξ is stable: higher up, the estimation variance increases "
        "(fewer points)."
    ),
    "Niveaux de retour": "Return levels",
    "Période de retour (ans)": "Return period (years)",
    "Sinistre (k€ 2007)": "Loss (2007 k€)",
    "Sinistre de période de retour {T} ans (échelle du marché)": "{T}-year return-period loss (market scale)",
    "{montant} M€ (2007)": "€{montant}M (2007)",
    "Échelle marché (toutes sociétés FFSA) : pour un assureur, λ est proportionnel à sa part de marché ; "
    "l'extrapolation au-delà de 2 à 3 fois la durée d'observation est très incertaine.": (
        "Market scale (all FFSA insurers): for one insurer, λ is proportional to its market share; "
        "extrapolating beyond 2 to 3 times the observation period is highly uncertain."
    ),
    "Écrêtement et chargement de mutualisation": "Capping and pooling loading",
    "Plafond d'écrêtement (quantile des sinistres)": "Capping level (claim quantile)",
    "Plafond": "Cap",
    "Chargement graves": "Large-loss loading",
    "Part de la charge au-delà du plafond": "Share of losses above the cap",
    "Les {part_sinistres} de sinistres les plus graves portent {part} de la charge : on modélise la prime "
    "pure sur les charges écrêtées (segmentation stable) et on mutualise l'excédent par un chargement "
    "uniforme de {chargement}.": (
        "The largest {part_sinistres} of claims carry {part} of losses: the pure premium is modelled on "
        "capped losses (stable segmentation) and the excess is pooled through a flat loading of {chargement}."
    ),
    "Profil annuel des sinistres": "Annual claims profile",
    # ------------------------------------------------------------ climat
    "Open data : Cat Nat & tempêtes (réel)": "Open data: Cat Nat & windstorms (real)",
    "Chaîne cat du portefeuille (simulé)": "Portfolio cat chain (simulated)",
    "Données Cat Nat absentes. Étapes : `iard data download` (GASPAR + communes), puis `iard run-real`.": (
        "No Cat Nat data. Steps: `iard data download` (GASPAR + municipalities), then `iard run-real`."
    ),
    "Périls": "Perils",
    "Année de survenance": "Year of occurrence",
    "Reconnaissances communales": "Municipal recognitions",
    "Péril": "Peril",
    "Les pics correspondent aux grands événements (ex. inondations de 1999, sécheresses 2003 et 2022). "
    "Les années récentes sont incomplètes : les arrêtés sont publiés avec retard.": (
        "Peaks match major events (e.g. 1999 floods, 2003 and 2022 droughts). Recent years are "
        "incomplete: decrees are published with a delay."
    ),
    "Péril détaillé": "Detailed peril",
    "**Événements les plus étendus**": "**Most widespread events**",
    "**Période de retour selon l'étendue**": "**Return period by extent**",
    "Zonier inondation communal": "Municipal flood zoning",
    "Zones affichées": "Zones shown",
    "Fréquence annuelle d'arrêtés par commune, crédibilisée vers la moyenne départementale "
    "(Z = n / (n + k)), puis classée en 5 zones. Usage : variable tarifaire ou chargement cat en MRP / Agri.": (
        "Annual decree frequency by municipality, credibility-weighted towards the department mean "
        "(Z = n / (n + k)), then classified into 5 zones. Use: rating factor or cat loading for commercial / "
        "agricultural property."
    ),
    "Tempêtes : journées de vent généralisé": "Windstorms: days of widespread wind",
    "**Rafales de période de retour 10, 50 et 100 ans par station (GEV)**": (
        "**10, 50 and 100-year return-period gusts by station (GEV)**"
    ),
    "Périmètre": "Scope",
    "Perte annuelle moyenne (AAL)": "Average annual loss (AAL)",
    "Période de retour (ans, échelle log)": "Return period (years, log scale)",
    "Perte (€)": "Loss (€)",
    "AEP : probabilité que la perte cumulée de l'année dépasse un montant. OEP : idem pour le plus gros "
    "événement de l'année. L'OEP sert à dimensionner la réassurance par événement, l'AEP le capital.": (
        "AEP: probability that the year's aggregate loss exceeds an amount. OEP: same for the year's largest "
        "event. The OEP sizes per-event reinsurance, the AEP sizes capital."
    ),
    "S/P climatique observé par péril": "Observed cat loss ratio by peril",
    "Principaux événements observés": "Main observed events",
    "Événement le plus coûteux : {type} du {date}, {nb} sinistres, {charge} ({part} de la charge "
    "climatique 2019-2025).": (
        "Costliest event: {type} on {date}, {nb} claims, {charge} ({part} of 2019-2025 cat losses)."
    ),
}

# En-têtes de colonnes des tableaux (noms des colonnes des CSV produits par les pipelines).
COLONNES_EN = {
    "controle": "check",
    "nb_anomalies": "n_anomalies",
    "statut": "status",
    "product": "product",
    "produit": "product",
    "annee": "year",
    "indicateur": "indicator",
    "base_technique": "technical_base",
    "comptabilite": "accounting",
    "ecart": "gap",
    "ecart_relatif": "relative_gap",
    "periode": "period",
    "alerte": "alert",
    "modele": "model",
    "deviance_gamma": "gamma_deviance",
    "deviance_poisson": "poisson_deviance",
    "predit_sur_observe": "predicted_over_observed",
    "duree_s": "duration_s",
    "ddl": "df",
    "n_modalites": "n_levels",
    "n_niveaux_distincts": "n_distinct_levels",
    "force_interaction": "interaction_strength",
    "composante": "component",
    "garantie": "cover",
    "modalite": "level",
    "relativite": "relativity",
    "canal": "channel",
    "nb_sinistres": "n_claims",
    "charge_totale": "total_losses",
    "sinistre_max": "max_claim",
    "mediane": "median",
    "plafond_keur": "cap_keur",
    "chargement_empirique": "empirical_loading",
    "chargement_gpd": "gpd_loading",
    "date_debut": "start_date",
    "date_fin": "end_date",
    "nb_communes": "n_municipalities",
    "nb_departements": "n_departments",
    "nb_communes_min": "min_municipalities",
    "evenements": "events",
    "periode_retour_ans": "return_period_years",
    "zone_catnat": "catnat_zone",
    "communes": "municipalities",
    "freq_moyenne": "mean_frequency",
    "debut": "start",
    "fin": "end",
    "part_stations_max": "max_share_of_stations",
    "rafale_max": "max_gust",
    "indice_severite": "severity_index",
    "n_annees": "n_years",
    "forme_gev": "gev_shape",
    "rafale_10ans_kmh": "gust_10y_kmh",
    "rafale_50ans_kmh": "gust_50y_kmh",
    "rafale_100ans_kmh": "gust_100y_kmh",
    "peril": "peril",
    "rayon_km": "radius_km",
    "charge": "incurred",
}

# Valeurs textuelles des tableaux et des listes de choix.
VALEURS_EN = {
    # statuts
    "OK": "OK",
    "KO": "FAILED",
    "ÉCART": "GAP",
    "ECART": "GAP",
    "stable": "stable",
    "vigilance": "watch",
    "changement": "shift",
    # modèles
    "penalise": "penalized",
    # canaux
    "agent": "agent",
    "courtier": "broker",
    "direct": "direct",
    # indicateurs de réconciliation
    "primes_acquises": "earned_premium",
    "charge_sinistres": "incurred_losses",
    "nb_sinistres": "claim_count",
    # contrôles de qualité
    "sinistres_sans_contrat": "claims_without_policy",
    "sinistres_survenance_hors_exercice": "claims_outside_policy_year",
    "declaration_avant_survenance": "reported_before_occurrence",
    "charges_negatives": "negative_amounts",
    "doublons_contrat_exercice": "duplicate_policy_years",
    "expositions_invalides": "invalid_exposures",
    # périls
    "inondation": "flood",
    "secheresse": "drought",
    "submersion_marine": "coastal_flooding",
    "mouvement_terrain": "landslide",
    "vent_cyclonique": "cyclonic_wind",
    "tempete": "windstorm",
    "grele": "hail",
    "seisme": "earthquake",
    "autre": "other",
    # composantes du tarif exporté
    "frequence": "frequency",
    "cout_moyen": "average_cost",
    # secteurs MRP
    "restaurant": "restaurant",
    "boulangerie": "bakery",
    "commerce_alimentaire": "food retail",
    "commerce_non_alimentaire": "non-food retail",
    "bureau_services": "office / services",
    "pharmacie": "pharmacy",
    "garage_auto": "car garage",
    "artisan_btp": "building trades",
    "hotel": "hotel",
    "coiffure_esthetique": "hair & beauty",
    # orientations agricoles
    "grandes_cultures": "arable crops",
    "elevage_bovin": "cattle farming",
    "viticulture": "vineyards",
    "maraichage": "market gardening",
    "polyculture_elevage": "mixed farming",
    "arboriculture": "orchards",
    # construction
    "dure": "masonry",
    "mixte": "mixed",
    "legere": "light",
    # périmètres
    "total": "total",
    "mrp": "commercial",
    "agri": "agricultural",
}
