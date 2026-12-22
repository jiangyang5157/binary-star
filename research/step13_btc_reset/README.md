# Step13 — BTC fresh long+short R&D (EMA21/55 default; EMA8 optional; EMA200 excluded)

**Scope: offline research only; current BTC live `trend_pullback_limit` untouched.** 720d BTC futures observations/features (69,398 rows); no raw re-pull/obs rebuild. 21/55 default; 8 optional; 200 not used in any new candidate. Open-minded families: breakout, pullback, prior-day VAH/VAL mean reversion; session, ATR, volume; long+short.

## Initial scan

`scan_btc.py`: 3,105 configs; BRK / PB / PDVA; both sides; features `m_*`, `h_ema*_slope`, `pd_*`, `hour/dow` (bar-open), ATR percentile, volume ratio. No EMA200.

### Promising but Gate not passed

| family / candidate | no-timeout | standard 72h | Gate |
|---|---|---|---|
| **PDVA ma2_px55 ny_overlap atr40 s3.5 t3** | n34 +16.69R PF1.81 DD−6.00 boot −0.0893 quarter 0.875 | n35 +17.62R PF2.03 DD−5.00 boot +0.0226 quarter 1.0 | **REJECT** (noTO bootstrap) |
| BRK ma2_slope asia n20 atr60 vr1.2 s5 t8 | n61 +61.17R PF2.36 DD−6.43 boot +0.176 quarter 0.75 | n114 −6.98R PF0.96 DD−20.87 boot −0.359 | **REJECT** (standard net) |
| PDVA ma2 london_ny atr20 s5 t4 | n87 +39.30R PF1.67 DD−15.23 | n118 −0.325R PF1.04 DD−19.85 | **REJECT** (standard net) |
| PB ma2 all atr60 s4 t6 | n133 +34.80R PF1.30 DD−24.37; long ≈ +2.69 / short +32.10 | not run | no Gate (weak) |

Artifacts: `scan_results.csv`, `scan_std_top.log`, `reports/`.

### Key finding: 72h standard vs no-timeout divergence

- Long-horizon breakout (5ATR stop / 8R TP) can be strong no-timeout (n61 +61.2R, boot +0.176) but **loses under 72h standard** (n114 −6.98R) because too many unresolved winners become 72h timeouts; Gate REJECT.
- Shorter PDVA (3.5ATR / 3R) resolves faster and is **positive in both horizons**; the closest candidate `ma2_px55 ny_overlap atr40` is REJECT **only because no-timeout bootstrap p05 −0.0893** (standard passes all criteria; n34).
- So next search should score **both 72h and no-timeout** up front, and seek slightly more n / bootstrap stability; do not accept no-timeout-only candidates.

### Long/short

- BRK top candidate: both sides positive in lab (long n33 +17.1R; short n35 +42.7R).
- PDVA ma2_px55 ny_overlap atr40: both sides positive (long n14 +4.06R; short n20 +13.87R).
- **No Gate-ready BTC long or short yet.**

## Current state

- Current BTC live remains old `trend_pullback_limit` (`btc_trend_pullback_limit_r1`, EMA8/21/55/200) — **not changed**.
- No live binding/config changes from this research; dashboard state unchanged.
- Next: dual-horizon scan; try PDVA atr20/atr60 and ma3 variants; improve n/bootstrap; only Gate PASS candidates go forward.

## Round 2 — PDVA threshold variants, still no Gate PASS

Gate-tested closer PDVA variants:

| candidate | n std/noTO | net R std/noTO | PF std/noTO | boot p05 std/noTO | Gate |
|---|---|---:|---:|---:|---|
| ma2_px55 ny_overlap atr20 s3.5 t3 | 42 / 41 | +18.77 / +16.15 | 1.87 / 1.62 | −0.0014 / −0.0947 | REJECT |
| ma2_px55 ny_overlap atr40 s3.5 t3 | 35 / 34 | +17.62 / +16.69 | 2.03 / 1.81 | +0.0226 / −0.0893 | REJECT |
| ma2_px55 ny_overlap atr60 s3.5 t3 | 31 / 30 | +14.84 / +17.40 | 2.04 / 1.99 | +0.0005 / −0.0654 | REJECT |
| ma3 london_ny atr20 s3.5 t3 | 42 / 38 | +15.64 / +11.89 | 1.70 / 1.49 | −0.0731 / −0.2082 | REJECT |

- **Closest remains `ma2_px55 ny_overlap atr40 s3.5 t3`**: standard passes all; no-timeout net/PF/DD/quarter are okay; only no-timeout bootstrap p05 −0.0893 fails.
- Lower ATR (atr20) gives more n but worse PF/DD/boot; higher ATR (atr60) gives PF ~2 but n=30 and noTO boot −0.0654.
- Adding 8 (`ma3`) / London session does not rescue bootstrap in this family.
- **No Gate-ready BTC long or short yet; no live changes.** Next: dual-horizon search outside this grid (funding/OI/CVD/volume/session combinations; or alternative entry/target geometry) rather than over-tuning PDVA threshold on the same data.

## Gate PASS — BTC fresh candidate (2026-12-22)

**`ma2_px55 ny_overlap atr30 s3.5 t3`**

```text
EMA21 > EMA55 且 close > EMA55（空头镜像）
weekday NY overlap 12–17 UTC
prior-day VAL sweep long / VAH rejection short
ATR pct >= 30
stop 3.5 × micro ATR
TP 3R
market, no timeout
无 EMA8；无 EMA200
```

