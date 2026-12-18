"""vp_regime v0 — 单一策略，trend / range 两个互斥 branch。

- branch：macro regime flags（先 range → 再 trending；同时 true 或都不满足 → hold）。
- trend：macro 趋势过滤 + pullback 到 nearest support/resistance + micro BOS/CHoCH 或 reversal pattern；
  limit entry=band center；SL=entry∓buffer*ATR；TP=对侧最近 level band；fee/slippage 后的 net RR。
- range：macro range + price 在 macro VP 内且靠 VAL/VAH 边缘 + micro rejection pattern；
  limit entry=边界；TP=macro POC；SL=边界外；cost/RR。
- 只从 Observation 取数（不读 raw/read）；read 只由 builder 做 filter，本模块不碰 read。
"""
from __future__ import annotations

import math
from typing import List, Optional

BULL_REVERSAL = ("bullish_engulfing", "hammer", "morning_star", "bullish_harami", "tweezer")
BEAR_REVERSAL = ("bearish_engulfing", "shooting_star", "evening_star", "bearish_harami", "tweezer")


def _num(x) -> Optional[float]:
    try:
        v = float(x)
        return v if math.isfinite(v) else None
    except Exception:  # noqa: BLE001
        return None


def _ev(path: str, note: str) -> dict:
    return {"observation_path": path, "note": note}


def _hold(branch: str, reason: str, codes: List[str], evidence: Optional[List[dict]] = None,
          risk: Optional[dict] = None) -> dict:
    return {"branch": branch,
            "decision": {"action": "hold", "side": "none", "order_intent": None,
                         "reason": reason, "reason_codes": codes, "evidence": evidence or [],
                         "degraded": False, "degraded_reason": None},
            "risk": {"checks": risk or {}, "notes": []}}


def _checks_empty() -> dict:
    return {"rr": None, "rr_net": None, "sl_atr": None, "entry_distance": None, "cost": None, "read_gate": None}


def _structure_trigger(micro: dict, side: str, max_age: int, *, allow_bos: bool = True,
                       allow_choch: bool = True) -> Optional[str]:
    """micro BOS/CHoCH 最近 side=side 且 age<=max_age → 返回 evidence path；否则 None。

    allow_bos/allow_choch 是研究可调开关（默认都 True；用于「只认 CHoCH / 不认 BOS」变体）。
    """
    allowed = set()
    if allow_bos:
        allowed.add("bos")
    if allow_choch:
        allowed.add("choch")
    if not allowed:
        return None
    ms = (micro.get("trend") or {}).get("market_structure") or {}
    for i, e in enumerate(ms.get("events") or []):
        if e.get("type") in allowed and e.get("side") == side:
            age = e.get("age_bars", e.get("bars_ago"))
            if age is not None and int(age) <= max_age:
                return f"timeframes.micro.trend.market_structure.events[{i}]"
    for key in ("last_bos", "last_choch"):
        e = ms.get(key) or {}
        if e.get("type") in allowed and e.get("side") == side:
            age = e.get("age_bars", e.get("bars_ago"))
            if age is not None and int(age) <= max_age:
                return f"timeframes.micro.trend.market_structure.{key}"
    return None


def _pattern_trigger(micro: dict, names: tuple, max_age: int) -> Optional[str]:
    want = "bull" if names is BULL_REVERSAL else "bear"
    for i, p in enumerate(micro.get("patterns") or []):
        if p.get("name") not in names:
            continue
        if p.get("name") != "tweezer" and p.get("side") != want:
            continue
        age = p.get("bars_ago")
        if age is not None and int(age) <= max_age:
            return f"timeframes.micro.patterns[{i}]"
    return None


