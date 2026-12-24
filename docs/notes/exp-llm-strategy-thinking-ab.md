# LLM single-run — one-input high vs max reasoning check

> 2026-12-24. **One frozen input**, one call per setting; not a quality result.
> Purpose: choose the default reasoning budget for the single-run research tool.

## Input held constant

- Symbol / decision as-of: XAUTUSDT / 2026-12-24 06:00 UTC
- Input hash: `85e5bb65884b2960ff883907a9c62edf2d896aa53e7c8ad3055d7ba70e99193c`
- Prompt hash: `d78656b91fa55892f5bfe9b006fd7805a90b6fa706f1aa9fee94bfa509b9d7ba`
- model `deepseek-flash`, temperature `0.0`, `thinking: enabled`
- high run: `3c7db34fa931c2ef` (stored under `llm_strategy_run/`)
- max result: ad-hoc A/B call, summary only (not a production record)

## Result

| setting | finish | prompt tok | completion tok | reasoning tok | wall | valid | action/order |
|---|---:|---:|---:|---:|---:|---|---|
| high (effort=high, max_tokens=65536) | stop | 18164 | 4838 | 4606 | 27.9s | yes | LIMIT LONG 3616.5 / SL 3606.5 / TP 3649.5 / 24h (RR 3.30) |
| max (effort=max, max_tokens=131072) | stop | 18164 | 21743 | 21516 | 219.3s | yes | LIMIT LONG 3616.5 / SL 3604.5 / TP 3648.5 / 24h (RR 2.67) |

Both returned valid JSON, the same action, side and limit price. The stop/target
and rationale differed (high cited EMA21/BOS; max cited Donchian/EMA8). This
does **not** establish which is better; there is one input and no forward
outcome. It does establish that both can finish, and quantifies the cost:
max used ~4.7× reasoning tokens and ~7.9× wall time on this snapshot.

## Decision

- Keep **default high + thinking enabled + max_tokens 65536**.
- Keep `max` as a separate A/B variant; if it is used, give it **max_tokens
  131072** and `timeout_seconds >= 300` (the max call took 219s; the current
  180s timeout would have killed it).
- `max_tokens` is a truncation budget that includes reasoning, not a thinking
  effort dial. Do not lower it to 4096. Use usage + finish_reason to detect
  truncation.
