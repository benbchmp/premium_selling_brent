# Projet VRP Brent : backtest d'une stratégie de prime de risque de volatilité

> Fichier de référence du projet. Claude Code : lis-le en entier avant toute action. Toutes les décisions de conception, formules, formats de données et pièges connus sont ici. Si une information manque ou contredit les données réelles, demande à Ben avant de trancher.

---

## 0. Instructions de travail pour Claude Code

- **Langue** : échanges avec Ben en français ; code, noms de variables, docstrings et commentaires en anglais.
- **Style de texte** : ne jamais utiliser " - " (tiret entouré d'espaces) comme séparateur dans la prose ; utiliser ";" à la place.
- **Profil de Ben** : étudiant MSc Financial Markets & Investments (SKEMA), CFA L1, expérience front-office (Python, VBA, Bloomberg BQuant). Il apprend visuellement : privilégier graphiques, exemples chiffrés concrets, raisonnement « comme en poste ». Réponses rigoureuses, sans complaisance.
- **Méthode** :
  1. Coder d'abord le moteur et le valider sur **données synthétiques** (section 9), avant l'arrivée des données Bloomberg.
  2. Une fonction = un test. Ne jamais passer à l'étape suivante avec un test rouge.
  3. Toute hypothèse nouvelle est ajoutée à la section 13 (journal des décisions) de ce fichier.
  4. Aucun paramètre en dur dans le code : tout passe par `config.yaml`.
  5. Zéro look-ahead (section 11). En cas de doute, le signaler explicitement.

---

## 1. Contexte

Projet choisi parmi une liste de 9 projets commodities (énoncé original, item 5) :

> *Backtest a volatility risk premium strategy on Brent, when you sell ATM options, 25 delta Call, 15 delta Call, 10 Delta Call, 25 Delta Put, 15 Delta Put, 10 Delta Put.*

**Question de recherche** : sur le Brent, la vente systématique d'options est-elle rentable une fois le risque directionnel neutralisé et les coûts inclus, et quel strike (ATM, ailes call, ailes put) capture la meilleure prime ajustée du risque ?

---

## 2. Concepts clés (version courte)

| Concept | Définition opérationnelle |
|---|---|
| Option = assurance | Le vendeur encaisse une prime et paie si le Brent bouge fortement. |
| Vol implicite (σ_i) | Vol contenue dans le prix de l'option ; ce que le vendeur facture. |
| Vol réalisée (σ_r) | Écart type annualisé des rendements effectifs du future sur la vie de l'option ; ce que le vendeur paie. |
| VRP | σ_i − σ_r. Positive en moyenne (demande structurelle de couverture : producteurs, compagnies aériennes, raffineurs, fonds). |
| Delta | Sensibilité au future ; proxy de la probabilité d'exercice. ATM ≈ 50Δ, ailes = 25/15/10Δ. |
| Skew / smile | Les ailes n'ont pas la même σ_i que l'ATM. Sur le pétrole, risque des deux côtés : puts chers en choc de demande (2020), calls chers en choc d'offre (2022). |
| Delta hedge | Neutralisation quotidienne du delta en futures, pour isoler le pari σ_i contre σ_r. |
| Gamma | Vitesse de variation du delta ; intensité de l'exposition à la vol réalisée. Maximal ATM et près de l'échéance. |

**PnL théorique d'une option vendue et delta-hedgée** (par jour) :

PnL_t ≈ ½ · Γ · F² · ( σ_i² · Δt − (ΔF/F)² )

On gagne chaque jour où le marché bouge moins que ce qui a été facturé ; on perd lourdement lors des gros mouvements. Profil « ramasser des pièces devant un rouleau compresseur » : skewness négative, kurtosis élevée.

---

## 3. Hypothèses figées

| Paramètre | Valeur par défaut | Variantes de robustesse |
|---|---|---|
| Sous-jacent | Futures ICE Brent | ; |
| Modèle de pricing | Black-76 (lognormal) | Bachelier (normal, vol en $/bbl) ; lien avec le projet 2 |
| Tenor | ~1 mois : option de la prochaine échéance mensuelle | Échéance suivante (~2 mois) |
| Fréquence | Vente mensuelle, roll à chaque expiration | ; |
| Strikes | ATM (K = F, ATM forward), 25Δ C, 15Δ C, 10Δ C, 25Δ P, 15Δ P, 10Δ P | Strangles 25Δ et 10Δ |
| Couverture | Delta hedge quotidien au settlement, avec le contrat future sous-jacent de l'option | Hebdomadaire ; non couvert |
| Taille | Normalisée par vega initial : 10 000 $ de vega par point de vol par trade | Normalisation par prime |
| Coûts options | Demi-spread de 0,75 point de vol à l'entrée (× vega) | 0 ; 0,5 ; 1,5 |
| Coûts futures | 0,5 tick par baril rebalancé (0,005 $/bbl) + 2 $ de frais par contrat | ×2 |
| Repricing quotidien | Sticky strike : vol du strike K lue sur le smile du jour | Sticky delta |
| Période | 2010-01 à la dernière date disponible | Hors crises ; par sous-période |
| Exercice | Traité comme européen (options sur futures) | ; |

Spécifications contrat : 1 000 barils par contrat ; tick 0,01 $/bbl = 10 $. Vérifier sur la fiche ICE le style d'exercice et la règle d'expiration des options (environ 3 jours ouvrés avant le dernier jour de cotation du future sous-jacent).

---

## 4. Données à extraire (Bloomberg)

Période d'extraction : **2009-12-01 à aujourd'hui**, quotidien (jours de bourse). Le mois initial sert à initialiser la vol réalisée.

### 4.1 Bloc A : indispensable

**A1. Futures**

| Donnée | Ticker / champ | Usage |
|---|---|---|
| Settlement génériques | `CO1`, `CO2`, `CO3 Comdty` ; `PX_SETTLE` (sinon `PX_LAST`) | Contrôles, pente de courbe |
| Contrat pointé par le générique | `FUT_CUR_GEN_TICKER` sur CO1, CO2 | Détection des rolls |
| Séries par contrat (méthode propre) | Chaque contrat COF0, COG0… (tickers exacts via `CT <GO>` / `FUT <GO>`) ; `PX_SETTLE` | Pricing et hedge sur le même contrat |
| Dernier jour de cotation | `FUT_LAST_TRADE_DT` par contrat | Calendrier |

**A2. Calendrier des options**

| Donnée | Source | Usage |
|---|---|---|
| Date d'expiration des options de chaque mois | `OPT_EXPIRE_DT` sur un ticker d'option de la série, ou `OMON` | T exact, dates de vente et de règlement |

**A3. Vols implicites par delta, tenor 1M, sur `CO1 Comdty`**

| Point | Champ candidat |
|---|---|
| 10Δ put | `1M_PUT_IMP_VOL_10DELTA_DFLT` |
| 25Δ put | `1M_PUT_IMP_VOL_25DELTA_DFLT` |
| ATM | `1M_CALL_IMP_VOL_50DELTA_DFLT` ou vol ATM 100 % moneyness |
| 25Δ call | `1M_CALL_IMP_VOL_25DELTA_DFLT` |
| 10Δ call | `1M_CALL_IMP_VOL_10DELTA_DFLT` |
| 15Δ | Rarement coté : interpolé (section 6.4) |

⚠️ **À vérifier en premier** dans `FLDS <GO>` + un BDH test sur 2010. Ces champs existent pour les indices actions ; leur couverture historique sur le Brent n'est pas garantie.
- Plan B : historique de surface via `OVDV`, ou tickers `BVOL` s'ils existent pour le Brent.
- Plan C : prix de settlement d'options par strike (chaîne `OMON`) puis inversion des vols soi-même.

Vérifier aussi la **convention de delta** de Bloomberg sur ces champs (forward/non actualisé ou spot/actualisé ; premium-adjusted ou non) et la noter en section 13.

**A4. Taux**

| Donnée | Ticker | Usage |
|---|---|---|
| Taux 1M USD | `US0001M Index` jusqu'à 2021, puis `SOFRRATE Index` ou `GB1M Govt` | Actualisation |

### 4.2 Bloc B : robustesse

| Donnée | Ticker / champ | Usage |
|---|---|---|
| Smile 2M | Mêmes champs avec préfixe `2M_` | Effet maturité ; interpolation de la vol pour T entre 1M et 2M |
| Bid/ask futures | `PX_BID`, `PX_ASK` sur CO1 | Calibrage des coûts de hedge |
| Bid/ask options en vol | Snapshots OVML / OMON à quelques dates (calme et crise) | Calibrage du demi-spread |
| Volume, open interest options | `VOLUME`, `OPEN_INT` sur la chaîne ou stats ICE | Liquidité réelle des 10Δ |

### 4.3 Bloc C : régimes et filtres (optionnel)

| Donnée | Ticker | Usage |
|---|---|---|
| Vol pétrole CBOE | `OVX Index` | Régime (attention : construit sur le WTI via l'USO) |
| VIX | `VIX Index` | Stress global |
| ATM 3M | `3M_CALL_IMP_VOL_50DELTA_DFLT` | Structure à terme de la vol : filtre si inversion |
| Pente futures | CO1 contre CO3 | Backwardation / contango |

### 4.4 Calculé, pas extrait

Vol réalisée ; VRP ; strikes ; greeks ; prix ; dates de crise (définies à la main : 2014-06 à 2016-02 ; 2020-02 à 2020-05 ; 2022-02 à 2022-07).

### 4.5 Conseils d'extraction

- Formule type : `=BDH("CO1 Comdty";"PX_SETTLE";"01/12/2009";"31/12/2025";"Days";"T";"Fill";"NA")`
- `Fill = NA` pour voir les trous au lieu de les masquer.
- **Synchronisation** : vols et futures au même moment de la journée (settlement partout).

---

## 5. Format des fichiers d'entrée (`data/raw/`)

Dates au format ISO `YYYY-MM-DD`, séparateur `,`, une ligne par date. Vols telles que fournies par Bloomberg (en %), converties en décimal par le loader.

| Fichier | Colonnes |
|---|---|
| `futures_generic.csv` | `date, CO1, CO2, CO3, CO1_ticker, CO2_ticker` |
| `futures_contracts.csv` (format long) | `date, contract, settle[, bid, ask]` |
| `contracts.csv` | `contract, last_trade_date, option_expiry_date` |
| `vols_1m.csv` | `date, P10, P25, ATM, C25, C10[, P15, C15]` |
| `vols_2m.csv` (optionnel) | idem |
| `rates.csv` | `date, r_1m` |
| `regimes.csv` (optionnel) | `date, OVX, VIX, ATM_3M` |

Si les fichiers réels diffèrent, adapter `data_loader.py`, jamais le reste du code.

---

## 6. Formules

Notations : F future, K strike, T maturité en années (jours calendaires / 365), r taux, σ vol lognormale (décimale), σ_N vol normale ($/bbl), N cdf normale, n pdf normale, D = e^{−rT}.

### 6.1 Black-76

- d1 = [ln(F/K) + σ²T/2] / (σ√T) ; d2 = d1 − σ√T
- Call = D · [F·N(d1) − K·N(d2)]
- Put = D · [K·N(−d2) − F·N(−d1)]
- Delta forward (convention de cotation) : call N(d1) ; put N(d1) − 1
- Delta de hedge en futures : D · N(d1) (call) ; D · (N(d1) − 1) (put)
- Gamma = D · n(d1) / (F σ √T)
- Vega = D · F · n(d1) · √T (pour 1,00 de vol ; diviser par 100 pour un point)
- Theta à calculer numériquement si besoin (bump de T).

### 6.2 Strike à partir du delta (Black-76, delta forward)

- Call de delta Δ_c : K = F · exp( −σ√T · N⁻¹(Δ_c) + σ²T/2 )
- Put de delta Δ_p (négatif, ex. −0,25) : K = F · exp( −σ√T · N⁻¹(1 + Δ_p) + σ²T/2 )
- ATM : convention K = F (ATM forward). Documenter si Bloomberg utilise la convention delta-neutral straddle.
- σ est la vol du point de delta considéré (lue sur le smile). Si la convention Bloomberg diffère (delta actualisé ou premium-adjusted), résoudre K numériquement (brentq) au lieu de la forme fermée.
- **Test** : le delta recalculé au strike obtenu doit redonner Δ cible à 1e-8 près.

### 6.3 Bachelier (normal)

- d = (F − K) / (σ_N √T)
- Call = D · [(F − K)·N(d) + σ_N√T · n(d)]
- Put = D · [(K − F)·N(−d) + σ_N√T · n(d)]
- Delta call N(d) ; put N(d) − 1 ; Gamma = D · n(d) / (σ_N√T) ; Vega = D · √T · n(d)
- Strike : call K = F − σ_N√T · N⁻¹(Δ_c) ; put K = F − σ_N√T · N⁻¹(1 + Δ_p)
- Passage σ → σ_N : par strike, trouver σ_N qui égalise le prix Black-76 (brentq). Approximation ATM : σ_N ≈ σ · F.

### 6.4 Construction du smile du jour (`surface.py`)

1. Pour chaque point coté (P10, P25, ATM, C25, C10) : calculer son strike K_i avec sa propre vol σ_i (6.2).
2. Obtenir les couples (x_i = ln(K_i/F), σ_i).
3. Interpoler σ(x) : polynôme de degré 2 par moindres carrés (défaut) ou spline cubique naturelle (variante). Extrapolation plate au-delà des 10Δ.
4. 15Δ call et put : résoudre le point fixe K tel que delta(K, σ(K)) = ±0,15 (brentq).
5. Vol pour une maturité T ≠ 1M : interpolation linéaire en **variance totale** σ²T entre 1M et 2M si le 2M est disponible ; sinon utiliser le smile 1M et documenter la limite.

### 6.5 Vol réalisée et VRP

- Rendements log quotidiens **sur le même contrat** : ret_t = ln(F_t / F_{t−1}).
- σ_r (vie de l'option) = √(252 / n · Σ ret_t²) (estimateur sans moyenne).
- VRP ex post du trade = σ_i(entrée, strike K) − σ_r(entrée → expiration).

---

## 7. Algorithme du backtest

```
for each monthly cycle (entry_date → option_expiry):
    entry_date   = first business day after previous option expiry
    contract     = futures contract whose options expire next (NOT the generic)
    T            = (option_expiry − entry_date).days / 365
    F0           = settle(contract, entry_date)
    smile0       = build_smile(vols_1m[entry_date], F0, T)

    for each strike_spec in [ATM, C25, C15, C10, P25, P15, P10]:
        K        = strike_from_delta(strike_spec, smile0, F0, T)
        sigma0   = smile0.vol(K)
        premium  = price(F0, K, T, sigma0, r0, type)
        n        = vega_target / (vega_per_vol_point(F0, K, T, sigma0) × 1000)   # contracts, fractional OK
        entry_cost = half_spread_vol × vega_target
        hedge    = +delta_hedge(F0, K, T, sigma0) × n × 1000                    # we are SHORT the option
        record day 0

        for each business day t in (entry_date, option_expiry]:
            F_t, smile_t = settle(contract, t), build_smile(vols_1m[t], F_t, T_t)
            V_t      = price(F_t, K, T_t, smile_t.vol(K), r_t, type)  # sticky strike
            pnl_opt  = −(V_t − V_{t−1}) × n × 1000
            pnl_hdg  = hedge_{t−1} × (F_t − F_{t−1})
            new_hedge = delta_hedge(...) × n × 1000
            cost_hdg = |new_hedge − hedge_{t−1}| × (half_tick + fee_per_bbl)
            record row (date, cycle, strike, F, K, sigma, V, delta, gamma, vega,
                        pnl_opt, pnl_hdg, cost_hdg)
            hedge    = new_hedge

        at expiry: V_T = intrinsic value on F_T; hedge closed at F_T
```

- **Variante non couverte** : même boucle avec hedge = 0.
- **Rebalancement hebdomadaire** : ne mettre à jour le hedge que le dernier jour de bourse de chaque semaine.
- Si une donnée manque un jour donné : reporter la position (pas de rebalancement), logger l'événement ; ne jamais remplir avec une valeur future.

**Sortie** : DataFrame `trades_daily` (une ligne par jour × strike × variante) et `trades_summary` (une ligne par cycle × strike × variante : prime, PnL option, PnL hedge, coûts, PnL net, σ_i entrée, σ_r réalisée, VRP).

---

## 8. Architecture du code

```
vrp_brent/
├── CLAUDE.md               ce fichier
├── config.yaml             tous les paramètres (section 3)
├── requirements.txt        numpy, pandas, scipy, matplotlib, pyyaml, pytest (+ xbbg/blpapi optionnel)
├── data/
│   ├── raw/                exports Bloomberg (section 5)
│   ├── synthetic/          données simulées (section 9)
│   └── processed/          parquet nettoyés
├── src/
│   ├── data_loader.py      lecture, conversion % → décimal, alignement des dates, contrôles qualité
│   ├── calendar.py         mapping date → contrat actif, dates d'entrée et d'expiration
│   ├── pricing.py          black76_*, bachelier_*, greeks, strike_from_delta, implied_vol
│   ├── surface.py          Smile (fit, vol(K), strike_for_delta), interpolation en maturité
│   ├── synthetic.py        générateur de marché simulé
│   ├── backtest.py         run_backtest(config) → trades_daily, trades_summary
│   ├── analytics.py        métriques, décomposition, régimes, VRP
│   └── plots.py            tous les graphiques
├── tests/
│   ├── test_pricing.py
│   ├── test_surface.py
│   ├── test_backtest.py
│   └── test_no_lookahead.py
├── notebooks/
│   └── report.ipynb        assemblage final des résultats
└── outputs/
    ├── figures/
    └── tables/
```

---

## 9. Données synthétiques (pour développer avant Bloomberg)

`synthetic.py` génère des fichiers au **même format** que la section 5 :

- F : GBM avec sauts (Merton), σ_r = 30 % par défaut, quelques sauts de ±10 %.
- Vols implicites : σ_i(ATM) = σ_r + VRP (VRP = 3 points par défaut), smile symétrique en U + skew paramétrable.
- Calendrier : contrats mensuels fictifs, expiration options 3 jours ouvrés avant le dernier jour de cotation.

**Tests de validation du moteur** :
1. VRP = 0, pas de sauts, hedge continu → PnL moyen hedgé ≈ 0 (à l'erreur de discrétisation près).
2. VRP > 0 → PnL moyen ATM hedgé ≈ ½ · Γ · F² · (σ_i² − σ_r²) · T agrégé, au bruit près.
3. Avec sauts → skewness du PnL des ailes nettement négative.

---

## 10. Analyse et livrables

### 10.1 Métriques (par strike × variante)

Calculées sur le PnL net mensuel (en $, et en multiples du vega cible) :
rendement annualisé ; volatilité ; Sharpe (moyenne/écart type × √12, r = 0 car le PnL est un excès de rendement) ; Sortino ; max drawdown ($ et en mois de prime) ; Calmar ; skewness ; kurtosis ; % de mois gagnants ; pire mois ; meilleur mois ; VaR et CVaR 95 % mensuelles.

### 10.2 Graphiques (`outputs/figures/`)

1. PnL cumulé des 7 stratégies (couvert), une figure ; idem non couvert.
2. Décomposition empilée : prime / PnL gamma (hedge) / coûts, par strike.
3. Série temporelle de σ_i, σ_r et VRP (ATM, 25Δ C, 25Δ P), avec zones de crise grisées.
4. Histogramme des PnL mensuels par strike (montrer la queue gauche).
5. Barres : Sharpe et pire mois par strike, côte à côte.
6. Heatmap de sensibilité : Sharpe en fonction des coûts × fréquence de hedge.
7. Performance par régime (hors crise / 2014-15 / 2020 / 2022).

### 10.3 Tableaux (`outputs/tables/`)

`metrics_hedged.csv`, `metrics_unhedged.csv`, `metrics_by_regime.csv`, `sensitivities.csv`, `vrp_stats.csv` (moyenne, médiane, % de mois positifs de la VRP par strike).

### 10.4 Conclusion attendue

Quel strike ou quelle combinaison (ex. strangle 25Δ) offre la meilleure prime ajustée du risque ; asymétrie call / put sur le pétrole ; règles de gestion du risque nécessaires pour rendre la stratégie exploitable (taille, stop, filtre de régime sur la structure à terme de la vol ou l'OVX).

### 10.5 Rapport final

Structure : question ; données et hypothèses ; méthodologie et formules ; résultats ; analyse de risque ; robustesse ; conclusion opérationnelle ; limites.

---

## 11. Pièges connus (à vérifier systématiquement)

1. **Roll du générique** : CO1 saute de contrat ; ne jamais calculer un PnL ou un rendement entre deux contrats. Toujours travailler sur `futures_contracts.csv` via `calendar.py`.
2. **Look-ahead** : strike, taille et hedge du jour t n'utilisent que des données ≤ t. La vol réalisée ne sert qu'à l'analyse. `test_no_lookahead.py` : modifier les données après t ne doit pas changer les décisions prises en t.
3. **Désynchronisation** vols / futures : tout au settlement.
4. **Convention de delta** Bloomberg (forward, actualisé, premium-adjusted) : une erreur décale tous les strikes des ailes.
5. **Vol constante maturité** : le champ 1M est une vol à maturité glissante ; l'option vieillit. Interpoler en variance totale avec le 2M, sinon documenter la limite.
6. **Sharpe trompeur** : toujours afficher kurtosis, pire mois et drawdown à côté.
7. **Coûts** : sans coûts, la vente d'ailes paraît toujours excellente.
8. **Liquidité des 10Δ** : vérifier volume / open interest avant de conclure.
9. **Taille non normalisée** : sans normalisation par vega, l'ATM domine la comparaison.
10. **Données manquantes** : jamais de forward fill silencieux sur les vols ; logger chaque trou.

---

## 12. Feuille de route

- [x] **Phase 0** : valider les hypothèses de la section 3 avec Ben ; créer `config.yaml` ; fait : hypothèses figées, `config.yaml` créé.
- [x] **Phase 1a** : Ben teste les champs de vol (A3) dans FLDS et choisit plan A, B ou C ; fait : champs `*_DFLT` jugés peu fiables, plan C retenu.
- [x] **Phase 1b** : extraction Bloomberg (blocs A puis B) au format section 5 ; fait : extraction Bloomberg faite (2009-12 à 2026-11, options par strike 2021 à 2026).
- [x] **Phase 2** : `pricing.py` + `test_pricing.py` (parité call-put, delta → strike → delta, comparaison avec OVML sur 3 cas) ; fait : `pricing.py` testé (module `smile.py` à la place de `surface.py`).
- [x] **Phase 2b** : `surface.py` + tests (smile passe par les points cotés, 15Δ cohérent, extrapolation plate) ; fait : `smile.py` construit sur les settlements OTM listés.
- [x] **Phase 3a** : `synthetic.py` + `backtest.py` validés sur données synthétiques (section 9) ; fait : `synthetic.py` + `backtest.py` validés.
- [x] **Phase 3b** : `data_loader.py` + `calendar.py` + contrôles qualité sur les vraies données ; fait : `data_loader.py` + `cycles.py` (remplace `calendar.py`).
- [x] **Phase 3c** : backtest complet sur données réelles, 7 strikes × couvert / non couvert ; fait : backtest réel 2021 à 2026, 71 cycles × 7 jambes × 9 variantes.
- [x] **Phase 4** : `analytics.py`, `plots.py`, sensibilités, régimes ; fait : `analytics.py`, `plots.py`, tables et 10 figures (régimes inclus).
- [x] **Phase 5** : `report.ipynb` et rapport écrit ; fait (2026-11-18), `notebooks/report.ipynb`, à relire par Ben.

Calendrier indicatif : 3 à 4 semaines à temps partiel ; le goulot est la donnée, pas le code.

---

## 13. Journal des décisions et questions ouvertes

### Questions ouvertes
- [ ] Les champs `1M_*_IMP_VOL_*DELTA_DFLT` sont-ils historisés sur le Brent depuis 2010 ?
- [ ] Convention de delta et d'ATM utilisée par Bloomberg sur ces champs ?
- [ ] Style d'exercice et règle d'expiration exacte des options ICE Brent (fiche ICE) ?
- [ ] Spread bid/ask réaliste en vol pour les 10Δ, en régime calme et en crise ?

### Décisions
- 2026-10-10 : modèle principal Black-76, Bachelier en robustesse ; tenor ~1M ; roll mensuel ; delta hedge quotidien ; normalisation par vega ; sticky strike ; période 2010 à aujourd'hui.
- 2026-11-09 : les champs `1M_*_IMP_VOL_*DELTA_DFLT` sont jugés peu fiables (ailes 10Δ = 25Δ la plupart des jours en 2011, 2012, 2018 à 2023 ; maturité constante 1M ; écart de ~5 à 20 points avec OVDV Settle au 2022-03-08). **Source principale = plan C** : `PX_SETTLE` par strike des options expirées (ticker à chiffre unique, ex. `COK2C 100 Comdty`), accessible seulement pour les contrats 2021 à 2026. Période principale ramenée à 2021 à 2026 ; 2010 à 2020 en robustesse sous condition de validation. Vols inversées en Black-76 alors que l'exercice est américain : biais faible attendu pour des options OTM sur futures à 1 mois, à documenter.
- 2026-11-17 : cœur du backtest 2021 à 2026 terminé (plan `docs/superpowers/plans/2026-11-09-vrp-brent-core.md`, tâches 1 à 12). Choix d'implémentation : module `cycles.py` (et non `calendar.py`, nom de module standard) ; strike = strike listé le plus proche du strike cible en delta, ATM = strike listé le plus proche de F ; option valorisée au settlement réel du strike (sticky strike sur strike listé) ; smile linéaire en ln(K/F) entre les vols implicites des OTM listées (variante quadratique en robustesse) ; strangles STR25 et STR10 ajoutés en analytics ; régimes par date d'entrée.
- 2026-11-18 : Ben valide les choix de la spec (strike listé le plus proche, valorisation au settlement, smile linéaire) ; crise 2026 fixée de 2026-02-01 à 2026-10-31 (fin de l'échantillon) ; ajout d'un bootstrap apparié des écarts de Sharpe.

---

## 14. Liens avec les autres projets de la liste

- **Projet 2** (vol implicite Bachelier en $/bbl et polynôme du skew) : `surface.py` et `pricing.bachelier_*` sont directement réutilisables ; le polynôme de degré 2 en log-moneyness est le même objet.
- **Projet 3** (time spreads) : la pente CO1/CO3 sert de variable de régime ici.

---

## 15. Glossaire

ATM : at the money ; ATMF : ATM forward (K = F) ; Δ : delta ; Γ : gamma ; vega : sensibilité à 1 point de vol ; VRP : volatility risk premium ; σ_i : vol implicite ; σ_r : vol réalisée ; sticky strike : la vol d'un strike donné est relue chaque jour sur le smile du jour ; settlement : prix de clôture officiel ICE ; OVDV / OVML / OMON / FLDS / CT : écrans Bloomberg (surface de vol, pricer d'options, chaîne d'options, recherche de champs, chaîne de contrats).
