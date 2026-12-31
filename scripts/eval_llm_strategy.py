#!/usr/bin/env python3
"""Stage 1 CLI: Light Gate scan + offline LLM counterfactual / TimesFM A/B evaluator.

Examples
--------
# 1) Zero-cost Light Gate scan & RMB cost estimate on cached 4h TimesFM grid:
python3 scripts/eval_llm_strategy.py --symbol BTCUSDT --from 2026-09-01 --to 2026-12-19 \
  --only-forecast-cached --cooldown-hours 8 --dry-run

# 2) Free evaluation of already-persisted live/manual runs in llm_strategy_run/:
python3 scripts/eval_llm_strategy.py --symbol BTCUSDT --eval-existing

# 3) Run DeepSeek A/B (with TimesFM vs without TimesFM) on up to 100 gated cutoffs:
python3 scripts/eval_llm_strategy.py --symbol BTCUSDT --from 2026-09-01 --to 2026-12-19 \
  --only-forecast-cached --cooldown-hours 8 --max-calls 100 --workers 4 --ab --run \
  --out-md research/llm_eval/btc_ab.md --out-json research/llm_eval/btc_ab.json
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv
load_dotenv()

from src.pipeline.data import load_system_config
from src.pipeline.llm_strategy import runner
from src.pipeline.llm_strategy.eval_offline import (
    cached_forecast_cutoffs,
    evaluate_llm_records,
    load_hourly_observations,
    project_rmb_cost,
    render_eval_markdown,
    run_offline_batch,
)
from src.execution.audit_params import cost_model
from src.pipeline.llm_strategy.light_gate import (
    LightGateConfig,
    filter_gated_cutoffs,
    load_light_gate_config,
)
from src.pipeline import profile as _profile
from src.store.history import interval_ms, load_klines


def _parse_iso_ms(s: str | None) -> int | None:
    if not s:
        return None
    txt = s.strip()
    if len(txt) == 10:
        txt += "T00:00:00+00:00"
    elif txt.endswith("Z"):
        txt = txt[:-1] + "+00:00"
    dt = datetime.fromisoformat(txt)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return int(dt.timestamp() * 1000)


def _uniform_sample(items: list[dict], max_n: int) -> list[dict]:
    if max_n <= 0 or len(items) <= max_n:
        return items
    step = len(items) / float(max_n)
    return [items[int(i * step)] for i in range(max_n)]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Light Gate + offline LLM strategy evaluator")
    ap.add_argument("--symbol", default="BTCUSDT")
    ap.add_argument("--from", dest="ts_from", default=None, help="ISO start UTC (e.g. 2026-09-01)")
    ap.add_argument("--to", dest="ts_to", default=None, help="ISO end UTC (e.g. 2026-12-19)")
    ap.add_argument("--only-forecast-cached", action="store_true",
                    help="restrict cutoffs to timestamps where all 4 TimesFM targets are cached")
    ap.add_argument("--no-gate", action="store_true", help="disable Light Gate (use every aligned macro bar)")
    ap.add_argument("--min-atr-pct", type=float, default=None, help="override light_gate.min_micro_atr_pct")
    ap.add_argument("--cooldown-macro-bars", type=float, default=None,
                    help="override cooldown in macro bars (default: active profile light_gate.cooldown_macro_bars)")
    ap.add_argument("--cooldown-hours", type=float, default=None,
                    help="optional wall-clock cooldown override in hours")
    ap.add_argument("--max-calls", type=int, default=0,
                    help="cap triggered cutoffs via uniform time sampling (0 = all)")
    ap.add_argument("--no-forecast", action="store_true", help="omit TimesFM forecast from LLM input")
    ap.add_argument("--ab", action="store_true", help="run both with-forecast and no-forecast A/B on the same cutoffs")
    ap.add_argument("--tag", default="stage1_v1", help="cache subdirectory name under llm_strategy_eval/")
    ap.add_argument("--prompt-path", default=None, help="override prompt file path (default: active profile llm_strategy.yaml)")
    ap.add_argument("--risk-pct", type=float, default=1.0)
    ap.add_argument("--cap-usdt", type=float, default=500.0)
    ap.add_argument("--timeout-hours", type=int, default=None,
                    help="position horizon in hours (default: 72 macro bars for active profile; 0=disable)")
    ap.add_argument("--workers", type=int, default=3)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true", help="scan Light Gate & print cost estimate (0 API calls)")
    mode.add_argument("--run", action="store_true", help="run configured LLM API (cached/resumable) and evaluate")
    mode.add_argument("--eval-existing", action="store_true",
                      help="evaluate already-persisted live/manual runs in llm_strategy_run/ (0 API calls)")
    ap.add_argument("--out-md", default=None)
    ap.add_argument("--out-json", default=None)
    args = ap.parse_args(argv)

    cfg = load_system_config()
    prof = _profile.active_profile(cfg)
    symbol = args.symbol.upper()
    bars_micro = load_klines(symbol, str(prof["micro"]), cfg)
    cost = cost_model(symbol)
    timeout_h = None if args.timeout_hours is None else (args.timeout_hours if args.timeout_hours > 0 else 0)

    if args.eval_existing:
        recs = runner.list_runs(symbol, cfg)
        rep = evaluate_llm_records(symbol, recs, bars_micro, cost, cfg=cfg, timeout_hours=timeout_h)
        md = render_eval_markdown(rep, title=f"Existing LLM Runs Evaluation — {symbol}")
        print(md)
        if args.out_md:
            Path(args.out_md).parent.mkdir(parents=True, exist_ok=True)
            Path(args.out_md).write_text(md, encoding="utf-8")
        if args.out_json:
            Path(args.out_json).parent.mkdir(parents=True, exist_ok=True)
            Path(args.out_json).write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
        return 0

    t0 = _parse_iso_ms(args.ts_from)
    t1 = _parse_iso_ms(args.ts_to)
    allowed = None
    if args.only_forecast_cached or args.ab or not args.no_forecast:
        fc_cutoffs = cached_forecast_cutoffs(symbol, cfg)
        if args.only_forecast_cached or args.ab or (not args.no_forecast):
            allowed = fc_cutoffs

    obs_list = load_hourly_observations(symbol, cfg, ts_from=t0, ts_to=t1, allowed_cutoffs=allowed)
    if not obs_list:
        print(f"No aligned 1h observations found for {symbol} (from={args.ts_from}, to={args.ts_to}, forecast_cached={allowed is not None}).")
        return 1

    if args.no_gate:
        gated = [{"cutoff_ms": ts, "observation": obs, "gate": {"triggered": True, "reasons": ["no_gate"]}}
                 for ts, obs in obs_list]
        gate_summary = {
            "version": "disabled", "config": {}, "config_hash": "none",
            "total_cutoffs": len(obs_list), "raw_hits": len(obs_list),
            "cooldown_skipped": 0, "selected": len(obs_list),
            "trigger_rate": 1.0, "reason_counts": {"no_gate": len(obs_list)}, "blocked_counts": {},
        }
    else:
        macro_ms = interval_ms(str(prof["macro"]))
        base_gcfg = load_light_gate_config()
        gcfg = LightGateConfig(
            min_micro_atr_pct=(base_gcfg.min_micro_atr_pct if args.min_atr_pct is None else args.min_atr_pct),
            near_prior_day_va_atr=base_gcfg.near_prior_day_va_atr,
            vol_expansion_atr_pct=base_gcfg.vol_expansion_atr_pct,
            positioning_min_atr_pct=base_gcfg.positioning_min_atr_pct,
            cooldown_macro_bars=(
                base_gcfg.cooldown_macro_bars if args.cooldown_macro_bars is None else args.cooldown_macro_bars
            ),
            hold_cooldown_macro_bars=base_gcfg.hold_cooldown_macro_bars,
            hold_fresh_event_bypass=base_gcfg.hold_fresh_event_bypass,
            enable_near_prior_day_va=base_gcfg.enable_near_prior_day_va,
            enable_fresh_macro_breakout=base_gcfg.enable_fresh_macro_breakout,
            enable_fresh_macro_volume_surge=base_gcfg.enable_fresh_macro_volume_surge,
            enable_vol_expansion=base_gcfg.enable_vol_expansion,
            enable_positioning_extreme=base_gcfg.enable_positioning_extreme,
            cooldown_hours=args.cooldown_hours,
        )
        gated, gate_summary = filter_gated_cutoffs(obs_list, gcfg, macro_ms=macro_ms)

    sampled = _uniform_sample(gated, args.max_calls)
    span_days = max(1e-6, (obs_list[-1][0] - obs_list[0][0]) / 86_400_000.0) if len(obs_list) > 1 else 1.0
    n_calls = len(sampled) * (2 if args.ab else 1)
    est = project_rmb_cost(n_calls)

    if args.dry_run:
        print(f"=== DRY RUN: {symbol} ===")
        print(f"window           : {datetime.fromtimestamp(obs_list[0][0]/1000, tz=timezone.utc).strftime('%Y-%m-%d %H:%M UTC')} "
              f"-> {datetime.fromtimestamp(obs_list[-1][0]/1000, tz=timezone.utc).strftime('%Y-%m-%d %H:%M UTC')} ({span_days:.1f} days)")
        print(f"forecast_cached  : {allowed is not None} ({len(obs_list)} aligned cutoffs)")
        print(f"light_gate       : raw_hits={gate_summary['raw_hits']}, cooldown_skipped={gate_summary['cooldown_skipped']}, "
              f"selected={gate_summary['selected']} ({gate_summary['selected']/span_days:.2f}/day, {gate_summary['trigger_rate']*100:.1f}%)")
        print(f"reasons          : {gate_summary['reason_counts']}")
        print(f"blocked          : {gate_summary['blocked_counts']}")
        print(f"planned_cutoffs  : {len(sampled)} ({'A/B ×2 = ' + str(n_calls) + ' calls' if args.ab else str(n_calls) + ' calls'})")
        print(f"estimated_cost   : off-peak ¥{est['offpeak_rmb']:.2f} / peak ¥{est['peak_rmb']:.2f} (deepseek-flash thinking=high)")
        return 0

    def _prog(done: int, total: int, rec: dict, cached: bool) -> None:
        act = (rec.get("decision") or {}).get("action") or rec.get("status")
        src = "cache" if cached else "api"
        print(f"  [{done}/{total}] {rec.get('run_id')} ({src}) -> {act}", flush=True)

    if args.ab:
        print(f"Running A (with TimesFM forecast): {len(sampled)} cutoffs ...", flush=True)
        recs_a = run_offline_batch(
            symbol, sampled, cfg, tag=f"{args.tag}_with_fc", include_forecast=True,
            risk_pct=args.risk_pct, cap_usdt=args.cap_usdt, workers=args.workers,
            progress_cb=_prog, prompt_path=args.prompt_path,
        )
        print(f"Running B (NO TimesFM forecast): {len(sampled)} cutoffs ...", flush=True)
        recs_b = run_offline_batch(
            symbol, sampled, cfg, tag=f"{args.tag}_no_fc", include_forecast=False,
            risk_pct=args.risk_pct, cap_usdt=args.cap_usdt, workers=args.workers,
            progress_cb=_prog, prompt_path=args.prompt_path,
        )
        rep_a = evaluate_llm_records(symbol, recs_a, bars_micro, cost, cfg=cfg, timeout_hours=timeout_h)
        rep_b = evaluate_llm_records(symbol, recs_b, bars_micro, cost, cfg=cfg, timeout_hours=timeout_h)
        md = render_eval_markdown(
            rep_a, title=f"LLM Strategy TimesFM A/B — {symbol}",
            gate_summary=gate_summary, compare_report=rep_b,
            compare_labels=("A: With TimesFM Forecast", "B: Without TimesFM Forecast"),
        )
        payload = {"symbol": symbol, "gate": gate_summary, "with_forecast": rep_a, "no_forecast": rep_b}
    else:
        inc_fc = not args.no_forecast
        subtag = f"{args.tag}_{'with_fc' if inc_fc else 'no_fc'}"
        print(f"Running {subtag}: {len(sampled)} cutoffs ...", flush=True)
        recs = run_offline_batch(
            symbol, sampled, cfg, tag=subtag, include_forecast=inc_fc,
            risk_pct=args.risk_pct, cap_usdt=args.cap_usdt, workers=args.workers,
            progress_cb=_prog, prompt_path=args.prompt_path,
        )
        rep = evaluate_llm_records(symbol, recs, bars_micro, cost, cfg=cfg, timeout_hours=timeout_h)
        md = render_eval_markdown(rep, title=f"LLM Strategy Offline Eval ({subtag}) — {symbol}", gate_summary=gate_summary)
        payload = {"symbol": symbol, "gate": gate_summary, "report": rep}

    print("\n" + md)
    if args.out_md:
        Path(args.out_md).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out_md).write_text(md, encoding="utf-8")
    if args.out_json:
        Path(args.out_json).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out_json).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
