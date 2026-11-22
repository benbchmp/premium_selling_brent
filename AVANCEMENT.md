# Avancement du projet VRP Brent

> Suivi de l'état du projet, mis à jour à chaque étape. Le détail des choix vit dans `CLAUDE.md` (référence) et dans la spec (`docs/superpowers/specs/`), une fois rédigée.

## Où on en est

**Dernière mise à jour** : 2026-11-17 (tâches 1 à 12 faites). Tout est poussé sur `https://github.com/benbchmp/premium_selling_brent` (privé, branche `main`).
**Exécution du plan** `docs/superpowers/plans/2026-11-09-vrp-brent-core.md` en mode direct : **tâches 1 à 12 terminées** (analytics, tables et 10 figures générées dans `outputs/`). Suite de tests verte (74 tests, ~3 min 30). Run réel fait : 4 473 lignes de synthèse, 96 327 lignes journalières, aucun NaN dans `pnl_net`, COK2022 ATM K = 95 et sigma_entry = 0,466 (dans 0,49 ± 0,03), 0 % des jambes à plus de 0,03 de leur delta cible.
**Rapport** (2026-11-18) : `notebooks/report.ipynb` rédigé et exécuté (question, données, méthode, résultats couverts / non couverts, régimes, robustesse, liquidité, conclusion, limites) ; export HTML dans `outputs/report.html` (non versionné). Il relit `outputs/` et `data/processed/` : sur un autre PC, lancer d'abord `python scripts/run_backtest.py`, `python -m src.analytics`, `python -m src.plots`. Dépendances en plus : `nbformat nbconvert ipykernel`.
**Relecture** (2026-11-18, en cours) : sections 1 et 2 relues ; Ben valide le strike listé le plus proche (spec 4.5) la valorisation au settlement réel le smile linéaire (quadratique en robustesse) et la crise 2026 prolongée jusqu'au 2026-10-31 (vol implicite encore deux fois le niveau d'avant crise d'août à octobre ; 57 / 6 / 8 cycles calme / 2022 / 2026 ; section 5.2 du rapport réécrite) ; ajout d'un bootstrap apparié des écarts de Sharpe (`analytics.sharpe_diff_bootstrap`, table `sharpe_diff.csv`, section 4.0 du rapport) : 2 paires sur 36 sous 5 % (P10 > P15, STR10 > C10), soit le niveau du hasard ; aucun classement établi. Suite de tests : 75 verts.
**Prochaine étape** (2026-11-22) : notebook resynchronisé avec le test directionnel ; suite de la relecture du rapport par Ben (section 3 et suivantes) ; point ouvert : exposition directionnelle résiduelle des puts couverts ; ensuite, facultatif : extension 2010 à 2020 (bloquée par la donnée) et tenor 2M. Bachelier et smile quadratique sont déjà dans `sensitivities.csv`.
**Chiffres clés (base, couvert, 71 cycles, vega 10 000 $ par point)** : Sharpe P10 1,26 ; P15 1,00 ; ATM 1,03 ; P25 0,91 ; C15 0,78 ; C25 0,71 ; C10 0,66 ; STR25 0,87 ; STR10 1,02 (erreur standard ≈ 0,42, écarts non significatifs). Pire mois : P10 −277 k$ ; ATM −421 k$ ; C10 −773 k$ ; STR10 −934 k$. Max drawdown : P10 277 k$ ; C10 1 069 k$. Non couvert : puts Sharpe 2,7 à 7,0 (biais directionnel haussier), calls pire mois jusqu'à −3,9 M$. Coûts : P10 passe de 1,56 (spread 0) à 0,96 (1,5 point) ; hedge hebdomadaire 0,63. Liquidité : 10Δ call volume médian 250, p10 = 10.
**Questions en attente de Ben** : aucune (tous les « [choix Claude] » validés le 2026-11-18).

## Rulings pris pendant l'exécution (à relire par Ben)

- Travail direct sur `main` (pas de branche ni de worktree) : Ben veut reprendre sur un autre PC depuis `main`.
- Tâche 2 : l'approximation σN ≈ σ·F n'est testée qu'à la monnaie (fausse hors de la monnaie).
- Tâche 4 : `Market.expiries` combine `_expiries_bbg.csv` (source `bbg_option`) et `expiries.csv` pour les contrats sans fichier d'options (ex. COF2021, nécessaire comme borne du premier cycle), avec une colonne `source`.
- Tâche 5 : filtre des cycles = entrée ≥ `first_entry` et expiration ≤ `last_expiry` (sinon COF2021 donnerait un 72e cycle sans données).
- Tâche 7 : pas d'avertissement de delta pour la jambe ATM (le delta forward de K = F vaut 0,52 à 0,56 par construction) ; tolérance du test de sélection de strike 0,04 max et 0,015 médiane (le pas de 1 $ sur un future synthétique à ~47 $ déplace le delta 25Δ de ~0,07) ; `run_leg` accepte un cache de smiles optionnel ; inversion de vol vectorisée (`black76_implied_vol_vec`) ajoutée pour la vitesse.
- Le registre de progression (`.superpowers/`) n'est pas versionné : l'état de référence est `git log` plus ce fichier.

