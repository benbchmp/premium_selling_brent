# Spec : backtest VRP Brent (vente d'options ATM, 25Δ, 15Δ, 10Δ call et put)

> Date : 2026-11-09. Complète `CLAUDE.md` (référence générale) ; en cas de contradiction, **cette spec prévaut** sur les sections 3 à 9 de `CLAUDE.md`, car elle intègre ce que les données réelles ont révélé. Journal détaillé des constats : `AVANCEMENT.md`.
> Les choix marqués **[choix Claude]** n'ont pas été validés explicitement par Ben (il a demandé de sauter les questions) : à relire en priorité.

---

## 1. Intention

Répondre à la consigne : *backtest a volatility risk premium strategy on Brent, selling ATM, 25Δ, 15Δ, 10Δ calls and puts*. Question de recherche : la vente systématique d'options Brent est-elle rentable une fois le risque directionnel neutralisé et les coûts inclus, et quel strike capte la meilleure prime ajustée du risque ?

Le livrable doit être défendable « comme en poste » : données de marché réelles, pas de look-ahead, coûts inclus, risque de queue montré (pas seulement un Sharpe).

### Objectifs
- Backtest des 7 jambes (ATM, C25, C15, C10, P25, P15, P10), couvertes en delta et non couvertes, sur des **prix de marché réels**.
- Décomposition du PnL (prime, gamma / hedge, coûts), métriques de risque complètes, VRP par strike, asymétrie call / put.
- Analyse par régime, avec deux crises dans l'échantillon (2022 ; 2026).

