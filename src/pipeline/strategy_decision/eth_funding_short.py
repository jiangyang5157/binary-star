"""eth_funding_short — ETH USD-M futures funding-crowding short (research Gate PASS; Spot Margin execution).

Macro bearish_stack + funding_rate 90-event percentile >85 + micro ATR percentile>=60;
TP must be within exchange 20% PERCENT_PRICE_BY_SIDE feasibility:
(target_r * atr_stop * ATR / close) <= max_tp_pct.
Market short next open; SL=2.5x micro ATR; TP=8R; 72h audit; live no position timeout.
"""
from __future__ import annotations
from .vp_regime import _checks_empty, _ev, _hold, _num


def evaluate_eth_funding_short(observation: dict, cfg: dict, risk_cfg: dict, cost: dict, pending_timeout_min: int) -> dict:
    p = cfg.get("eth_funding_short") or {}
    micro = (observation.get("timeframes") or {}).get("micro") or {}
    macro = (observation.get("timeframes") or {}).get("macro") or {}
    fr = (observation.get("positioning") or {}).get("funding_rate") or {}
    align = str((macro.get("trend") or {}).get("alignment") or "")
    pr = micro.get("price") or {}; vo = micro.get("volatility") or {}
    close = _num(pr.get("close")); atr = _num((vo.get("atr") or {}).get("value")); atr_pct = _num((vo.get("atr") or {}).get("percentile"))
    f_pct = _num(fr.get("percentile_90e")); f_last = _num(fr.get("last"))
    evidence = [_ev("timeframes.macro.trend.alignment", f"macro alignment={align}"), _ev("positioning.funding_rate.percentile_90e", f"funding 90-event pct={f_pct}"),
                _ev("positioning.funding_rate.last", f"funding last={f_last}"), _ev("timeframes.micro.volatility.atr.percentile", f"ATR pct={atr_pct}"),
                _ev("timeframes.micro.price.close", f"close={close}"), _ev("timeframes.micro.volatility.atr.value", f"micro ATR={atr}")]
    if any(x is None for x in (close, atr, atr_pct, f_pct)) or atr <= 0:
        return _hold("eth_funding_short", "missing inputs", ["missing_inputs"], evidence, _checks_empty())
    if align != "bearish_stack":
        return _hold("eth_funding_short", "macro alignment not bearish_stack", ["macro_alignment_filter"], evidence, _checks_empty())
    thr = float(p.get("funding_pct_threshold", 85.0))
    if f_pct <= thr:
        return _hold("eth_funding_short", f"funding 90-event percentile {f_pct} <= {thr}", ["funding_filter"], evidence, _checks_empty())
    atr_min = float(p.get("min_atr_percentile", 60.0))
    if atr_pct < atr_min:
        return _hold("eth_funding_short", f"ATR percentile {atr_pct} < {atr_min}", ["atr_filter"], evidence, _checks_empty())
    atr_stop = float(p.get("atr_stop", 2.5)); target_r = float(p.get("target_r", 8.0)); max_tp_pct = float(p.get("max_tp_pct", 20.0))
    if atr_stop <= 0 or target_r <= 0: return _hold("eth_funding_short", "invalid risk", ["invalid_risk"], evidence, _checks_empty())
    if target_r * atr_stop * atr / close * 100.0 > max_tp_pct:
        return _hold("eth_funding_short", f"TP {target_r*atr_stop*atr/close*100:.2f}% exceeds max_tp_pct {max_tp_pct}", ["tp_price_band_filter"], evidence, _checks_empty())
    risk_dist = atr_stop * atr; entry = close; sl = entry + risk_dist; tp = entry - target_r * risk_dist
    checks = _checks_empty(); checks["rr"] = target_r >= float(risk_cfg.get("min_rr", 1.2)) - 1e-12
    fees = 2.0 * float(cost.get("taker_fee_rate", 0.0)); slip = float(cost.get("sl_slippage_buffer", 0.0))
    rr_net = (target_r * risk_dist - fees * entry) / (risk_dist + slip) if risk_dist + slip > 0 else -1.0
    checks["rr_net"] = rr_net >= float(risk_cfg.get("min_rr_net", 0.0001)); checks["cost"] = bool(checks["rr_net"]); checks["sl_atr"] = atr_stop >= float(risk_cfg.get("min_sl_atr", 0.5)) - 1e-12; checks["entry_distance"] = None
    if not (checks["rr"] and checks["rr_net"]):
        fails = [k for k in ("rr", "rr_net") if not checks[k]]
        return _hold("eth_funding_short", f"risk/cost gate failed: {','.join(fails)}", ["risk_gate"] + [f"{k}_failed" for k in fails], evidence, checks)
    order = {"order_type": "market", "entry": round(entry, 8), "stop_loss": round(sl, 8), "take_profit": round(tp, 8), "risk_pct": float(risk_cfg.get("risk_pct", 0.5)), "reward_risk": round(target_r, 4), "reward_risk_net": round(rr_net, 4), "pending_timeout_min": 0}
    return {"branch": "eth_funding_short", "decision": {"action": "enter", "side": "short", "order_intent": order,
            "reason": f"eth_funding_short: macro bearish_stack; funding pct90 {f_pct:.2f}>{thr}; ATR pct {atr_pct:.1f}>={atr_min}; TP {target_r*atr_stop*atr/close*100:.1f}%<={max_tp_pct}%; close {close:.2f}; SL {sl:.2f}; TP {tp:.2f}; net RR {rr_net:.2f}",
            "reason_codes": ["eth_funding_short_setup"], "evidence": evidence, "degraded": False, "degraded_reason": None},
            "risk": {"checks": checks, "notes": []}}
