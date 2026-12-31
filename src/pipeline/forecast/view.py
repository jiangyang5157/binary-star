"""Read-only ForecastView used by the dashboard TV-style risk viewer.

This view never creates forecasts, writes artifacts, or produces orders. It
resolves the latest stored ForecastInputSnapshot + Forecast pair, adds the
research verdict from the capability summary, and optionally joins the latest
Step2 Observation as *separate, separately timestamped context*.
"""
from __future__ import annotations

import math
import time
from pathlib import Path
from typing import Any, Optional

from src.pipeline.data import load_system_config
from src.store.io import last_jsonl_record as _store_last_jsonl_record, read_json
from src.store.paths import data_root_for, klines_path, observation_dir
from src.utils.path_utils import resolve_project_root

from .contract import (
    forecast_key,
    forecast_model_hash,
    load_forecast_model_profile,
    standard_forecast_spec_ids,
    symbol_forecast_prefix,
)
from .storage import forecast_path

MODEL_ID = "timesfm3_mlx_research"
VIEW_TARGETS = ("range_24h", "volatility_24h", "volatility_72h", "range_72h")
VIEW_TARGETS_4H = ("range_24h", "volatility_24h", "volatility_96h", "range_96h")
FORECAST_EVAL_DIR = "research/forecast_eval"


def view_targets_for_cfg(cfg: Optional[dict] = None) -> tuple[str, ...]:
    """Select canonical TimesFM target horizons matching the active timeframe profile.

    - ``15m/1h`` profiles (``macro < 4h``) use 24h + 72h (preserving live cache keys).
    - ``1h/4h``+ profiles (``macro >= 4h``) use 24h + 96h (matching 24x4h = 4d swing horizon).
    """
    try:
        from src.pipeline import profile as _profile
        prof = _profile.active_profile(cfg or load_system_config())
        if float(prof.get("macro_minutes") or 60.0) >= 240.0:
            return VIEW_TARGETS_4H
    except Exception:  # noqa: BLE001
        pass
    return VIEW_TARGETS


def _capability_summary_path(symbol: str) -> Optional[Path]:
    """Convention-based lookup for optional offline TimesFM capability summaries."""
    root = Path(resolve_project_root()) / FORECAST_EVAL_DIR
    prefix = symbol_forecast_prefix(symbol)
    per_sym = root / prefix / "timesfm_capability_summary.json"
    if per_sym.is_file():
        return per_sym
    if prefix == "btc":
        btc_root = root / "timesfm_capability_summary.json"
        if btc_root.is_file():
            return btc_root
    return None


def _registered_symbols() -> set[str]:
    """Every instrument registered in `config/instruments.yaml` is supported via dynamic 1h templates."""
    from src.pipeline.symbol_config import all_symbols

    return {str(sym).upper() for sym in all_symbols()}
VERDICT_LABELS = {
    "strong_baseline_passed": ("研究候选：通过当前门槛", "gold"),
    "strong_signal_coverage_fail": ("有信号，但区间覆盖不足", "warn"),
    "strong_baseline_not_cleared": ("有信号，但未过强基线门槛", "warn"),
    "rejected_by_strong_baseline": ("未通过强基线", "neutral"),
    "activity_candidate": ("活动度候选", "neutral"),
    "rejected_no_incremental_value": ("无增量", "neutral"),
    "first_screen_candidate_no_strong_baseline": ("候选：未做统计强基线", "warn"),
}
TARGET_LABELS = {
    "range_24h": "未来24h高低幅度",
    "range_72h": "未来72h高低幅度",
    "range_96h": "未来96h高低幅度",
    "volatility_24h": "未来24h实现波动率",
    "volatility_72h": "未来72h实现波动率",
    "volatility_96h": "未来96h实现波动率",
}


def _parse_file_ts(name: str) -> Optional[int]:
    try:
        from datetime import datetime, timezone

        return int(datetime.strptime(name.split("_", 1)[0], "%Y%m%dT%H%M%SZ")
                   .replace(tzinfo=timezone.utc).timestamp() * 1000)
    except Exception:
        return None


def _summary_for(symbol: str, cfg: Optional[dict] = None) -> dict:
    symbol = str(symbol).upper()
    desired_targets = view_targets_for_cfg(cfg)
    specs = standard_forecast_spec_ids(symbol, target_ids=desired_targets)
    summary_path = _capability_summary_path(symbol)
    if summary_path is not None:
        summary = read_json(summary_path, default=None)
        if not isinstance(summary, dict):
            raise ValueError(f"forecast capability summary invalid: {summary_path}")
        summary = dict(summary)
        tmap = dict(summary.get("targets") or {})
        for tid in desired_targets:
            if tid not in tmap:
                h_hours = 96 if tid.endswith("96h") else (72 if tid.endswith("72h") else 24)
                tmap[tid] = {
                    "spec_id": specs[tid],
                    "horizon_hours": h_hours,
                    "verdict": "first_screen_candidate_no_strong_baseline",
                }
        summary["targets"] = tmap
        return summary
    if symbol not in _registered_symbols():
        raise ValueError(f"no forecast capability summary for {symbol}")
    # Zero-tuning default forecast view synthesized from canonical 1h templates.
    return {
        "schema": "timesfm_capability_summary/v1",
        "status": "research_only_not_policy_ready",
        "scope": {"symbol": symbol, "grid": "1h", "context_bars": 1024, "model_profile": MODEL_ID},
        "targets": {
            tid: {
                "spec_id": specs[tid],
                "horizon_hours": 96 if tid.endswith("96h") else (72 if tid.endswith("72h") else 24),
                "verdict": "first_screen_candidate_no_strong_baseline",
            }
            for tid in desired_targets
        },
    }


