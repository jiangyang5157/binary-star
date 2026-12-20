"""xaut_val_reclaim_long — XAUT long-only mean-reversion at macro VAL (production-shaped, stateless).

Macro VP VAL sweep: micro low <= macro VAL + 0.5x micro ATR, close back inside VA (>VAL, <VAH);
ATR percentile >=30; market next open; SL 5x ATR; TP 20R. Research/audit horizon 72h; live no position timeout.
"""
from __future__ import annotations
from .vp_regime import _checks_empty, _ev, _hold, _num


def evaluate_xaut_val_reclaim_long(observation: dict, cfg: dict, risk_cfg: dict, cost: dict, pending_timeout_min: int) -> dict:
    p = cfg.get("xaut_val_reclaim_long") or {}
    micro = (observation.get("timeframes") or {}).get("micro") or {}
    macro = (observation.get("timeframes") or {}).get("macro") or {}
    vp = macro.get("vp") or {}; pr = micro.get("price") or {}; vo = micro.get("volatility") or {}
    price = _num(pr.get("close")); low = _num(pr.get("low")); atr = _num((vo.get("atr") or {}).get("value")); atr_pct = _num((vo.get("atr") or {}).get("percentile"))
    val = _num(vp.get("val")); vah = _num(vp.get("vah"))
    evidence = [_ev("timeframes.micro.price.close", f"price={price}"), _ev("timeframes.micro.price.low", f"low={low}"),
                _ev("timeframes.micro.volatility.atr.value", f"ATR={atr}"), _ev("timeframes.micro.volatility.atr.percentile", f"ATR pct={atr_pct}"),
                _ev("timeframes.macro.vp.val", f"macro VAL={val}"), _ev("timeframes.macro.vp.vah", f"macro VAH={vah}")]
    if any(x is None for x in (price, low, atr, atr_pct, val, vah)) or atr <= 0:
        return _hold("xaut_val_reclaim_long", "missing inputs", ["missing_inputs"], evidence, _checks_empty())
    if atr_pct < float(p.get("min_atr_percentile", 30)):
        return _hold("xaut_val_reclaim_long", f"ATR percentile {atr_pct} < {p.get('min_atr_percentile', 30)}", ["atr_filter"], evidence, _checks_empty())
    touch = float(p.get("touch_atr", 0.5))
    if not (low <= val + touch * atr and price > val and price < vah):
        return _hold("xaut_val_reclaim_long", "no macro VAL sweep + close back inside VA", ["no_val_reclaim"], evidence, _checks_empty())
    atr_stop = float(p.get("atr_stop", 5.0)); target_r = float(p.get("target_r", 20.0)); risk_dist = atr_stop * atr
    if risk_dist <= 0: return _hold("xaut_val_reclaim_long", "invalid risk", ["invalid_risk"], evidence, _checks_empty())
    entry = price; sl = entry - risk_dist; tp = entry + target_r * risk_dist
    checks = _checks_empty(); checks["sl_atr"] = atr_stop >= float(risk_cfg.get("min_sl_atr", 0.5)) - 1e-12; checks["rr"] = target_r >= float(risk_cfg.get("min_rr", 1.2)) - 1e-12
    fees = 2.0 * float(cost.get("taker_fee_rate", 0.0)); slip = float(cost.get("sl_slippage_buffer", 0.0))
    rr_net = (target_r * risk_dist - fees * entry) / (risk_dist + slip) if risk_dist + slip > 0 else -1.0
    checks["rr_net"] = rr_net >= float(risk_cfg.get("min_rr_net", 1.2)); checks["cost"] = bool(checks["rr_net"]); checks["entry_distance"] = None
    if not (checks["rr"] and checks["rr_net"]):
        fails = [k for k in ("rr", "rr_net") if not checks[k]]
        return _hold("xaut_val_reclaim_long", f"risk/cost gate failed: {','.join(fails)}", ["risk_gate"] + [f"{k}_failed" for k in fails], evidence, checks)
    order = {"order_type": "market", "entry": round(entry, 8), "stop_loss": round(sl, 8), "take_profit": round(tp, 8), "risk_pct": float(risk_cfg.get("risk_pct", 0.5)), "reward_risk": round(target_r, 4), "reward_risk_net": round(rr_net, 4), "pending_timeout_min": 0}
    return {"branch": "xaut_val_reclaim_long", "decision": {"action": "enter", "side": "long", "order_intent": order,
            "reason": f"xaut_val_reclaim_long: low {low:.2f} <= macro VAL {val:.2f}+{touch}ATR; close {price:.2f} back in VA; SL {sl:.2f}; TP {tp:.2f}; net RR {rr_net:.2f}",
            "reason_codes": ["xaut_val_reclaim_long_setup"], "evidence": evidence, "degraded": False, "degraded_reason": None},
            "risk": {"checks": checks, "notes": []}}
