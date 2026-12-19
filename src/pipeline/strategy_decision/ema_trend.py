"""ema_trend — 简单 EMA 趋势策略（研究策略；0-LLM；只用 EMA + ATR；固定 SL/TP；market next-open）。

- 方向/触发：micro 的 fast×slow EMA 金叉/死叉（state=bull/bear；bars_ago <= cross_max_age）；
  macro trend alignment 同向（可选）；price 在 trend EMA 同侧（可选）。
- 入场：market（模拟器在下一根 micro bar open 成交；order_intent.entry 是 signal close 参考）。
- SL = signal close ∓ atr_stop×ATR；TP = signal close ± target_r×risk；固定；无 trailing/partial。
- 成本 gate：fee=2×taker_rate；sl_slippage_buffer（绝对价）；net RR >= min_rr_net；min_sl_atr。
- 不使用 VP/levels/read；read 仍由 builder 做（research 一律 read_mode=none）。
"""
from __future__ import annotations

import math
from typing import List, Optional

from .vp_regime import _checks_empty, _ev, _hold, _num

BULL = "bullish_stack"
BEAR = "bearish_stack"


def evaluate_ema_trend(observation: dict, cfg: dict, risk_cfg: dict, cost: dict, pending_timeout_min: int) -> dict:
    p = cfg.get("ema_adx_band") or cfg.get("ema_trend") or {}
    micro = (observation.get("timeframes") or {}).get("micro") or {}
    macro = (observation.get("timeframes") or {}).get("macro") or {}
    signal_tf = str(p.get("signal_timeframe") or "micro")
    if signal_tf not in ("micro", "macro"):
        return _hold("ema_trend", f"bad signal_timeframe {signal_tf}", ["bad_signal_timeframe"], [], _checks_empty())
    sig = micro if signal_tf == "micro" else macro
    tr = sig.get("trend") or {}
    mtr = macro.get("trend") or {}
    fast = str(int(p.get("fast", 8))); slow = str(int(p.get("slow", 21))); trend_n = str(int(p.get("trend", 55)))
    cross_key = f"{fast}x{slow}"
    price = _num((sig.get("price") or {}).get("close"))
    atr = _num((sig.get("volatility") or {}).get("atr", {}).get("value"))
    ema = tr.get("ema") or {}
    fast_v = _num((ema.get(fast) or {}).get("value"))
    slow_v = _num((ema.get(slow) or {}).get("value"))
    trend_v = _num((ema.get(trend_n) or {}).get("value"))
    cross = (tr.get("crosses") or {}).get(cross_key) or {}
    max_age = int(p.get("cross_max_age", 4))
    macro_align = str(mtr.get("alignment") or "")
    evidence = [_ev(f"timeframes.{signal_tf}.price.close", f"price={price}"),
                _ev(f"timeframes.{signal_tf}.volatility.atr.value", f"ATR={atr}"),
                _ev(f"timeframes.{signal_tf}.trend.ema.{fast}.value", f"EMA{fast}={fast_v}"),
                _ev(f"timeframes.{signal_tf}.trend.ema.{slow}.value", f"EMA{slow}={slow_v}"),
                _ev(f"timeframes.{signal_tf}.trend.crosses.{cross_key}", f"cross={cross}")]
    if price is None or atr is None or atr <= 0 or fast_v is None or slow_v is None or trend_v is None:
        return _hold("ema_trend", "missing EMA/price/ATR", ["missing_ema_inputs"], evidence, _checks_empty())
    state = str(cross.get("state") or "")
    age = cross.get("bars_ago")
    if state not in ("bull", "bear"):
        return _hold("ema_trend", f"no fresh {cross_key} EMA cross", ["no_cross"], evidence, _checks_empty())
    if age is None or int(age) > max_age:
        return _hold("ema_trend", f"EMA cross too old ({age} > {max_age})", ["no_cross"], evidence, _checks_empty())
    direction = "long" if state == "bull" else "short"
    allow_side = str(p.get("allow_side", "both"))
    if allow_side in ("long", "short") and direction != allow_side:
        return _hold("ema_trend", f"side {direction} filtered by allow_side={allow_side}", ["side_filter"], evidence, _checks_empty())
    if bool(p.get("require_macro_alignment", True)):
        want = BULL if direction == "long" else BEAR
        if macro_align != want:
            return _hold("ema_trend", f"macro alignment {macro_align!r} != {want}", ["macro_filter"], evidence, _checks_empty())
    if bool(p.get("require_trend_ema", True)):
        if (direction == "long" and price <= trend_v) or (direction == "short" and price >= trend_v):
            return _hold("ema_trend", f"price {price} wrong side of EMA{trend_n} {trend_v}", ["trend_ema_filter"], evidence, _checks_empty())
    # optional research risk filters (default off; XAUT only unless configured)
    _ex_vol = [str(x) for x in (p.get("exclude_vol_states") or [])]
    if _ex_vol:
        _vs = str(((micro.get("volatility") or {}).get("state") or ""))
        if _vs in _ex_vol:
            return _hold("ema_trend", f"vol_state {_vs} excluded", ["vol_filter"], evidence, _checks_empty())
    if bool(p.get("exclude_squeeze", False)):
        _sq = str((((micro.get("volatility") or {}).get("squeeze") or {}).get("state") or ""))
        if _sq == "squeeze":
            return _hold("ema_trend", "squeeze state excluded", ["squeeze_filter"], evidence, _checks_empty())
    # optional ADX filter (default 0 = off; simple EMA-only variant)
    min_adx = float(p.get("min_adx", 0) or 0)
    adx_v = _num((tr.get("adx") or {}).get("value"))
    if min_adx > 0 and (adx_v is None or adx_v < min_adx):
        return _hold("ema_trend", f"micro ADX {adx_v} < {min_adx}", ["micro_adx_low"], evidence, _checks_empty())
    max_adx = float(p.get("max_adx", 0) or 0)
    if max_adx > 0 and adx_v is not None and adx_v > max_adx:
        return _hold("ema_trend", f"micro ADX {adx_v} > {max_adx} (overextended)", ["micro_adx_high"], evidence, _checks_empty())
    atr_stop = float(p.get("atr_stop", 1.5))
    target_r = float(p.get("target_r", 2.0))
    risk = atr_stop * atr
    if risk <= 0:
        return _hold("ema_trend", "invalid risk", ["invalid_risk"], evidence, _checks_empty())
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
    evidence += [_ev(f"timeframes.macro.trend.alignment", f"macro alignment={macro_align}"),
                 _ev(f"timeframes.micro.trend.ema.{trend_n}.value", f"EMA{trend_n}={trend_v}")]
    if not (checks["rr"] and checks["rr_net"]):
        fails = [k for k in ("rr", "rr_net") if not checks[k]]
        return _hold("ema_trend", f"risk/cost gate failed: {','.join(fails)}", ["risk_gate"] + [f"{k}_failed" for k in fails], evidence, checks)
    order = {"order_type": "market", "entry": round(entry, 8), "stop_loss": round(sl, 8),
             "take_profit": round(tp, 8), "risk_pct": float(risk_cfg.get("risk_pct", 0.5)),
             "reward_risk": round(target_r, 4), "reward_risk_net": round(rr_net, 4),
             "pending_timeout_min": 0}
    return {"branch": "ema_trend",
            "decision": {"action": "enter", "side": direction, "order_intent": order,
                         "reason": f"ema_trend {direction}: {cross_key} {state} cross age {age}; entry~{entry:.4f}, SL {sl:.4f}, TP {tp:.4f}, net RR {rr_net:.2f}",
                         "reason_codes": ["ema_trend_setup"], "evidence": evidence,
                         "degraded": False, "degraded_reason": None},
            "risk": {"checks": checks, "notes": []}}
