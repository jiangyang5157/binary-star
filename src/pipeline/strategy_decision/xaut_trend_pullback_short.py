"""xaut_trend_pullback_short — XAUT short-only trend pullback at micro EMA21 with LIMIT entry.

Step6 research asset production-shaped evaluator. Macro bearish_stack; micro ATR percentile >=50;
micro close < EMA55 and < EMA21; SELL LIMIT at EMA21; SL 5x micro ATR; TP 20R; pending 120m.
Research/audit horizon 72h; live has no position timeout; no live binding by this module alone.
"""
from __future__ import annotations
from .vp_regime import _checks_empty, _ev, _hold, _num


def evaluate_xaut_trend_pullback_short(observation: dict, cfg: dict, risk_cfg: dict, cost: dict, pending_timeout_min: int) -> dict:
    p = cfg.get("xaut_trend_pullback_short") or {}
    micro = (observation.get("timeframes") or {}).get("micro") or {}
    macro = (observation.get("timeframes") or {}).get("macro") or {}
    mtr = macro.get("trend") or {}; tr = micro.get("trend") or {}; ema = tr.get("ema") or {}
    pr = micro.get("price") or {}; vo = micro.get("volatility") or {}
    price = _num(pr.get("close")); atr = _num((vo.get("atr") or {}).get("value")); atr_pct = _num((vo.get("atr") or {}).get("percentile"))
    e21 = _num((ema.get("21") or {}).get("value")); e55 = _num((ema.get("55") or {}).get("value")); align = str(mtr.get("alignment") or "")
    evidence = [_ev("timeframes.macro.trend.alignment", f"macro alignment={align}"), _ev("timeframes.micro.price.close", f"price={price}"),
                _ev("timeframes.micro.volatility.atr.value", f"ATR={atr}"), _ev("timeframes.micro.volatility.atr.percentile", f"ATR pct={atr_pct}"),
                _ev("timeframes.micro.trend.ema.21.value", f"EMA21={e21}"), _ev("timeframes.micro.trend.ema.55.value", f"EMA55={e55}")]
    if any(x is None for x in (price, atr, atr_pct, e21, e55)) or atr <= 0:
        return _hold("xaut_trend_pullback_short", "missing inputs", ["missing_inputs"], evidence, _checks_empty())
    if align != "bearish_stack":
        return _hold("xaut_trend_pullback_short", f"macro alignment {align!r} != bearish_stack", ["macro_filter"], evidence, _checks_empty())
    if atr_pct < float(p.get("min_atr_percentile", 50)):
        return _hold("xaut_trend_pullback_short", f"ATR percentile {atr_pct} < {p.get('min_atr_percentile', 50)}", ["atr_filter"], evidence, _checks_empty())
    if price >= e21:
        return _hold("xaut_trend_pullback_short", "price not below EMA21 (no pullback)", ["no_pullback"], evidence, _checks_empty())
    if bool(p.get("require_below_ema55", True)) and not (price < e55):
        return _hold("xaut_trend_pullback_short", "price not below EMA55", ["trend_ema_filter"], evidence, _checks_empty())
    atr_stop = float(p.get("atr_stop", 5.0)); target_r = float(p.get("target_r", 20.0)); risk_dist = atr_stop * atr
    if risk_dist <= 0: return _hold("xaut_trend_pullback_short", "invalid risk", ["invalid_risk"], evidence, _checks_empty())
    entry = e21; sl = entry + risk_dist; tp = entry - target_r * risk_dist
    checks = _checks_empty(); checks["sl_atr"] = atr_stop >= float(risk_cfg.get("min_sl_atr", 0.5)) - 1e-12; checks["rr"] = target_r >= float(risk_cfg.get("min_rr", 1.2)) - 1e-12
    fees = 2.0 * float(cost.get("taker_fee_rate", 0.0)); slip = float(cost.get("sl_slippage_buffer", 0.0))
    rr_net = (target_r * risk_dist - fees * entry) / (risk_dist + slip) if risk_dist + slip > 0 else -1.0
    checks["rr_net"] = rr_net >= float(risk_cfg.get("min_rr_net", 1.2)); checks["cost"] = bool(checks["rr_net"]); checks["entry_distance"] = None
    if not (checks["rr"] and checks["rr_net"]):
        fails = [k for k in ("rr", "rr_net") if not checks[k]]
        return _hold("xaut_trend_pullback_short", f"risk/cost gate failed: {','.join(fails)}", ["risk_gate"] + [f"{k}_failed" for k in fails], evidence, checks)
    pto = int(p.get("pending_timeout_min", pending_timeout_min or 120) or 120)
    order = {"order_type": "limit", "entry": round(entry, 8), "limit_price": round(entry, 8), "stop_loss": round(sl, 8), "take_profit": round(tp, 8), "risk_pct": float(risk_cfg.get("risk_pct", 0.5)), "reward_risk": round(target_r, 4), "reward_risk_net": round(rr_net, 4), "pending_timeout_min": pto}
    return {"branch": "xaut_trend_pullback_short", "decision": {"action": "enter", "side": "short", "order_intent": order,
            "reason": f"xaut_trend_pullback_short: macro bearish_stack; ATR pct {atr_pct:.1f}; close {price:.2f} < EMA21 {e21:.2f}; limit EMA21; SL {sl:.2f}; TP {tp:.2f}; net RR {rr_net:.2f}",
            "reason_codes": ["xaut_trend_pullback_short_setup"], "evidence": evidence, "degraded": False, "degraded_reason": None},
            "risk": {"checks": checks, "notes": []}}
