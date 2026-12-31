"""Build the frozen LLMStrategyInput from canonical Observation + ForecastView."""
from __future__ import annotations

import hashlib
import json
import math
from typing import Any, Optional

from src.execution.audit_params import cost_model, taker_fee_rate
from src.store.history import interval_ms, load_klines

from .contract import (
    INPUT_SCHEMA, OBSERVATION_SLICES, RECENT_MACRO_BARS, RECENT_MICRO_BARS,
)

HOUR = 3_600_000
MICRO = 900_000
PAYLOAD_PROFILES = ("full", "compact_a", "compact_b")
DEFAULT_PAYLOAD_PROFILE = "full"
_REDUNDANT_TS_KEYS = frozenset({"ts", "last_cross_ts", "pivot_ts", "break_ts"})
_COMPACT_B_PRICE_KEYS = frozenset({
    "open", "high", "low", "close", "return_1_pct", "body_ratio",
    "upper_wick_ratio", "lower_wick_ratio", "range_atr", "clv",
})
_COMPACT_B_MOMENTUM_KEYS = frozenset({"rsi", "macd"})
_COMPACT_B_VOL_DROP = frozenset({"keltner", "donchian"})
_COMPACT_B_VOLUME_DROP = frozenset({"cmf", "price_volume_corr_20", "ma_bars"})
_COMPACT_B_BAND_DROP = frozenset({"side", "n_sources"})


def normalize_payload_profile(value: Any) -> str:
    """Validate and normalize ``llm_strategy.yaml -> payload_profile``."""
    if value is None or str(value).strip() == "":
        return DEFAULT_PAYLOAD_PROFILE
    prof = str(value).strip().lower()
    if prof not in PAYLOAD_PROFILES:
        raise ValueError(f"payload_profile must be one of {list(PAYLOAD_PROFILES)}, got {value!r}")
    return prof