def _finalize_order(direction: str, entry: float, sl: float, tp: float, *, branch: str,
                    atr: float, price: float, cfg: dict, risk_cfg: dict, cost: dict,
                    pending_timeout_min: int, evidence: List[dict]) -> dict:
    """校验 SL/RR/cost gate；通过返回 enter decision，否则 hold。"""
    checks = _checks_empty()
    bcfg = (cfg.get("branches") or {}).get(branch) or {}
    max_dist = float(bcfg.get("max_entry_distance_atr", 1.0))
    min_dist = float(bcfg.get("min_entry_distance_atr", 0.0))
    min_sl_atr = float(risk_cfg.get("min_sl_atr", 0.5))
    min_rr = float(risk_cfg.get("min_rr", 1.2))
    min_rr_net = float(risk_cfg.get("min_rr_net", 1.2))
    if atr <= 0 or price <= 0:
        return _hold(branch, "invalid atr/price", ["invalid_atr"], evidence, checks)
    risk = abs(entry - sl)
    if risk <= 0:
        return _hold(branch, "invalid risk", ["invalid_risk"], evidence, checks)
    checks["sl_atr"] = (risk / atr >= min_sl_atr)
    dist_atr = abs(entry - price) / atr
    checks["entry_distance"] = (min_dist <= dist_atr <= max_dist)
    reward = abs(tp - entry)
    rr = reward / risk
    checks["rr"] = (rr >= min_rr)
    fee_rt = 2.0 * float(cost.get("taker_fee_rate", 0.0))
    slip = float(cost.get("sl_slippage_buffer", 0.0))
    net_reward = reward - fee_rt * entry
    net_risk = risk + slip
    rr_net = net_reward / net_risk if net_risk > 0 else -1.0
    checks["rr_net"] = (rr_net >= min_rr_net)
    checks["cost"] = bool(checks["rr_net"])
    checks["read_gate"] = None
    evidence = evidence + [
        _ev("timeframes.micro.volatility.atr.value", f"micro ATR={atr:.4f}"),
        _ev("levels", "entry/SL/TP from Observation levels/VP (local rule)"),
    ]
    if not (checks["sl_atr"] and checks["entry_distance"] and checks["rr"] and checks["rr_net"]):
        fails = [k for k in ("sl_atr", "entry_distance", "rr", "rr_net") if not checks[k]]
        return _hold(branch, f"risk/cost gate failed: {','.join(fails)}",
                     ["risk_gate"] + [f"{k}_failed" for k in fails], evidence, checks)
    order = {"order_type": "limit", "entry": round(entry, 8), "stop_loss": round(sl, 8),
             "take_profit": round(tp, 8), "risk_pct": float(risk_cfg.get("risk_pct", 0.5)),
             "reward_risk": round(rr, 4), "reward_risk_net": round(rr_net, 4),
             "pending_timeout_min": int(pending_timeout_min), "max_entry_distance_atr": max_dist}
    return {"branch": branch,
            "decision": {"action": "enter", "side": direction, "order_intent": order,
                         "reason": f"{branch} setup: level {entry:.4f}, SL {sl:.4f}, TP {tp:.4f}, net RR {rr_net:.2f}",
                         "reason_codes": [f"{branch}_setup"], "evidence": evidence,
                         "degraded": False, "degraded_reason": None},
            "risk": {"checks": checks, "notes": []}}


