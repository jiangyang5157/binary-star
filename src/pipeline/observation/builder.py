"""Step 2 Observation 组装器：raw window + derived → 结构化观测 JSON。"""
from __future__ import annotations

import math
import time
from typing import Any, Dict, List, Optional

from src.pipeline.observation import config as cfgmod
from src.pipeline.observation import cross as crossmod
from src.pipeline.observation import levels as lvmod
from src.pipeline.observation import liquidation_estimates as liqestmod
from src.pipeline.observation import positioning as posmod
from src.pipeline.observation import regime as regmod
from src.pipeline.observation import timeframe as tfmod
from src.pipeline.observation import vp as vpmod

HOUR = 3_600_000


def _clean(obj):
    """递归清理 NaN/Inf/numpy 类型 → JSON-safe（None/float/int/bool/str/list/dict）。"""
    if isinstance(obj, dict):
        return {str(k): _clean(v) for k, v in obj.items() if not str(k).startswith("_")}
    if isinstance(obj, (list, tuple)):
        return [_clean(v) for v in obj]
    if hasattr(obj, "item") and not isinstance(obj, (str, bytes)):
        try:
            obj = obj.item()
        except Exception:  # noqa: BLE001
            pass
    if isinstance(obj, float):
        return obj if math.isfinite(obj) else None
    if isinstance(obj, (int, bool, str)) or obj is None:
        return obj
    return str(obj)


def _ret_24h(candles, ts: int) -> Optional[float]:
    bars = list(candles or [])
    if len(bars) < 2:
        return None
    last = bars[-1]
    last_c = float(last["close"] if isinstance(last, dict) else last.close)
    ref_t = int(ts) - 24 * HOUR
    ref = None
    for b in bars:
        t = int(b["open_time"] if isinstance(b, dict) else b.open_time)
        if t <= ref_t:
            ref = b
        else:
            break
    if ref is None:
        return None
    rc = float(ref["close"] if isinstance(ref, dict) else ref.close)
    return (last_c / rc - 1.0) * 100.0 if rc else None


def _session(ts: int, micro_ms: int = 900_000) -> dict:
    close_ms = int(ts) + max(1, int(micro_ms))
    t = time.gmtime(close_ms / 1000)
    h = t.tm_hour
    session = ("asia" if h < 7 else ("europe" if h < 13 else ("us" if h < 21 else "late")))
    return {"hour_utc": h, "weekday": time.strftime("%A", t), "weekday_utc": t.tm_wday,
            "session": session, "is_weekend": t.tm_wday >= 5,
            "as_of": time.strftime("%Y-%m-%dT%H:%M:%SZ", t)}


