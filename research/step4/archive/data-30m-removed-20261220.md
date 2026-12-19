# Old 30m canonical data removed — 2026-12-20

- Old `data/` (3.0G; 30m observations/decisions/audits; 34,654 BTC / 12,161 XAUT observations) was removed when switching canonical to **15m**.
- Preserved from old root before removal:
  - raw 15m/1h history moved to `data_15m/<SYM>/history/` (actual dirs, not symlinks);
  - old logs archived at `research/step4/archive/logs-30m-20261220/` (`current-30m-live.jsonl`, `prelive-30m.jsonl`);
  - research reports/configs under `research/step4/` kept as historical evidence (30m research results remain valid for the 30m baseline only).
- New canonical: `data_15m/`, profile `15m_1h_m15`, decision grid 15m (micro × 1).
- Do not mix 30m artifacts into `data_15m/`.
