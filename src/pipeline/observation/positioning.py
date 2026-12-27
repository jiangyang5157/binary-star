"""衍生/持仓观测：OI、LS（账户/主动/大户）、funding、清算（缺失）与 OI-price 状态。"""
from __future__ import annotations

import statistics
from typing import Any, Dict, List, Optional

HOUR = 3_600_000
LOOKBACK_H = 168


def _num(x, nd=6):
    if x is None:
        return None
    try:
        f = float(x)
    except (TypeError, ValueError):
        return None
    return round(f, nd)


def _rows(rows) -> List[tuple]:
    out = []
    for r in rows or []:
        try:
            ts_raw = r.get("ts") if isinstance(r, dict) else getattr(r, "ts", 0)
            ts = int(ts_raw or 0)
            keys = [k for k in ("open_interest", "long_short_ratio", "funding_rate") if (k in r if isinstance(r, dict) else hasattr(r, k))]
            if not ts or not keys:
                continue
            out.append((ts, float(r[keys[0]] if isinstance(r, dict) else getattr(r, keys[0]))))
        except Exception:  # noqa: BLE001
            continue
    out.sort()
    return out


def _at(series: List[tuple], ts: int) -> Optional[float]:
    val = None
    for t, v in series:
        if t <= ts:
            val = v
        else:
            break
    return val


def _at_ts(series: List[tuple], ts: int) -> Optional[int]:
    t_last = None
    for t, _ in series:
        if t <= ts:
            t_last = t
        else:
            break
    return t_last


def _change_pct(series: List[tuple], ts: int, hours: float) -> Optional[float]:
    cur = _at(series, ts); prev = _at(series, ts - int(hours * HOUR))
    if cur is None or prev is None or prev == 0:
        return None
    return (cur - prev) / abs(prev) * 100.0


def _pct_rank(series: List[tuple], ts: int, value, lookback_h: int = LOOKBACK_H) -> Optional[float]:
    vals = [v for t, v in series if ts - lookback_h * HOUR <= t <= ts]
    if not vals or value is None:
        return None
    return sum(1 for v in vals if v <= value) / len(vals) * 100.0


def _last_events(series: List[tuple], ts: int, n: int = 90) -> List[float]:
    vals = [v for t, v in series if t <= ts]
    return vals[-n:]


def _z(series: List[tuple], ts: int, value, lookback_h: int = LOOKBACK_H) -> Optional[float]:
    vals = [v for t, v in series if ts - lookback_h * HOUR <= t <= ts]
    if len(vals) < 3 or value is None:
        return None
    mu = statistics.mean(vals); sd = statistics.pstdev(vals)
    return (value - mu) / sd if sd > 0 else None


def _ratio_block(rows, ts: int, cfg: dict, crowding_z: float) -> dict:
    s = _rows(rows)
    if not s:
        return {"available": False}
    last_ts = _at_ts(s, ts); last = _at(s, ts)
    if last_ts is None or ts - last_ts > 24 * HOUR:
        return {"available": False, "reason": "stale_or_missing", "last_ts": last_ts}
    z = _z(s, ts, last)
    crowd = "neutral"
    if z is not None:
        crowd = "long_crowded" if z >= crowding_z else ("short_crowded" if z <= -crowding_z else "neutral")
    return {
        "available": True, "last_ts": last_ts, "last_age_hours": _num((ts - last_ts) / HOUR, 2),
        "value": _num(last, 4),
        "delta_pct": {"1h": _num(_change_pct(s, ts, 1), 3), "4h": _num(_change_pct(s, ts, 4), 3),
                      "24h": _num(_change_pct(s, ts, 24), 3)},
        "percentile_168h": _num(_pct_rank(s, ts, last), 1), "z_168h": _num(z, 3),
        "level": ("high" if (_pct_rank(s, ts, last) or 50) >= 90 else ("low" if (_pct_rank(s, ts, last) or 50) <= 10 else "normal")),
        "crowding": crowd,
    }


