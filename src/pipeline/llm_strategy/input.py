"""Build the frozen LLMStrategyInput from canonical Observation + ForecastView."""
from __future__ import annotations

import hashlib
import json
import math
from typing import Any, Optional

from src.execution.audit_params import taker_fee_rate
from src.store.history import load_klines

from .contract import (
    INPUT_SCHEMA, OBSERVATION_SLICES, RECENT_1H_BARS, RECENT_15M_BARS,
)

HOUR = 3_600_000
MICRO = 900_000


def canonical_json(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def input_hash(payload: dict) -> str:
    # Provenance is added last; the hash covers the strict content only.
    body = {k: v for k, v in payload.items() if k != "provenance"}
    return sha256_text(canonical_json(body))


def make_account_context(risk_pct: float, cap_usdt: float) -> dict:
    """Build the single-run account snapshot from the UI's Risk % + Cap USDT."""
    if cap_usdt is None or (isinstance(cap_usdt, str) and not cap_usdt.strip()):
        raise ValueError("cap_usdt is required and must be > 0")
    if isinstance(risk_pct, bool) or isinstance(cap_usdt, bool):
        raise ValueError("risk_pct and cap_usdt must be numbers")
    try:
        rp = float(risk_pct)
        cap = float(cap_usdt)
    except (TypeError, ValueError) as exc:
        raise ValueError("risk_pct and cap_usdt must be numbers") from exc
    if not math.isfinite(rp) or rp <= 0 or rp > 100:
        raise ValueError("risk_pct must be > 0 and <= 100")
    if not math.isfinite(cap) or cap <= 0:
        raise ValueError("cap_usdt is required and must be > 0")
    return {
        "position": "flat",
        "open_orders": 0,
        "risk_pct": round(rp, 8),
        "cap_usdt": round(cap, 8),
        "taker_fee_rate": float(taker_fee_rate()),
    }


def _bar_tail(rows: list[dict], cutoff_ms: int, step_ms: int, count: int) -> list[dict]:
    eligible = [b for b in rows if int(b["open_time"]) + step_ms <= cutoff_ms]
    out = []
    for b in eligible[-count:]:
        out.append({
            "ts_ms": int(b["open_time"]), "open": float(b["open"]),
            "high": float(b["high"]), "low": float(b["low"]),
            "close": float(b["close"]), "volume": float(b.get("volume") or 0.0),
        })
    return out


def _display_quantiles(target: dict) -> list:
    unit = (target.get("display") or {}).get("unit")
    vals = []
    for q in target.get("quantiles") or []:
        v = float(q["value"])
        disp = (math.exp(v) - 1.0) * 100.0 if unit == "high_low_span_pct" else math.exp(v) * 100.0
        vals.append(round(disp, 6))
    return vals


def _target_payload(target: dict) -> dict:
    available = bool(target.get("available"))
    out = {
        "target_id": target.get("target_id"),
        "spec_id": target.get("spec_id"),
        "horizon_hours": target.get("horizon_hours"),
        "unit": (target.get("display") or {}).get("unit"),
        "available": available,
        "quantile_levels": [q.get("level") for q in (target.get("quantiles") or [])] if available else None,
        "quantiles": _display_quantiles(target) if available else None,
        "research": target.get("research") or {},
    }
    if not available:
        out["reason"] = target.get("reason") or "unavailable"
    return out


def build_llm_strategy_input(
    symbol: str,
    view: dict,
    observation: dict,
    cfg: dict,
    *,
    include_forecast: bool = True,
    account_context: Optional[dict] = None,
    bars_1h: Optional[list[dict]] = None,
    bars_15m: Optional[list[dict]] = None,
) -> dict:
    """Return the exact LLMStrategyInput/v1 for one information cutoff.

    Raises ValueError when the view/observation cannot be made co-timed.
    This builder reads no data newer than ``decision_as_of``.
    """
    f = view.get("freshness") or {}
    cutoff = f.get("forecast_information_cutoff_ms")
    if not cutoff:
        raise ValueError("forecast view has no forecast_information_cutoff_ms")
    cutoff = int(cutoff)
    if not f.get("is_latest"):
        raise ValueError("forecast view is not aligned to the latest 1h bar")
    if f.get("latest_1h_bar_ts_ms") is None or int(f["latest_1h_bar_ts_ms"]) + HOUR != cutoff:
        raise ValueError("latest 1h bar does not close at information cutoff")
    if observation.get("ts") is None or int(observation["ts"]) + MICRO != cutoff:
        raise ValueError("Step2 Observation window does not end at information cutoff")

    ref = (observation.get("context") or {}).get("last_price")
    if ref is None:
        ref = (view.get("context") or {}).get("last_price")
    if ref is None:
        raise ValueError("no reference price")
    ref = float(ref)

    targets = list(view.get("targets") or [])
    if include_forecast:
        for t in targets:
            if not t.get("available"):
                raise ValueError(f"forecast target unavailable: {t.get('target_id')}")
            if t.get("information_cutoff_ms") != cutoff:
                raise ValueError(f"forecast target cutoff mismatch: {t.get('target_id')}")

    bars_1h = bars_1h if bars_1h is not None else load_klines(symbol, "1h", cfg)
    bars_15m = bars_15m if bars_15m is not None else load_klines(symbol, "15m", cfg)
    tail_1h = _bar_tail(bars_1h, cutoff, HOUR, RECENT_1H_BARS)
    tail_15m = _bar_tail(bars_15m, cutoff, MICRO, RECENT_15M_BARS)
    if len(tail_1h) != RECENT_1H_BARS or len(tail_15m) != RECENT_15M_BARS:
        raise ValueError("insufficient recent bars for LLM input")

    if account_context is None:
        raise ValueError("account_context is required (risk_pct and cap_usdt)")

    payload = {
        "schema": INPUT_SCHEMA,
        "symbol": str(symbol).upper(),
        "timeframe": "1h",
        "decision_as_of_ms": cutoff,
        "information_cutoff_ms": cutoff,
        "observation_bar_open_ms": int(observation["ts"]),
        "reference_price": ref,
        "account_context": account_context,
        "observation": {k: observation.get(k) for k in OBSERVATION_SLICES if k in observation},
        "recent_bars": {"15m": tail_15m, "1h": tail_1h},
        "provenance": {
            "observation_key": observation.get("key"),
            "forecast_keys": {
                t.get("target_id"): ((t.get("provenance") or {}).get("forecast_key"))
                for t in targets if t.get("target_id")
            },
        },
    }
    if include_forecast:
        payload["forecast"] = {
            "information_cutoff_ms": cutoff,
            "targets": [_target_payload(t) for t in targets],
        }
    digest = input_hash(payload)
    payload["provenance"]["input_hash"] = digest
    return payload