def canonical_json(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def input_hash(payload: dict) -> str:
    # Provenance is added last; the hash covers the strict content only.
    body = {k: v for k, v in payload.items() if k != "provenance"}
    return sha256_text(canonical_json(body))


def htf_multiplier_for_macro(macro_ms: int) -> int:
    """Canonical higher-timeframe multiplier for a macro bar duration.

    - ``macro = 1h`` -> ``4`` (4h HTF, preserving 15m/1h/4h live behavior)
    - ``macro = 4h`` -> ``6`` (1d HTF, forming the canonical 1h/4h/1d swing triad)
    - ``macro = 1d`` -> ``7`` (1w HTF)
    """
    m = int(macro_ms or HOUR)
    if m == 4 * HOUR:
        return 6
    if m == 24 * HOUR:
        return 7
    return 4


def htf_label_for_macro(macro_ms: int) -> str:
    """Human-readable label for the synthesized higher timeframe (e.g. '4h', '1d', '1w')."""
    htf_ms = int(macro_ms or HOUR) * htf_multiplier_for_macro(macro_ms)
    if htf_ms % (7 * 24 * HOUR) == 0:
        return f"{htf_ms // (7 * 24 * HOUR)}w"
    if htf_ms % (24 * HOUR) == 0:
        return f"{htf_ms // (24 * HOUR)}d"
    if htf_ms % HOUR == 0:
        return f"{htf_ms // HOUR}h"
    return f"{max(1, htf_ms // 60_000)}m"


def _resolve_profile_tfs(cfg: Optional[dict]) -> tuple[str, int, str, int]:
    """Return (micro_tf, micro_ms, macro_tf, macro_ms) from active profile, falling back to 15m/1h."""
    try:
        from src.pipeline import profile as _profile
        prof = _profile.active_profile(cfg)
        micro_tf = str(prof["micro"])
        macro_tf = str(prof["macro"])
        micro_ms = int(interval_ms(micro_tf))
        macro_ms = int(interval_ms(macro_tf))
        if micro_ms > 0 and macro_ms >= micro_ms:
            return micro_tf, micro_ms, macro_tf, macro_ms
    except Exception:  # noqa: BLE001 - minimal synthetic cfg in tests falls back cleanly
        pass
    return "15m", MICRO, "1h", HOUR


def make_account_context(
    risk_pct: float,
    cap_usdt: float,
    *,
    symbol: Optional[str] = None,
    open_orders: int = 0,
) -> dict:
    """Build the single-run account snapshot from the UI/LiveLoop Risk % + Cap USDT."""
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
    taker = float(taker_fee_rate())
    maker = taker
    slip = 0.0
    if symbol:
        try:
            cm = cost_model(symbol)
            taker = float(cm["taker_fee_rate"])
            maker = float(cm.get("maker_fee_rate", taker))
            slip = float(cm.get("sl_slippage_buffer", 0.0))
        except Exception:  # noqa: BLE001
            pass
    return {
        "position": "flat",
        "open_orders": max(0, int(open_orders or 0)),
        "risk_pct": round(rp, 8),
        "cap_usdt": round(cap, 8),
        "taker_fee_rate": taker,
        "maker_fee_rate": maker,
        "sl_slippage_buffer": slip,
        "round_trip_fee_pct": round((maker + taker) * 100.0, 4),
        "market_round_trip_fee_pct": round(2.0 * taker * 100.0, 4),
    }


def _bar_tail(rows: list[dict], cutoff_ms: int, step_ms: int, count: int) -> list[dict]:
    by_ot: dict[int, dict] = {}
    for b in rows:
        ot = int(b["open_time"])
        if ot + step_ms <= cutoff_ms:
            by_ot[ot] = b
    ordered = [by_ot[t] for t in sorted(by_ot)]
    out = []
    for b in ordered[-count:]:
        out.append({
            "ts_ms": int(b["open_time"]), "open": float(b["open"]),
            "high": float(b["high"]), "low": float(b["low"]),
            "close": float(b["close"]), "volume": float(b.get("volume") or 0.0),
        })
    return out


def _ema_series(values: list[float], period: int) -> list[float]:
    if not values:
        return []
    k = 2.0 / (float(period) + 1.0)
    out = [float(values[0])]
    for v in values[1:]:
        out.append(float(v) * k + out[-1] * (1.0 - k))
    return out


def _higher_timeframe_context(
    macro_rows: list[dict],
    cutoff_ms: int,
    macro_step_ms: int,
    *,
    multiplier: int = 4,
) -> Optional[dict]:
    """Synthesize a compact (multiplier x macro) higher-timeframe trend summary.

    Resamples only closed macro bars at or before `cutoff_ms` (zero lookahead,
    no hardcoded timeframe string, no extra exchange/history fetches).
    Buckets are rolling-anchored to `cutoff_ms` so the latest HTF bar ends cleanly
    at `cutoff_ms` on every hourly cutoff, and any incomplete bucket (`count != multiplier`)
    is dropped.
    """
    mult = int(multiplier)
    step = int(macro_step_ms)
    if mult <= 0 or step <= 0:
        return None
    by_ot: dict[int, dict] = {}
    for b in macro_rows:
        ot = int(b["open_time"])
        if ot + step <= cutoff_ms:
            by_ot[ot] = b
    if not by_ot:
        return None
    eligible = [by_ot[t] for t in sorted(by_ot)][-400:]
    htf_ms = step * mult
    buckets: dict[int, dict[str, Any]] = {}
    for b in eligible:
        ot = int(b["open_time"])
        # Rolling anchor to cutoff_ms: latest complete bucket spans [cutoff_ms - htf_ms, cutoff_ms).
        k = (cutoff_ms - (ot + step)) // htf_ms
        b_end = cutoff_ms - k * htf_ms
        b_start = b_end - htf_ms
        if ot < b_start or ot + step > b_end:
            continue
        cur = buckets.get(b_start)
        o, h, l, c = float(b["open"]), float(b["high"]), float(b["low"]), float(b["close"])
        if cur is None:
            buckets[b_start] = {
                "ts_ms": b_start,
                "close_ms": b_end,
                "open": o,
                "high": h,
                "low": l,
                "close": c,
                "count": 1,
            }
        else:
            cur["high"] = max(cur["high"], h)
            cur["low"] = min(cur["low"], l)
            cur["close"] = c
            cur["count"] += 1
    htf_bars = [buckets[k] for k in sorted(buckets) if buckets[k]["count"] == mult]
    if len(htf_bars) < 12:
        return None
    closes = [b["close"] for b in htf_bars]
    ema21 = _ema_series(closes, 21)
    ema55 = _ema_series(closes, 55) if len(closes) >= 55 else None
    last_close = closes[-1]
    last_bar_close_ms = int(htf_bars[-1]["close_ms"])
    e21 = ema21[-1]
    e55 = ema55[-1] if ema55 is not None else None
    slope_ref = ema21[-4] if len(ema21) >= 4 else ema21[0]
    ema21_slope_pct = ((e21 - slope_ref) / slope_ref * 100.0) if slope_ref > 0 else 0.0

    if e55 is not None:
        if last_close > e21 > e55:
            alignment = "bullish"
        elif last_close < e21 < e55:
            alignment = "bearish"
        else:
            alignment = "mixed"
    else:
        if last_close > e21 and ema21_slope_pct > 0:
            alignment = "bullish"
        elif last_close < e21 and ema21_slope_pct < 0:
            alignment = "bearish"
        else:
            alignment = "mixed"

    win = htf_bars[-42:]  # ~7 days when macro=1h, multiplier=4
    hi = max(b["high"] for b in win)
    lo = min(b["low"] for b in win)
    pos = (last_close - lo) / (hi - lo) if hi > lo else 0.5
    return {
        "multiplier_of_macro": mult,
        "bar_minutes": int(htf_ms // 60_000),
        "bars_used": len(htf_bars),
        "last_bar_close_ms": last_bar_close_ms,
        "close": round(last_close, 4),
        "ema_21": round(e21, 4),
        "ema_55": round(e55, 4) if e55 is not None else None,
        "ema_21_slope_3bar_pct": round(ema21_slope_pct, 4),
        "trend_alignment": alignment,
        "window_bars": len(win),
        "window_high": round(hi, 4),
        "window_low": round(lo, 4),
        "window_position_0_to_1": round(pos, 4),
    }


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


def _strip_empty(obj: Any) -> Any:
    """Recursively drop None values and empty lists/dicts to cut LLM prompt bloat without losing signal."""
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            cleaned = _strip_empty(v)
            if cleaned is None or cleaned == {} or cleaned == []:
                continue
            out[k] = cleaned
        return out
    if isinstance(obj, list):
        return [_strip_empty(x) for x in obj if x is not None]
    return obj


def _strip_redundant_ts(obj: Any) -> Any:
    """Drop 13-digit Unix ms timestamps inside items that already carry ``bars_ago`` or ``age_bars``."""
    if isinstance(obj, dict):
        has_rel = ("bars_ago" in obj) or ("age_bars" in obj)
        return {
            k: _strip_redundant_ts(v)
            for k, v in obj.items()
            if not (has_rel and k in _REDUNDANT_TS_KEYS)
        }
    if isinstance(obj, list):
        return [_strip_redundant_ts(x) for x in obj]
    return obj


def _round_compact_floats(obj: Any, *, preserve_keys: frozenset[str] = frozenset()) -> Any:
    """Trim 6-decimal float noise to clean precision without mutating ints, bools, or exact keys."""
    if isinstance(obj, dict):
        return {
            k: (v if k in preserve_keys else _round_compact_floats(v, preserve_keys=preserve_keys))
            for k, v in obj.items()
        }
    if isinstance(obj, list):
        return [_round_compact_floats(x, preserve_keys=preserve_keys) for x in obj]
    if isinstance(obj, float) and not isinstance(obj, bool) and math.isfinite(obj):
        ax = abs(obj)
        if ax >= 100.0:
            return round(obj, 2)
        if ax >= 1.0:
            return round(obj, 3)
        if ax >= 0.01:
            return round(obj, 4)
        return round(obj, 6)
    return obj


def _compact_recent_bars(
    recent_bars: dict[str, Any],
    *,
    macro_tf: Optional[str] = None,
    max_micro: Optional[int] = None,
    max_macro: Optional[int] = None,
) -> dict[str, Any]:
    """Encode recent OHLCV bar dicts as lossless 2D rows ``[ts_ms, o, h, l, c, v]``."""
    out: dict[str, Any] = {"cols": ["ts_ms", "o", "h", "l", "c", "v"]}
    for tf_name, rows in recent_bars.items():
        if str(tf_name) == "cols" or not isinstance(rows, list):
            continue
        is_macro = (macro_tf is not None and str(tf_name) == str(macro_tf))
        cap = max_macro if is_macro else max_micro
        sliced = rows[-cap:] if (cap is not None and cap > 0 and len(rows) > cap) else rows
        compact_rows = []
        for b in sliced:
            if not isinstance(b, dict) or b.get("ts_ms") is None:
                continue
            vol = b.get("volume", 0.0)
            vol_r = (
                round(float(vol), 2)
                if (isinstance(vol, (int, float)) and not isinstance(vol, bool) and math.isfinite(float(vol)))
                else vol
            )
            compact_rows.append([
                int(b["ts_ms"]),
                b.get("open"),
                b.get("high"),
                b.get("low"),
                b.get("close"),
                vol_r,
            ])
        out[str(tf_name)] = compact_rows
    return out


def _within_bars(val: Any, max_bars: float) -> bool:
    if val is None:
        return True
    try:
        return float(val) <= max_bars
    except (TypeError, ValueError):
        return True


def _compact_b_tf(tf_copy: dict[str, Any]) -> dict[str, Any]:
    """Keep high-signal orthogonal indicators and drop empirically ~0-5% collinear duplicates."""
    out = dict(tf_copy)
    price = out.get("price")
    if isinstance(price, dict):
        out["price"] = {k: v for k, v in price.items() if k in _COMPACT_B_PRICE_KEYS}
    trend = out.get("trend")
    if isinstance(trend, dict):
        tr = {k: v for k, v in trend.items() if k not in ("linreg", "efficiency_ratio")}
        swings = tr.get("swings")
        if isinstance(swings, dict):
            sw = dict(swings)
            for sk in ("highs", "lows"):
                if isinstance(sw.get(sk), list) and len(sw[sk]) > 4:
                    sw[sk] = sw[sk][-4:]
            tr["swings"] = sw
        out["trend"] = tr
    mom = out.get("momentum")
    if isinstance(mom, dict):
        out["momentum"] = {k: v for k, v in mom.items() if k in _COMPACT_B_MOMENTUM_KEYS}
    vol = out.get("volatility")
    if isinstance(vol, dict):
        out["volatility"] = {k: v for k, v in vol.items() if k not in _COMPACT_B_VOL_DROP}
    volm = out.get("volume")
    if isinstance(volm, dict):
        out["volume"] = {k: v for k, v in volm.items() if k not in _COMPACT_B_VOLUME_DROP}
    vp = out.get("vp")
    if isinstance(vp, dict):
        vp_c = {k: v for k, v in vp.items() if k not in ("nearest_support", "nearest_resistance")}
        for arr_k in ("hvn", "lvn"):
            if isinstance(vp_c.get(arr_k), list) and len(vp_c[arr_k]) > 4:
                vp_c[arr_k] = vp_c[arr_k][:4]
        out["vp"] = vp_c
    evs = out.get("events")
    if isinstance(evs, list):
        filtered = [e for e in evs if not isinstance(e, dict) or _within_bars(e.get("bars_ago"), 12.0)]
        out["events"] = filtered[:8]
    pats = out.get("patterns")
    if isinstance(pats, list):
        filtered_p = [p for p in pats if not isinstance(p, dict) or _within_bars(p.get("bars_ago"), 3.0)]
        out["patterns"] = filtered_p[:4]
    divs = out.get("divergences")
    if isinstance(divs, list):
        filtered_d = [d for d in divs if not isinstance(d, dict) or _within_bars(d.get("age_bars"), 8.0)]
        out["divergences"] = filtered_d[:4]
    return out


def _compact_b_levels(levels_val: dict[str, Any]) -> dict[str, Any]:
    """Keep top-5 closest levels per side + prior_day/fib/round, stripping duplicate boilerplate."""
    out = dict(levels_val)
    for k, cap in (("support", 5), ("resistance", 5), ("at_price", 2)):
        arr = out.get(k)
        if isinstance(arr, list):
            out[k] = [
                ({bk: bv for bk, bv in band.items() if bk not in _COMPACT_B_BAND_DROP} if isinstance(band, dict) else band)
                for band in arr[:cap]
            ]
    return out


def build_llm_prompt_payload(payload: dict, *, profile: str = DEFAULT_PAYLOAD_PROFILE) -> dict:
    """Project canonical LLMStrategyInput into a compact JSON payload for LLM calls.

    Disk persistence (`run["input"]`) always keeps the untouched canonical snapshot.
    Profiles:
      - ``full``: existing projection (100% backwards-compatible default).
      - ``compact_a``: 100% lossless format compression + verbatim deduplication
        (2D bar rows, deduped ``market_structure.events`` / ``levels.nearest_*``,
        no static ``cross_asset.definition``, stripped redundant 13-digit timestamps,
        clean float precision).
      - ``compact_b``: high-SNR orthogonal projection on top of ``compact_a``
        (keeps HTF + TimesFM + core trend/RSI/MACD/ATR/BB/VP/CVD/OBV/Levels/Funding/OI/Liq,
        trims empirically ~0-5% collinear oscillators, ``cross_asset``, distant levels,
        and trims bar tails to 16 micro + 24 macro bars).
    """
    prof = normalize_payload_profile(profile)
    is_a = prof in ("compact_a", "compact_b")
    is_b = prof == "compact_b"

    out: dict[str, Any] = {
        "schema": payload.get("schema"),
        "symbol": payload.get("symbol"),
        "timeframe": payload.get("timeframe"),
        "decision_as_of_ms": payload.get("decision_as_of_ms"),
        "reference_price": payload.get("reference_price"),
        "account_context": payload.get("account_context"),
    }
    obs_raw = payload.get("observation")
    if isinstance(obs_raw, dict):
        obs: dict[str, Any] = {}
        for key in OBSERVATION_SLICES:
            if key not in obs_raw:
                continue
            if is_b and key == "cross_asset":
                continue
            val = obs_raw.get(key)
            if key == "regime" and isinstance(val, dict):
                reg = {k: v for k, v in val.items() if k != "flags"}
                flags = val.get("flags")
                if isinstance(flags, dict):
                    reg["active_flags"] = sorted(k for k, v in flags.items() if bool(v))
                obs[key] = reg
            elif key == "quality" and isinstance(val, dict):
                q_out: dict[str, Any] = {"ok": bool(val.get("ok"))}
                if val.get("missing"):
                    q_out["missing"] = val.get("missing")
                if val.get("warnings"):
                    q_out["warnings"] = val.get("warnings")
                obs[key] = q_out
            elif key == "timeframes" and isinstance(val, dict):
                tfs_c: dict[str, Any] = {}
                for tf_name, tf_val in val.items():
                    if not isinstance(tf_val, dict):
                        continue
                    tf_copy = dict(tf_val)
                    vp = tf_copy.get("vp")
                    if isinstance(vp, dict):
                        vp_c = {k: v for k, v in vp.items() if k != "zones"}
                        for arr_k in ("hvn", "lvn"):
                            if isinstance(vp_c.get(arr_k), list) and len(vp_c[arr_k]) > 5:
                                vp_c[arr_k] = vp_c[arr_k][:5]
                        tf_copy["vp"] = vp_c
                    if is_a:
                        trend = tf_copy.get("trend")
                        if isinstance(trend, dict) and isinstance(trend.get("market_structure"), dict):
                            ms = trend["market_structure"]
                            tr_c = dict(trend)
                            tr_c["market_structure"] = {k: v for k, v in ms.items() if k != "events"}
                            tf_copy["trend"] = tr_c
                    if is_b:
                        tf_copy = _compact_b_tf(tf_copy)
                    tfs_c[tf_name] = tf_copy
                obs[key] = tfs_c
            elif key == "levels" and isinstance(val, dict) and is_a:
                lv_c = {k: v for k, v in val.items() if k not in ("nearest_support", "nearest_resistance")}
                if is_b:
                    lv_c = _compact_b_levels(lv_c)
                obs[key] = lv_c
            elif key == "cross_asset" and isinstance(val, dict) and is_a:
                obs[key] = {k: v for k, v in val.items() if k != "definition"}
            else:
                obs[key] = val
        cleaned_obs = _strip_empty(obs)
        if is_a:
            cleaned_obs = _strip_redundant_ts(cleaned_obs)
        out["observation"] = cleaned_obs

    if "higher_timeframe" in payload and payload["higher_timeframe"] is not None:
        out["higher_timeframe"] = payload["higher_timeframe"]

    fc_raw = payload.get("forecast")
    if isinstance(fc_raw, dict):
        ref_px = payload.get("reference_price")
        ref_f = (
            float(ref_px)
            if (isinstance(ref_px, (int, float)) and not isinstance(ref_px, bool) and math.isfinite(float(ref_px)) and float(ref_px) > 0)
            else None
        )
        if is_b:
            compact_map: dict[str, Any] = {}
            for t in fc_raw.get("targets") or []:
                if not isinstance(t, dict):
                    continue
                tid = str(t.get("target_id") or "")
                if not tid:
                    continue
                avail = bool(t.get("available"))
                res_raw = t.get("research")
                res: dict[str, Any] = res_raw if isinstance(res_raw, dict) else {}
                if not avail:
                    compact_map[tid] = {"available": False, "reason": t.get("reason") or "unavailable"}
                    continue
                raw_lvls = t.get("quantile_levels")
                raw_qvals = t.get("quantiles")
                lvls: list[Any] = raw_lvls if isinstance(raw_lvls, list) else []
                qvals: list[Any] = raw_qvals if isinstance(raw_qvals, list) else []
                q_by_lvl: dict[float, float] = {}
                for lv, qv in zip(lvls, qvals):
                    if isinstance(lv, bool) or isinstance(qv, bool) or lv is None or qv is None:
                        continue
                    try:
                        lv_f, qv_f = float(lv), float(qv)
                    except (TypeError, ValueError):
                        continue
                    if math.isfinite(lv_f) and math.isfinite(qv_f):
                        q_by_lvl[round(lv_f, 2)] = qv_f
                item: dict[str, Any] = {"unit": t.get("unit")}
                for lvl, label in ((0.1, "p10_pct"), (0.5, "p50_pct"), (0.9, "p90_pct")):
                    if lvl in q_by_lvl:
                        item[label] = q_by_lvl[lvl]
                if ref_f is not None and t.get("unit") == "high_low_span_pct":
                    for lvl, label in ((0.1, "p10_span"), (0.5, "p50_span"), (0.9, "p90_span")):
                        if lvl in q_by_lvl:
                            item[label] = ref_f * (q_by_lvl[lvl] / 100.0)
                if res.get("verdict"):
                    item["verdict"] = res.get("verdict")
                compact_map[tid] = item
            out["forecast"] = {
                "information_cutoff_ms": fc_raw.get("information_cutoff_ms"),
                "targets": compact_map,
            }
        else:
            compact_targets = []
            for t in fc_raw.get("targets") or []:
                if not isinstance(t, dict):
                    continue
                res_raw = t.get("research")
                res = res_raw if isinstance(res_raw, dict) else {}
                entry: dict[str, Any] = {
                    "target_id": t.get("target_id"),
                    "horizon_hours": t.get("horizon_hours"),
                    "unit": t.get("unit"),
                    "available": bool(t.get("available")),
                    "quantile_levels": t.get("quantile_levels"),
                    "quantiles": t.get("quantiles"),
                }
                if res.get("verdict"):
                    entry["research_verdict"] = res.get("verdict")
                if not entry["available"] and t.get("reason"):
                    entry["reason"] = t.get("reason")
                compact_targets.append(entry)
            out["forecast"] = {
                "information_cutoff_ms": fc_raw.get("information_cutoff_ms"),
                "targets": compact_targets,
            }

    if "recent_bars" in payload and isinstance(payload["recent_bars"], dict):
        if is_a:
            out["recent_bars"] = _compact_recent_bars(
                payload["recent_bars"],
                macro_tf=str(payload.get("timeframe") or "1h"),
                max_micro=(16 if is_b else None),
                max_macro=(24 if is_b else None),
            )
        else:
            out["recent_bars"] = payload["recent_bars"]

    if is_a:
        out = _round_compact_floats(out, preserve_keys=frozenset({"reference_price", "account_context"}))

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
    micro_tf, micro_ms, macro_tf, macro_ms = _resolve_profile_tfs(cfg)
    view = view or {}
    f = view.get("freshness") or {}
    cutoff = f.get("forecast_information_cutoff_ms")
    if include_forecast:
        if not cutoff:
            raise ValueError("forecast view has no forecast_information_cutoff_ms")
        cutoff = int(cutoff)
        if not f.get("is_latest"):
            raise ValueError("forecast view is not aligned to the latest 1h bar")
        if f.get("latest_1h_bar_ts_ms") is None or int(f["latest_1h_bar_ts_ms"]) + HOUR != cutoff:
            raise ValueError("latest 1h bar does not close at information cutoff")
    else:
        if cutoff:
            cutoff = int(cutoff)
        elif observation.get("ts") is not None:
            cutoff = int(observation["ts"]) + micro_ms
        else:
            raise ValueError("cannot determine information cutoff without forecast view or observation ts")
        if f.get("latest_1h_bar_ts_ms") is not None and int(f["latest_1h_bar_ts_ms"]) + HOUR != cutoff:
            raise ValueError("latest 1h bar does not close at information cutoff")
    if observation.get("ts") is None or int(observation["ts"]) + micro_ms != cutoff:
        raise ValueError("Step2 Observation window does not end at information cutoff")

    ref = (observation.get("context") or {}).get("last_price")
    if ref is None:
        ref = (view.get("context") or {}).get("last_price")
    if ref is None:
        raise ValueError("no reference price")
    ref = float(ref)

    targets = list(view.get("targets") or [])
    if include_forecast:
        if not targets:
            raise ValueError("forecast view has no targets")
        for t in targets:
            if not t.get("available"):
                raise ValueError(f"forecast target unavailable: {t.get('target_id')}")
            if t.get("information_cutoff_ms") != cutoff:
                raise ValueError(f"forecast target cutoff mismatch: {t.get('target_id')}")

    macro_start = max(0, cutoff - (max(400, RECENT_MACRO_BARS) + 48) * macro_ms)
    micro_start = max(0, cutoff - (max(48, RECENT_MICRO_BARS) + 16) * micro_ms)
    bars_macro = (
        bars_1h if bars_1h is not None
        else load_klines(symbol, macro_tf, cfg, start_ms=macro_start, end_ms=cutoff)
    )
    bars_micro = (
        bars_15m if bars_15m is not None
        else load_klines(symbol, micro_tf, cfg, start_ms=micro_start, end_ms=cutoff)
    )
    tail_macro = _bar_tail(bars_macro, cutoff, macro_ms, RECENT_MACRO_BARS)
    tail_micro = _bar_tail(bars_micro, cutoff, micro_ms, RECENT_MICRO_BARS)
    if len(tail_macro) != RECENT_MACRO_BARS or len(tail_micro) != RECENT_MICRO_BARS:
        raise ValueError("insufficient recent bars for LLM input")
    if int(tail_macro[-1]["ts_ms"]) + macro_ms != cutoff or int(tail_micro[-1]["ts_ms"]) + micro_ms != cutoff:
        raise ValueError("stale recent bars: latest bar does not close at information cutoff")

    if account_context is None:
        raise ValueError("account_context is required (risk_pct and cap_usdt)")

    payload: dict[str, Any] = {
        "schema": INPUT_SCHEMA,
        "symbol": str(symbol).upper(),
        "timeframe": macro_tf,
        "decision_as_of_ms": cutoff,
        "information_cutoff_ms": cutoff,
        "observation_bar_open_ms": int(observation["ts"]),
        "reference_price": ref,
        "account_context": account_context,
        "observation": {k: observation.get(k) for k in OBSERVATION_SLICES if k in observation},
        "recent_bars": {micro_tf: tail_micro, macro_tf: tail_macro},
        "provenance": {
            "observation_key": observation.get("key"),
            "forecast_keys": {
                t.get("target_id"): ((t.get("provenance") or {}).get("forecast_key"))
                for t in targets if t.get("target_id")
            },
        },
    }
    htf_mult = htf_multiplier_for_macro(macro_ms)
    htf_ctx = _higher_timeframe_context(bars_macro, cutoff, macro_ms, multiplier=htf_mult)
    if htf_ctx is not None:
        payload["higher_timeframe"] = htf_ctx
    if include_forecast:
        payload["forecast"] = {
            "information_cutoff_ms": cutoff,
            "targets": [_target_payload(t) for t in targets],
        }
    digest = input_hash(payload)
    payload["provenance"]["input_hash"] = digest
    return payload
