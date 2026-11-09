# VRP Brent : moteur de backtest (cœur 2021 à 2026) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Backtest the sale of 1-month ICE Brent options (ATM, 25/15/10Δ calls and puts), delta-hedged and unhedged, marked to real settlement prices, from the cycle entered 2020-11-26 to the one expiring 2026-10-27, and produce the metrics, tables and figures of `CLAUDE.md` section 10.

**Architecture:** Flat package `src/` of small modules: pricing (Black-76 / Bachelier) → smile (per-day implied-vol curve from listed OTM settlements) → data loading with canonical contract codes → cycle calendar → backtest engine (strike choice at entry, daily mark-to-market on the real option settle, futures hedge) → analytics → plots. A synthetic market generator writes files in the real format so the engine is validated before touching real data.

**Tech Stack:** Python 3.11, pandas 3.0.6, numpy 2.4.6, scipy 1.17.1, matplotlib 3.11.2, pyyaml, pytest. Bloomberg `blpapi` only in `scripts/` (extraction).

**Spec:** `docs/superpowers/specs/2026-11-09-vrp-brent-design.md` (prevails over `CLAUDE.md` sections 3 to 9); general reference `CLAUDE.md`; data findings `AVANCEMENT.md`.

## Global Constraints

- Code, names, docstrings, comments in English; anything addressed to Ben (logs meant for him, report text) in French; never use " - " (spaced hyphen) as a separator in prose.
- No hard-coded parameter: every value below lives in `config.yaml` and is read through `src/config.py`.
- Zero look-ahead: strike, size and hedge decided at t use only data dated ≤ t. Realised vol is analysis only.
- Never forward-fill a price or a vol silently; every gap is logged.
- Never compute a return or PnL across two different futures contracts.
- Contract size 1 000 bbl; vega target 10 000 $ per vol point per trade; option half-spread 0.75 vol point × vega target at entry; futures cost 0.005 $/bbl + 2 $ per contract (= 0.002 $/bbl) per barrel rebalanced.
- Black-76 discounted with `RATE_1M_USED` (percent in the file, decimal in code); T = calendar days / 365.
- Legs and target forward deltas: ATM = call at K* = F; C25 +0.25; C15 +0.15; C10 +0.10; P25 −0.25; P15 −0.15; P10 −0.10.
- Smile from OTM settlements only (put if K ≤ F, call if K > F), settle ≥ 0.02 $, vol in [0.01, 5.0]; linear interpolation of σ in x = ln(K/F), flat extrapolation.
- Traded strike = listed strike nearest to K* with a valid settle on entry day.
- Calendar = `data/raw/options/_expiries_bbg.csv`; entry = first futures trading day strictly after the previous cycle's option expiry.
- Canonical contract code = `CO` + month letter + 4-digit year (`COF6`, `COF26`, `COF2026` → `COF2026`); a single-digit year d maps to 2020 + d.
- Option files are named with a 2-digit year (`COM26.csv`, never `COM6.csv`: COM1 to COM9 are reserved device names on Windows); the `contract` column inside 2026 files still reads `COF6` … `COZ6`, canonicalised by the loader. Never write a file named with a single-digit COM code.
- `calendar` must not be used as a module name (shadows the stdlib): the calendar module is `src/cycles.py`.

## Review Focus

1. Held strike has no settle on some day (illiquid wing): day is skipped and logged, the PnL is caught up next available day; the unhedged cycle PnL equals the no-gap PnL exactly. Test in Task 7.
2. Bloomberg naming drift (`COF6` in option files, `COF26` in futures): both resolve to `COF2026` and the cycle finds its futures prices. Test in Task 4.
3. Held option goes deep ITM or the day's smile lacks quotes near K: hedge vol comes from the flat-extrapolated smile, no exception, no NaN hedge. Test in Task 7.
4. Expiry day: option settle missing or stale; the final value must be the intrinsic value on the future's settle, not the option settle. Test in Task 7.
5. Target delta beyond the listed grid (10Δ in a vol spike): nearest listed strike is taken, `delta_achieved` recorded, a warning logged when |delta_achieved − target| > 0.03. Test in Task 7.
Also: the last row of the Bloomberg files (2026-11-09) is empty; the loader drops dates where every futures price is NaN (Task 4).