`reports/btc-pdva-ma2px55-nyoverlap-atr30-s3.5-t3.{md,json}` — **Gate PASS**:

| metric | standard 72h | no-timeout |
|---|---:|---:|
| n | 37 | 36 |
| net R | **+23.261** | **+22.321** |
| avg R | +0.629 | +0.620 |
| PF | **2.35** | **2.06** |
| maxDD | −5.00R | −6.00R |
| bootstrap p05 | **+0.1534** | **+0.0689** |
| quarter ratio | **1.00** | 0.875 |
| tp/sl fail | 0/0 | 0/0 |

Side split (lab, same config, no-timeout):
- long n15 +6.87R, PF1.67, DD−5.67;
- short n21 +16.73R, PF2.39, DD−4.39.

Standard side split (lab):
- long n15 +7.51R PF1.82 DD−4.57;
- short n22 +17.72R PF3.01 DD−2.91.

Splits (no-timeout): early 31 trades +21.19R; current 5 +2.40R; **val (after 2026-11-01): 0 trades**. Candidate is in-sample; Gate PASS but **no late OOS trades**; not a pristine forward validation.

Order frequency: n37 over 722.9d ≈ **1 order / 19.5 days** (standard) / n36 ≈ 1 / 20.1 days (no-timeout). Low frequency.

## Current state

- **BTC live still old `trend_pullback_limit`; not changed.**
- New candidate is **not released/bound**; awaits user approval (goal: no live changes without approval).
- Current XAUT: `xaut_pdva_short` (10) + old `capitulation_bounce_long` (20); unchanged.

## Round 3 — robustness around the selected candidate

Gate-tested nearby PDVA `ma2_px55` NY-overlap variants (stop 3.5 × micro ATR; session/trend fixed):

| candidate | n std/noTO | net R std/noTO | PF std/noTO | maxDD std/noTO | boot p05 std/noTO | Gate |
|---|---:|---:|---:|---:|---:|---|
| **atr30, target 3R — SELECTED** | 37 / 36 | +23.26 / +22.32 | 2.35 / 2.06 | −5.00 / −6.00 | +0.1534 / +0.0689 | **PASS** |
| atr30, target 4R | 35 / 34 | +15.99 / +20.15 | 1.94 / 1.89 | −5.00 / −5.56 | −0.0189 / +0.0038 | PASS |
| atr50, target 4R | 33 / 32 | +16.19 / +22.59 | 2.02 / 2.09 | −4.46 / −5.56 | −0.0022 / +0.0839 | PASS |
| atr40, target 3R | 35 / 34 | +17.62 / +16.69 | 2.03 / 1.81 | −5.00 / −6.00 | +0.0226 / −0.0893 | REJECT |
| atr20, target 3R | 42 / 41 | +18.77 / +16.15 | 1.87 / 1.62 | −6.26 / −9.03 | −0.0014 / −0.0947 | REJECT |
| atr60, target 3R | 31 / 30 | +14.84 / +17.40 | 2.04 / 1.99 | −3.35 / −4.86 | +0.0005 / −0.0654 | REJECT |

- **Selected: atr30 + target 3R** — best standard net/PF, highest both-horizon bootstrap, n37/36.
- **Not a fully robust parameter plateau**: atr30-target3 / atr30-target4 / atr50-target4 pass; atr20/40/60-target3 fail no-timeout bootstrap. At least two target geometries and two ATR thresholds pass, but selection is still in-sample.
- Standard-quarter performance of selected candidate: **8/8 quarters positive** (2025Q1–2026Q4): +2.38, +4.44, +2.80, +4.31, +4.84, +2.94, +0.58, +1.92R.
- No-timeout: 7/8 quarters positive (2026Q3 −1.57R).
- No trades after 2026-11-01 in no-timeout run (val n=0), so **no pristine late OOS**; Gate PASS is in-sample + quarterly. Do not call validated production.
- **Current BTC live `trend_pullback_limit` is unchanged; candidate not released.** Await user approval.


## Release 2026-12-22

User approved both new strategies live. BTC binding replaced old `trend_pullback_limit` with new `btc_pdva_r1` (priority 10; long+short). Production evaluator `src/pipeline/strategy_decision/btc_pdva.py`; parity **74/74** signals vs research sequence. XAUT binding now only `xaut_pdva_short_r1`; old XAUT long `capitulation_bounce_long_r1` removed/archived in this same reset. Current live: BTC PDVA, XAUT PDVA short, ETH funding-short. Tests 244 passed; config_validate 0/0; dashboard still stopped; user restarts/Arms/Starts.


### 2026-12-22 — APR default 0 re-Gate (PASS)

Gate default changed to `borrow_apr=0.0` (fee/slippage still included; interest excluded). Old `.md/.json` with borrow_apr=0.1 are legacy.

- `reports/btc-pdva-ma2px55-nyoverlap-atr30-s3.5-t3-apr0.*` — **Gate PASS** (`--set min_atr_percentile=30`):
  - standard n37 +24.218R avg +0.655R PF2.35 DD−5.00R boot +.1784 quarter 1.00;
  - no-timeout n36 +23.594R avg +0.655R PF2.06 boot +.1029 quarter .875; tp/sl fail 0/0.
- See `docs/notes/gate-apr-default-2026-12-22.md`.