### Non-objectifs
- Pas de stratégie optimisée (pas de recherche de paramètres sur l'échantillon).
- Pas de modélisation de l'exercice anticipé (mesuré négligeable, section 6).
- Pas de surface de vol complète (une seule échéance par cycle suffit).

### Anti-objectifs (échec même si le code tourne)
- Un Sharpe affiché sans pire mois, kurtosis et drawdown.
- Une aile 10Δ pricée avec une vol fausse (le défaut des champs Bloomberg `1M_*_DFLT`).
- Un PnL calculé entre deux contrats différents, ou une décision en t utilisant une donnée de t+1.

---

## 2. Données (décidé)

### 2.1 Source principale : prix de settlement par strike (« plan C »)
- `data/raw/options/<contrat>.csv`, format long : `date, contract, cp, strike, settle, open_int, volume`. 71 cycles, de COG21 (entrée 2020-11-26) à COZ6 (expiration 2026-10-27).
- `data/raw/options/_expiries_bbg.csv` : date d'expiration Bloomberg réelle et style d'exercice par contrat. **Fait foi** pour le calendrier (la règle « 3 jours avant LTD » se trompe sur 10 contrats sur 71).
- Extraction : `scripts/extract_options.py` (relançable, un fichier par contrat). Accès limité aux contrats 2021 à 2026 (ticker à chiffre unique, ex. `COK2C 100 Comdty`).
- Grille actuelle : pas de 1 $ entre 0,75·F et 1,35·F, pas de 5 $ au-delà. **À compléter** : pas de 1 $ sur toute la plage (tâche du plan), car les 10Δ tombent parfois dans la zone à 5 $ en forte vol.

### 2.2 Données Bloomberg complémentaires
- `data/raw/bbg_20261109/` (jusqu'au 2026-11-06) : `futures_by_contract.csv` (settlements par contrat, format large), `futures.csv` (génériques, bid/ask CO1), `rates.csv` (`RATE_1M_USED` en %), `regimes.csv` (OVX, VIX, ATM 1M/3M, pente CO1 − CO3), `vols_1m.csv`, `vols_2m.csv`, `expiries.csv`.
- Archive de la première extraction : `data/raw/bbg_20261010/` (identique sur l'historique commun).
- **Normalisation des codes contrat** obligatoire dans le loader : Bloomberg écrit tantôt `COF6`, tantôt `COF26`. Code canonique interne : racine + mois + année sur 4 chiffres (ex. `CO-F-2026`) ; correspondance vers les deux formes.

### 2.3 Champs `1M_*_IMP_VOL_*DELTA_DFLT` : rôle secondaire
Fiables seulement quand leurs ailes ne sont pas plates (écart médian 0,2 point au 25Δ et 0,6 point au 10Δ contre le plan C, mi-2024 à 2026). Sous-estiment le 10Δ put de 4 à 23 points quand elles sont plates. Servent uniquement à l'extension 2010 à 2020 (section 9) et aux graphiques de contexte.

---

## 3. Calendrier d'un cycle (décidé)

- Contrat vendu au cycle i : le contrat dont l'expiration d'options est la prochaine.
- **Date d'entrée** : premier jour de bourse strictement après l'expiration d'options du cycle précédent (dates de `_expiries_bbg.csv`).
- **Date de sortie** : expiration d'options du contrat ; règlement à la valeur intrinsèque sur le settlement du future ce jour-là ; hedge débouclé au même prix.
- T = jours calendaires jusqu'à l'expiration / 365 (27 à 35 jours à l'entrée).
- Jours de bourse : ceux de `futures_by_contract.csv` où le contrat a un settlement.

---

## 4. Choix du strike à l'entrée

1. Pour chaque strike listé du jour d'entrée, vol implicite Black-76 actualisée (taux `RATE_1M_USED`) inversée sur le **settlement de l'option hors de la monnaie** : put si K ≤ F, call si K > F.
2. Filtres : settlement ≥ `min_option_price` (défaut 0,02 $, sinon vol trop bruitée par le tick) ; inversion réussie ; vol entre 1 % et 500 %.
3. Smile du jour : **interpolation linéaire de σ en x = ln(K/F)** entre les points filtrés ; extrapolation plate. **[validé par Ben le 2026-11-18]** Raison : la grille est dense (1 $), l'interpolation passe exactement par les prix de marché ; le polynôme de degré 2 de `CLAUDE.md` est conservé en variante (lien projet 2) mais il lisse mal le skew pétrole très asymétrique (ex. mars 2026 : 10ΔP 90 %, 10ΔC 123 %).
4. Strike cible : K* tel que delta forward Black-76 (N(d1) pour un call, N(d1) − 1 pour un put) avec σ(K*) égale la cible (+0,50 ATM ; ±0,25 ; ±0,15 ; ±0,10), résolu par `brentq`. Pour l'ATM : convention ATM forward, K* = F (choix de `CLAUDE.md`), et on vend le **call** ATM.
5. **Strike traité : le strike listé le plus proche de K***. **[validé par Ben le 2026-11-18]** Raison : c'est ce qu'un trader peut réellement vendre, et on peut ensuite le valoriser chaque jour à son vrai prix de marché. Le delta effectivement obtenu est enregistré (écart attendu < 0,01 avec une grille à 1 $).

---

## 5. Valorisation et couverture quotidiennes

- **Mark-to-market = settlement réel de l'option détenue** (pas de modèle). **[validé par Ben le 2026-11-18]** Conséquence : le sticky strike et le problème de maturité glissante 1M (piège n°5 de `CLAUDE.md`) disparaissent.
- Si le settlement manque un jour : pas de nouvelle valeur ni de rebalancement ce jour-là, PnL rattrapé au jour suivant disponible ; événement loggé. Aucun forward fill silencieux.
- **Delta de hedge** = delta Black-76 de hedge en futures, D·N(d1) (call) ou D·(N(d1) − 1) (put), avec σ = vol implicite du jour **au strike détenu**, lue sur le smile du jour (donc venant de l'option OTM de ce strike si la nôtre est passée dans la monnaie).
- Taille : n = vega_cible / (vega Black-76 par point de vol × 1 000) à l'entrée, avec vega_cible = 10 000 $ ; contrats fractionnaires autorisés ; n fixe pendant le cycle.
- PnL quotidien : option −(V_t − V_{t−1})·n·1 000 ; hedge h_{t−1}·(F_t − F_{t−1}) ; coût de hedge |h_t − h_{t−1}|·(0,005 $ + 2 $/1 000 bbl).
- Coût d'entrée option : demi-spread 0,75 point de vol × vega_cible (pas de coût de sortie : détention jusqu'à l'échéance).
- Variantes de couverture : quotidienne (défaut) ; hebdomadaire (dernier jour de bourse de la semaine) ; non couverte.

---

## 6. Modèle et exercice (décidé, mesuré)

- Black-76 actualisé, options traitées comme européennes. Bachelier en variante : il ne change que les deltas de hedge (la valorisation reste le prix de marché).
- Exercice américain : prime d'exercice anticipé mesurée sur 5 212 paires (2021 à 2026), médiane 0,004 à 0,011 $/bbl, 90e centile ≤ 0,04 $ ; < 0,1 point de vol. Le smile n'utilise que des options OTM (prime quasi nulle). Assignation anticipée non modélisée ; documentée comme limite.

---

## 7. Variantes et sensibilités

| Axe | Valeurs |
|---|---|
| Couverture | quotidienne ; hebdomadaire ; aucune |
| Demi-spread option (points de vol) | 0 ; 0,5 ; 0,75 ; 1,5 |
| Coûts futures | ×1 ; ×2 |
| Combinaisons | strangle 25Δ (P25 + C25) ; strangle 10Δ (P10 + C10) ; sommes des jambes |
| Smile | linéaire (défaut) ; polynôme de degré 2 |
| Modèle de hedge | Black-76 ; Bachelier |

Hors périmètre initial : tenor 2M (fenêtre d'extraction insuffisante ; nécessiterait une réextraction).

---

## 8. Sorties et analyse

- `trades_daily` (jour × jambe × variante) et `trades_summary` (cycle × jambe × variante), colonnes de `CLAUDE.md` section 7, plus `strike_listed`, `delta_achieved`, `n_contracts`, `missing_days`.
- Métriques, graphiques et tableaux : `CLAUDE.md` section 10, sur le PnL net mensuel en $ et en multiples du vega cible.
- VRP ex post par jambe : σ_i à l'entrée (au strike détenu) − σ_r (rendements log quotidiens du même contrat, de l'entrée à l'expiration).
- Régimes : hors crise ; 2022-02 à 2022-07 ; **2026-02 à 2026-10, fin de l'échantillon [validé par Ben le 2026-11-18 sur graphique]**. Indicateurs de contexte : OVX, structure par terme de la vol, pente CO1 − CO3.
- Liquidité : open interest et volume au strike détenu, par jambe (piège n°8).
- Sur 71 mois, l'erreur type d'un Sharpe annualisé est d'environ ±0,4 : à afficher.

---

## 9. Extension 2010 à 2020 (robustesse, dernière priorité)

Champs `1M_*_DFLT` extraits **par contrat** (le contrat vendu), utilisés seulement pour les cycles dont le smile d'entrée a des ailes non plates (10Δ ≠ 25Δ des deux côtés). Valorisation par modèle (sticky strike sur le smile du jour, vol 1M), donc qualité inférieure : résultats présentés à part, jamais fusionnés avec la période principale. À lancer seulement une fois le cœur terminé.

---

## 10. Validation (méthode de `CLAUDE.md`, adaptée)

- Une fonction = un test ; pas d'étape suivante avec un test rouge.
- `synthetic.py` produit des fichiers **au format réel** (settlements d'options par strike et par contrat, futures par contrat, expirations), prix Black-76 tirés d'un smile paramétrable sur un future GBM avec sauts. Tests moteur de `CLAUDE.md` section 9 (VRP = 0 → PnL couvert ≈ 0 ; VRP > 0 → PnL ATM ≈ ½ΓF²(σ_i² − σ_r²)T ; sauts → skewness des ailes négative).
- `test_no_lookahead.py` : modifier les données après t ne change ni strike, ni taille, ni hedge en t.
- Contrôles sur données réelles : delta obtenu proche de la cible ; parité call-put sur les strikes où les deux existent ; smile du 2022-03-08 cohérent avec OVDV (≈ 76 / 78 / 90 / 104 / 114).

---

## 11. Environnement et structure

- Python 3.11 ; présents : pandas 3.0.6, numpy 2.4.6, scipy 1.17.1, matplotlib 3.11.2, blpapi. À installer : pyyaml, pytest (pyarrow optionnel, sinon CSV pour `data/processed/`).
- Structure de `CLAUDE.md` section 8, à la racine du projet ; scripts d'extraction dans `scripts/`.
- Dépôt git privé : `https://github.com/benbchmp/premium_selling_brent` (branche `main`). `data/raw/` est versionné (~22 Mo) pour pouvoir travailler sans Bloomberg ; `data/processed/` et `outputs/` sont régénérés et non versionnés.

---

## 12. Laissé au builder

Découpage en modules et signatures ; format exact de `config.yaml` ; détail des logs ; style des graphiques (règles de `CLAUDE.md`) ; ordre fin des tâches dans chaque phase.