def supported_symbols() -> list[str]:
    return sorted(_registered_symbols())


def latest_forecast_pair(spec_id: str, cfg: dict, profile_id: str = MODEL_ID, *, profile_hash: Optional[str] = None):
    """Latest stored (snapshot, forecast) pair for one spec, or None."""
    if profile_hash is None:
        profile = load_forecast_model_profile(profile_id)
        profile_hash = forecast_model_hash(profile)
    snaps = data_root_for(cfg) / "forecast_input" / spec_id
    if not snaps.is_dir():
        return None
    for path in sorted(snaps.glob("*.json"), reverse=True):
        snap = read_json(path, default=None)
        if not isinstance(snap, dict):
            continue
        key = str(snap.get("key") or "")
        ts = int(snap.get("ts_ms") or 0)
        if not key or not ts:
            continue
        fc = read_json(forecast_path(profile_id, ts, forecast_key(key, profile_hash), cfg), default=None)
        if isinstance(fc, dict):
            return snap, fc
    return None


def _last_jsonl_record(path: Path) -> Optional[dict]:
    return _store_last_jsonl_record(path)


def _compact_level(level) -> Optional[dict]:
    if not isinstance(level, dict) or level.get("center") is None:
        return None
    return {
        "center": level.get("center"), "low": level.get("low"), "high": level.get("high"),
        "dist_atr": level.get("dist_atr"), "dist_pct": level.get("dist_pct"),
        "strength": level.get("strength"), "sources": level.get("sources") or [],
        "types": level.get("types") or [],
    }


def _compact_liq(liq) -> dict:
    if not isinstance(liq, dict):
        return {"available": False, "estimated": None, "reason": "observation lacks liquidation_estimates (rebuild required)"}
    def clusters(rows):
        out = []
        for row in rows or []:
            if not isinstance(row, dict):
                continue
            out.append({k: row.get(k) for k in ("price", "intensity", "distance_atr", "distance_pct")})
        return out
    return {
        "available": bool(liq.get("available")), "estimated": liq.get("estimated"),
        "reason": liq.get("reason"), "method": liq.get("method"),
        "as_of_ts": liq.get("as_of_ts"), "price": liq.get("price"),
        "long_liquidation": clusters(liq.get("long_liquidation")),
        "short_liquidation": clusters(liq.get("short_liquidation")),
    }


def _context(symbol: str, cfg: dict, bars_ts: Optional[int]) -> Optional[dict]:
    """Latest Step2 Observation as *separate* context (never part of the forecast)."""
    obs_dir = observation_dir(symbol, cfg)
    if not obs_dir.is_dir():
        return None
    candidates = []
    for p in obs_dir.glob("*.json"):
        ts = _parse_file_ts(p.name)
        if ts is not None:
            candidates.append((ts, p))
    if not candidates:
        return None
    latest_ts = max(ts for ts, _ in candidates)
    files = [p for ts, p in candidates if ts == latest_ts]
    obs = None
    best = (-1, "", -1.0)
    for p in files:
        rec = read_json(p, default=None)
        if not isinstance(rec, dict):
            continue
        score = (int(isinstance(rec.get("liquidation_estimates"), dict)),
                 str(rec.get("created_at") or ""), p.stat().st_mtime)
        if score > best:
            obs, best = rec, score
    if not isinstance(obs, dict):
        return None
    tf = obs.get("timeframes") or {}
    micro = tf.get("micro") or {}
    vol = micro.get("volatility") or {}
    atr = vol.get("atr") or {}
    levels = obs.get("levels") or {}
    prior = levels.get("prior_day") or {}
    return {
        "as_of_ts": obs.get("ts"),
        "last_price": (obs.get("context") or {}).get("last_price"),
        "atr_micro": (obs.get("context") or {}).get("atr_micro"),
        "atr_percentile": atr.get("percentile"),
        "nearest_support": _compact_level(levels.get("nearest_support")),
        "nearest_resistance": _compact_level(levels.get("nearest_resistance")),
        "prior_day": {k: prior.get(k) for k in ("vah", "val", "poc", "high", "low", "close")},
        "liquidation_estimates": _compact_liq(obs.get("liquidation_estimates")),
    }