---

### Task 1: Project setup, config and git

**Files:**
- Create: `config.yaml`, `src/__init__.py`, `src/config.py`, `pytest.ini`, `requirements.txt`, `.gitignore`, `tests/__init__.py`, `tests/test_config.py`

**Interfaces:**
- Produces: `load_config(path: str = "config.yaml") -> dict`; config keys used by later tasks:
  `paths.{bbg_dir, options_dir, outputs_dir}`, `contract.{size_bbl, single_digit_decade}`, `sizing.vega_target`, `costs.{half_spread_vol, fut_half_tick, fut_fee_per_contract}`, `smile.{min_option_price, vol_min, vol_max, method}`, `legs` (mapping leg → {cp, delta}), `backtest.{first_entry, last_expiry, delta_warn_tol}`, `variants` (list of dicts with `id, hedge, half_spread_vol, fut_cost_mult, smile, hedge_model`), `regimes` (mapping name → [start, end]), `synthetic.{...}`.

- [ ] **Step 1: Install dependencies and init git**

Run: `python -m pip install pyyaml pytest`. Git already exists (private repo `https://github.com/benbchmp/premium_selling_brent`, branch `main`); `data/raw/` **is versioned** so work can resume on a PC without Bloomberg. `.gitignore` already ignores `data/processed/`, `outputs/`, `~$*`, `__pycache__/`, `.pytest_cache/`. `pytest.ini`: `[pytest]` `pythonpath = .`, `testpaths = tests`, `markers = real: needs data/raw (skipped if absent)`.

- [ ] **Step 2: Write the failing test** `tests/test_config.py::test_config_values`

```python
cfg = load_config()
assert cfg["sizing"]["vega_target"] == 10_000
assert cfg["costs"]["half_spread_vol"] == 0.75
assert cfg["contract"]["size_bbl"] == 1000
assert cfg["legs"]["P10"] == {"cp": "P", "delta": -0.10}
assert cfg["legs"]["ATM"] == {"cp": "C", "delta": 0.50}
assert cfg["smile"]["min_option_price"] == 0.02
assert {v["id"] for v in cfg["variants"]} >= {"base", "weekly", "unhedged"}
assert cfg["regimes"]["crisis_2022"] == ["2022-02-01", "2022-07-31"]
```

- [ ] **Step 3: Run, expect FAIL** (`pytest tests/test_config.py -v`, ModuleNotFoundError)

- [ ] **Step 4: Write `config.yaml` and `src/config.py`**

Variants: `base` (daily, 0.75, ×1, linear, black76); `weekly`; `unhedged`; `cost0`, `cost05`, `cost15` (half spread 0, 0.5, 1.5); `futcost2` (×2); `quad` (smile quadratic); `bachelier` (hedge model). Regimes: `crisis_2022: [2022-02-01, 2022-07-31]`, `crisis_2026: [2026-02-01, 2026-07-31]` (provisional, spec section 8). `backtest.first_entry: 2020-11-01`, `last_expiry: 2026-10-31`, `delta_warn_tol: 0.03`. `paths.bbg_dir: data/raw/bbg_20261109`.

- [ ] **Step 5: Run, expect PASS; commit** `git add -A && git commit -m "chore: project setup and config"`

---

### Task 2: Black-76 and Bachelier pricing

**Files:**
- Create: `src/pricing.py`, `tests/test_pricing.py`

