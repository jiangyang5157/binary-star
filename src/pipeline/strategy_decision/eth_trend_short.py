"""eth_trend_short — ETH spot-margin trend-following SHORT (Step8 research candidate).

Macro bearish_stack + micro RSI14>65 + micro ATR percentile>=60 → short market next open;
SL=5x micro ATR; TP=4R; research/audit 72h; live no position timeout.
Only the Gate PASS variant (rsi_min=65) is released; see research/step8_eth/README.md.
"""
from __future__ import annotations
from .vp_regime import _checks_empty, _ev, _hold, _num


def evaluate_eth_trend_short(observation: dict, cfg: dict, risk_cfg: dict, cost: dict, pending_timeout_min: int) -> dict:
    p = cfg.get("eth_trend_short") or {}
    micro = (observation.get("timeframes") or {}).get("micro") or {}
    macro = (observation.get("timeframes") or {}).get("macro") or {}
    h_tr = macro.get("trend") or {}; pr = micro.get("price") or {}; mo = micro.get("momentum") or {}; vo = micro.get("volatility") or {}
    align = str(h_tr.get("alignment") or "")
    close = _num(pr.get("close")); atr = _num((vo.get("atr") or {}).get("value")); atr_pct = _num((vo.get("atr") or {}).get("percentile"))
    rsi = _num(((mo.get("rsi") or {}).get("14") or {}).get("value"))
    evidence = [_ev("timeframes.macro.trend.alignment", f"macro alignment={align}"), _ev("timeframes.micro.momentum.rsi.14.value", f"RSI14={rsi}"),
                _ev("timeframes.micro.volatility.atr.percentile", f"ATR pct={atr_pct}"), _ev("timeframes.micro.price.close", f"close={close}"),
                _ev("timeframes.micro.volatility.atr.value", f"micro ATR={atr}")]
    if any(x is None for x in (close, atr, atr_pct, rsi)) or atr <= 0:
        return _hold("eth_trend_short", "missing inputs", ["missing_inputs"], evidence, _checks_empty())
    if align != "bearish_stack":
        return _hold("eth_trend_short", "macro alignment not bearish_stack", ["macro_alignment_filter"], evidence, _checks_empty())
    rsi_min = float(p.get("rsi_min", 65.0))
    if rsi <= rsi_min:
        return _hold("eth_trend_short", f"RSI14 {rsi} <= {rsi_min}", ["rsi_filter"], evidence, _checks_empty())
    atr_min = float(p.get("min_atr_percentile", 60.0))
    if atr_pct < atr_min:
        return _hold("eth_trend_short", f"ATR percentile {atr_pct} < {atr_min}", ["atr_filter"], evidence, _checks_empty())
    risk_dist = float(p.get("atr_stop", 5.0)) * atr; target_r = float(p.get("target_r", 4.0))
    if risk_dist <= 0: return _hold("eth_trend_short", "invalid risk", ["invalid_risk"], evidence, _checks_empty())
    entry = close; sl = entry + risk_dist; tp = entry - target_r * risk_dist
    checks = _checks_empty(); checks["rr"] = target_r >= float(risk_cfg.get("min_rr", 1.2)) - 1e-12
    fees = 2.0 * float(cost.get("taker_fee_rate", 0.0)); slip = float(cost.get("sl_slippage_buffer", 0.0))
    rr_net = (target_r * risk_dist - fees * entry) / (risk_dist + slip) if risk_dist + slip > 0 else -1.0
    checks["rr_net"] = rr_net >= float(risk_cfg.get("min_rr_net", 0.0001)); checks["cost"] = bool(checks["rr_net"]); checks["sl_atr"] = float(p.get("atr_stop", 5.0)) >= float(risk_cfg.get("min_sl_atr", 0.5)) - 1e-12; checks["entry_distance"] = None
    if not (checks["rr"] and checks["rr_net"]):
        fails = [k for k in ("rr", "rr_net") if not checks[k]]
        return _hold("eth_trend_short", f"risk/cost gate failed: {','.join(fails)}", ["risk_gate"] + [f"{k}_failed" for k in fails], evidence, checks)
    order = {"order_type": "market", "entry": round(entry, 8), "stop_loss": round(sl, 8), "take_profit": round(tp, 8), "risk_pct": float(risk_cfg.get("risk_pct", 0.5)), "reward_risk": round(target_r, 4), "reward_risk_net": round(rr_net, 4), "pending_timeout_min": 0}
    return {"branch": "eth_trend_short", "decision": {"action": "enter", "side": "short", "order_intent": order,
            "reason": f"eth_trend_short: macro bearish_stack; RSI14 {rsi:.2f}>{rsi_min}; ATR pct {atr_pct:.1f}>={atr_min}; close {close:.2f}; SL {sl:.2f}; TP {tp:.2f}; net RR {rr_net:.2f}",
            "reason_codes": ["eth_trend_short_setup"], "evidence": evidence, "degraded": False, "degraded_reason": None},
            "risk": {"checks": checks, "notes": []}}
