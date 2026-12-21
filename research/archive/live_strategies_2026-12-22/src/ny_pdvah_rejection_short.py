"""ny_pdvah_rejection_short — XAUT Step7 research production evaluator (short-only).

Fixed 12:00–16:59 UTC session; micro ATR percentile>=40; prior-day VAH sweep within
0.5 micro ATR and close back below VAH. Market next open; SL=2x 1h ATR; TP=3R.
Research only until separately approved; 72h audit horizon; live no position timeout.
"""
from __future__ import annotations
from datetime import datetime, timezone
from .vp_regime import _checks_empty, _ev, _hold, _num


def evaluate_ny_pdvah_rejection_short(observation: dict, cfg: dict, risk_cfg: dict, cost: dict, pending_timeout_min: int) -> dict:
    p = cfg.get("ny_pdvah_rejection_short") or {}
    micro = (observation.get("timeframes") or {}).get("micro") or {}
    macro = (observation.get("timeframes") or {}).get("macro") or {}
    levels = observation.get("levels") or {}; pd_lv = levels.get("prior_day") or {}
    pr = micro.get("price") or {}; vo = micro.get("volatility") or {}; h_vo = macro.get("volatility") or {}
    close = _num(pr.get("close")); high = _num(pr.get("high")); m_atr = _num((vo.get("atr") or {}).get("value"))
    atr_pct = _num((vo.get("atr") or {}).get("percentile")); h_atr = _num((h_vo.get("atr") or {}).get("value")); pd_vah = _num(pd_lv.get("vah"))
    open_hr = datetime.fromtimestamp(int(observation["ts"]) / 1000, tz=timezone.utc).hour
    evidence = [_ev("context.hour_utc/open_time", f"open UTC hour={open_hr}"), _ev("timeframes.micro.price.high", f"high={high}"),
                _ev("timeframes.micro.price.close", f"close={close}"), _ev("levels.prior_day.vah", f"prior-day VAH={pd_vah}"),
                _ev("timeframes.micro.volatility.atr.value", f"micro ATR={m_atr}"), _ev("timeframes.micro.volatility.atr.percentile", f"ATR pct={atr_pct}"),
                _ev("timeframes.macro.volatility.atr.value", f"1h ATR={h_atr}")]
    if any(x is None for x in (close, high, m_atr, atr_pct, h_atr, pd_vah)) or h_atr <= 0 or m_atr <= 0:
        return _hold("ny_pdvah_rejection_short", "missing inputs", ["missing_inputs"], evidence, _checks_empty())
    hs = int(p.get("hour_start", 12)); he = int(p.get("hour_end", 17))
    if not (hs <= open_hr < he):
        return _hold("ny_pdvah_rejection_short", f"UTC open hour {open_hr} outside [{hs},{he})", ["session_filter"], evidence, _checks_empty())
    if atr_pct < float(p.get("min_atr_percentile", 40)):
        return _hold("ny_pdvah_rejection_short", f"ATR percentile {atr_pct} < {p.get('min_atr_percentile', 40)}", ["atr_filter"], evidence, _checks_empty())
    touch = float(p.get("touch_atr", 0.5))
    if not (high >= pd_vah - touch * m_atr and close < pd_vah):
        return _hold("ny_pdvah_rejection_short", "no prior-day VAH sweep + close back below", ["no_vah_rejection"], evidence, _checks_empty())
    risk_dist = float(p.get("stop_h_atr", 2.0)) * h_atr; target_r = float(p.get("target_r", 3.0))
    if risk_dist <= 0: return _hold("ny_pdvah_rejection_short", "invalid risk", ["invalid_risk"], evidence, _checks_empty())
    entry = close; sl = entry + risk_dist; tp = entry - target_r * risk_dist
    checks = _checks_empty(); checks["rr"] = target_r >= float(risk_cfg.get("min_rr", 1.2)) - 1e-12
    fees = 2.0 * float(cost.get("taker_fee_rate", 0.0)); slip = float(cost.get("sl_slippage_buffer", 0.0))
    rr_net = (target_r * risk_dist - fees * entry) / (risk_dist + slip) if risk_dist + slip > 0 else -1.0
    checks["rr_net"] = rr_net >= float(risk_cfg.get("min_rr_net", 1.2)); checks["cost"] = bool(checks["rr_net"]); checks["sl_atr"] = True; checks["entry_distance"] = None
    if not (checks["rr"] and checks["rr_net"]):
        fails = [k for k in ("rr", "rr_net") if not checks[k]]
        return _hold("ny_pdvah_rejection_short", f"risk/cost gate failed: {','.join(fails)}", ["risk_gate"] + [f"{k}_failed" for k in fails], evidence, checks)
    order = {"order_type": "market", "entry": round(entry, 8), "stop_loss": round(sl, 8), "take_profit": round(tp, 8), "risk_pct": float(risk_cfg.get("risk_pct", 0.5)), "reward_risk": round(target_r, 4), "reward_risk_net": round(rr_net, 4), "pending_timeout_min": 0}
    return {"branch": "ny_pdvah_rejection_short", "decision": {"action": "enter", "side": "short", "order_intent": order,
            "reason": f"ny_pdvah_short: UTC {open_hr}; high {high:.2f} >= prior-day VAH {pd_vah:.2f}-{touch}microATR; close {close:.2f} below VAH; SL {sl:.2f}; TP {tp:.2f}; net RR {rr_net:.2f}",
            "reason_codes": ["ny_pdvah_rejection_short_setup"], "evidence": evidence, "degraded": False, "degraded_reason": None},
            "risk": {"checks": checks, "notes": []}}