**Interfaces:**
- Produces (scalars or numpy arrays, `cp` in {"C","P"}):
  `black76_price(F, K, T, sigma, r, cp) -> float`;
  `black76_greeks(F, K, T, sigma, r, cp) -> dict` with keys `delta_fwd` (N(d1) or N(d1)−1), `delta_hedge` (D·delta_fwd), `gamma`, `vega` (per 1.00 of vol);
  `black76_implied_vol(price, F, K, T, r, cp) -> float` (brentq on [1e-4, 10]; NaN if price ≤ discounted intrinsic or not bracketed);
  `strike_from_delta(delta, F, T, sigma, cp) -> float` (closed form, `CLAUDE.md` 6.2);
  `bachelier_price(F, K, T, sigma_n, r, cp)`, `bachelier_greeks(...) -> dict` (same keys), `normal_vol_from_black(F, K, T, sigma, r, cp) -> float` (brentq so Bachelier price = Black-76 price).

- [ ] **Step 1: Write failing tests**

```python
def test_atm_call_reference():   # F=80,K=80,T=1/12,σ=0.35,r=0
    assert black76_price(80, 80, 1/12, 0.35, 0.0, "C") == pytest.approx(3.2232410068, abs=1e-9)
def test_reference_values():     # F=80,K=75,T=0.1,σ=0.35,r=0.04
    assert black76_price(80, 75, 0.1, 0.35, 0.04, "C") == pytest.approx(6.4590847121, abs=1e-9)
    assert black76_price(80, 75, 0.1, 0.35, 0.04, "P") == pytest.approx(1.4790447654, abs=1e-9)
    g = black76_greeks(80, 75, 0.1, 0.35, 0.04, "C")
    assert g["vega"] == pytest.approx(8.1987855185, abs=1e-8)
    assert g["gamma"] == pytest.approx(0.0366017211, abs=1e-9)
def test_put_call_parity():      # C − P = D(F − K)
def test_strike_table():         # F=80, σ=0.35, T=1/12
    # C25 → 86.0801, C10 → 91.5252, P25 → 75.1122, P10 → 70.6436 (abs 1e-3)
def test_delta_strike_roundtrip():   # each target in ±0.10/0.15/0.25: delta_fwd at returned K == target, abs 1e-8
def test_implied_vol_roundtrip():    # σ in {0.1, 0.35, 1.2}: implied_vol(price(σ)) == σ, abs 1e-8
def test_implied_vol_below_intrinsic_is_nan():
def test_vega_matches_bump():        # (price(σ+1e-4) − price(σ−1e-4)) / 2e-4 ≈ vega, rel 1e-6
def test_bachelier_matches_black_price():  # normal_vol_from_black then bachelier_price == black76_price, abs 1e-8
```

- [ ] **Step 2: Run, expect FAIL**
- [ ] **Step 3: Implement `src/pricing.py`** (formulas of `CLAUDE.md` 6.1 to 6.3, vectorised with numpy/scipy.stats.norm)
- [ ] **Step 4: Run `pytest tests/test_pricing.py -v`, expect PASS**
- [ ] **Step 5: Commit** `feat: Black-76 and Bachelier pricing`

---

### Task 3: Daily smile from listed settlements

**Files:**
- Create: `src/smile.py`, `tests/test_smile.py`

**Interfaces:**
- Consumes: `black76_implied_vol`, `black76_greeks` (Task 2).
- Produces: `class Smile` with
  `Smile.from_quotes(quotes: pd.DataFrame, F: float, T: float, r: float, min_price: float, vol_min: float, vol_max: float, method: str = "linear") -> Smile` where `quotes` has columns `strike, cp, settle` for one contract and one day;
  attributes `strikes: np.ndarray`, `vols: np.ndarray` (kept OTM points, sorted), `F`, `T`, `r`;
  `vol(K: float) -> float`; `strike_for_delta(target: float) -> float` (forward delta; target > 0 call, < 0 put; brentq on K with σ = vol(K)); `Smile.from_quotes` raises `ValueError` if fewer than 3 points survive the filters.
  `method="quad"`: least-squares degree-2 polynomial in x, flat beyond the outermost kept points.

