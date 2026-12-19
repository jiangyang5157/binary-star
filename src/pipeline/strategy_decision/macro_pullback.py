"""macro_pullback — macro trend + micro pullback (research strategy; 0-LLM; fixed SL/TP; market next-open).

Idea: in a confirmed 1h macro EMA stack, buy a micro pullback while the larger trend is intact.
- Long: macro alignment bullish_stack; micro close > EMA200 and > EMA55; RSI(14) < rsi_long_max;
  micro close <= EMA21 (pullback, not a breakout).
- Short: macro alignment bearish_stack; micro close < EMA200 and < EMA55; RSI(14) > rsi_short_min;
  micro close >= EMA21.
- Entry: market (next micro open; order_intent.entry is signal close reference).
- SL = entry_ref ∓ atr_stop×ATR; TP = entry_ref ± target_r×risk; fixed; no trailing/partial.
- Cost gate: fee=2×taker_rate; sl_slippage_buffer; net RR >= min_rr_net; min_sl_atr.
"""
from __future__ import annotations

from .vp_regime import _checks_empty, _ev, _hold, _num

BULL = "bullish_stack"
BEAR = "bearish_stack"


def evaluate_macro_pullback(observation: dict, cfg: dict, risk_cfg: dict, cost: dict,
                            pending_timeout_min: int) -> dict:
    p = cfg.get("macro_pullback") or {}
    micro = (observation.get("timeframes") or {}).get("micro") or {}
    macro = (observation.get("timeframes") or {}).get("macro") or {}
    mtr = macro.get("trend") or {}
    tr = micro.get("trend") or {}
    ema = tr.get("ema") or {}
    fast = int(p.get("fast_ema", 21)); slow = int(p.get("slow_ema", 55)); trend = int(p.get("trend_ema", 200))
    rsi_n = str(int(p.get("rsi_period", 14)))
    price = _num((micro.get("price") or {}).get("close"))
    atr = _num((micro.get("volatility") or {}).get("atr", {}).get("value"))
    rsi = _num(((micro.get("momentum") or {}).get("rsi") or {}).get(rsi_n, {}).get("value"))
    fast_v = _num((ema.get(str(fast)) or {}).get("value"))
    slow_v = _num((ema.get(str(slow)) or {}).get("value"))
    trend_v = _num((ema.get(str(trend)) or {}).get("value"))
    macro_align = str(mtr.get("alignment") or "")
    evidence = [
        _ev("timeframes.micro.price.close", f"price={price}"),
        _ev("timeframes.micro.volatility.atr.value", f"ATR={atr}"),
        _ev(f"timeframes.micro.trend.ema.{fast}.value", f"EMA{fast}={fast_v}"),
        _ev(f"timeframes.micro.trend.ema.{slow}.value", f"EMA{slow}={slow_v}"),
        _ev(f"timeframes.micro.trend.ema.{trend}.value", f"EMA{trend}={trend_v}"),
        _ev(f"timeframes.micro.momentum.rsi.{rsi_n}.value", f"RSI{rsi_n}={rsi}"),
        _ev("timeframes.macro.trend.alignment", f"macro alignment={macro_align}"),
    ]
    if any(x is None for x in (price, atr, rsi, fast_v, slow_v, trend_v)) or atr <= 0:
        return _hold("macro_pullback", "missing pullback inputs", ["missing_pullback_inputs"], evidence, _checks_empty())
    allow_side = str(p.get("allow_side", "both"))
    if macro_align == BULL:
        direction = "long"
    elif macro_align == BEAR:
        direction = "short"
    else:
        return _hold("macro_pullback", f"macro alignment {macro_align!r} is not a stack", ["macro_filter"], evidence, _checks_empty())
    if allow_side in ("long", "short") and direction != allow_side:
        return _hold("macro_pullback", f"side {direction} filtered by allow_side={allow_side}", ["side_filter"], evidence, _checks_empty())
    if direction == "long":
        if not (price > trend_v and price > slow_v):
            return _hold("macro_pullback", f"long price {price} not above EMA{trend}/EMA{slow}", ["trend_ema_filter"], evidence, _checks_empty())
        if not (rsi < float(p.get("rsi_long_max", 40))):
            return _hold("macro_pullback", f"long RSI {rsi} >= rsi_long_max", ["no_pullback"], evidence, _checks_empty())
        if not (price <= fast_v):
            return _hold("macro_pullback", f"long price {price} not pulled back to EMA{fast}", ["no_pullback"], evidence, _checks_empty())
    else:
        if not (price < trend_v and price < slow_v):
            return _hold("macro_pullback", f"short price {price} not below EMA{trend}/EMA{slow}", ["trend_ema_filter"], evidence, _checks_empty())
        if not (rsi > float(p.get("rsi_short_min", 60))):
            return _hold("macro_pullback", f"short RSI {rsi} <= rsi_short_min", ["no_pullback"], evidence, _checks_empty())
        if not (price >= fast_v):
            return _hold("macro_pullback", f"short price {price} not pulled back up to EMA{fast}", ["no_pullback"], evidence, _checks_empty())
    atr_stop = float(p.get("atr_stop", 3.0)); target_r = float(p.get("target_r", 4.0))
    risk = atr_stop * atr
    if risk <= 0:
        return _hold("macro_pullback", "invalid risk", ["invalid_risk"], evidence, _checks_empty())
    entry = price
    sl = entry - risk if direction == "long" else entry + risk
    tp = entry + target_r * risk if direction == "long" else entry - target_r * risk
    checks = _checks_empty()
    checks["sl_atr"] = (atr_stop >= float(risk_cfg.get("min_sl_atr", 0.5)) - 1e-12)
    checks["rr"] = (target_r >= float(risk_cfg.get("min_rr", 1.2)) - 1e-12)
    fees = 2.0 * float(cost.get("taker_fee_rate", 0.0))
    slip = float(cost.get("sl_slippage_buffer", 0.0))
    net_reward = target_r * risk - fees * entry
    net_risk = risk + slip
    rr_net = net_reward / net_risk if net_risk > 0 else -1.0
    checks["rr_net"] = (rr_net >= float(risk_cfg.get("min_rr_net", 1.2)))
    checks["cost"] = bool(checks["rr_net"])
    checks["entry_distance"] = None
    checks["read_gate"] = None
    if not (checks["rr"] and checks["rr_net"]):
        fails = [k for k in ("rr", "rr_net") if not checks[k]]
        return _hold("macro_pullback", f"risk/cost gate failed: {','.join(fails)}", ["risk_gate"] + [f"{k}_failed" for k in fails], evidence, checks)
    order = {"order_type": "market", "entry": round(entry, 8), "stop_loss": round(sl, 8),
             "take_profit": round(tp, 8), "risk_pct": float(risk_cfg.get("risk_pct", 0.5)),
             "reward_risk": round(target_r, 4), "reward_risk_net": round(rr_net, 4),
             "pending_timeout_min": 0}
    return {"branch": "macro_pullback",
            "decision": {"action": "enter", "side": direction, "order_intent": order,
                         "reason": f"macro_pullback {direction}: macro {macro_align}; RSI{rsi_n} {rsi:.2f}; close {entry:.4f} vs EMA{fast} {fast_v:.4f}; SL {sl:.4f}, TP {tp:.4f}, net RR {rr_net:.2f}",
                         "reason_codes": ["macro_pullback_setup"], "evidence": evidence,
                         "degraded": False, "degraded_reason": None},
            "risk": {"checks": checks, "notes": []}}
