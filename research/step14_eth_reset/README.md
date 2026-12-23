# Step14 — ETH fresh long+short R&D (EMA21/55 default; EMA8 optional; EMA200 excluded)

**Status: initial scan only; no Gate PASS yet; ETH live `eth_funding_short` untouched.**

## Setup

- ETH 720d futures observations: 68,150; features `research/step9_eth_fut/data/eth_fut_funding_features.pkl` (68,149 rows).
- No raw re-pull/obs rebuild; 21/55 default; 8 optional; 200 not used.
- Families: breakout (BRK), pullback (PB), prior-day VAH/VAL (PDVA), funding extremes (FUND); long+short; session/ATR/volume/VP/trend.

## Initial scan highlights

| family/candidate | no-timeout | notes |
|---|---|---|
| FUND ma2_px55 london_ny atr60 s5 t4 | n52 +38.62R PF2.11 DD−6.97 boot +0.178 | lab looked strong; **exact Gate below rejected** |
| BRK ma3_slope weekday n96 atr40 vr1.2 s3 t4 | n233 +54.44R PF1.29 DD−20.52; long +21.13 / short +33.31 | high n, both sides; not Gate |
| PDVA ma2 all atr20 s5 t4 | n110 +60.10R PF1.76 DD−11.79; long +37.48 / short +22.62 | both sides; std boot likely weak |
| PDVA ma2 london_ny atr60 s5 t4 | n52 +44.48R PF2.32 DD−5.35; long +17.12 / short +27.36 | both sides |
| FUND ma2_px55 ny_overlap atr20 s5 t4 | n45 +35.57R PF2.19 DD−5.48; long +12.38 / short +23.18 | lab only |

`scan_results.csv`, `std_top_results.csv`.

## Gate attempt: funding-extreme candidate REJECT

Candidate: EMA21>EMA55 & close>EMA55 long (mirror short), London/NY weekdays 07–21 UTC, funding 90-event percentile ≤15 long / >85 short, ATR pct≥60, stop 5×micro ATR, TP 4R, market, no timeout.

- `reports/eth-fund-extreme-ma2px55-london-atr60-s5-t4.*` — **Gate REJECT**:
  - standard: n64, net **+19.215R**, PF1.56, boot **−0.0379**, quarter .875;
  - no-timeout: n49, net **+15.149R**, PF1.46, boot **−0.1895**, quarter .625;
  - tp/sl fail 0/0.
- Lab scan had shown n52/+38.6R/boot+.178; **lab not authoritative**.

### Root cause of lab vs Gate mismatch (funding)

`eth_fut_funding_features.pkl`'s `f_pct90` does **not** equal observation `positioning.funding_rate.percentile_90e` on the same bars:
- 68,149 common rows; max diff 35.56 percentile points; **29,182 rows differ by >1**; corr 0.989.
- Exact Gate/release path reads observation `percentile_90e`; scans used `f_pct90`; therefore funding-family lab results are not reliable until merged to the observation field.
- Need re-run funding scan with observation `percentile_90e` (or rebuild a research feature from observations) before judging funding candidates.

## Current state

- No ETH Gate-ready long or short yet.
- **ETH live `eth_funding_short_r1` unchanged** (old 200-based strategy); no live/binding changes; no orders.
- Next: fix funding feature (merge observation percentile_90e), re-scan FUND; dual-horizon screen BRK/PDVA; Gate top candidates.

## Round 2 — funding scan fixed to observation percentile_90e; still no Gate PASS

Merged observation `positioning.funding_rate.percentile_90e` into `eth_fut_funding_v2.pkl` (66,644 mapped of 68,149; local untracked research artifact). Re-scanned funding extremes.

Best dual-horizon lab candidates (lab boot; exact Gate below):
- ma2, ny_overlap, fthr=82, atr>=25, stop5, target6: n54/84, noTO +38.94R PF1.92 boot +0.084; std +28.66R PF1.70 boot +0.017.
- ma2, ny_overlap, fthr=82, atr>=30, stop5, target6: n54/84, +39.00/+27.95R, boot +0.086/+0.014.
- ma2, ny_overlap, fthr=82, atr>=10, stop5, target6: n55/85, +37.78/+29.01R, boot +0.062/+0.015.

**Exact Gate for `ma2 ny_overlap fthr82 atr25 s5 t6` (picked from top):**
- `reports/eth-fund-ma2-nyoverlap-f82-atr25-s5-t6.*` — **REJECT**:
  - standard: n81, net +24.873R, PF1.65, boot **−0.0182**, quarter .875; tp_fail 1;
  - no-timeout: n47, net +29.405R, PF1.88, boot **−0.0881**, quarter .875; tp/sl fail 0/0.
- Lab had n54/84 and boot +0.084/+0.017; exact Gate differs (n and boot); exact Gate is authoritative. Do not use lab as Gate evidence; exact sequence/lab alignment for this funding candidate still needs investigation (merge only fixed the field mismatch, not full parity).