- [ ] **Step 1: Write failing tests** (synthetic quotes priced with Black-76 from a known smile σ(x) = 0.35 + 0.1·x² − 0.05·x, F=80, T=30/365, r=0.04, strikes 40..140 step 1)

```python
def test_passes_through_points():   # vol(K_i) == inverted vol of the OTM quote at K_i, abs 1e-10
def test_uses_otm_side_only():       # an absurd ITM call settle at K=70 does not change vol(70)
def test_filters_min_price():        # quotes with settle < 0.02 are dropped
def test_flat_extrapolation():       # vol(10) == vols[0]; vol(500) == vols[-1]
def test_strike_for_delta_hits_target():  # for ±0.10, ±0.15, ±0.25: delta_fwd(K, vol(K)) == target, abs 1e-8
def test_recovers_generating_smile():     # vol(K) within 1e-6 of σ(ln(K/F)) at listed strikes
def test_too_few_points_raises():
@pytest.mark.real
def test_real_2022_03_08_matches_ovdv():  # COK2022 on 2022-03-08, F = 127.98, T = 20/365
    # vol(F) in [0.86, 0.92]; vol(strike_for_delta(0.25)) in [1.00, 1.08];
    # vol(strike_for_delta(0.10)) in [1.10, 1.18]; vol(strike_for_delta(-0.25)) in [0.74, 0.82]
```

- [ ] **Step 2: Run, expect FAIL**
- [ ] **Step 3: Implement `src/smile.py`**
- [ ] **Step 4: Run, expect PASS** (the `real` test may stay skipped until Task 4 exists; it reads the CSV directly with pandas)
- [ ] **Step 5: Commit** `feat: daily smile from listed OTM settlements`

---

### Task 4: Data loader with canonical contract codes, and strike-grid completion

**Files:**
- Create: `src/data_loader.py`, `tests/test_data_loader.py`
- Modify: `scripts/extract_options.py` (add a fill mode)

**Interfaces:**
- Consumes: `load_config` (Task 1).
- Produces:
  `canonical(code: str, single_digit_decade: int = 2020) -> str`;
  `@dataclass Market: futures: pd.DataFrame` (index date, columns canonical contracts, $/bbl), `rates: pd.Series` (decimal), `expiries: pd.DataFrame` (index canonical contract; columns `opt_expiry: Timestamp`, `exercise: str`), `options: pd.DataFrame` (columns `date, contract, cp, strike, settle, open_int, volume`, canonical `contract`), `regimes: pd.DataFrame | None`;
  `load_market(cfg: dict, bbg_dir: str | None = None, options_dir: str | None = None) -> Market`;
  `quality_report(m: Market) -> pd.DataFrame` (one row per contract: n_days, n_strikes, missing settle share, min/max F).

- [ ] **Step 1: Complete the strike grid on real data (Bloomberg on this PC)**

**Needs the Bloomberg PC.** If Bloomberg is not available, skip this step, continue the plan, and come back to it: the engine still works with the current grid (5 $ steps beyond 0.75·F / 1.35·F), only some 10Δ legs will carry delta warnings.
Add `FILL=1` mode to `scripts/extract_options.py`: for each existing contract file, request every integer strike in the original put/call ranges that is not yet present, append rows, keep the file sorted by `date, cp, strike`. Run `FILL=1 python scripts/extract_options.py data/raw/bbg_20261109`. Expected: log line per contract, 0 or few invalid tickers; afterwards every contract has 1 $ steps over its whole range.

- [ ] **Step 2: Write failing tests**