def build_observation(symbol: str, ts: int, window: dict, derived: Dict[str, List[Any]],
                      cfg: Optional[dict] = None, sys_cfg: Optional[dict] = None,
                      version_info: Optional[dict] = None, key: Optional[str] = None,
                      peer_windows: Optional[Dict[str, Optional[dict]]] = None) -> dict:
    """组装一个 ts 的 Observation。

    - window: ``window_at`` 的输出（micro/macro 原始 bars + meta；不重复存 raw）；
    - derived: {kind: rows}（core 3 + taker/top LS 等；缺失 → available=false/null）；
    - cfg: observation 配置（默认加载）；sys_cfg: 系统/时间周期配置（取 intervals）。
    """
    from src.pipeline.data import load_system_config
    from src.utils.datetime_utils import get_interval_seconds

    cfg = cfg or cfgmod.load_observation_config()
    sys_cfg = sys_cfg or load_system_config()
    tf = (sys_cfg.get("data") or {}).get("timeframes") or {}
    micro_iv = str((tf.get("micro") or {}).get("interval", "15m"))
    macro_iv = str((tf.get("macro") or {}).get("interval", "1h"))
    micro_min = get_interval_seconds(micro_iv) / 60.0
    macro_min = get_interval_seconds(macro_iv) / 60.0
    micro_cfg = cfgmod.resolve_timeframe_config(cfg, "micro")
    macro_cfg = cfgmod.resolve_timeframe_config(cfg, "macro")
    micro = tfmod.build_timeframe(window.get("micro") or [], micro_iv, micro_min, micro_cfg)
    macro = tfmod.build_timeframe(window.get("macro") or [], macro_iv, macro_min, macro_cfg)
    micro_meta = micro.pop("_meta", {}) if isinstance(micro, dict) else {}
    macro_meta = macro.pop("_meta", {}) if isinstance(macro, dict) else {}
    micro_atr = float(micro_meta.get("atr") or 0.0)
    price = None
    if isinstance(micro, dict) and micro.get("available"):
        price = (micro.get("price") or {}).get("close")
    if price is None:
        bars = window.get("micro") or []
        if bars:
            b = bars[-1]
            price = float(b["close"] if isinstance(b, dict) else b.close)

    ret24 = _ret_24h(window.get("micro") or [], ts)
    prior_day = vpmod.prior_day_vp(window.get("micro") or [], ts, cfg, int(round(micro_min * 60_000))) if price else None
    price = float(price) if price is not None else 0.0
    positioning = posmod.build_positioning(derived, ts, cfg, price_change_24h_pct=ret24)
    liquidation_estimates = liqestmod.build_liquidation_estimates(
        window.get("micro") or [], derived, int(ts), price, micro_atr,
        cfg.get("liquidation_estimates") or {},
    )
    levels = lvmod.build_levels(micro if isinstance(micro, dict) else {}, macro if isinstance(macro, dict) else {},
                                prior_day, price, micro_atr, cfg)
    regime = regmod.build_regime(micro if isinstance(micro, dict) else {}, macro if isinstance(macro, dict) else {},
                                 positioning, levels, cfg, micro_cfg=micro_cfg, macro_cfg=macro_cfg)
    cross_asset = crossmod.build_cross(symbol, window, peer_windows or {}, cfg, sys_cfg, int(ts))
    # quality
    missing: List[str] = []
    warnings: List[str] = []
    for k in ("taker_long_short_ratio", "top_long_short_accounts"):
        if not (positioning.get(k) or {}).get("available"):
            missing.append(k)
    if not (positioning.get("liquidations") or {}).get("available"):
        missing.append("liquidations")
        warnings.append("liquidations unavailable: Binance has no public market-wide endpoint (treated as absent)")
    opt_missing = [m for m in missing if m != "liquidations"]
    if opt_missing:
        warnings.append(f"optional derived unavailable: {opt_missing}")
    for cp in (cross_asset.get("peers") or []):
        if not cp.get("available"):
            warnings.append(f"cross asset {cp.get('symbol')} unavailable: {cp.get('reason')}")
    if prior_day is None:
        warnings.append("prior_day_vp unavailable (window insufficient/partial prior UTC day)")
    if not liquidation_estimates.get("available"):
        warnings.append(f"liquidation_estimates unavailable: {liquidation_estimates.get('reason')}")
    for name, tf_ in (("micro", micro), ("macro", macro)):
        if not isinstance(tf_, dict) or not tf_.get("available"):
            warnings.append(f"{name} timeframe observation unavailable: {(tf_ or {}).get('reason') if isinstance(tf_, dict) else 'invalid'}")
    meta = window.get("meta") or {}
    quality = {
        "ok": bool(isinstance(micro, dict) and micro.get("available") and isinstance(macro, dict) and macro.get("available")),
        "warnings": warnings, "missing": sorted(set(missing)),
        "derived": {k: bool((positioning.get(k) or {}).get("available")) for k in
                    ("open_interest", "long_short_ratio", "taker_long_short_ratio", "top_long_short_accounts", "funding_rate", "liquidations")}
                   | {"liquidation_estimates": bool(liquidation_estimates.get("available"))},
        "window": {"micro_bars": meta.get("micro_bars"), "macro_bars": meta.get("macro_bars"),
                   "start_ms": meta.get("start_ms"), "end_ms": meta.get("end_ms")},
        "notes": ["liquidations (actual events) intentionally absent (API limit); no key/architecture impact",
                  "liquidation_estimates is derived from klines + OI + taker flow, not actual liquidations",
                  "raw bars not duplicated; replay via window hashes + history"],
    }
    vi = dict(version_info or {})
    version = {
        "schema": "observation/v1", "schema_version": cfgmod.SCHEMA_VERSION,
        "obs_version": vi.get("obs_version") or cfgmod.observation_version(cfg),
        "config_hash": vi.get("config_hash") or cfgmod.observation_config_hash(cfg),
        "profile": vi.get("profile"), "profile_hash": vi.get("profile_hash"),
        "window_klines_hash": vi.get("klines_hash"), "window_derived_hash": vi.get("derived_hash"),
        "extra_derived_hash": vi.get("extra_hash"),
    }
    micro_ms = int(round(micro_min * 60_000))
    ctx = {"symbol": symbol, "ts": int(ts), **_session(int(ts), micro_ms),
           "micro_interval": micro_iv, "macro_interval": macro_iv,
           "micro_minutes": micro_min, "macro_minutes": macro_min,
           "last_price": round(price, 6) if price else None,
           "atr_micro": round(micro_atr, 6) if micro_atr else None,
           "atr_macro": round(float(macro_meta.get("atr") or 0.0), 6) if macro_meta.get("atr") else None}
    payload = {
        "schema": "observation/v1", "schema_version": cfgmod.SCHEMA_VERSION,
        "key": key, "stage": "observation", "symbol": symbol.upper(), "ts": int(ts),
        "context": ctx,
        "version": version,
        "window": {"micro_interval": micro_iv, "macro_interval": macro_iv,
                   "micro_bars": meta.get("micro_bars"), "macro_bars": meta.get("macro_bars"),
                   "start_ms": meta.get("start_ms"), "end_ms": meta.get("end_ms")},
        "timeframes": {"micro": micro, "macro": macro},
        "levels": levels,
        "positioning": positioning,
        "liquidation_estimates": liquidation_estimates,
        "cross_asset": cross_asset,
        "regime": regime,
        "quality": quality,
        "params": cfg,
    }
    return _clean(payload)
