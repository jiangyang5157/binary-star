# BTC Trend Pullback Limit — timeout sensitivity (24h multiples, exact research engine)

Date: 2026-12-21. Same 720d canonical observations, same 69 enter decisions, same production/research rules; only research/audit timeout horizon changed. `research_audit` → `simulate_one_position` → `outcome_audit.simulate_selected`, same engine as `portfolio_outcome_audit`.

| timeout | n | net R | avg | win | PF | maxDD | dev | val | early | current | TP/SL/TO |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 24h | 50 | +27.10 | +0.542 | 36.0% | 1.70 | −13.57 | +26.58 | +0.52 | +15.14 | +11.96 | 9/29/12 |
| 48h *(previous)* | 49 | +33.88 | +0.691 | 32.7% | 1.85 | −14.33 | +33.68 | +0.20 | +16.76 | +17.12 | 12/31/6 |
| **72h (chosen/default)** | 49 | **+40.39** | **+0.824** | 32.7% | **1.99** | −14.33 | **+33.20** | +7.19 | +18.60 | +21.79 | 14/32/3 |
| 96h | 49 | +38.44 | +0.784 | 30.6% | 1.91 | −14.33 | +30.50 | +7.94 | +18.60 | +19.84 | 14/33/2 |
| 120h | 49 | +38.50 | +0.786 | 32.7% | 1.92 | −14.33 | +32.85 | +5.64 | +18.60 | +19.89 | 14/33/2 |
| 144h | 49 | +38.49 | +0.785 | 32.7% | 1.92 | −14.33 | +31.73 | +6.76 | +18.60 | +19.88 | 14/33/2 |
| 168h | 49 | +41.44 | +0.846 | 32.7% | 1.99 | −14.33 | +31.32 | +10.12 | +18.60 | +22.83 | 15/33/1 |
| 192h | 49 | +40.57 | +0.828 | 30.6% | 1.96 | −14.33 | +30.45 | +10.12 | +18.60 | +21.96 | 15/33/1 |
| 240h | 49 | +40.36 | +0.824 | 30.6% | 1.95 | −14.33 | +30.24 | +10.12 | +18.60 | +21.75 | 15/33/1 |
| 288h | 49 | +39.70 | +0.810 | 30.6% | 1.92 | −14.33 | +29.59 | +10.12 | +18.60 | +21.10 | 15/34/0 |
| 336h | 49 | +39.70 | +0.810 | 30.6% | 1.92 | −14.33 | +29.59 | +10.12 | +18.60 | +21.10 | 15/34/0 |

## Reading

- 24h is clearly too short: fewer winners, 12 timeouts, lower PF/net.
- 48h is better but still truncates some trend winners: 6 timeouts; net +33.88.
- **72h is the best balance**: net +40.39, PF1.99, same maxDD −14.33, dev +33.20 (best among high-net), val +7.19, early/current +18.60/+21.79.
- 96h is close (+38.44, PF1.91); 168h has slightly higher net (+41.44) but lower dev (+31.32); beyond 72h results are a plateau (roughly +38–41R).
- 48h is not "wrong", but in this sample it is on the low side. **72h was chosen and set as the research/audit horizon on 2026-12-21 (release `audit_timeout_macro_bars: 72`; research config same; research_audit defaults to config).** Caution: same 720d used for all; post-hoc; do not tune further; verify forward/paper. Live has no position timeout; only SL/TP.

## Config sources (why two/three places)

- **72h single source**: `config/strategies/btc_trend_pullback_limit_r1.yaml` → `audit_timeout_macro_bars: 72`.
- `research_audit.py`: default `--timeout-hours` now reads config `audit_timeout_macro_bars` → release file `config/strategies/<release>.yaml` → profile; explicit CLI still overrides. The research sequence config no longer duplicates 72; it references release `btc_trend_pullback_limit_r1`.
- `portfolio_outcome_audit` / dashboard read the same release override (`_resolve_binding` now propagates `audit_timeout_macro_bars`).
- `config/timeframes/15m_1h_m15/profile.yaml` still has `audit.timeout_macro_bars: 48` as the **global default for strategies without an override** (XAUT / old releases); it is not a fallback for Trend. The old hard-coded 48 fallback in `research_audit` was removed.
- **Same engine** (`simulate_selected`) for research and audit; same value (72) for Trend.
- **Live execution has no position-timeout exit** (`FixedSlTpPolicy` only SL/TP; 120m pending timeout is limit expiry, not position timeout). Accepted by user; 72h is research/audit only.

**Applied 2026-12-21:** release `audit_timeout_macro_bars: 72`, research config `audit_timeout_macro_bars: 72`; `research_audit` defaults to config (explicit `--timeout-hours` still overrides); live remains no-timeout (SL/TP only). 72h is research/audit horizon only. Do not tune further on 720d.