```python
def test_canonical():
    assert canonical("COF6") == canonical("COF26") == canonical("COF2026") == "COF2026"
    assert canonical("COK22") == "COK2022"; assert canonical("COG1") == "COG2021"
@pytest.mark.real
def test_load_real():
    m = load_market(load_config())
    assert m.futures.columns.is_unique and all(c[-4:].isdigit() for c in m.futures.columns)
    assert "COF2026" in m.futures.columns and m.futures.loc["2025-10-29", "COF2026"] == pytest.approx(64.32, abs=0.01)
    assert m.futures.index.max() == pd.Timestamp("2026-11-06")      # empty 2026-11-09 row dropped
    assert 0 < m.rates.max() < 0.2                                   # decimal
    assert m.expiries.loc["COK2022", "opt_expiry"] == pd.Timestamp("2022-03-28")
    assert set(m.options.contract) <= set(m.expiries.index)
    assert m.options.groupby(["date", "contract", "cp", "strike"]).size().max() == 1
```

- [ ] **Step 3: Run, expect FAIL**
- [ ] **Step 4: Implement `src/data_loader.py`** (reads `futures_by_contract.csv`, `rates.csv` column `RATE_1M_USED`, `regimes.csv`, `options/*.csv`, `options/_expiries_bbg.csv`; logs gaps via `logging`)
- [ ] **Step 5: Run, expect PASS; commit** `feat: data loader with canonical contract codes`

---

### Task 5: Cycle calendar

**Files:**
- Create: `src/cycles.py`, `tests/test_cycles.py`

**Interfaces:**
- Consumes: `Market` (Task 4).
- Produces: `build_cycles(m: Market, first_entry: str, last_expiry: str) -> pd.DataFrame` with columns `cycle_id` (int from 0), `contract`, `entry_date`, `expiry_date`, `prev_expiry`; one row per contract whose option expiry is in range and which has a futures settle on its entry date.

- [ ] **Step 1: Write failing tests**

```python
@pytest.mark.real
def test_real_cycles():
    c = build_cycles(load_market(cfg), "2020-11-01", "2026-10-31")
    assert len(c) == 71
    assert (c.iloc[0].contract, str(c.iloc[0].entry_date.date())) == ("COG2021", "2020-11-26")
    r = c.set_index("contract").loc["COK2022"]
    assert str(r.entry_date.date()) == "2022-02-24" and str(r.expiry_date.date()) == "2022-03-28"
    assert (c.entry_date > c.prev_expiry).all() and c.entry_date.is_monotonic_increasing
    assert ((c.expiry_date - c.entry_date).dt.days.between(20, 40)).all()
def test_entry_skips_holiday():   # synthetic Market where the day after prev expiry has no futures row → next row is the entry
```

- [ ] **Step 2: Run, expect FAIL** · **Step 3: Implement** · **Step 4: Run, expect PASS** · **Step 5: Commit** `feat: monthly cycle calendar`

---

### Task 6: Synthetic market in the real file format

**Files:**
- Create: `src/synthetic.py`, `tests/test_synthetic.py`

**Interfaces:**
- Consumes: `black76_price` (Task 2), `canonical`, `load_market` (Task 4).
- Produces: `make_synthetic(params: dict, seed: int, out_dir: str) -> None` writing `out_dir/bbg/futures_by_contract.csv`, `out_dir/bbg/rates.csv`, `out_dir/options/<contract>.csv`, `out_dir/options/_expiries_bbg.csv` in exactly the real formats (raw single-digit codes in option files, two-digit in futures, to exercise canonicalisation).
  `params` (from `config.yaml` `synthetic`): `n_cycles` (default 120), `F0` 80, `sigma_r` 0.30, `vrp` 0.03, `jump_prob` (per day) 0.0, `jump_size` 0.10, `skew` 0.0, `curv` 0.0, `r` 0.04, `strike_step` 1.
  Futures: each contract follows its own path, all contracts driven by the same GBM shocks (daily, business days); option expiry = 3 business days before futures last trade; implied vol σ_i(x) = sigma_r + vrp + skew·x + curv·x²; settles = Black-76 at that smile, rounded to 0.01, strikes from 0.4·F to 2.0·F.

- [ ] **Step 1: Write failing tests**