## Current state after Round 2

- **ETH live still old `eth_funding_short_r1`; no ETH live change.**
- No ETH Gate-ready long or short yet.
- No 200 in candidates; 8 optional; 21/55 default.
- Next: exact Gate/lab parity for funding; evaluate high-n BRK/PDVA candidates; look for long/short Gate pass.

## Round 2 — refined funding thresholds; Gate still rejects

Scanned around the near-pass `ma2 ny_overlap` funding family (fthr 75–85, ATR 10–30, stop 4–6, target 3–6) using observation `percentile_90e` (v2).

Best lab candidates (both lab boots positive):
- `ma2 ny_overlap fthr82 atr25 s5 t6`: n54/84, +38.94/+28.66R, PF1.92/1.70, boot +0.084/+0.017.
- `ma2 ny_overlap fthr82 atr30 s5 t6`: n54/84, +39.00/+27.95R, boot +0.086/+0.014.
- `ma2 ny_overlap fthr82 atr10 s5 t6`: n55/85, +37.78/+29.01R, boot +0.062/+0.015.

**Exact Gate for `ma2 ny_overlap fthr82 atr25 s5 t6`: REJECT**
- standard: n81, +24.873R, PF1.65, DD−9.38R, boot **−0.0182**, quarter .875, tp_fail 1;
- no-timeout: n47, +29.405R, PF1.88, DD−7.45R, boot **−0.0881**, quarter .875.
- Sequence and lab signal sets are identical (**1008/1008**), so mismatch is in simulation/horizon/entry semantics, not signal definition. Exact Gate remains authoritative.

No ETH Gate PASS yet; ETH live unchanged.

## Round 3 — additional ETH funding Gate attempts (all reject)

- `eth-fund-extreme-ma2px55-london-atr40-s5-t4` (funding 90e >85 / <15, EMA21/55+px55, London/NY, ATR≥40, stop5, TP4) — **Gate REJECT**: standard n74 +16.89R PF1.42 boot −0.1116; noTO n55 +13.21R PF1.36 boot −0.2040; quarter .875/.625; tp/sl 0/0.
- Previous Round 2 refined `ma2 ny_overlap fthr82 atr25 s5 t6` — **REJECT** (standard n81 +24.87R boot −0.0182; noTO n47 +29.41R boot −0.0881).
- Round 1 `ma2_px55 london fthr85 atr60 s5 t4` — **REJECT** (noTO n49 +15.15R PF1.46 boot −0.1895).

No ETH Gate PASS yet. Lab/Gate simulation mismatch remains unresolved for ETH; exact Gate authoritative. ETH live unchanged.

## Gate PASS — ETH fresh funding short-only (2026-12-22)

**`eth_fund_short` — ma2_px55, ny_overlap, funding>82, ATR≥15, stop4, TP4**

```text
EMA21<EMA55 且 close<EMA55
weekday NY overlap 12–17 UTC
funding 90-event pct > 82
ATR pct >= 15
stop 4×micro ATR
TP 4R
market, no timeout, short-only
无 EMA8；无 EMA200
```

`reports/eth-fund-short-ma2px55-nyoverlap-f82-atr15-s4-t4.{md,json}` — **Gate PASS**:

| metric | standard 72h | no-timeout |
|---|---:|---:|
| n | 37 | 34 |
| net R | **+30.878** | **+30.738** |
| avg R | +0.835 | +0.904 |
| PF | **2.87** | **2.47** |
| maxDD | −5.49R | −6.70R |
| bootstrap p05 | **+0.2744** | **+0.1932** |
| quarter ratio | 0.625 | 0.625 |
| tp/sl fail | 0/0 | 0/0 |

- This is a **short-only** candidate. **No ETH long Gate PASS yet.**
- It is a fresh 21/55 + funding crowding short; no EMA8, no EMA200.
- Exact Gate is authoritative; lab/Gate simulation mismatch issue remains a research caveat, but this exact Gate PASS is direct evidence.
- ETH live is still old `eth_funding_short_r1`; **not changed / not released**; awaits approval.
- Compare old ETH funding short: old Gate PASS n39/31, net +31.98/+50.78R, PF2.17/3.20, boot +0.0309/+0.5057; new n37/34, net +30.88/+30.74R, PF2.87/2.47, boot +0.2744/+0.1932, quarter .625/.625; new no 200, lower noTO net, higher standard boot/PF, lower noTO boot. Both are candidate-grade; choose after comparison.

## Round 5 — long-only search: still no Gate PASS

Evaluated 144 long-only ETH candidates (BRK/PB/PDVA/FUND; 21/55; no 200) with dual-horizon bootstrap (`long_top_results.csv`).

