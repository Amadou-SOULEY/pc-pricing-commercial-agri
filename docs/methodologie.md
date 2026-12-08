# Note de méthodologie

[🇬🇧 English version](methodology.md)

## 1. Fréquence × coût moyen

- **Fréquence** : GLM Poisson, lien log, `offset = log(exposition)`. La modalité de référence est la plus exposée.
  L'estimation se fait sur données **agrégées par cellule tarifaire** : la somme des sinistres et des expositions
  constitue une statistique suffisante, ce qui donne des estimateurs identiques au GLM ligne à ligne.
- **Coût moyen** : GLM Gamma, lien log, au niveau sinistre, sur charges **écrêtées** au quantile 99,5 %. La charge au-delà
  du plafond est mutualisée par un chargement multiplicatif (`(1 + chargement)` dans la prime pure). Les charges sont
  **indexées as-if** sur la dernière année, avec une inflation sinistres configurable.
- **Validation** : out-of-time sur le simulé (apprentissage jusqu'en 2023, test 2024-2025) ; échantillon test de 20 %
  par contrat sur freMTPL2. Les critères suivis sont la déviance, le Gini (Lorenz ordonné), le lift, le double lift
  GLM / GBM et le rapport prédit / observé.

## 2. GLM pénalisé (approche type Akur8)

Les variables ordonnées sont encodées « en thermomètre » : le coefficient d'une colonne mesure l'écart entre deux
modalités voisines. Une pénalité L1 sur ces écarts (**lasso fusionné**) fusionne automatiquement les modalités
voisines et lisse la courbe. Les variables nominales sont encodées en one-hot avec une pénalité L1 : les modalités
peu crédibles sont ramenées à la moyenne.

- **Lasso adaptatif** (Zou, 2006) : poids de pénalité `1/|β_GLM|`. Les vrais sauts sont peu biaisés et les écarts
  nuls tombent exactement à zéro (testé : deux tranches de même risque sont fusionnées, la relativité de 3 est retrouvée).
- **Optimisation** : FISTA avec recherche linéaire et redémarrage adaptatif, codé en numpy.
- **Choix de λ** : validation croisée sur un chemin de régularisation à démarrage à chaud, puis règle « 1 écart-type »
  **appariée par pli**.

## 3. GAM et GBM

- **GAM** : splines cubiques (nœuds aux quantiles) dans un GLM Poisson / Gamma. Il sert à voir la forme des effets
  continus (bonus-malus, âge, vétusté) et à choisir les tranches.
- **GBM** : LightGBM Poisson / Gamma, importance SHAP. Il sert surtout à **détecter les interactions** absentes
  du GLM : pour chaque paire (a, b), on calcule la part de variance de `log(GBM/GLM)` expliquée par les cellules
  croisées au-delà des effets additifs.

## 4. Zonier

1. On estime un GLM sans variable géographique et on calcule observé / attendu par commune (ou par région sur freMTPL2).
2. On applique la crédibilité de Bühlmann-Straub `Z = E / (E + k)`.
3. On lisse par noyau gaussien sur la distance de haversine, pondéré par les sinistres attendus.
4. On forme les classes par quantiles pondérés.

Sur le simulé, le zonier retrouve le champ spatial caché avec une corrélation de 0,84.

## 5. Sinistres graves (EVT)

La méthode POT ajuste une GPD au-delà d'un seuil. Le seuil est choisi à l'aide de la fonction d'excès moyen
(linéaire croissante, signe d'une queue de Pareto) et de la stabilité de ξ. Un bootstrap donne l'intervalle sur ξ.
On en déduit :

- le niveau de retour `u + GPD⁻¹(1 − 1/(T·λ_u))` ;
- le chargement d'écrêtement `E[(X−c)+] / E[min(X,c)]`, calculé en empirique et en GPD.

## 6. Climat

- **Cat Nat (réel)** : les arrêtés sont classés par péril (inondation, sécheresse, submersion, mouvements de terrain).
  On les regroupe en événements par proximité des dates de début, puis on calcule les périodes de retour d'un
  événement qui touche au moins N communes. La fréquence communale est crédibilisée vers le département et donne
  un zonier inondation.
- **Tempêtes (réel)** : maxima annuels de rafale par station, ajustement GEV (niveaux 10, 50 et 100 ans). Une
  journée de tempête est une journée où au moins 5 % des stations dépassent 100 km/h.
- **Chaîne cat complète (simulé)** :
  1. Vulnérabilité calibrée sur les couples (risque, événement) observés : GLM binomial et GLM Gamma.
  2. **As-if** du catalogue 1990-2025 sur le portefeuille actuel.
  3. Modèle fréquence (Poisson) × sévérité (lognormale), courbes AEP / OEP.
  4. Chargement cat par commune, produit et zone inondable, crédibilisé vers la région.

## 7. Pilotage

- **Réconciliation** : primes, charges et nombre de sinistres par produit × exercice, avec une tolérance relative.
  À cela s'ajoutent des contrôles ligne à ligne : orphelins, dates, doublons, expositions.
- **Anti-sélection** : on définit l'adéquation tarifaire comme la prime actuelle divisée par la prime technique, et on
  la découpe en déciles. On suit, par décile, la part d'affaires nouvelles, la résiliation et le S/P. L'alerte se
  déclenche si les affaires nouvelles se concentrent sur les risques sous-tarifés et si ces risques restent davantage.
- **Dérives** : PSI du mix d'affaires nouvelles, ratio A/E d'un modèle figé par canal, CUSUM.
- **Renouvellement** : on applique le tarif cible avec lissage (plancher et plafond). La rétention est projetée par un
  modèle logistique de résiliation en fonction de l'écart au prix de marché, et le S/P est projeté avant et après.