```python
def test_synthetic_loads(tmp_path):        # load_market on the synthetic dirs works; build_cycles returns n_cycles rows
def test_synthetic_realised_vol(tmp_path): # annualised realised vol of daily log returns within 0.30 ± 0.02 (no jumps, 120 cycles)
def test_synthetic_smile_recovered(tmp_path):  # Smile.from_quotes on an entry day: vol(F) within 0.33 ± 0.002
```

- [ ] **Step 2: Run, expect FAIL** · **Step 3: Implement** · **Step 4: Run, expect PASS** · **Step 5: Commit** `feat: synthetic market generator`

---

### Task 7: Backtest engine

**Files:**
- Create: `src/backtest.py`, `tests/test_backtest.py`

**Interfaces:**
- Consumes: `Market`, `build_cycles`, `Smile`, `black76_*`, `bachelier_*`, `normal_vol_from_black`, `load_config`.
- Produces:
  `select_strike(smile: Smile, quotes: pd.DataFrame, cp: str, target: float) -> tuple[float, float]` → (listed strike, delta_achieved); ATM: K* = F;
  `run_leg(m: Market, cycle: pd.Series, leg: str, variant: dict, cfg: dict) -> pd.DataFrame` (daily rows);
  `run_backtest(m: Market, cfg: dict, variant_ids: list[str] | None = None) -> tuple[pd.DataFrame, pd.DataFrame]` → `(trades_daily, trades_summary)`.
  `trades_daily` columns: `date, cycle_id, contract, leg, variant, F, K, sigma, V, delta_hedge, gamma, vega, hedge_bbl, pnl_opt, pnl_hdg, cost_hdg, rebalanced (bool), missing (bool)`.
  `trades_summary` columns: `cycle_id, contract, leg, variant, entry_date, expiry_date, K, delta_target, delta_achieved, n_contracts, premium, pnl_opt, pnl_hdg, cost_opt, cost_hdg, pnl_net, sigma_entry, sigma_realised, vrp, missing_days, open_int_entry, volume_entry`.