Best long-only lab rows (all boot p05 negative):
- BRK ma2_slope london_ny n40 atr60 stop2 tgt3: n157, +24.69R, PF1.21, DD−17.04, boot −0.068; standard n157 +27.69R, boot −0.052.
- BRK ma3_slope london_ny n20 atr60 stop2 tgt3: n168, +23.05R, PF1.18, DD−16.11, boot −0.082.
- PDVA ma2 all atr20 s5 t4: n77, +26.14R, PF1.45, DD−11.86, boot −0.044; standard n119 +16.40R, boot −0.134.
- PDVA ma2 london_ny atr20 s5 t4: n51, +24.90R, PF1.67, DD−9.65, boot +0.003; standard n75 +8.86R, boot −0.198.
- Funding long-only: PF ≈1.1–1.2 / boot negative.

**No ETH long Gate PASS.** Best long-only candidates have either negative bootstrap or fail standard / split stability. ETH long remains open.

## Current state (Round 5)

- ETH short: **Gate PASS** candidate `eth_fund_short` (n37/34, +30.88/+30.74R, PF2.87/2.47, boot +0.2744/+0.1932, quarter .625/.625; short-only, no 8/200).
- ETH long: **no Gate PASS**.
- ETH live: still old `eth_funding_short_r1`; no changes; no release; no orders.

## Round 6 — long capitulation/reversal also fails

Scanned 2,546 long-only capitulation/reversal configs: RSI<25–40, CLV>0.2–0.5, ATR≥20–60, stop 2.5–5 ATR, TP 2–4R, session all/weekday/London-NY/NY-overlap/Asia, context none / bear 21/55 / bull 21/55 / 8-21-55 bear/bull. No 200.

- Every candidate with n≥20 had **negative bootstrap p05** in at least one horizon; best min_boot ≈ **−0.197**.
- Examples: `ma3_bear asia atr20 rsi40 clv0.2 s2.5 t2` n179 +? net −5.38R boot−0.197; `bull21_55 all atr20 rsi25 clv0.2 s3.5 t3` n93 +13.22R noTO boot −0.157, std +4.56R boot −0.220.
- **No ETH long Gate PASS.** Long-only ETH remains unresolved; all tried families (BRK/PB/PDVA/FUND/capitulation) fail Gate.

## Current state (Round 6)

- ETH short: **Gate PASS** `eth_fund_short` (n37/34, +30.88/+30.74R, PF2.87/2.47, boot +0.2744/+0.1932, quarter .625/.625; short-only, no 8/200).
- ETH long: **no Gate PASS** after 5 long families.
- ETH live: `eth_funding_short_r1` unchanged; no release/binding/orders.

## Round 7 — long-history (2020–2026) long-only scan: still no Gate-usable long

Scanned 945 long-only configs on `eth_fut_long_features.pkl` (244,308 rows, 2020-01-01 → 2026-12-19; no 200; 21/55; 8 optional where available); BRK / PB / CAP.

Long-history headline:
- BRK ma3 london_ny n96 atr60 s4 t6: n251 +112.72R PF1.55 DD−20.45; **early +115.64 / current −2.92 / val −3.19**.
- PB ma3 weekday atr60 s4 t6: n81 +52.30R PF1.82; early +59.84 / current −7.54 / val −4.30.
- CAP bull21_55 all atr40 s5 t4: n312 +47.74R PF1.19; early +58.49 / current −10.74 / val −7.52.
- Every top long-history long is **early-period driven; current and val negative**.
- No 720d Gate PASS; no long-history candidate is acceptable as current ETH long. 2020–2026 long edge does not persist into the recent 720d regime.

**Final ETH research read:** short has a Gate PASS fresh candidate (`eth_fund_short`); long has no Gate PASS across BRK/PB/PDVA/FUND/capitulation/2020–2026 long-history. ETH live remains old `eth_funding_short_r1`; no changes.


## Release 2026-12-22

User approved new ETH strategy live. ETH binding replaced old `eth_funding_short_r1` with `eth_fund_short_r1` (priority 10; short-only). Production evaluator `src/pipeline/strategy_decision/eth_fund_short.py`; parity **418/418** signals vs research sequence; config_validate 0/0; 244 tests passed. Dashboard was running (BTC/XAUT sessions active, no positions); **restart required** to load new ETH release; ETH Start after restart.


### 2026-12-22 — APR default 0 re-Gate (PASS)

Gate default changed to `borrow_apr=0.0` (fee/slippage still included; interest excluded). Old `.md/.json` with borrow_apr=0.1 are legacy.

- `reports/eth-fund-short-ma2px55-nyoverlap-f82-atr15-s4-t4-apr0.*` — **Gate PASS**:
  - standard n37 +31.732R avg +0.858R PF2.87 DD−5.49R boot +.2939 quarter .625;
  - no-timeout n34 +31.806R avg +0.935R PF2.47 boot +.2239 quarter .625; tp/sl fail 0/0.
- See `docs/notes/gate-apr-default-2026-12-22.md`.


> **Archive note (2026-12-23):** old lab `scan_*.py` scripts and feature `.pkl` cache moved to `research/archive/old_scans_2026-12-23/`; release configs/strategies/reports remain here. See archive README.
