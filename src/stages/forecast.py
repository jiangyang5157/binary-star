"""Step 2F: build ForecastInputSnapshots, run a model profile, evaluate offline."""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from src.pipeline.data import load_system_config
from src.pipeline.forecast import (
    build_forecast_input,
    load_forecast_input_spec,
    load_forecast_model_profile,
    run_forecast,
)
from src.pipeline.forecast.backends import make_backend
from src.pipeline.forecast.contract import PAST_DERIVED_FIELDS, DISTRIBUTION_TARGET_TRANSFORMS
from src.pipeline.forecast.evaluation import evaluate_forecasts
from src.pipeline.forecast.volatility_evaluation import evaluate_volatility_forecasts
from src.store.history import load_derived, load_klines
from src.utils.env_switch import add_switch_args, apply_switch_args
from src.utils.path_utils import resolve_project_root


def _parse_ms(value: str) -> int:
    s = str(value).strip()
    if s.isdigit():
        return int(s)
    d = datetime.fromisoformat(s.replace("Z", "+00:00"))
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return int(d.timestamp() * 1000)


def _candidate_ts(bars: list[dict], start_ms: int, end_ms: int, step_ms: int,
                  stride_bars: int) -> list[int]:
    out = []
    first = ((int(start_ms) + step_ms - 1) // step_ms) * step_ms
    for i, b in enumerate(bars):
        t = int(b["open_time"])
        if t < first or t > end_ms:
            continue
        if t % step_ms or (t - first) % (step_ms * stride_bars):
            continue
        out.append(t)
    return out


def _run(spec_id: str, model_id: str, start: str, end: str, stride_hours: float,
         limit: int | None, checkpoint: str | None, write: bool) -> int:
    spec = load_forecast_input_spec(spec_id)
    profile = load_forecast_model_profile(model_id)
    cfg = load_system_config()
    bars = load_klines(spec.target_symbol, spec.interval, cfg)
    needed_derived = {
        PAST_DERIVED_FIELDS[c["field"]]
        for c in spec.past_covariates if c["source"] == "derived"
    }
    derived = {
        kind: load_derived(spec.target_symbol, kind, cfg) for kind in needed_derived
    }
    stride_bars = max(1, int(round(stride_hours * 3600_000 / spec.step_ms)))
    ts_list = _candidate_ts(bars, _parse_ms(start), _parse_ms(end), spec.step_ms, stride_bars)
    if limit:
        ts_list = ts_list[:limit]
    backend = None
    counts = {"built": 0, "reused": 0, "skipped": 0}
    from src.pipeline.forecast.contract import forecast_key, forecast_model_hash
    from src.pipeline.forecast.ondemand import forecast_lock
    from src.pipeline.forecast.storage import forecast_path

    p_hash = forecast_model_hash(profile)
    with forecast_lock(cfg):
        for ts in ts_list:
            snap = build_forecast_input(
                spec, ts, cfg, bars=bars, derived=derived, write=write,
            )
            if snap is None:
                counts["skipped"] += 1
                continue
            fc_p = forecast_path(profile.id, int(snap["ts_ms"]), forecast_key(str(snap["key"]), p_hash), cfg)
            if backend is None and (not write or not fc_p.exists()):
                backend = make_backend(profile, checkpoint=checkpoint)
            fc, status = run_forecast(snap, profile, backend=backend, cfg=cfg, write=write)
            counts[status] += 1
    print(f"spec={spec.id} model={profile.id} origins={len(ts_list)} {counts}")
    return 0


def _evaluate(spec_id: str, model_id: str, start: str | None, end: str | None,
              output: str | None, stride_hours: float | None) -> int:
    spec = load_forecast_input_spec(spec_id)
    profile = load_forecast_model_profile(model_id)
    cfg = load_system_config()
    evaluator = (
        evaluate_volatility_forecasts
        if spec.transform in DISTRIBUTION_TARGET_TRANSFORMS else evaluate_forecasts
    )
    report = evaluator(
        spec, profile.id, cfg,
        start_ms=_parse_ms(start) if start else None,
        end_ms=_parse_ms(end) if end else None,
        stride_hours=stride_hours,
    )
    print(report)
    if output:
        from src.store.io import write_json
        path = Path(output)
        if not path.is_absolute():
            path = Path(resolve_project_root()) / path
        write_json(path, report)
        print(f"wrote {path}")
    return 0


def _refresh(symbol: str, now_ms: int | None, fetch: bool = False) -> int:
    import contextlib
    import os
    from src.pipeline.forecast.ondemand import forecast_lock, refresh_latest

    cfg = load_system_config()
    # Skip re-acquiring flock when invoked as a child of a parent already holding forecast_lock(cfg)
    # (prevents cross-process self-deadlock on warm-worker -> one-shot subprocess fallback).
    lock_cm = (
        contextlib.nullcontext()
        if os.environ.get("BINARYSTAR_FORECAST_LOCK_HELD") == "1"
        else forecast_lock(cfg)
    )
    with lock_cm:
        result = refresh_latest(symbol, cfg, now_ms=now_ms, fetch=fetch)
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result.get("status") == "ok" else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    run = sub.add_parser("run", help="build input snapshots and forecasts for a time range")
    run.add_argument("--spec", required=True)
    run.add_argument("--model", required=True)
    run.add_argument("--from", dest="start", required=True)
    run.add_argument("--to", dest="end", required=True)
    run.add_argument("--stride-hours", type=float, default=1.0)
    run.add_argument("--limit", type=int)
    run.add_argument("--checkpoint")
    run.add_argument("--no-write", action="store_true")
    add_switch_args(run)

    ev = sub.add_parser("evaluate", help="score stored forecasts against realized bars")
    ev.add_argument("--spec", required=True)
    ev.add_argument("--model", required=True)
    ev.add_argument("--from", dest="start")
    ev.add_argument("--to", dest="end")
    ev.add_argument("--output")
    ev.add_argument("--stride-hours", type=float)
    add_switch_args(ev)

    rf = sub.add_parser("refresh", help="build/run the latest closed 1h forecast targets for a symbol")
    rf.add_argument("--symbol", required=True)
    rf.add_argument("--now-ms", type=int)
    rf.add_argument("--fetch", action="store_true", help="first pull missing Step1 history/derived")
    add_switch_args(rf)

    args = ap.parse_args()
    apply_switch_args(args)
    if args.cmd == "run":
        return _run(args.spec, args.model, args.start, args.end, args.stride_hours,
                    args.limit, args.checkpoint, not args.no_write)
    if args.cmd == "refresh":
        return _refresh(args.symbol, args.now_ms, args.fetch)
    return _evaluate(args.spec, args.model, args.start, args.end, args.output, args.stride_hours)


if __name__ == "__main__":
    raise SystemExit(main())