Algorithm (spec sections 4 and 5): at entry build the smile, pick the strike, size n = vega_target / (vega/100 × 1000), record premium = V0·n·1000, cost_opt = half_spread_vol × vega_target, hedge h0 = +delta_hedge·n·1000 (0 if `hedge == "none"`). Each later day t: V_t = settle of (contract, cp, K) at t; if missing and t is not the expiry, mark `missing`, no PnL, no rebalance; else pnl_opt = −(V_t − V_prev)·n·1000 and pnl_hdg = h_prev·(F_t − F_prevF) where V_prev / F_prevF are the last values actually used; rebalance on `daily` every non-missing day, on `weekly` on the last trading day of each ISO week, never on `none`; hedge σ = smile_t.vol(K) (previous σ if the day's smile raises); `bachelier` hedge model uses `bachelier_greeks` with `normal_vol_from_black`. On expiry date: V_T = intrinsic on F_T whatever the option settle; the hedge is closed with no extra cost beyond the last rebalance. `sigma_realised` = √(252/n·Σ ln(F_t/F_{t−1})²) over entry → expiry on the same contract. Combos are built later in analytics, not here.

- [ ] **Step 1: Write failing tests** (all on `make_synthetic` output in `tmp_path`, small n_cycles where the statistic allows)

```python
def test_strike_selection_delta():      # each leg: |delta_achieved − target| < 0.02 with strike_step 1
def test_zero_vrp_hedged_mean_zero():   # vrp=0, no jumps, base variant with half_spread 0 and futures costs 0, 120 cycles:
                                        # |mean pnl_net(ATM)| < 3 × std / √120
def test_positive_vrp_matches_vega():   # vrp=0.03, no jumps, flat smile, zero costs, 120 cycles:
                                        # mean pnl_net(ATM) within 3 standard errors of 30 000 $ (= vega_target × 3 points)
def test_jumps_negative_skew():         # jump_prob 0.01: skewness of pnl_net for P10 and C10 hedged < −1
def test_unhedged_pnl_identity():       # unhedged: pnl_opt summed == premium − n·1000·intrinsic(F_T), abs 1e-6
def test_missing_settle_carried():      # drop the held strike's settle on 2 mid-cycle days: those rows have missing=True,
                                        # unhedged cycle pnl_net identical (abs 1e-6) to the run without the gap
def test_expiry_uses_intrinsic():       # set the held option's settle on expiry day to 999: summary pnl unchanged
def test_deep_itm_hedge_no_nan():       # path with F +40 % mid-cycle: delta_hedge finite, |delta_hedge| ≤ 1
def test_far_target_warns(caplog):      # quotes truncated so the 10Δ is off-grid: delta_achieved recorded and a warning logged
def test_costs():                       # cost_opt == 0.75 × 10 000 per trade; cost_hdg == Σ|Δh| × 0.007
```

- [ ] **Step 2: Run, expect FAIL**
- [ ] **Step 3: Implement `src/backtest.py`**
- [ ] **Step 4: Run `pytest tests/test_backtest.py -v`, expect PASS**
- [ ] **Step 5: Commit** `feat: backtest engine on real option settlements`

---

### Task 8: No-look-ahead test

**Files:**
- Create: `tests/test_no_lookahead.py`

**Interfaces:**
- Consumes: `make_synthetic`, `load_market`, `run_backtest`.

- [ ] **Step 1: Write the test**

```python
def test_future_data_does_not_change_past_decisions(tmp_path):
    # run base variant; pick t* = entry_date of cycle 5 + 7 days; multiply every futures and option price dated > t*
    # by random factors in [0.5, 1.5]; rerun.
    # For cycles with entry_date ≤ t*: K, n_contracts, premium identical; trades_daily rows with date ≤ t*:
    # hedge_bbl, pnl_opt, pnl_hdg identical (abs 1e-9).
```

- [ ] **Step 2: Run, expect PASS** (if it fails, fix the engine in `src/backtest.py`, not the test)
- [ ] **Step 3: Commit** `test: no look-ahead`

---

### Task 9: Real-data run

**Files:**
- Create: `scripts/run_backtest.py`
- Output: `data/processed/trades_daily.csv`, `data/processed/trades_summary.csv`, `outputs/tables/data_quality.csv`, `outputs/run_log.txt`

**Interfaces:**
- Consumes: `load_config`, `load_market`, `quality_report`, `run_backtest`.

- [ ] **Step 1: Run** `python scripts/run_backtest.py` (all variants of `config.yaml`).
Expected: 71 cycles × 7 legs × 9 variants = 4 473 summary rows; log lists missing-settle days and delta warnings.

- [ ] **Step 2: Sanity checks** (print and keep in `outputs/run_log.txt`)
COK2022 base ATM: K = 95 (nearest listed to F = 95.42), sigma_entry ≈ 0.49 ± 0.03; share of base legs with |delta_achieved − target| > 0.03 below 5 %; no NaN in `pnl_net`.

- [ ] **Step 3: Commit** `feat: real-data backtest run`

---

### Task 10: Analytics

**Files:**
- Create: `src/analytics.py`, `tests/test_analytics.py`
- Output: `outputs/tables/metrics_hedged.csv`, `metrics_unhedged.csv`, `metrics_by_regime.csv`, `sensitivities.csv`, `vrp_stats.csv`, `liquidity.csv`

**Interfaces:**
- Consumes: `trades_summary` (Task 7 columns), `cfg["regimes"]`.
- Produces:
  `add_combos(summary: pd.DataFrame) -> pd.DataFrame` (appends legs `STR25` = P25 + C25 and `STR10` = P10 + C10, summing $ columns per cycle and variant);
  `metrics(pnl: pd.Series, vega_target: float) -> dict` with keys `ann_return, ann_vol, sharpe, sharpe_se, sortino, max_dd, max_dd_months_premium, calmar, skew, kurt, pct_positive, worst, best, var95, cvar95, n` (monthly PnL; Sharpe × √12, r = 0; `sharpe_se` = √((1 + SR_m²/2)/n)·√12 with SR_m the monthly Sharpe; kurtosis = excess);
  `metrics_table(summary, variant: str) -> pd.DataFrame` (one row per leg);
  `regime_label(date: pd.Timestamp, regimes: dict) -> str` ("calm" outside all ranges);
  `metrics_by_regime(summary, regimes) -> pd.DataFrame`;
  `sensitivity_table(summary) -> pd.DataFrame` (Sharpe per leg × variant);
  `vrp_stats(summary) -> pd.DataFrame` (mean, median, % positive of `vrp` per leg);
  `liquidity_table(summary) -> pd.DataFrame` (median and 10th percentile of `open_int_entry`, `volume_entry` per leg).

- [ ] **Step 1: Write failing tests** (hand-built series)

```python
def test_metrics_known_series():   # pnl = [100, −50, 100, −50]: ann_return 300, worst −50, best 100, pct_positive 0.5,
                                   # max_dd 50, sharpe == mean/std(ddof=1)·√12
def test_var_cvar():               # 20 values 1..20 minus 10: var95 == 5th-percentile loss, cvar95 == mean of tail
def test_combos_sum():             # STR25 pnl_net == P25 + C25 for each cycle
def test_regime_label():           # 2022-03-15 → "crisis_2022"; 2023-06-01 → "calm"
```

- [ ] **Step 2: Run, expect FAIL** · **Step 3: Implement** · **Step 4: Run, expect PASS**
- [ ] **Step 5: Generate the tables** from `data/processed/trades_summary.csv` via a `main()` in `src/analytics.py` (`python -m src.analytics`); commit `feat: analytics and tables`

---

### Task 11: Figures

**Files:**
- Create: `src/plots.py`, `tests/test_plots.py`
- Output: `outputs/figures/*.png`

**Interfaces:**
- Consumes: `trades_summary`, `trades_daily`, analytics functions (Task 10), `cfg["regimes"]`.
- Produces: one function per figure of `CLAUDE.md` 10.2, each `(data..., out_path: str) -> None`:
  `plot_cum_pnl(summary, variant, out_path)` (figure 1; called for `base` and `unhedged`), `plot_decomposition`, `plot_vol_vrp` (figure 3, crisis ranges shaded), `plot_pnl_hist`, `plot_sharpe_worst`, `plot_sensitivity_heatmap` (half-spread {0, 0.5, 0.75, 1.5} × hedge {daily, weekly}; the option cost is a constant per trade, so each cell re-prices `base` / `weekly` with pnl_net + (0.75 − hs) × vega_target), `plot_regimes`; plus `plot_smile_day(m, contract, date, out_path)` (entry-day smile with the 7 chosen strikes marked; used for 2022-03-08 and 2026-03-27). Read the `dataviz` skill before writing chart code.

- [ ] **Step 1: Write failing test** `test_all_figures_written(tmp_path)`: on a small synthetic run, every function writes a non-empty PNG.
- [ ] **Step 2: Run, expect FAIL** · **Step 3: Implement** · **Step 4: Run, expect PASS**
- [ ] **Step 5: Generate real figures** with `python -m src.plots`; commit `feat: figures`

---

### Task 12: Close-out

**Files:**
- Modify: `AVANCEMENT.md`, `CLAUDE.md` (section 12 roadmap ticks, section 13 decisions: `cycles.py` name, nearest listed strike, real-settle marking, linear smile)

- [ ] **Step 1:** Run the full suite `pytest -v` (real tests included); expected all PASS.
- [ ] **Step 2:** Update `AVANCEMENT.md` with the headline numbers (Sharpe, worst month, max drawdown per leg, base and unhedged) and the open points for Ben (regime dates 2026, `[choix Claude]` items).
- [ ] **Step 3:** Commit `docs: progress update after core backtest`

Out of scope for this plan (separate plans later): 2010 to 2020 extension (spec section 9), 2M tenor, `report.ipynb` and the written report.