def build_positioning(derived: Optional[Dict[str, Any]], ts: int, cfg: dict,
                      price_change_24h_pct: Optional[float] = None) -> dict:
    """derived: {kind: rows}（rows 为 dict 或 dataclass 列表；只使用 ts 之前的数据）。"""
    derived = derived or {}
    th = cfg.get("thresholds") or {}
    ls_z = float(th.get("ls_crowding_z", 1.5))
    fh = float(th.get("funding_pct_high", 90)); fl = float(th.get("funding_pct_low", 10))
    # OI
    oi_rows = _rows(derived.get("open_interest"))
    oi_last = _at(oi_rows, ts); oi_ts = _at_ts(oi_rows, ts)
    oi: dict[str, Any] = {"available": bool(oi_rows and oi_ts is not None and ts - oi_ts <= 24 * HOUR)}
    if oi["available"]:
        oi.update({
            "last_ts": oi_ts, "value": _num(oi_last, 2),
            "delta_pct": {"1h": _num(_change_pct(oi_rows, ts, 1), 3), "4h": _num(_change_pct(oi_rows, ts, 4), 3),
                          "24h": _num(_change_pct(oi_rows, ts, 24), 3)},
            "percentile_168h": _num(_pct_rank(oi_rows, ts, oi_last), 1),
            "z_168h": _num(_z(oi_rows, ts, oi_last), 3),
            "change_24h_pct": _num(_change_pct(oi_rows, ts, 24), 3),
        })
    # LS account / taker / top
    ls = _ratio_block(derived.get("long_short_ratio"), ts, cfg, ls_z)
    taker = _ratio_block(derived.get("taker_long_short_ratio"), ts, cfg, ls_z)
    top = _ratio_block(derived.get("top_long_short_accounts"), ts, cfg, ls_z)
    # funding
    fr_rows = _rows(derived.get("funding_rate"))
    fr_last = _at(fr_rows, ts); fr_ts = _at_ts(fr_rows, ts)
    fr24 = [v for t, v in fr_rows if ts - 24 * HOUR <= t <= ts]
    funding: Dict[str, Any] = {"available": bool(fr_rows and fr_ts is not None and ts - fr_ts <= 24 * HOUR)}
    if funding["available"]:
        pct = _pct_rank(fr_rows, ts, fr_last)
        ev = _last_events(fr_rows, ts, 90)
        pct90 = (sum(1 for v in ev if v <= fr_last) / len(ev) * 100.0) if len(ev) >= 90 and fr_last is not None else None
        z90 = None
        if len(ev) >= 90 and fr_last is not None:
            mu90 = statistics.mean(ev); sd90 = statistics.pstdev(ev)
            z90 = (fr_last - mu90) / sd90 if sd90 > 0 else None
        state = "neutral"
        if pct is not None and pct >= fh:
            state = "high"
        elif pct is not None and pct <= fl:
            state = "low"
        elif fr_last is not None:
            state = "positive" if fr_last > 0 else ("negative" if fr_last < 0 else "neutral")
        funding.update({
            "last_ts": fr_ts, "last": _num(fr_last, 8),
            "mean_24h": _num(statistics.mean(fr24), 8) if fr24 else None,
            "sum_24h": _num(sum(fr24), 8) if fr24 else None,
            "percentile_168h": _num(pct, 1), "z_168h": _num(_z(fr_rows, ts, fr_last), 3),
            "percentile_90e": _num(pct90, 6), "z_90e": _num(z90, 6),
            "state": state,
        })
    # OI × price 24h
    oi_chg = oi.get("change_24h_pct"); pc = price_change_24h_pct
    oi_price = "unavailable"
    if oi_chg is not None and pc is not None:
        if pc > 0 and oi_chg > 0:
            oi_price = "long_buildup"
        elif pc > 0 and oi_chg < 0:
            oi_price = "short_covering"
        elif pc < 0 and oi_chg > 0:
            oi_price = "short_buildup"
        elif pc < 0 and oi_chg < 0:
            oi_price = "long_unwind"
        else:
            oi_price = "neutral"
    return {
        "open_interest": oi,
        "long_short_ratio": ls,
        "taker_long_short_ratio": taker,
        "top_long_short_accounts": top,
        "funding_rate": funding,
        "liquidations": {"available": False, "reason": "Binance has no public market-wide liquidation endpoint"},
        "oi_price_regime": oi_price,
        "price_change_24h_pct": _num(pc, 3),
        "crowding_z_threshold": ls_z,
    }
