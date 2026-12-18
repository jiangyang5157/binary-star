"""squeeze_breakout — 波动收缩后的 Donchian 突破（研究策略；0-LLM；无 VP/levels/read；固定 SL/TP；market next-open）。

- 触发：micro `volatility.donchian.broke_upper` → long；`broke_lower` → short；
  且 `bollinger.bandwidth_percentile <= max_bandwidth_percentile`（或 squeeze.state == "squeeze"，可选）。
- 可选：macro trend alignment 同向过滤；无 ADX/EMA 要求（保持简单；变体再测）。
- SL = signal close ∓ atr_stop×ATR；TP = signal close ± target_r×risk；固定；market next-open。
- 成本 gate 与 ema_trend 相同（fee 2×taker、sl buffer、net RR >= min_rr_net、min_sl_atr）。
"""
from __future__ import annotations

from typing import Optional

from .vp_regime import _checks_empty, _ev, _hold, _num

BULL = "bullish_stack"; BEAR = "bearish_stack"


def evaluate_squeeze_breakout(observation: dict, cfg: dict, risk_cfg: dict, cost: dict, pending_timeout_min: int) -> dict:
    p = cfg.get("squeeze_breakout") or {}
    micro = (observation.get("timeframes") or {}).get("micro") or {}
    macro = (observation.get("timeframes") or {}).get("macro") or {}
    price = _num((micro.get("price") or {}).get("close"))
    atr = _num((micro.get("volatility") or {}).get("atr", {}).get("value"))
    vol = micro.get("volatility") or {}
    don = vol.get("donchian") or {}
    bb = vol.get("bollinger") or {}
    sq = vol.get("squeeze") or {}
    macro_align = str(((macro.get("trend") or {}).get("alignment")) or "")
    ev = [_ev("timeframes.micro.price.close", f"price={price}"),
          _ev("timeframes.micro.volatility.atr.value", f"ATR={atr}"),
          _ev("timeframes.micro.volatility.donchian", f"donchian={ {k: don.get(k) for k in ('upper','lower','broke_upper','broke_lower','position','width_atr')} }"),
          _ev("timeframes.micro.volatility.squeeze", f"squeeze={sq}"),
          _ev("timeframes.micro.volatility.bollinger.bandwidth_percentile", f"bandwidth_percentile={bb.get('bandwidth_percentile')}")]
    if price is None or atr is None or atr <= 0:
        return _hold("squeeze_breakout", "missing price/ATR", ["missing_price_atr"], ev, _checks_empty())
    up = bool(don.get("broke_upper")); dn = bool(don.get("broke_lower"))
    if up == dn:
        return _hold("squeeze_breakout", "no Donchian breakout", ["no_breakout"], ev, _checks_empty())
    direction = "long" if up else "short"
    bp = _num(bb.get("bandwidth_percentile"))
    sq_state = str(sq.get("state") or "")
    max_bp = float(p.get("max_bandwidth_percentile", 20))
    allow_sq = bool(p.get("allow_squeeze_state", True))
    squeeze_ok = (bp is not None and bp <= max_bp) or (allow_sq and sq_state == "squeeze")
    if not squeeze_ok:
        return _hold("squeeze_breakout", f"not in squeeze (bw_pct={bp}, state={sq_state}, max_bp={max_bp})", ["not_squeeze"], ev, _checks_empty())
    if bool(p.get("require_macro_alignment", False)):
        want = BULL if direction == "long" else BEAR
        if macro_align != want:
            return _hold("squeeze_breakout", f"macro alignment {macro_align!r} != {want}", ["macro_filter"], ev, _checks_empty())
    atr_stop = float(p.get("atr_stop", 1.5)); target_r = float(p.get("target_r", 2.0))
    risk = atr_stop * atr
    entry = price
    sl = entry - risk if direction == "long" else entry + risk
    tp = entry + target_r * risk if direction == "long" else entry - target_r * risk
    checks = _checks_empty()
    checks["sl_atr"] = (atr_stop >= float(risk_cfg.get("min_sl_atr", 0.5)) - 1e-12)
    checks["rr"] = (target_r >= float(risk_cfg.get("min_rr", 1.2)) - 1e-12)
    fees = 2.0 * float(cost.get("taker_fee_rate", 0.0)); slip = float(cost.get("sl_slippage_buffer", 0.0))
    net_reward = target_r * risk - fees * entry; net_risk = risk + slip
    rr_net = net_reward / net_risk if net_risk > 0 else -1.0
    checks["rr_net"] = (rr_net >= float(risk_cfg.get("min_rr_net", 1.2)))
    checks["cost"] = bool(checks["rr_net"]); checks["entry_distance"] = None; checks["read_gate"] = None
    ev += [_ev("timeframes.macro.trend.alignment", f"macro alignment={macro_align}")]
    if not (checks["rr"] and checks["rr_net"]):
        fails = [k for k in ("rr", "rr_net") if not checks[k]]
        return _hold("squeeze_breakout", f"risk/cost gate failed: {','.join(fails)}", ["risk_gate"] + [f"{k}_failed" for k in fails], ev, checks)
    order = {"order_type": "market", "entry": round(entry, 8), "stop_loss": round(sl, 8),
             "take_profit": round(tp, 8), "risk_pct": float(risk_cfg.get("risk_pct", 0.5)),
             "reward_risk": round(target_r, 4), "reward_risk_net": round(rr_net, 4), "pending_timeout_min": 0}
    return {"branch": "squeeze_breakout",
            "decision": {"action": "enter", "side": direction, "order_intent": order,
                         "reason": f"squeeze_breakout {direction}: donchian broke_{'upper' if up else 'lower'}, bw_pct={bp}, sq={sq_state}; entry~{entry:.4f}, SL {sl:.4f}, TP {tp:.4f}, net RR {rr_net:.2f}",
                         "reason_codes": ["squeeze_breakout_setup"], "evidence": ev,
                         "degraded": False, "degraded_reason": None},
            "risk": {"checks": checks, "notes": []}}
