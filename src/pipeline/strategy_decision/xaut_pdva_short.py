"""xaut_pdva_short — XAUT Step12 fresh prior-day VAH rejection short (no-trend mean reversion).

Weekday (bar-open UTC), micro ATR percentile >= 60, prior-day VAH sweep
(high >= VAH and close < VAH), stop 3.5 x micro ATR, TP 3R, market next open,
no position timeout. No EMA trend and no EMA200. Research Gate PASS candidate.
"""
from __future__ import annotations

from datetime import datetime, timezone

from .vp_regime import _checks_empty, _ev, _hold, _num


def evaluate_xaut_pdva_short(observation: dict, cfg: dict, risk_cfg: dict, cost: dict, pending_timeout_min: int) -> dict:
    p = cfg.get("xaut_pdva_short") or {}
    micro = (observation.get("timeframes") or {}).get("micro") or {}
    levels = observation.get("levels") or {}; pd_lv = levels.get("prior_day") or {}
    pr = micro.get("price") or {}; vo = micro.get("volatility") or {}
    close = _num(pr.get("close")); high = _num(pr.get("high")); m_atr = _num((vo.get("atr") or {}).get("value"))
    atr_pct = _num((vo.get("atr") or {}).get("percentile")); pd_vah = _num(pd_lv.get("vah"))
    ts = int(observation["ts"]); dt = datetime.fromtimestamp(ts / 1000, tz=timezone.utc)
    evidence = [_ev("context.weekday_open_utc", f"weekday={dt.weekday()} ({dt.strftime('%A')})"), _ev("timeframes.micro.price.high", f"high={high}"),
                _ev("timeframes.micro.price.close", f"close={close}"), _ev("levels.prior_day.vah", f"prior-day VAH={pd_vah}"),
                _ev("timeframes.micro.volatility.atr.value", f"micro ATR={m_atr}"), _ev("timeframes.micro.volatility.atr.percentile", f"ATR pct={atr_pct}")]
    if any(x is None for x in (close, high, m_atr, atr_pct, pd_vah)) or m_atr <= 0:
        return _hold("xaut_pdva_short", "missing inputs", ["missing_inputs"], evidence, _checks_empty())
    # weekday is based on bar-open UTC, matching research features hour/dow.
    if dt.weekday() >= 5:
        return _hold("xaut_pdva_short", "weekend filter (bar-open UTC Mon-Fri only)", ["weekend_filter"], evidence, _checks_empty())
    if atr_pct < float(p.get("min_atr_percentile", 60)):
        return _hold("xaut_pdva_short", f"ATR percentile {atr_pct} < {p.get('min_atr_percentile', 60)}", ["atr_filter"], evidence, _checks_empty())
    if not (high >= pd_vah and close < pd_vah):
        return _hold("xaut_pdva_short", "no prior-day VAH sweep + close back below", ["no_vah_rejection"], evidence, _checks_empty())
    stop_atr = float(p.get("stop_atr", 3.5)); target_r = float(p.get("target_r", 3.0))
    if stop_atr <= 0 or target_r <= 0:
        return _hold("xaut_pdva_short", "invalid risk params", ["invalid_risk"], evidence, _checks_empty())
    risk_dist = stop_atr * m_atr
    entry = close; sl = entry + risk_dist; tp = entry - target_r * risk_dist
    checks = _checks_empty()
    checks["rr"] = target_r >= float(risk_cfg.get("min_rr", 1.2)) - 1e-12
    checks["sl_atr"] = stop_atr >= float(risk_cfg.get("min_sl_atr", 0.5)) - 1e-12
    fees = 2.0 * float(cost.get("taker_fee_rate", 0.0)); slip = float(cost.get("sl_slippage_buffer", 0.0))
    rr_net = (target_r * risk_dist - fees * entry) / (risk_dist + slip) if risk_dist + slip > 0 else -1.0
    checks["rr_net"] = rr_net >= float(risk_cfg.get("min_rr_net", 1.2)); checks["cost"] = bool(checks["rr_net"])
    checks["entry_distance"] = None
    if not (checks["rr"] and checks["rr_net"] and checks["sl_atr"]):
        fails = [k for k in ("rr", "rr_net", "sl_atr") if not checks[k]]
        return _hold("xaut_pdva_short", f"risk/cost gate failed: {','.join(fails)}", ["risk_gate"] + [f"{k}_failed" for k in fails], evidence, checks)
    order = {"order_type": "market", "entry": round(entry, 8), "stop_loss": round(sl, 8), "take_profit": round(tp, 8),
             "risk_pct": float(risk_cfg.get("risk_pct", 0.5)), "reward_risk": round(target_r, 4), "reward_risk_net": round(rr_net, 4), "pending_timeout_min": 0}
    return {"branch": "xaut_pdva_short", "decision": {"action": "enter", "side": "short", "order_intent": order,
            "reason": f"xaut_pdva_short: weekday bar-open {dt.strftime('%A')}; high {high:.2f} >= prior-day VAH {pd_vah:.2f}; close {close:.2f} below VAH; ATR pct {atr_pct:.1f}; SL {sl:.2f}; TP {tp:.2f}; net RR {rr_net:.2f}",
            "reason_codes": ["xaut_pdva_short_setup"], "evidence": evidence, "degraded": False, "degraded_reason": None},
            "risk": {"checks": checks, "notes": []}}