def _trend(observation: dict, cfg: dict, risk_cfg: dict, cost: dict, pending: int) -> dict:
    micro = observation.get("timeframes", {}).get("micro") or {}
    macro = observation.get("timeframes", {}).get("macro") or {}
    tr = macro.get("trend") or {}
    flags = (observation.get("regime") or {}).get("flags") or {}
    bcfg = (cfg.get("branches") or {}).get("trend") or {}
    evidence: List[dict] = []
    align = tr.get("alignment")
    if align == "bullish_stack" or flags.get("macro_trend_up"):
        direction, want = "long", "bull"
    elif align == "bearish_stack" or flags.get("macro_trend_down"):
        direction, want = "short", "bear"
    else:
        return _hold("trend", "no macro trend", ["no_macro_trend"], evidence)
    adx = _num((tr.get("adx") or {}).get("value"))
    if adx is None or adx < float(bcfg.get("min_macro_adx", 15)):
        return _hold("trend", f"macro ADX {adx} < {bcfg.get('min_macro_adx', 15)}", ["macro_adx_low"],
                     [_ev("timeframes.macro.trend.adx.value", f"macro ADX={adx}")], _checks_empty())
    price = _num((micro.get("price") or {}).get("close"))
    atr = _num((micro.get("volatility") or {}).get("atr", {}).get("value"))
    if price is None or atr is None or atr <= 0:
        return _hold("trend", "missing price/ATR", ["missing_price_atr"], evidence, _checks_empty())
    levels = observation.get("levels") or {}
    ev = [_ev("timeframes.macro.trend.alignment", f"macro alignment={align}"),
          _ev("timeframes.macro.trend.adx.value", f"macro ADX={adx}"),
          _ev("timeframes.micro.price.close", f"price={price}")]
    if direction == "long":
        band = levels.get("nearest_support") or {}
        center = _num(band.get("center")); low = _num(band.get("low"))
        if not center or not low or price <= low or price <= center:
            return _hold("trend", "no valid nearest support", ["no_level"], ev, _checks_empty())
        targets = [b for b in (levels.get("resistance") or []) if _num(b.get("center")) and _num(b.get("center")) > center]
        if not targets:
            return _hold("trend", "no target resistance", ["no_target"], ev, _checks_empty())
        target = min(targets, key=lambda b: float(b["center"]))
        tp = float(target["center"]); entry = float(center); sl = entry - float(bcfg.get("structural_buffer_atr", 1.0)) * atr
        ev2 = ev + [_ev("levels.nearest_support.center", f"nearest support center={center}"),
                    _ev("levels.resistance", f"target resistance center={tp}")]
    else:
        band = levels.get("nearest_resistance") or {}
        center = _num(band.get("center")); high = _num(band.get("high"))
        if not center or not high or price >= high or price >= center:
            return _hold("trend", "no valid nearest resistance", ["no_level"], ev, _checks_empty())
        targets = [b for b in (levels.get("support") or []) if _num(b.get("center")) and _num(b.get("center")) < center]
        if not targets:
            return _hold("trend", "no target support", ["no_target"], ev, _checks_empty())
        target = max(targets, key=lambda b: float(b["center"]))
        tp = float(target["center"]); entry = float(center); sl = entry + float(bcfg.get("structural_buffer_atr", 1.0)) * atr
        ev2 = ev + [_ev("levels.nearest_resistance.center", f"nearest resistance center={center}"),
                    _ev("levels.support", f"target support center={tp}")]
    # trigger: structure BOS/CHoCH or reversal pattern (research switches; defaults all on)
    allow_bos = bool(bcfg.get("allow_bos_trigger", True))
    allow_choch = bool(bcfg.get("allow_choch_trigger", True))
    allow_patterns = bool(bcfg.get("allow_patterns", True))
    trg_path = _structure_trigger(micro, want, int(bcfg.get("trigger_max_age", 4)),
                                  allow_bos=allow_bos, allow_choch=allow_choch)
    if trg_path:
        ev2.append(_ev(trg_path, f"micro {want} BOS/CHoCH within {bcfg.get('trigger_max_age', 4)} bars"))
    elif allow_patterns:
        trg_path = _pattern_trigger(micro, BULL_REVERSAL if want == "bull" else BEAR_REVERSAL, int(bcfg.get("pattern_max_age", 2)))
        if trg_path:
            ev2.append(_ev(trg_path, f"micro {want} reversal pattern"))
    if not trg_path:
        return _hold("trend", "no micro trigger", ["no_trigger"], ev2, _checks_empty())
    return _finalize_order(direction, entry, sl, tp, branch="trend", atr=atr, price=price,
                           cfg=cfg, risk_cfg=risk_cfg, cost=cost, pending_timeout_min=pending, evidence=ev2)


