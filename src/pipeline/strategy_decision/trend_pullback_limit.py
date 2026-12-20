"""trend_pullback_limit — BTC trend-following pullback at micro EMA21 with LIMIT entry.

Production-shaped, stateless evaluator for the Step5 BTC Trend Pullback Limit research asset.
Rules:
- macro EMA alignment bullish_stack (long) / bearish_stack (short) and macro_trending flag.
- long: price > EMA200 & EMA55; RSI14 <50; price > EMA21.
- short: mirror (price < EMA200 & EMA55; RSI14 >50; price < EMA21).
- LIMIT at micro EMA21; pending 120m; SL = 2.5 x micro ATR; TP = 6R; fixed; no trailing/partial.
Research only until production + paper/forward validation; no live binding is added by this module.
"""
from __future__ import annotations

from .vp_regime import _checks_empty, _ev, _hold, _num


def evaluate_trend_pullback_limit(observation: dict, cfg: dict, risk_cfg: dict, cost: dict,
                                  pending_timeout_min: int) -> dict:
    p = cfg.get("trend_pullback_limit") or {}
    micro = (observation.get("timeframes") or {}).get("micro") or {}
    macro = (observation.get("timeframes") or {}).get("macro") or {}
    mtr = macro.get("trend") or {}
    tr = micro.get("trend") or {}
    mo = micro.get("momentum") or {}
    ema = tr.get("ema") or {}
    flags = ((observation.get("regime") or {}).get("flags") or {})
    price = _num((micro.get("price") or {}).get("close"))
    atr = _num((micro.get("volatility") or {}).get("atr", {}).get("value"))
    rsi = _num((((mo.get("rsi") or {}).get("14") or {}).get("value")))
    ema21 = _num((ema.get("21") or {}).get("value"))
    ema55 = _num((ema.get("55") or {}).get("value"))
    ema200 = _num((ema.get("200") or {}).get("value"))
    align = str(mtr.get("alignment") or "")
    evidence = [
        _ev("timeframes.macro.trend.alignment", f"macro alignment={align}"),
        _ev("regime.flags.macro_trending", f"macro_trending={flags.get('macro_trending')}"),
        _ev("timeframes.micro.price.close", f"price={price}"),
        _ev("timeframes.micro.volatility.atr.value", f"ATR={atr}"),
        _ev("timeframes.micro.momentum.rsi.14.value", f"RSI14={rsi}"),
        _ev("timeframes.micro.trend.ema.21.value", f"EMA21={ema21}"),
        _ev("timeframes.micro.trend.ema.55.value", f"EMA55={ema55}"),
        _ev("timeframes.micro.trend.ema.200.value", f"EMA200={ema200}"),
    ]
    if any(x is None for x in (price, atr, rsi, ema21, ema55, ema200)) or atr <= 0:
        return _hold("trend_pullback_limit", "missing trend-pullback inputs", ["missing_inputs"], evidence, _checks_empty())
    if not bool(flags.get("macro_trending")):
        return _hold("trend_pullback_limit", "macro_trending flag is false", ["macro_not_trending"], evidence, _checks_empty())
    allow_side = str(p.get("allow_side", "both"))
    if align == "bullish_stack":
        direction = "long"
    elif align == "bearish_stack":
        direction = "short"
    else:
        return _hold("trend_pullback_limit", f"macro alignment {align!r} is not a stack", ["macro_filter"], evidence, _checks_empty())
    if allow_side in ("long", "short") and direction != allow_side:
        return _hold("trend_pullback_limit", f"side {direction} filtered by allow_side={allow_side}", ["side_filter"], evidence, _checks_empty())
    rsi_long_max = float(p.get("rsi_long_max", 50.0)); rsi_short_min = float(p.get("rsi_short_min", 50.0))
    if direction == "long":
        if not (price > ema200 and price > ema55):
            return _hold("trend_pullback_limit", "long price not above EMA200/EMA55", ["trend_ema_filter"], evidence, _checks_empty())
        if not (rsi < rsi_long_max):
            return _hold("trend_pullback_limit", f"long RSI14 {rsi} >= {rsi_long_max}", ["no_pullback"], evidence, _checks_empty())
        if not (price > ema21):
            return _hold("trend_pullback_limit", "long price not above EMA21", ["no_pullback"], evidence, _checks_empty())
    else:
        if not (price < ema200 and price < ema55):
            return _hold("trend_pullback_limit", "short price not below EMA200/EMA55", ["trend_ema_filter"], evidence, _checks_empty())
        if not (rsi > rsi_short_min):
            return _hold("trend_pullback_limit", f"short RSI14 {rsi} <= {rsi_short_min}", ["no_pullback"], evidence, _checks_empty())
        if not (price < ema21):
            return _hold("trend_pullback_limit", "short price not below EMA21", ["no_pullback"], evidence, _checks_empty())
    atr_stop = float(p.get("atr_stop", 2.5)); target_r = float(p.get("target_r", 6.0))
    risk_dist = atr_stop * atr
    if risk_dist <= 0:
        return _hold("trend_pullback_limit", "invalid risk", ["invalid_risk"], evidence, _checks_empty())
    entry = ema21  # LIMIT at micro EMA21
    sl = entry - risk_dist if direction == "long" else entry + risk_dist
    tp = entry + target_r * risk_dist if direction == "long" else entry - target_r * risk_dist
    checks = _checks_empty()
    checks["sl_atr"] = (atr_stop >= float(risk_cfg.get("min_sl_atr", 0.5)) - 1e-12)
    checks["rr"] = (target_r >= float(risk_cfg.get("min_rr", 1.2)) - 1e-12)
    fees = 2.0 * float(cost.get("taker_fee_rate", 0.0)); slip = float(cost.get("sl_slippage_buffer", 0.0))
    net_reward = target_r * risk_dist - fees * entry
    net_risk = risk_dist + slip
    rr_net = net_reward / net_risk if net_risk > 0 else -1.0
    checks["rr_net"] = (rr_net >= float(risk_cfg.get("min_rr_net", 1.2)))
    checks["cost"] = bool(checks["rr_net"])
    checks["entry_distance"] = None
    if not (checks["rr"] and checks["rr_net"]):
        fails = [k for k in ("rr", "rr_net") if not checks[k]]
        return _hold("trend_pullback_limit", f"risk/cost gate failed: {','.join(fails)}", ["risk_gate"] + [f"{k}_failed" for k in fails], evidence, checks)
    pto = int(p.get("pending_timeout_min", pending_timeout_min or 120) or 120)
    order = {"order_type": "limit", "entry": round(entry, 8), "limit_price": round(entry, 8),
             "stop_loss": round(sl, 8), "take_profit": round(tp, 8),
             "risk_pct": float(risk_cfg.get("risk_pct", 0.5)),
             "reward_risk": round(target_r, 4), "reward_risk_net": round(rr_net, 4),
             "pending_timeout_min": pto}
    return {"branch": "trend_pullback_limit",
            "decision": {"action": "enter", "side": direction, "order_intent": order,
                         "reason": f"trend_pullback_limit {direction}: macro {align}; RSI14 {rsi:.2f}; close {price:.2f}; limit EMA21 {entry:.2f}; SL {sl:.2f}; TP {tp:.2f}; net RR {rr_net:.2f}",
                         "reason_codes": ["trend_pullback_limit_setup"], "evidence": evidence,
                         "degraded": False, "degraded_reason": None},
            "risk": {"checks": checks, "notes": []}}