## Pour reprendre sur l'autre PC (consignes à Claude Code)

- Lire `CLAUDE.md`, puis ce fichier, puis la spec `docs/superpowers/specs/2026-11-09-vrp-brent-design.md` (prévaut sur `CLAUDE.md` sections 3 à 9), puis le plan.
- **Mode pédagogique** : Ben veut maîtriser tous les concepts. Expliquer chaque notion simplement, en français, avec exemples chiffrés, avant de lui demander de trancher ; une seule question à la fois.
- **Mettre à jour ce fichier à chaque étape** sans attendre qu'on le demande, et pousser sur GitHub.
- Installation : `git clone https://github.com/benbchmp/premium_selling_brent.git`, puis `python -m pip install pandas numpy scipy matplotlib pyyaml pytest` (versions du PC d'origine : Python 3.11.9, pandas 3.0.6, numpy 2.4.6, scipy 1.17.1, matplotlib 3.11.2).
- **Toutes les données sont dans le dépôt** (`data/raw/`) : pas besoin de Bloomberg pour coder et lancer le backtest. Seule exception : la tâche 4, étape 1 (compléter la grille de strikes à 1 $) demande le PC Bloomberg ; si Bloomberg est absent, la sauter et y revenir.
- `blpapi` n'est utile que sur le PC Bloomberg (scripts `scripts/extract.py`, `scripts/extract_options.py`, `scripts/blp.py`). Sur ce PC, lancer Python **sans** `-I` (pandas est dans le site-packages utilisateur).

## Fichiers clés

| Chemin | Contenu |
|---|---|
| `data/raw/options/<contrat>.csv` | Settlements, open interest, volume par strike, 71 cycles (entrée 2020-11-26 à expiration 2026-10-27). Noms de fichiers avec année sur 2 chiffres (`COM26.csv` : `COM6` est un nom réservé de Windows, impossible à versionner) ; la colonne `contract` des fichiers 2026 contient encore `COF6` … `COZ6` |
| `data/raw/options/_expiries_bbg.csv` | Expirations d'options réelles (font foi) et style d'exercice |
| `data/raw/bbg_20261109/` | Extraction Bloomberg complète jusqu'au 2026-11-06 (futures par contrat, génériques, taux, vols, régimes) |
| `data/raw/bbg_20261010/` | Première extraction (archive, identique sur l'historique commun) |
| `brent_vrp_data.xlsx` (racine) | Classeur Excel de la première extraction (resté à la racine car ouvert dans Excel) |
| `scripts/` | Extraction Bloomberg et diagnostics |

## Étapes

| # | Étape | Statut |
|---|---|---|
| 0 | Fichier de contexte `CLAUDE.md` | fait |
| 1 | Extraction Bloomberg | fait (rafraîchie le 2026-11-09, plus options par strike 2021 à 2026) |
| 2 | Diagnostic des données réelles | fait (constats ci-dessous) |
| 3 | Spec d'exécution | fait (2026-11-09), « [choix Claude] » à relire par Ben |
| 4 | Plan d'exécution | fait (2026-11-09), à valider par Ben |
| 5 | Exécution du plan cœur 2021 à 2026 (12 tâches) | fait (2026-11-17) |
| 6 | Rapport (`notebooks/report.ipynb`) | fait (2026-11-18), à relire par Ben |
| 7 | Extension 2010 à 2020, tenor 2M | facultatif, plus tard (plans séparés) |

## Historique du 2026-11-09 (résumé)

- Ben choisit le smile **en delta** plutôt qu'en moneyness ; les trous des champs delta sur `CO1` viennent des 6 derniers jours avant l'expiration de ses options (réparables par contrat).
- Problème majeur trouvé : ailes plates (10Δ = 25Δ) dans les champs `1M_*_DFLT` la plupart des jours de 2011, 2012, 2018 à 2023 ; la moneyness est pire. OVDV Settle au 2022-03-08 montre un vrai smile : les champs API sont faux.
- Solution : **plan C**, settlements d'options expirées par strike (`COK2C 100 Comdty`), accessibles pour 2021 à 2026 seulement ; vols recalculées cohérentes avec OVDV. Format de ticker avant 2021 introuvable (pas de help desk ni de LSEG).
- Extraction plan C, contrôle qualité, rafraîchissement des futures, mesure de l'exercice américain (négligeable), spec et plan rédigés.


## Constats sur les données (2026-10-10)

- Fichiers présents : `futures.csv`, `futures_by_contract.csv` (format large), `expiries.csv`, `vols_1m.csv`, `vols_2m.csv`, `rates.csv`, `regimes.csv`. Format différent de la section 5 de `CLAUDE.md` ; à absorber dans `data_loader.py`.
- Période : 2009-12-01 au 2026-10-09 (4 354 jours). Vols jusqu'au 2026-10-08.
- **Vols 1M par delta (10DP, 25DP, ATM50D, 25DC, 10DC) : environ 30 % de jours manquants**, concentrés autour des échéances d'options : environ 80 % de trous dans les 5 jours de bourse avant l'expiration et environ 80 % le jour d'entrée (juste après l'expiration précédente). Peu de trous en milieu de cycle. Nettement mieux en 2025 et 2026.
- **Vols par moneyness (30D et 60D, 90 % à 110 %) : quasi complètes** (1 à 4 % de trous, sans motif lié aux échéances).
- Le 2M n'existe qu'en moneyness, pas en delta. Pas de 15Δ coté.
- `expiries.csv` : règle ICE « 3 jours de bourse avant LTD » utilisée pour l'historique ; Bloomberg confirme sur 10 contrats récents, diverge sur 3. Exercice indiqué `American` sur les contrats récents (CLAUDE.md suppose européen).
- Python 3.11 installé sans pandas : environnement à créer.
- **Cohérence delta / moneyness** (3 095 jours où les deux existent) : l'ATM par delta (`1M_ATM50D`) et l'ATM 100 % (`30D_100MNY`) sont proches en général (écart médian −0,1 point) mais divergent parfois nettement (5 % des jours sous −3,9 points, 5 % au dessus de +6,0 points). Les deux grilles ne mesurent pas exactement la même chose (maturité 1M glissante contre 30 jours, ATM delta 50 contre K = F).
- **Points suspects** : certains jours, des points voisins sont identiques (ex. 2019-10-04 : 10DP = 25DP, 25DC = 10DC, 90 % = 95 %, 105 % = 110 %), ce qui ressemble à une extrapolation plate de Bloomberg plutôt qu'à des cotations. Autre cas : 2014-11-12, ATM par delta (31,6) au dessus de toutes les ailes, smile en « bosse » peu plausible. À traiter dans les contrôles qualité.

- **Cause des trous delta** : l'hypothèse « CO1 pointe vers un contrat dont les options ont déjà expiré » est rejetée (les trous existent aussi quand les options de CO1 sont vivantes). Cause côté Bloomberg inconnue. Exemple : jours d'entrée 2023-03-29 à 2023-11-28 tous manquants en delta, présents en moneyness.

## Repères chiffrés (pour comprendre)

Avec F = 80 $, vol 35 %, maturité 1 mois, Black-76, delta forward :

| Point | Strike | En % de F |
|---|---|---|
| 10Δ put | ≈ 70,6 $ | ≈ 88 % |
| 15Δ put | ≈ 72,0 $ | ≈ 90 % |
| 25Δ put | ≈ 75,0 $ | ≈ 94 % |
| ATM | 80,0 $ | 100 % |
| 25Δ call | ≈ 86,1 $ | ≈ 108 % |
| 15Δ call | ≈ 89,3 $ | ≈ 112 % |
| 10Δ call | ≈ 91,5 $ | ≈ 114 % |

La grille moneyness 90 % à 110 % couvre donc jusqu'à environ 15Δ ; les 10Δ sont en dehors (plus encore quand la vol monte, ex. 2020).

## Décisions prises pendant la spec

- 2026-10-10 : mode de travail pédagogique ; chaque concept et chaque question est expliqué simplement, avec exemples chiffrés, avant de décider.
- 2026-11-09 : **source du smile = vols par delta** (choix de Ben, contre la recommandation moneyness). Question ouverte 1 close.
- 2026-11-09 : **cœur du backtest = plan C sur 2021 à 2026** (vols recalculées à partir des settlements par strike, maturité exacte de l'option vendue). Extension 2010 à 2020 avec les champs `1M_*_DFLT` seulement si validés contre le plan C sur 2024 à 2026, présentée comme robustesse. Pas d'accès LSEG ni help desk Bloomberg.

## Constats complémentaires (2026-11-09)

- Recomptage sur les 201 cycles mensuels (entrée = 1er jour de bourse après l'expiration précédente) : smile delta complet le jour d'entrée sur **146 cycles (73 %)**, pas ~20 % comme noté le 2026-10-10 (le constat précédent est à corriger dans ce sens).
- Quand l'entrée manque, le 1er jour complet arrive à +3 jours de bourse dans 47 cas, +1 à +4 dans les autres ; aucun cycle sans aucun jour disponible.
- Trous d'entrée concentrés en 2020 (0/12), 2021 (0/12), 2022 (1/12), 2023 (2/12) : les crises 2020 et 2022 sont exactement là.
- **Trous du delta : cause trouvée et réparable** (test blpapi 2026-11-09). Le champ 1M sur `CO1` est vide pendant les ~6 derniers jours de bourse avant l'expiration des options de CO1 (75 % de trous hors 2020 à 2023, 96 % en 2020 à 2023). Les mêmes champs sur le contrat précis (`COM20 Comdty`, `CON20 Comdty`, `COM23 Comdty`) ou sur `CO2` sont complets sur avril 2020 et mars 2023. Solution : réextraire les vols delta **par contrat** (le contrat dont on vend les options), ce qui est aussi plus correct. Format de ticker expiré : `COM20 Comdty` (2 chiffres).
- **Nouveau problème majeur : ailes plates.** Part des jours où 10Δ = 25Δ (put / call) : 2011 66/71 %, 2012 47/54 %, 2018 70/78 %, 2019 75/77 %, 2020 73/64 %, 2021 91/93 %, 2022 100/100 %, 2023 97/100 %, 2024 20 % ; < 12 % en 2010, 2013 à 2016, 2025, 2026. Bloomberg extrapole à plat au-delà du 25Δ : pas d'information réelle sur les 10Δ ces années-là. Même constat sur les données par contrat.
- La moneyness est encore pire (90 % = 95 % et 105 % = 110 % : ~100 % des jours en 2011 à 2013, 2018, 2019, 2021 à 2023) : le choix du delta était le bon.
- Options expirées : `CON0C 30 Comdty` pointe vers 2030, `CON20C 30 Comdty` n'existe pas ; l'historique des prix d'options expirées (plan C) semble inaccessible par l'API. Options vivantes : `PX_SETTLE` disponible.
- OVDV (COA Comdty) : une seule source de surface disponible (« Bloomberg »), en Mid ou Settle ; OVDV affiche des points 15Δ et 35Δ, mais les champs API `1M_*_15DELTA_DFLT` / `35DELTA` sont invalides. En 2026, les valeurs de l'API concordent avec OVDV et les ailes sont réelles.
- **OVDV Settle au 2022-03-08 (contrat May-22) montre un vrai smile** : ~76 (10-15ΔP), 78 (25ΔP), 90 (ATM), 104 (25ΔC), 114 (10ΔC). Les champs API `1M_*_DFLT` du même jour donnent 91,8 / 91,8 / 83,9 / 85,7 / 85,7 : **les champs API sont faux ou inadaptés** (ailes plates, et maturité constante 1M au lieu de l'échéance réelle de 20 jours, alors que la structure par terme est très inversée).
- `IVOL_DELTA` / `IVOL_MONEYNESS` : « Field not applicable » sur les futures Brent.
- **Plan C faisable** : `PX_SETTLE`, `OPEN_INT`, `VOLUME` historiques disponibles sur les options expirées au format `COK2C 100 Comdty` (chiffre unique de l'année). Inversion Black-76 au 2022-03-08 (F = 127,98, T = 20 j) : P80 94 %, P100 76,8 %, P110 76,1 % (−0,17Δ), C130 88,8 % (0,51Δ), C150 101,9 % (0,29Δ), C180 112,9 % (0,12Δ) ; **cohérent avec OVDV**.
- Couverture du format : `COM1C` → 2021 … `COM6C` → 2026 ; 7, 8, 9, 0 → 2027 à 2030 (contrats vivants). **2010 à 2020 : format de ticker inconnu** (`COK15C`, `COK12C`, `COM20C` invalides). À chercher dans le terminal. Testé sans succès (2026-11-09) : ~20 variantes de ticker (espaces, `60.00`, année à 2 chiffres), service `//blp/instruments` (aucun résultat pour les options), `OPT_CHAIN` sur un future expiré (« not applicable »). Pas de help desk sur ce poste. Pistes restantes : autre source (LSEG/Refinitiv à SKEMA ?), ou hybride (plan C 2021 à 2026 ; champs `1M_*_DFLT` sur 2010 à 2020 uniquement les jours à ailes non plates, après validation contre le plan C sur 2024 à 2026).
- **Expirations réelles** : la règle ICE « 3 jours avant LTD » se trompe d'un jour (parfois 2 à 4) sur 10 des 71 contrats, surtout en décembre et août (jours fériés UK). Utiliser `_expiries_bbg.csv`.
- **Champs `1M_*_DFLT` contre plan C** (jour d'entrée, sur le contrat vendu, 71 cycles) : quand les ailes ne sont pas plates (28 cycles, mi-2024 à 2026), écart médian de 0,2 point au 25Δ et 0,6 point au 10Δ, donc **fiables**. Quand elles sont plates (jusqu'au début de 2024), le 10Δ put est **sous-estimé de 4 à 23 points** (−7 en moyenne) ; le 25Δ est à 1 à 4 points près (jusqu'à 8 en crise). Pour l'extension 2010 à 2020, les champs sont donc utilisables seulement les jours à ailes non plates.
- **2026 est une crise majeure dans l'échantillon** : F de 62 $ (janvier) à 105 $ (fin mars), vol ATM > 100 % en mars, skew call très prononcé (10ΔC à 123 %).
- **Exercice américain mesuré** (5 212 paires, un jour sur 5, 2021 à 2026) : prime d'exercice anticipé = prix réel de l'option dans la monnaie − prix européen déduit de l'option hors de la monnaie au même strike. Médiane 0,004 $ (intrinsèque 0 à 3 $) à 0,011 $ (10 à 20 $), 90e centile ≤ 0,04 $ ; conforme à la théorie (intrinsèque × r × T). Équivaut à ~0,05 à 0,1 point de vol ATM : négligeable.
- Pendant la vie d'un trade, 30 % des jours n'ont pas le smile delta complet en moyenne (≈ 40 % de 2020 à 2023, 5 % en 2025 et 2026).

## Questions ouvertes

1. Validation des « [choix Claude] » de la spec : close (2026-11-18, tous validés).
2. Bornes de la crise 2026 : close (2026-02-01 à 2026-10-31, validé le 2026-11-18).
3. Plus tard, sur le PC Bloomberg : compléter la grille de strikes à 1 $ (plan, tâche 4, étape 1) ; tickers des options expirées avant 2021 si une piste apparaît.
4. Questions closes : source du smile (delta, puis plan C) ; test OVDV (fait, ailes réelles en 2022 dans OVDV, fausses dans l'API) ; exercice américain (négligeable, mesuré).

## 2026-11-18 : test du biais directionnel
- `analytics.directional_table` et `cycle_returns` : lien PnL par cycle / mouvement du Brent, couvert vs non couvert (`outputs/tables/directional.csv`). 77 tests verts.
- Résultat : Brent haussier sur 42 des 71 cycles ; le hedge retire 72 à 80 % du gain non couvert des puts (5,7 à 8,0 M USD) ; corrélation PnL non couvert / prix de 0,31 à 0,53 pour les puts (modérée), de -0,61 à -0,90 pour calls et ATM. Le biais des puts est donc en grande partie, pas totalement, directionnel.
- Le doc Claude (section 5.1) contient ce résultat et un graphique couvert vs non couvert.

## 2026-11-22 : reprise sur le PC principal, notebook resynchronisé
- PC principal aligné sur `origin/main` (anciennes branches locales gardées en tags `backup/engine-local`, `backup/master-local`). 77 tests verts.
- `outputs/` et `data/processed/` régénérés (`scripts/run_backtest.py`, `src.analytics`, `src.plots`) : chiffres identiques au 2026-11-18.
- `report.ipynb` section 5.1 : ajout du test du biais directionnel (table `directional.csv`, nuage PnL / rendement du future pour P10, ATM, C10, lecture). Notebook réexécuté, `outputs/report.html` réexporté.
- Nuance ajoutée : le P10 non couvert gagne presque autant en cycle baissier (102 k$) qu'haussier (118 k$) ; son gain vient de l'absence de krach plus que du sens du marché. Le P25 est plus directionnel (193 contre 63 k$).
- **Point ouvert** : les puts couverts restent corrélés négativement au Brent (−0,27 à −0,45 ; 39 à 55 k$ par cycle baissier contre 16 à 20 k$ par cycle haussier). Cause non identifiée (le skew jouerait dans l'autre sens) ; à vérifier.