def _range(observation: dict, cfg: dict, risk_cfg: dict, cost: dict, pending: int) -> dict:
    micro = observation.get("timeframes", {}).get("micro") or {}
    macro = observation.get("timeframes", {}).get("macro") or {}
    bcfg = (cfg.get("branches") or {}).get("range") or {}
    mvp = macro.get("vp") or {}
    price = _num((micro.get("price") or {}).get("close"))
    atr = _num((micro.get("volatility") or {}).get("atr", {}).get("value"))
    val = _num(mvp.get("val")); vah = _num(mvp.get("vah")); poc = _num(mvp.get("poc"))
    ev: List[dict] = []
    if price is None or atr is None or atr <= 0 or not val or not vah or not poc or vah <= val:
        return _hold("range", "missing VP/price/ATR", ["missing_vp"], ev, _checks_empty())
    if str(mvp.get("price_location") or "") != "in_va" or not (val < price < vah):
        return _hold("range", "price not inside macro value area", ["outside_va"],
                     [_ev("timeframes.macro.vp.price_location", str(mvp.get("price_location")))], _checks_empty())
    if (vah - val) < float(bcfg.get("min_va_atr", 2.0)) * atr:
        return _hold("range", "value area too narrow", ["va_too_narrow"], [_ev("timeframes.macro.vp", "VA width too narrow")], _checks_empty())
    edge = float(bcfg.get("edge_zone_atr", 0.5)) * atr
    near_low = (price - val) <= edge
    near_high = (vah - price) <= edge
    if near_low == near_high:
        return _hold("range", "not at a single VP edge", ["not_at_edge"], [_ev("timeframes.macro.vp", "price not near VAL/VAH")], _checks_empty())
    direction, want, entry, sl, tp = ("long", "bull", val, val, poc) if near_low else ("short", "bear", vah, vah, poc)
    if direction == "long" and not (tp > entry):
        tp = vah
    if direction == "short" and not (tp < entry):
        tp = val
    buffer = float(bcfg.get("structural_buffer_atr", 0.75)) * atr
    sl = entry - buffer if direction == "long" else entry + buffer
    ev += [_ev("timeframes.macro.vp.val", f"VAL={val}"), _ev("timeframes.macro.vp.vah", f"VAH={vah}"),
           _ev("timeframes.macro.vp.poc", f"POC={poc}"), _ev("timeframes.micro.price.close", f"price={price}")]
    pat = _pattern_trigger(micro, BULL_REVERSAL if want == "bull" else BEAR_REVERSAL, int(bcfg.get("pattern_max_age", 2)))
    if pat:
        ev.append(_ev(pat, f"micro {want} rejection pattern"))
    else:
        # 旧 vp_range 的“触边 + 收盘不反向”拒绝确认；仅用 Observation 的最近 micro price bar（不读 raw）
        pb = micro.get("price") or {}
        b_low, b_high = _num(pb.get("low")), _num(pb.get("high"))
        b_open, b_close = _num(pb.get("open")), _num(pb.get("close"))
        rej = (b_low is not None and b_open is not None and b_close is not None and b_low <= val + edge and b_close >= b_open) if direction == "long" else \
              (b_high is not None and b_open is not None and b_close is not None and b_high >= vah - edge and b_close <= b_open)
        if not rej:
            return _hold("range", "no micro rejection pattern/touch-reject", ["no_trigger"], ev, _checks_empty())
        ev.append(_ev("timeframes.micro.price", f"micro {want} touch-reject at VP edge (close vs open, low/high)"))
    return _finalize_order(direction, entry, sl, tp, branch="range", atr=atr, price=price,
                           cfg=cfg, risk_cfg=risk_cfg, cost=cost, pending_timeout_min=pending, evidence=ev)


def evaluate_vp_regime(observation: dict, cfg: dict, risk_cfg: dict, cost: dict, pending_timeout_min: int) -> dict:
    """返回 {branch, decision, risk}；branch 选择先于任何订单，互斥；read 由 builder 处理。"""
    flags = (observation.get("regime") or {}).get("flags") or {}
    rng = bool(flags.get("macro_trend_range"))
    trn = bool(flags.get("macro_trending"))
    if rng and trn:
        return _hold("none", "ambiguous macro regime flags", ["regime_ambiguous"],
                     [_ev("regime.flags", "macro_trend_range and macro_trending both true")], _checks_empty())
    if rng:
        if not bool(((cfg.get("branches") or {}).get("range") or {}).get("enabled", True)):
            return _hold("range", "range branch disabled", ["branch_disabled"], [], _checks_empty())
        return _range(observation, cfg, risk_cfg, cost, pending_timeout_min)
    if trn:
        if not bool(((cfg.get("branches") or {}).get("trend") or {}).get("enabled", True)):
            return _hold("trend", "trend branch disabled", ["branch_disabled"], [], _checks_empty())
        return _trend(observation, cfg, risk_cfg, cost, pending_timeout_min)
    return _hold("none", "no macro regime", ["no_regime"],
                 [_ev("regime.flags", "neither macro_trend_range nor macro_trending")], _checks_empty())
