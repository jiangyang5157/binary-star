"""capitulation_bounce_long — XAUT Step7 production evaluator (long-only).

Macro 1h ADX>=40 and -DI>+DI, micro RSI14<35, CLV>0.3 and ATR percentile>=30:
exhaustion rebound. Market next open; SL=2.5x 1h ATR; TP=1.5R. 72h audit horizon;
live no position timeout.
"""
from __future__ import annotations
from .vp_regime import _checks_empty, _ev, _hold, _num


def evaluate_capitulation_bounce_long(observation: dict, cfg: dict, risk_cfg: dict, cost: dict, pending_timeout_min: int) -> dict:
    p = cfg.get("capitulation_bounce_long") or {}
    micro = (observation.get("timeframes") or {}).get("micro") or {}
    macro = (observation.get("timeframes") or {}).get("macro") or {}
    pr = micro.get("price") or {}; mo = micro.get("momentum") or {}; vo = micro.get("volatility") or {}
    h_tr = macro.get("trend") or {}; h_adx_d = h_tr.get("adx") or {}; h_vo = macro.get("volatility") or {}
    close = _num(pr.get("close")); clv = _num(pr.get("clv")); rsi = _num(((mo.get("rsi") or {}).get("14") or {}).get("value"))
    atr_pct = _num((vo.get("atr") or {}).get("percentile")); h_atr = _num((h_vo.get("atr") or {}).get("value"))
    h_adx = _num(h_adx_d.get("value")); pdi = _num(h_adx_d.get("plus_di")); mdi = _num(h_adx_d.get("minus_di"))
    evidence = [_ev("timeframes.macro.trend.adx.value", f"1h ADX={h_adx}"), _ev("timeframes.macro.trend.adx.plus_di", f"+DI={pdi}"),
                _ev("timeframes.macro.trend.adx.minus_di", f"-DI={mdi}"), _ev("timeframes.micro.momentum.rsi.14.value", f"RSI14={rsi}"),
                _ev("timeframes.micro.price.clv", f"CLV={clv}"), _ev("timeframes.micro.volatility.atr.percentile", f"ATR pct={atr_pct}"),
                _ev("timeframes.macro.volatility.atr.value", f"1h ATR={h_atr}"), _ev("timeframes.micro.price.close", f"close={close}")]
    if any(x is None for x in (close, clv, rsi, atr_pct, h_atr, h_adx, pdi, mdi)) or h_atr <= 0:
        return _hold("capitulation_bounce_long", "missing inputs", ["missing_inputs"], evidence, _checks_empty())
    if h_adx < float(p.get("min_adx", 40.0)):
        return _hold("capitulation_bounce_long", f"1h ADX {h_adx} < {p.get('min_adx', 40.0)}", ["adx_filter"], evidence, _checks_empty())
    if (pdi - mdi) >= 0:
        return _hold("capitulation_bounce_long", "not bearish DI dominance", ["di_filter"], evidence, _checks_empty())
    if rsi >= float(p.get("max_rsi", 35.0)):
        return _hold("capitulation_bounce_long", f"RSI14 {rsi} >= {p.get('max_rsi', 35.0)}", ["rsi_filter"], evidence, _checks_empty())
    if clv <= float(p.get("min_clv", 0.3)):
        return _hold("capitulation_bounce_long", f"CLV {clv} <= {p.get('min_clv', 0.3)}", ["clv_filter"], evidence, _checks_empty())
    if atr_pct < float(p.get("min_atr_percentile", 30)):
        return _hold("capitulation_bounce_long", f"ATR percentile {atr_pct} < {p.get('min_atr_percentile', 30)}", ["atr_filter"], evidence, _checks_empty())
    risk_dist = float(p.get("stop_h_atr", 2.5)) * h_atr; target_r = float(p.get("target_r", 1.5))
    if risk_dist <= 0: return _hold("capitulation_bounce_long", "invalid risk", ["invalid_risk"], evidence, _checks_empty())
    entry = close; sl = entry - risk_dist; tp = entry + target_r * risk_dist
    checks = _checks_empty(); checks["rr"] = target_r >= float(risk_cfg.get("min_rr", 1.2)) - 1e-12
    fees = 2.0 * float(cost.get("taker_fee_rate", 0.0)); slip = float(cost.get("sl_slippage_buffer", 0.0))
    rr_net = (target_r * risk_dist - fees * entry) / (risk_dist + slip) if risk_dist + slip > 0 else -1.0
    checks["rr_net"] = rr_net >= float(risk_cfg.get("min_rr_net", 1.2)); checks["cost"] = bool(checks["rr_net"]); checks["sl_atr"] = True; checks["entry_distance"] = None
    if not (checks["rr"] and checks["rr_net"]):
        fails = [k for k in ("rr", "rr_net") if not checks[k]]
        return _hold("capitulation_bounce_long", f"risk/cost gate failed: {','.join(fails)}", ["risk_gate"] + [f"{k}_failed" for k in fails], evidence, checks)
    order = {"order_type": "market", "entry": round(entry, 8), "stop_loss": round(sl, 8), "take_profit": round(tp, 8), "risk_pct": float(risk_cfg.get("risk_pct", 0.5)), "reward_risk": round(target_r, 4), "reward_risk_net": round(rr_net, 4), "pending_timeout_min": 0}
    return {"branch": "capitulation_bounce_long", "decision": {"action": "enter", "side": "long", "order_intent": order,
            "reason": f"cap_bounce_long: 1h ADX {h_adx:.1f}; DI {pdi:.1f}/{mdi:.1f}; RSI14 {rsi:.1f}; CLV {clv:.2f}; SL {sl:.2f}; TP {tp:.2f}; net RR {rr_net:.2f}",
            "reason_codes": ["capitulation_bounce_long_setup"], "evidence": evidence, "degraded": False, "degraded_reason": None},
            "risk": {"checks": checks, "notes": []}}