def build_forecast_tool_view(symbol: str, cfg: Optional[dict] = None) -> dict:
    symbol = str(symbol).upper()
    cfg = cfg or load_system_config()
    active_targets = view_targets_for_cfg(cfg)
    summary = _summary_for(symbol, cfg)
    profile = load_forecast_model_profile(MODEL_ID)
    p_hash = forecast_model_hash(profile)
    path = klines_path(symbol, "1h", cfg)
    last_bar = _last_jsonl_record(path)
    latest_bar_ts = int(last_bar["open_time"]) if last_bar else None
    latest_close = last_bar.get("close") if last_bar else None

    targets = []
    for target_id in active_targets:
        meta = (summary.get("targets") or {}).get(target_id)
        if not isinstance(meta, dict):
            continue
        spec_id = str(meta.get("spec_id") or "")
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
        item: dict[str, Any] = {
            "target_id": target_id, "label": TARGET_LABELS.get(target_id, target_id),
            "horizon_hours": meta.get("horizon_hours"), "spec_id": spec_id,
            "available": False, "research": research,
        }
        pair = latest_forecast_pair(spec_id, cfg, profile_hash=p_hash) if spec_id else None
        if pair is not None:
            snap, fc = pair
            outer = fc.get("quantiles")
            series = outer[0] if isinstance(outer, list) and outer and isinstance(outer[0], list) else []
            q = series[-1] if series and isinstance(series[-1], list) else []
            levels = fc.get("quantile_levels") or []
            if len(q) == len(levels) and levels and len(q) >= 9:
                q10, q50, q90 = float(q[0]), float(q[4]), float(q[8])
                is_range = target_id.startswith("range")
                values = [((math.exp(x) - 1.0) * 100.0 if is_range else math.exp(x) * 100.0)
                          for x in (q10, q50, q90)]
                item.update({
                    "available": True,
                    "as_of_ts_ms": int(snap.get("ts_ms") or 0),
                    "information_cutoff_ms": int(snap.get("information_cutoff_ms") or 0),
                    "quantiles": [{"level": lv, "value": float(v)} for lv, v in zip(levels, q)],
                    "display": {
                        "unit": "high_low_span_pct" if is_range else "hourly_rms_vol_pct",
                        "q10": values[0], "q50": values[1], "q90": values[2],
                        "formula": "(exp(q)-1)*100" if is_range else "exp(q)*100",
                    },
                    "provenance": {
                        "input_key": snap.get("key"), "forecast_key": fc.get("key"),
                        "input_spec_hash": snap.get("spec", {}).get("hash"),
                        "model_profile_hash": (fc.get("model_profile") or {}).get("hash"),
                    },
                })
            else:
                item["reason"] = "stored forecast has unexpected quantile shape"
        else:
            item["reason"] = "no stored forecast for this spec/time"
        targets.append(item)

    ts_list = [int(t["as_of_ts_ms"]) for t in targets if t["available"]]
    fc_ts: Optional[int] = max(ts_list) if ts_list else None
    cutoff_list = [int(t["information_cutoff_ms"]) for t in targets if t["available"]]
    cutoff_ts: Optional[int] = max(cutoff_list) if cutoff_list else None
    if latest_bar_ts is not None and ts_list:
        lag_hours = max(0.0, (latest_bar_ts - min(ts_list)) / 3600000.0)
        is_latest = (
            len(ts_list) == len(targets)
            and all(t == latest_bar_ts for t in ts_list)
        )
    else:
        lag_hours, is_latest = None, False
    freshness = {
        "latest_1h_bar_ts_ms": latest_bar_ts,
        "latest_forecast_as_of_ms": fc_ts,
        "forecast_information_cutoff_ms": cutoff_ts,
        "lag_hours": lag_hours,
        "is_latest": is_latest,
        "market_data_age_hours": (
            max(0.0, (time.time() * 1000.0 - (latest_bar_ts + 3600000)) / 3600000.0)
            if latest_bar_ts is not None else None
        ),
    }
    notices = [
        "Read-only: this view never changes a strategy, OrderIntent, SL/TP, or risk setting.",
        "range is the realized high-low span, not price direction and not upper/lower price boundaries.",
        "Forecasts are read from the latest stored TimesFM forecast cache; this page does not auto-refresh it.",
    ]
    if fc_ts is not None and not is_latest:
        notices.append("Latest forecast is behind the latest 1h bar; do not treat it as a current signal.")
    return {
        "schema": "forecast_tool_view/v1",
        "symbol": symbol,
        "read_only": True,
        "status": summary.get("status"),
        "model": {"id": MODEL_ID, "profile_hash": forecast_model_hash(profile)},
        "freshness": freshness,
        "targets": targets,
        "context": _context(symbol, cfg, latest_bar_ts),
        "market": {"last_1h_close": latest_close} if latest_close is not None else None,
        "notices": notices,
    }
