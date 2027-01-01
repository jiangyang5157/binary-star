"""Offline counterfactual + one-position evaluator for LLM single-run strategies.

Reuses the exact live input/prompt/validator/sizing pipeline and Step4's
`outcome_audit.simulate_selected` fill/SL/TP/fee/slippage engine. Offline runs
are persisted under `<DATA_ROOT>/<SYMBOL>/llm_strategy_eval/<tag>/` so they
never pollute live `llm_strategy_run/` artifacts.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
import math
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional

from src.pipeline import profile as _profile
from src.pipeline.forecast.contract import (
    forecast_key,
    forecast_model_hash,
    load_forecast_model_profile,
)
from src.pipeline.forecast.storage import forecast_path
from src.pipeline.forecast.view import (
    MODEL_ID,
    TARGET_LABELS,
    VERDICT_LABELS,
    _summary_for,
    view_targets_for_cfg,
)
from src.execution.bar_simulator import simulate_selected
from src.store.history import load_klines
from src.store.io import read_json, write_json
from src.store.keys import ts_name
from src.store.paths import data_root_for, observation_dir

from . import runner
from .client import (
    call_llm,
    default_base_url_for,
    infer_provider,
    normalize_thinking,
)
from .contract import PROMPT_ID, RUN_SCHEMA, VALIDATOR_VERSION, load_llm_strategy_config
from .input import (
    _resolve_profile_tfs,
    build_llm_strategy_input,
    canonical_json,
    make_account_context,
    normalize_payload_profile,
    sha256_text,
)
from .validation import check_live_hard_guard

HOUR = 3_600_000
MICRO = 900_000

# Official deepseek-flash RMB rates (per 1M tokens)
RMB_PEAK_MISS_PER_M = 2.0
RMB_PEAK_HIT_PER_M = 0.04
RMB_PEAK_OUT_PER_M = 8.0
RMB_OFFPEAK_FACTOR = 0.5

# Empirical defaults from measured deepseek-flash thinking=high runs
EST_PROMPT_TOKENS_PER_CALL = 18_000
EST_COMPLETION_TOKENS_PER_CALL = 5_800

_CITATION_PATTERNS = {
    "prior_day_va": re.compile(r"\b(prior_day|vah|val|poc)\b", re.I),
    "levels_sr": re.compile(r"\b(nearest_support|nearest_resistance|support|resistance|fibonacci|round_number)\b", re.I),
    "ema_trend": re.compile(r"\b(ema\d*|trend_alignment|adx|macro_trend|micro_trend)\b", re.I),
    "rsi_momentum": re.compile(r"\b(rsi|macd|divergence|overbought|oversold)\b", re.I),
    "atr_volatility": re.compile(r"\b(atr|bollinger|squeeze|volatility|expanding|compressing)\b", re.I),
    "volume_vp": re.compile(r"\b(volume|hvn|lvn|vp|vwap)\b", re.I),
    "positioning": re.compile(r"\b(funding|open_interest|\boi\b|long_short|taker|crowded)\b", re.I),
    "liquidation_est": re.compile(r"\b(liquidation|liq)\b", re.I),
    "timesfm_forecast": re.compile(r"\b(range_24h|range_72h|range_96h|volatility_24h|volatility_72h|volatility_96h|q10|q50|q90|forecast|timesfm)\b", re.I),
    "cross_asset": re.compile(r"\b(cross_asset|xaut|btc|correlation)\b", re.I),
}


def estimate_rmb_cost(
    prompt_miss_tokens: int,
    prompt_hit_tokens: int,
    completion_tokens: int,
) -> dict[str, float]:
    peak = (
        (prompt_miss_tokens / 1_000_000.0) * RMB_PEAK_MISS_PER_M
        + (prompt_hit_tokens / 1_000_000.0) * RMB_PEAK_HIT_PER_M
        + (completion_tokens / 1_000_000.0) * RMB_PEAK_OUT_PER_M
    )
    return {
        "peak_rmb": round(peak, 4),
        "offpeak_rmb": round(peak * RMB_OFFPEAK_FACTOR, 4),
    }


def project_rmb_cost(n_calls: int) -> dict[str, float]:
    n = max(0, int(n_calls))
    return estimate_rmb_cost(
        prompt_miss_tokens=n * EST_PROMPT_TOKENS_PER_CALL,
        prompt_hit_tokens=0,
        completion_tokens=n * EST_COMPLETION_TOKENS_PER_CALL,
    )


def _parse_obs_ts(name: str) -> Optional[int]:
    try:
        return int(
            datetime.strptime(name.split("_", 1)[0], "%Y%m%dT%H%M%SZ")
            .replace(tzinfo=timezone.utc)
            .timestamp()
            * 1000
        )
    except Exception:  # noqa: BLE001
        return None


def cached_forecast_cutoffs(symbol: str, cfg: dict, profile_id: str = MODEL_ID) -> set[int]:
    """Return cutoff_ms values where ALL active TimesFM targets exist in cache."""
    sym = str(symbol).upper()
    active_targets = view_targets_for_cfg(cfg)
    summary = _summary_for(sym, cfg)
    profile = load_forecast_model_profile(profile_id)
    profile_hash = forecast_model_hash(profile)
    root = data_root_for(cfg)

    per_target: list[set[int]] = []
    for target_id in active_targets:
        meta = (summary.get("targets") or {}).get(target_id)
        spec_id = str((meta or {}).get("spec_id") or "")
        if not spec_id:
            return set()
        snap_dir = root / "forecast_input" / spec_id
        if not snap_dir.is_dir():
            return set()
        found: set[int] = set()
        for p in snap_dir.glob("*.json"):
            bar_open_ms = _parse_obs_ts(p.name)
            if bar_open_ms is None:
                continue
            stem_parts = p.stem.split("_", 1)
            if len(stem_parts) != 2:
                continue
            skey = stem_parts[1]
            fc_p = forecast_path(profile_id, bar_open_ms, forecast_key(skey, profile_hash), cfg)
            if fc_p.is_file():
                found.add(bar_open_ms + HOUR)
        per_target.append(found)
    if not per_target:
        return set()
    common = set(per_target[0])
    for s in per_target[1:]:
        common &= s
    return common


def build_historical_forecast_view(
    symbol: str,
    cutoff_ms: int,
    cfg: dict,
    *,
    include_forecast: bool = True,
    profile_id: str = MODEL_ID,
) -> Optional[dict]:
    """Build a ForecastView aligned to a historical 1h `cutoff_ms`."""
    sym = str(symbol).upper()
    bar_open_ms = int(cutoff_ms) - HOUR
    freshness = {
        "latest_1h_bar_ts_ms": bar_open_ms,
        "latest_forecast_as_of_ms": bar_open_ms if include_forecast else None,
        "forecast_information_cutoff_ms": int(cutoff_ms),
        "lag_hours": 0.0,
        "is_latest": True,
    }
    if not include_forecast:
        return {
            "schema": "forecast_tool_view/v1",
            "symbol": sym,
            "read_only": True,
            "freshness": freshness,
            "targets": [],
        }

    active_targets = view_targets_for_cfg(cfg)
    summary = _summary_for(sym, cfg)
    profile = load_forecast_model_profile(profile_id)
    profile_hash = forecast_model_hash(profile)
    root = data_root_for(cfg)
    prefix = ts_name(bar_open_ms) + "_"

    targets = []
    for target_id in active_targets:
        meta = (summary.get("targets") or {}).get(target_id)
        if not isinstance(meta, dict):
            return None
        spec_id = str(meta.get("spec_id") or "")
        snap_dir = root / "forecast_input" / spec_id
        matches = sorted(snap_dir.glob(prefix + "*.json")) if snap_dir.is_dir() else []
        pair = None
        for mp in matches:
            snap = read_json(mp, default=None)
            if not isinstance(snap, dict):
                continue
            skey = str(snap.get("key") or "")
            fc = read_json(forecast_path(profile_id, bar_open_ms, forecast_key(skey, profile_hash), cfg), default=None)
            if isinstance(fc, dict):
                pair = (snap, fc)
                break
        if pair is None:
            return None
        snap, fc = pair
        q = ((fc.get("quantiles") or [[]])[0] or [])[-1]
        levels = fc.get("quantile_levels") or []
        if len(q) != len(levels) or len(q) < 9:
            return None
        q10, q50, q90 = float(q[0]), float(q[4]), float(q[8])
        is_range = target_id.startswith("range")
        values = [((math.exp(x) - 1.0) * 100.0 if is_range else math.exp(x) * 100.0) for x in (q10, q50, q90)]
        verdict_key = str(meta.get("verdict") or "")
        verdict_label, severity = VERDICT_LABELS.get(verdict_key, (verdict_key, "neutral"))
        research = {
            "verdict": meta.get("verdict"),
            "verdict_label": verdict_label,
            "severity": severity,
            "coverage_80": (meta.get("metrics") or {}).get("forecast", {}).get("coverage_80"),
            "pinball_improvement_vs_best_strong_pct": (
                (meta.get("strong_baseline") or {}).get("best_pinball_improvement_pct")
            ),
            "best_strong_baseline": (meta.get("strong_baseline") or {}).get("best"),
            "candidate_use": meta.get("candidate_use") or [],
            "caveat": meta.get("caveat"),
            "n_forecasts": meta.get("n_forecasts"),
        }
        targets.append({
            "target_id": target_id,
            "label": TARGET_LABELS.get(target_id, target_id),
            "horizon_hours": meta.get("horizon_hours"),
            "spec_id": spec_id,
            "available": True,
            "as_of_ts_ms": int(snap.get("ts_ms") or bar_open_ms),
            "information_cutoff_ms": int(snap.get("information_cutoff_ms") or cutoff_ms),
            "quantiles": [{"level": lv, "value": float(v)} for lv, v in zip(levels, q)],
            "display": {
                "unit": "high_low_span_pct" if is_range else "hourly_rms_vol_pct",
                "q10": values[0], "q50": values[1], "q90": values[2],
                "formula": "(exp(q)-1)*100" if is_range else "exp(q)*100",
            },
            "research": research,
            "provenance": {
                "input_key": snap.get("key"),
                "forecast_key": fc.get("key"),
                "input_spec_hash": (snap.get("spec") or {}).get("hash"),
                "model_profile_hash": (fc.get("model_profile") or {}).get("hash"),
            },
        })
    return {
        "schema": "forecast_tool_view/v1",
        "symbol": sym,
        "read_only": True,
        "status": summary.get("status"),
        "model": {"id": profile_id, "profile_hash": profile_hash},
        "freshness": freshness,
        "targets": targets,
    }


def load_hourly_observations(
    symbol: str,
    cfg: dict,
    *,
    ts_from: Optional[int] = None,
    ts_to: Optional[int] = None,
    allowed_cutoffs: Optional[set[int]] = None,
) -> list[tuple[int, dict]]:
    """Load macro-cutoff-aligned Step2 observations (`obs.ts + micro_ms == cutoff_ms`, `cutoff_ms % macro_ms == 0`)."""
    sym = str(symbol).upper()
    _, micro_ms, _, macro_ms = _resolve_profile_tfs(cfg)
    obs_dir = observation_dir(sym, cfg)
    if not obs_dir.is_dir():
        return []
    by_cutoff: dict[int, Path] = {}
    for p in sorted(obs_dir.glob("*.json")):
        obs_ts = _parse_obs_ts(p.name)
        if obs_ts is None:
            continue
        cutoff_ms = obs_ts + micro_ms
        if cutoff_ms % macro_ms != 0:
            continue
        if ts_from is not None and cutoff_ms < int(ts_from):
            continue
        if ts_to is not None and cutoff_ms > int(ts_to):
            continue
        if allowed_cutoffs is not None and cutoff_ms not in allowed_cutoffs:
            continue
        # Keep newest file if multiple hashes exist for the same ts
        prev = by_cutoff.get(cutoff_ms)
        if prev is None or p.stat().st_mtime >= prev.stat().st_mtime:
            by_cutoff[cutoff_ms] = p

    out: list[tuple[int, dict]] = []
    for cutoff_ms in sorted(by_cutoff):
        obs = read_json(by_cutoff[cutoff_ms], default=None)
        if isinstance(obs, dict) and int(obs.get("ts") or -1) + micro_ms == cutoff_ms:
            out.append((cutoff_ms, obs))
    return out


def eval_cache_dir(symbol: str, tag: str, cfg: dict) -> Path:
    return data_root_for(cfg) / str(symbol).upper() / "llm_strategy_eval" / str(tag)


def run_offline_cutoff(
    symbol: str,
    cutoff_ms: int,
    obs: dict,
    cfg: dict,
    *,
    cache_dir: Path,
    include_forecast: bool = True,
    risk_pct: float = 1.0,
    cap_usdt: float = 500.0,
    bars_1h: Optional[list[dict]] = None,
    bars_15m: Optional[list[dict]] = None,
    llm_call: Optional[Callable[[list[dict], dict], dict]] = None,
    gate_info: Optional[dict] = None,
    prompt_path: Optional[str] = None,
    payload_profile: Optional[str] = None,
) -> tuple[dict, bool]:
    """Run (or reuse cached) LLM decision at one historical cutoff. Returns (record, from_cache)."""
    sym = str(symbol).upper()
    from src.execution.protocols import accepts_kwarg
    lcfg = dict(
        load_llm_strategy_config(profile_id=_profile.profile_id_of(cfg))
        if accepts_kwarg(load_llm_strategy_config, "profile_id")
        else load_llm_strategy_config()
    )
    if prompt_path:
        lcfg["prompt_path"] = str(prompt_path)
    p_profile = normalize_payload_profile(payload_profile if payload_profile is not None else lcfg.get("payload_profile"))
    prompt_id = Path(str(lcfg.get("prompt_path") or "")).stem or PROMPT_ID
    view = build_historical_forecast_view(sym, cutoff_ms, cfg, include_forecast=include_forecast)
    if view is None:
        raise ValueError(f"missing forecast cache for {sym} at cutoff={cutoff_ms}")
    acct = make_account_context(risk_pct, cap_usdt, symbol=sym)
    inp = build_llm_strategy_input(
        sym, view, obs, cfg,
        include_forecast=include_forecast,
        account_context=acct,
        bars_1h=bars_1h,
        bars_15m=bars_15m,
    )
    prompt_text = runner.load_prompt_text(lcfg, cfg=cfg, input_payload=inp)
    ph = runner.prompt_hash(prompt_text)
    messages = runner.build_messages(prompt_text, inp, payload_profile=p_profile)
    model_id = str(lcfg.get("model") or "deepseek-flash")
    provider = infer_provider({"provider": lcfg.get("provider"), "model": model_id})
    params = {
        "provider": provider,
        "model": model_id,
        "temperature": float(lcfg.get("temperature", 0.0)),
        "thinking": normalize_thinking(lcfg.get("thinking")),
        "reasoning_effort": str(lcfg.get("reasoning_effort") or ""),
        "max_tokens": int(lcfg.get("max_output_tokens", 65536)),
        "response_format": {"type": "json_object"},
        "timeout_seconds": int(lcfg.get("timeout_seconds", 180)),
        "base_url": str(lcfg.get("base_url") or default_base_url_for(provider)),
    }
    if lcfg.get("thinking_budget") is not None and str(lcfg.get("thinking_budget")).strip() != "":
        params["thinking_budget"] = int(lcfg["thinking_budget"])
    if lcfg.get("thinking_level") is not None and str(lcfg.get("thinking_level")).strip() != "":
        params["thinking_level"] = str(lcfg["thinking_level"]).strip()
    if lcfg.get("retry_503_delay_seconds") is not None and str(lcfg.get("retry_503_delay_seconds")).strip() != "":
        params["retry_503_delay_seconds"] = float(lcfg["retry_503_delay_seconds"])
    public_params = {k: v for k, v in params.items() if k != "base_url"}
    plan = {
        "input": inp,
        "messages": messages,
        "params": params,
        "prompt_hash": ph,
        "prompt_id": prompt_id,
        "request_hash": sha256_text(canonical_json({"messages": messages, "params": public_params})),
        "provenance": {
            "observation_key": inp["provenance"].get("observation_key"),
            "forecast_keys": inp["provenance"].get("forecast_keys") or {},
        },
    }
    rkey = runner._run_key(inp, messages=messages, params=public_params, prompt_hash_=ph)
    run_id = rkey[:16]
    cache_dir.mkdir(parents=True, exist_ok=True)
    path = cache_dir / (ts_name(cutoff_ms) + "_" + run_id + ".json")
    existing = read_json(path, default=None)
    if isinstance(existing, dict) and existing.get("schema") == RUN_SCHEMA and existing.get("status") != "error":
        return existing, True

    record = runner.build_run_record(
        sym, plan, run_id=run_id,
        transport={"kind": "offline_eval", "include_forecast": bool(include_forecast)},
    )
    if gate_info is not None:
        record["light_gate"] = gate_info

    started = time.monotonic()
    try:
        call = llm_call or call_llm
        call_params: dict[str, Any] = {
            "provider": params.get("provider"),
            "base_url": params["base_url"],
            "model": params["model"],
            "temperature": params["temperature"],
            "thinking": params.get("thinking"),
            "reasoning_effort": params.get("reasoning_effort"),
            "max_tokens": params["max_tokens"],
            "timeout_seconds": params["timeout_seconds"],
        }
        for opt_key in ("thinking_budget", "thinking_level", "retry_503_delay_seconds"):
            if opt_key in params:
                call_params[opt_key] = params[opt_key]
        res = call(messages, call_params)
    except Exception as exc:  # noqa: BLE001
        record["status"] = "error"
        record["error"] = f"{type(exc).__name__}: {str(exc)[:1000]}"
        record["validation"] = {"valid": False, "errors": [], "validator_version": VALIDATOR_VERSION}
        record["decision"] = None
        record["facts"] = None
        record["sizing"] = None
        record["runtime_ms"] = int((time.monotonic() - started) * 1000)
        write_json(path, record)
        return record, False

    content = res.get("content") if isinstance(res, dict) else res
    meta = {
        "reasoning_content": res.get("reasoning_content") if isinstance(res, dict) else None,
        "finish_reason": res.get("finish_reason") if isinstance(res, dict) else None,
        "usage": res.get("usage") if isinstance(res, dict) else {},
        "response_id": res.get("response_id") if isinstance(res, dict) else None,
        "latency_ms": res.get("latency_ms") if isinstance(res, dict) else None,
    }
    runner.finalize_model_response(sym, record, content, meta=meta,
                                   runtime_ms=int((time.monotonic() - started) * 1000))
    write_json(path, record)
    return record, False


def run_offline_batch(
    symbol: str,
    gated_items: list[dict[str, Any]],
    cfg: dict,
    *,
    tag: str,
    include_forecast: bool = True,
    risk_pct: float = 1.0,
    cap_usdt: float = 500.0,
    workers: int = 3,
    llm_call: Optional[Callable[[list[dict], dict], dict]] = None,
    progress_cb: Optional[Callable[[int, int, dict, bool], None]] = None,
    prompt_path: Optional[str] = None,
    payload_profile: Optional[str] = None,
) -> list[dict]:
    """Run LLM across gated cutoffs with disk cache and optional concurrency."""
    sym = str(symbol).upper()
    cdir = eval_cache_dir(sym, tag, cfg)
    micro_tf, _, macro_tf, _ = _resolve_profile_tfs(cfg)
    bars_1h = load_klines(sym, macro_tf, cfg)
    bars_15m = load_klines(sym, micro_tf, cfg)
    total = len(gated_items)
    results: dict[int, dict] = {}
    done = 0

    def _one(item: dict) -> tuple[int, dict, bool]:
        rec, cached = run_offline_cutoff(
            sym, int(item["cutoff_ms"]), item["observation"], cfg,
            cache_dir=cdir, include_forecast=include_forecast,
            risk_pct=risk_pct, cap_usdt=cap_usdt,
            bars_1h=bars_1h, bars_15m=bars_15m,
            llm_call=llm_call, gate_info=item.get("gate"),
            prompt_path=prompt_path, payload_profile=payload_profile,
        )
        return int(item["cutoff_ms"]), rec, cached

    w = max(1, int(workers))
    if w == 1 or total <= 1:
        for item in gated_items:
            ts, rec, cached = _one(item)
            results[ts] = rec
            done += 1
            if progress_cb:
                progress_cb(done, total, rec, cached)
    else:
        with ThreadPoolExecutor(max_workers=w) as ex:
            futs = [ex.submit(_one, item) for item in gated_items]
            for fut in as_completed(futs):
                ts, rec, cached = fut.result()
                results[ts] = rec
                done += 1
                if progress_cb:
                    progress_cb(done, total, rec, cached)

    return [results[ts] for ts in sorted(results)]


def _selected_from_llm_record(rec: dict) -> Optional[dict]:
    dec = rec.get("decision")
    if not isinstance(dec, dict):
        return None
    action = dec.get("action")
    if action not in ("LIMIT", "MARKET"):
        return None
    order = dec.get("order")
    if not isinstance(order, dict):
        return None
    side = str(order.get("side") or "").lower()
    if side not in ("long", "short"):
        return None
    try:
        sl = float(order["stop_loss"])
        tp = float(order["take_profit"])
        if action == "LIMIT":
            lp = float(order["limit_price"])
            vh = int(float(order["valid_for_hours"]))
            if vh <= 0:
                return None
            order_intent = {
                "order_type": "limit",
                "entry": lp,
                "limit_price": lp,
                "stop_loss": sl,
                "take_profit": tp,
                "pending_timeout_min": vh * 60,
            }
        else:
            ref = float(dec["reference_price"])
            order_intent = {
                "order_type": "market",
                "entry": ref,
                "stop_loss": sl,
                "take_profit": tp,
            }
    except (KeyError, TypeError, ValueError):
        return None
    return {
        "source_stage": "llm_strategy_run",
        "source_key": "llm_strategy_run:" + str(rec.get("run_id") or ""),
        "release": "llm_single_run",
        "strategy": (rec.get("model") or {}).get("id") or "llm",
        "side": side,
        "order_intent": order_intent,
    }


def _trade_stats(trades: list[dict]) -> dict[str, Any]:
    n = len(trades)
    if n == 0:
        return {
            "n": 0, "net_r": 0.0, "avg_r": None, "gross_r": 0.0, "fee_r": 0.0,
            "win_rate": None, "pf": None, "max_dd_r": 0.0, "worst_r": None,
            "tp_n": 0, "sl_n": 0, "timeout_n": 0,
        }
    rs = [float(t["pnl_r"]) for t in trades]
    pos = sum(r for r in rs if r > 0)
    neg = sum(r for r in rs if r < 0)
    eq = peak = mdd = 0.0
    for r in rs:
        eq += r
        peak = max(peak, eq)
        mdd = min(mdd, eq - peak)
    return {
        "n": n,
        "net_r": round(sum(rs), 4),
        "avg_r": round(sum(rs) / n, 4),
        "gross_r": round(sum(float(t["gross_r"]) for t in trades), 4),
        "fee_r": round(sum(float(t["fee_r"]) for t in trades), 4),
        "win_rate": round(sum(1 for r in rs if r > 0) / n, 4),
        "pf": round(pos / abs(neg), 3) if neg < 0 else (None if pos <= 0 else 999.0),
        "max_dd_r": round(mdd, 4),
        "worst_r": round(min(rs), 4),
        "tp_n": sum(1 for t in trades if t.get("exit_reason") == "tp"),
        "sl_n": sum(1 for t in trades if t.get("exit_reason") == "sl"),
        "timeout_n": sum(1 for t in trades if t.get("exit_reason") == "timeout"),
    }


def evaluate_llm_records(
    symbol: str,
    records: list[dict],
    bars_15m: list[dict],
    cost: dict,
    *,
    timeout_hours: Optional[int] = None,
    default_timeout_macro_bars: int = 72,
    cfg: Optional[dict] = None,
    one_shot_cfg: Optional[Any] = None,
    max_fee_r: float = 0.25,
    min_rr_gross: float = 1.0,
    min_rr_net: Optional[float] = None,
) -> dict[str, Any]:
    """Counterfactual + one-position sequential evaluation of persisted LLM runs."""
    sym = str(symbol).upper()
    ordered = sorted(
        [r for r in records if isinstance(r, dict)],
        key=lambda r: (int(r.get("decision_as_of_ms") or 0), str(r.get("run_id") or "")),
    )

    # Infer micro/macro duration from cfg, records, or micro bars so default timeout
    # scales proportionally across timeframes (72 macro bars: 72h on 15m/1h, 288h on 1h/4h).
    inferred_micro_ms = MICRO
    inferred_macro_ms = HOUR
    if cfg is not None:
        _, inferred_micro_ms, _, inferred_macro_ms = _resolve_profile_tfs(cfg)
    else:
        for r in ordered:
            tf_s = ((r.get("input") or {}).get("timeframe")) if isinstance(r.get("input"), dict) else None
            if tf_s:
                from src.store.history import interval_ms
                try:
                    iv_ms = int(interval_ms(str(tf_s)))
                    if iv_ms >= 60_000:
                        inferred_macro_ms = iv_ms
                        break
                except Exception:  # noqa: BLE001
                    pass
        if len(bars_15m) >= 2:
            step = int(bars_15m[1].get("open_time", 0)) - int(bars_15m[0].get("open_time", 0))
            if step >= 60_000:
                inferred_micro_ms = step
    eff_timeout_hours: Optional[int] = (
        int(timeout_hours)
        if timeout_hours is not None
        else (
            int(round(int(default_timeout_macro_bars) * inferred_macro_ms / HOUR))
            if int(default_timeout_macro_bars or 0) > 0
            else None
        )
    )

    counts = {
        "total": len(ordered),
        "ok": 0,
        "invalid": 0,
        "error": 0,
        "hold": 0,
        "limit": 0,
        "market": 0,
        "long": 0,
        "short": 0,
        "hard_guard_allowed": 0,
        "hard_guard_blocked": 0,
    }
    hard_guard_block_reasons: dict[str, int] = {}
    citations: dict[str, int] = {k: 0 for k in _CITATION_PATTERNS}

    usage_tot = {"prompt_miss": 0, "prompt_hit": 0, "completion": 0, "reasoning": 0, "calls_with_usage": 0}
    cf_outcomes: list[dict] = []
    cf_pending_timeout = 0
    cf_open = 0
    cf_bad = 0

    # One-position sequential replay (both raw LIMIT and hard-guarded LIMIT)
    seq_raw_trades: list[dict] = []
    seq_raw_busy = 0
    seq_raw_unfilled = 0
    seq_raw_busy_until = -1

    seq_guard_trades: list[dict] = []
    seq_guard_busy = 0
    seq_guard_unfilled = 0
    seq_guard_busy_until = -1

    per_record: list[dict] = []
    t_macro = int(eff_timeout_hours) if eff_timeout_hours and int(eff_timeout_hours) > 0 else None

    for rec in ordered:
        st = str(rec.get("status") or "")
        if st == "ok":
            counts["ok"] += 1
        elif st == "error":
            counts["error"] += 1
        else:
            counts["invalid"] += 1

        u = (rec.get("response") or {}).get("usage") or {}
        if isinstance(u, dict) and u.get("prompt_tokens"):
            usage_tot["calls_with_usage"] += 1
            hit = int(
                u.get("prompt_cache_hit_tokens")
                or u.get("cached_tokens")
                or (u.get("prompt_tokens_details") or {}).get("cached_tokens")
                or 0
            )
            miss = int(u.get("prompt_cache_miss_tokens") or max(0, int(u.get("prompt_tokens") or 0) - hit))
            comp = int(u.get("completion_tokens") or 0)
            reas = int(
                u.get("thoughts_tokens")
                or (u.get("completion_tokens_details") or {}).get("reasoning_tokens")
                or 0
            )
            usage_tot["prompt_miss"] += miss
            usage_tot["prompt_hit"] += hit
            usage_tot["completion"] += comp
            usage_tot["reasoning"] += reas

        dec = rec.get("decision") if isinstance(rec.get("decision"), dict) else None
        if dec is None:
            continue
        rat = str(dec.get("rationale") or "")
        for cname, pat in _CITATION_PATTERNS.items():
            if pat.search(rat):
                citations[cname] += 1

        action = str(dec.get("action") or "")
        if action == "HOLD":
            counts["hold"] += 1
            continue
        if action == "LIMIT":
            counts["limit"] += 1
        elif action == "MARKET":
            counts["market"] += 1
        else:
            continue

        sel = _selected_from_llm_record(rec)
        if sel is None:
            cf_bad += 1
            continue
        counts[sel["side"]] += 1

        hg = check_live_hard_guard(
            rec.get("input") or {}, dec, rec.get("facts"), rec.get("sizing"),
            max_fee_r=max_fee_r, min_rr_gross=min_rr_gross, min_rr_net=min_rr_net,
            macro_ms=inferred_macro_ms,
        )
        if hg["allowed"]:
            counts["hard_guard_allowed"] += 1
        else:
            counts["hard_guard_blocked"] += 1
            for b in hg["blocks"]:
                key = b.split(":", 1)[0]
                hard_guard_block_reasons[key] = hard_guard_block_reasons.get(key, 0) + 1

        cutoff_ms = int(rec.get("decision_as_of_ms") or 0)
        obs_ts = int(rec.get("observation_bar_open_ms") or (cutoff_ms - inferred_micro_ms))
        # eff_timeout_hours is in wall-clock hours -> express in 60m macro units
        sim = simulate_selected(
            sym, obs_ts, sel, bars_15m, cost,
            timeout_macro_bars=t_macro, macro_minutes=(60 if t_macro else None),
            one_shot_cfg=one_shot_cfg,
        )
        s_status = sim.get("status")
        out = sim.get("outcome") if s_status == "resolved" else None
        if s_status == "resolved" and out:
            row = {
                "run_id": rec.get("run_id"),
                "cutoff_ms": cutoff_ms,
                "side": sel["side"],
                "hard_guard_allowed": hg["allowed"],
                **out,
            }
            cf_outcomes.append(row)
        elif s_status == "pending":
            if sim.get("expired"):
                cf_pending_timeout += 1
        elif s_status == "open":
            cf_open += 1
        else:
            cf_bad += 1

        per_record.append({
            "run_id": rec.get("run_id"),
            "cutoff_ms": cutoff_ms,
            "side": sel["side"],
            "hard_guard_allowed": hg["allowed"],
            "hard_guard_blocks": hg["blocks"],
            "sim_status": s_status,
            "exit_reason": (out or {}).get("exit_reason"),
            "pnl_r": (out or {}).get("pnl_r"),
            "fee_r": (out or {}).get("fee_r"),
        })

        # Sequential one-position replay (raw LIMIT)
        if cutoff_ms <= seq_raw_busy_until:
            seq_raw_busy += 1
        else:
            if s_status == "resolved" and out:
                seq_raw_trades.append({"side": sel["side"], **out})
                seq_raw_busy_until = int(out["exit_ts"])
            elif s_status == "pending":
                if sim.get("expired"):
                    seq_raw_unfilled += 1
                seq_raw_busy_until = int(sim.get("invalidated_ts") or sim.get("pending_deadline_ms") or cutoff_ms)
            elif s_status == "open":
                seq_raw_busy_until = 10**18

        # Sequential one-position replay (hard-guarded LIMIT)
        if hg["allowed"]:
            if cutoff_ms <= seq_guard_busy_until:
                seq_guard_busy += 1
            else:
                if s_status == "resolved" and out:
                    seq_guard_trades.append({"side": sel["side"], **out})
                    seq_guard_busy_until = int(out["exit_ts"])
                elif s_status == "pending":
                    if sim.get("expired"):
                        seq_guard_unfilled += 1
                    seq_guard_busy_until = int(sim.get("invalidated_ts") or sim.get("pending_deadline_ms") or cutoff_ms)
                elif s_status == "open":
                    seq_guard_busy_until = 10**18

    decided = counts["hold"] + counts["limit"] + counts["market"]
    orders_proposed = counts["limit"] + counts["market"]
    attempted_limits = len(cf_outcomes) + cf_pending_timeout + cf_open
    filled_limits = len(cf_outcomes) + cf_open

    by_side = {}
    for side in ("long", "short"):
        st_trades = [t for t in cf_outcomes if t["side"] == side]
        side_limits = counts[side]
        by_side[side] = {
            "proposals": side_limits,
            "fill_rate": round(len(st_trades) / side_limits, 4) if side_limits else None,
            **_trade_stats(st_trades),
        }

    return {
        "symbol": sym,
        "timeout_hours": eff_timeout_hours,
        "counts": counts,
        "rates": {
            "hold_rate": round(counts["hold"] / decided, 4) if decided else None,
            "limit_rate": round(counts["limit"] / decided, 4) if decided else None,
            "market_rate": round(counts["market"] / decided, 4) if decided else None,
            "fill_rate": round(filled_limits / attempted_limits, 4) if attempted_limits else None,
            "pending_timeout_rate": round(cf_pending_timeout / attempted_limits, 4) if attempted_limits else None,
            "hard_guard_pass_rate": round(counts["hard_guard_allowed"] / orders_proposed, 4) if orders_proposed else None,
        },
        "counterfactual": {
            "resolved": len(cf_outcomes),
            "pending_timeout": cf_pending_timeout,
            "open": cf_open,
            "bad_order": cf_bad,
            "all": _trade_stats(cf_outcomes),
            "hard_guarded": _trade_stats([t for t in cf_outcomes if t["hard_guard_allowed"]]),
            "by_side": by_side,
        },
        "one_position_replay": {
            "raw": {
                "busy_skipped": seq_raw_busy,
                "unfilled_expired": seq_raw_unfilled,
                **_trade_stats(seq_raw_trades),
            },
            "hard_guarded": {
                "busy_skipped": seq_guard_busy,
                "unfilled_expired": seq_guard_unfilled,
                **_trade_stats(seq_guard_trades),
            },
        },
        "hard_guard": {
            "max_fee_r": max_fee_r,
            "min_rr_gross": min_rr_gross,
            "min_rr_net": min_rr_net,
            "block_reasons": dict(sorted(hard_guard_block_reasons.items())),
        },
        "rationale_citations": citations,
        "usage": {
            **usage_tot,
            "cost": estimate_rmb_cost(
                usage_tot["prompt_miss"], usage_tot["prompt_hit"], usage_tot["completion"]
            ),
        },
        "per_record": per_record,
    }


def render_eval_markdown(
    report: dict[str, Any],
    *,
    title: str = "LLM Strategy Offline Evaluation",
    gate_summary: Optional[dict] = None,
    compare_report: Optional[dict[str, Any]] = None,
    compare_labels: tuple[str, str] = ("with_forecast", "no_forecast"),
) -> str:
    def _pct(x):
        return "—" if x is None else f"{x * 100:.1f}%"

    def _f(x, d=3):
        return "—" if x is None else f"{x:.{d}f}"

    lines = [f"# {title}", ""]
    if gate_summary:
        lines += [
            "## Light Gate Summary",
            f"- cutoffs scanned: `{gate_summary['total_cutoffs']}` · raw hits: `{gate_summary['raw_hits']}` "
            f"· cooldown skipped: `{gate_summary['cooldown_skipped']}` · selected: **`{gate_summary['selected']}`** "
            f"({_pct(gate_summary['trigger_rate'])})",
            f"- reasons: `{gate_summary['reason_counts']}`",
            "",
        ]

    def _section(label: str, rep: dict[str, Any]) -> list[str]:
        c = rep["counts"]
        r = rep["rates"]
        cf = rep["counterfactual"]["all"]
        cf_g = rep["counterfactual"]["hard_guarded"]
        sq = rep["one_position_replay"]["raw"]
        sq_g = rep["one_position_replay"]["hard_guarded"]
        u = rep["usage"]
        out = [
            f"## {label} ({rep['symbol']} · timeout={rep['timeout_hours']}h)",
            "",
            f"- runs: `{c['total']}` (ok `{c['ok']}` / invalid `{c['invalid']}` / error `{c['error']}`)",
            f"- decisions: **HOLD `{c['hold']}` ({_pct(r['hold_rate'])})** · **LIMIT `{c['limit']}` ({_pct(r['limit_rate'])})** "
            f"· **MARKET `{c['market']}` ({_pct(r.get('market_rate'))})** "
            f"(long `{c['long']}` / short `{c['short']}`)",
            f"- limit fills: **{_pct(r['fill_rate'])}** · expired unfilled: `{rep['counterfactual']['pending_timeout']}` "
            f"· live hard-guard pass: **{_pct(r['hard_guard_pass_rate'])}** (blocked `{c['hard_guard_blocked']}`: `{rep['hard_guard']['block_reasons']}`)",
            f"- tokens & cost: miss `{u['prompt_miss']:,}` / hit `{u['prompt_hit']:,}` / out `{u['completion']:,}` "
            f"→ **off-peak ¥{u['cost']['offpeak_rmb']:.2f} / peak ¥{u['cost']['peak_rmb']:.2f}**",
            "",
            "| view | n | net R | avg R | win | PF | maxDD R | fee R | TP/SL/TO |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---|",
        ]
        for name, s in (
            ("counterfactual (all)", cf),
            ("counterfactual (hard-guard)", cf_g),
            ("1-pos replay (raw)", sq),
            ("1-pos replay (hard-guard)", sq_g),
        ):
            out.append(
                f"| {name} | {s['n']} | {_f(s['net_r'])} | {_f(s['avg_r'])} | {_pct(s['win_rate'])} | "
                f"{_f(s['pf'], 2)} | {_f(s['max_dd_r'], 2)} | {_f(s['fee_r'], 2)} | "
                f"{s['tp_n']}/{s['sl_n']}/{s['timeout_n']} |"
            )
        bs = rep["counterfactual"]["by_side"]
        out += [
            "",
            "| side | proposals | fill rate | n | net R | avg R | win | PF |",
            "|---|---:|---:|---:|---:|---:|---:|---:|",
        ]
        for side in ("long", "short"):
            s = bs[side]
            out.append(
                f"| {side} | {s['proposals']} | {_pct(s['fill_rate'])} | {s['n']} | "
                f"{_f(s['net_r'])} | {_f(s['avg_r'])} | {_pct(s['win_rate'])} | {_f(s['pf'], 2)} |"
            )
        top_cit = sorted(rep["rationale_citations"].items(), key=lambda kv: -kv[1])
        out += ["", "- rationale citations: " + ", ".join(f"`{k}`={v}" for k, v in top_cit if v > 0), ""]
        return out

    if compare_report is not None:
        lines += _section(compare_labels[0], report)
        lines += _section(compare_labels[1], compare_report)
    else:
        lines += _section("Results", report)
    return "\n".join(lines)
