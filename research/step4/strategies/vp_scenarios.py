"""Stateful VP research scenario adapters (research only; not production live strategy IDs).

These functions exist to keep the VP V1/V2 experiments reproducible through
`scripts/research_audit.py`. They consume observation artifacts directly and return a
chronological decision stream; no new data/observation version is required.

Scenario 1: prior-day VAH/VAL edge rejection (market next-open; structural SL; fixed TP).
Scenario 2: prior-day VAH/VAL breakout + volume + acceptance + retest/confirmation.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

import numpy as np


def _p(dec_cfg: dict) -> dict:
    return dec_cfg.get("params") if isinstance(dec_cfg.get("params"), dict) else dec_cfg


def _extract(observations: List[dict]) -> dict:
    n = len(observations)
    a = {k: [] for k in ("ts", "open", "high", "low", "close", "atr", "vah", "val", "poc", "hvn", "lvn",
                         "vol_ratio", "macro_align", "macro_slope", "ema21_slope", "cvd", "pat0")}
    for d in observations:
        m = d["timeframes"]["micro"]; ma = d["timeframes"]["macro"]
        pday = d.get("levels", {}).get("prior_day") or {}
        vp = m.get("vp") or {}
        vv = ((m.get("volume") or {}).get("volume") or {})
        pats = [x.get("name") for x in (m.get("patterns") or []) if x.get("bars_ago") == 0]
        a["ts"].append(int(d["ts"])); a["open"].append(float(m["price"]["open"])); a["high"].append(float(m["price"]["high"]))
        a["low"].append(float(m["price"]["low"])); a["close"].append(float(m["price"]["close"]))
        a["atr"].append(float(m["volatility"]["atr"]["value"]))
        a["vah"].append(float(pday["vah"])); a["val"].append(float(pday["val"])); a["poc"].append(float(pday["poc"]))
        a["hvn"].append([(float(x.get("price")), float(x.get("strength") or 0)) for x in (vp.get("hvn") or []) if x.get("price") is not None])
        a["lvn"].append([(float(x.get("price")), float(x.get("vacuum_score") or 0)) for x in (vp.get("lvn") or []) if x.get("price") is not None])
        a["vol_ratio"].append(float(vv.get("ratio_vs_ma") or 0.0))
        a["macro_align"].append(str((ma.get("trend") or {}).get("alignment") or ""))
        a["macro_slope"].append(float((ma.get("trend") or {}).get("ema", {}).get("55", {}).get("slope_atr") or 0.0))
        a["ema21_slope"].append(float((m.get("trend") or {}).get("ema", {}).get("21", {}).get("slope_atr") or 0.0))
        a["cvd"].append(str(((m.get("volume") or {}).get("cvd") or {}).get("state") or ""))
        a["pat0"].append(pats)
    a["n"] = n
    return a


def _pat(a: dict, names, i: int) -> bool:
    return any(x in names for x in a["pat0"][i])


def _rr_valid(side: str, close: float, sl: float, tp: float, atr: float, cost: dict, rrmin: float) -> bool:
    risk = (close - sl) if side == "long" else (sl - close)
    reward = (tp - close) if side == "long" else (close - tp)
    if risk <= 0 or reward <= 0 or risk < 0.25 * atr:
        return False
    fee = 2.0 * float(cost.get("taker_fee_rate", 0.0)) * close
    slip = float(cost.get("sl_slippage_buffer", 0.0))
    return (reward - fee) / (risk + slip) >= rrmin


def _rec(ts, branch, side, entry, sl, tp, *, risk_pct=0.5) -> dict:
    return {"ts": int(ts), "branch": branch, "strategy": branch,
            "decision": {"action": "enter", "side": side,
                         "order_intent": {"order_type": "market", "entry": float(entry),
                                          "stop_loss": float(sl), "take_profit": float(tp),
                                          "risk_pct": float(risk_pct), "pending_timeout_min": 0},
                         "reason_codes": [f"{branch}_setup"]}}


def vp_value_rejection(observations: List[dict], dec_cfg: dict, cost: dict, pending: int) -> List[dict]:
    """Scenario 1 baseline/ablation adapter. Params: pattern, edge, buffer_atr, target, rr, rr_min."""
    p = _p(dec_cfg); a = _extract(observations); n = a["n"]
    c = np.array(a["close"]); h = np.array(a["high"]); lo = np.array(a["low"]); atr = np.array(a["atr"])
    vah = np.array(a["vah"]); val = np.array(a["val"]); poc = np.array(a["poc"])
    vr = np.array(a["vol_ratio"]); prev_vr = np.roll(vr, 1)
    mac = np.array(a["macro_align"]); msl = np.array(a["macro_slope"]); e21 = np.array(a["ema21_slope"])
    cvd = np.array(a["cvd"])
    pattern = str(p.get("pattern", "one_bar")); edge = str(p.get("edge", "prior_day"))
    if edge == "rolling_24h":
        # optional proxy not used by default; caller may provide separate arrays in a future version
        raise ValueError("rolling_24h edge is not wired in this adapter")
    buffer = float(p.get("buffer_atr", 0.5)); target = str(p.get("target", "opp"))
    rr = float(p.get("rr", 2.0)); rrmin = float(p.get("rr_min", 1.2))
    if pattern == "one_bar":
        s = (h > vah) & (c < vah); l = (lo < val) & (c > val); ext_h = h; ext_l = lo
    elif pattern == "one_bar_inside":
        s = (np.roll(c, 1) < vah) & (np.roll(c, 1) > val) & (h > vah) & (c < vah)
        l = (np.roll(c, 1) > val) & (np.roll(c, 1) < vah) & (lo < val) & (c > val)
        ext_h = h; ext_l = lo
    elif pattern in ("two_bar", "two_bar_fail"):
        s = (np.roll(c, 1) > vah) & (c < vah); l = (np.roll(c, 1) < val) & (c > val)
        if pattern == "two_bar_fail":
            s = (np.roll(h, 1) > vah) & (np.roll(c, 1) < vah) & (c < vah)
            l = (np.roll(lo, 1) < val) & (np.roll(c, 1) > val) & (c > val)
        ext_h = np.maximum(h, np.roll(h, 1)); ext_l = np.minimum(lo, np.roll(lo, 1))
    else:
        raise ValueError(f"unsupported pattern: {pattern}")
    s = s.copy(); l = l.copy(); s[0] = False; l[0] = False
    # optional filters
    if p.get("volume_fade"):
        s &= (vr < prev_vr); l &= (vr < prev_vr)
    if p.get("vol_max") is not None:
        vm = float(p["vol_max"]); s &= (vr < vm); l &= (vr < vm)
    if p.get("rejection"):
        s &= np.array([_pat(a, ("shooting_star", "bearish_engulfing"), i) for i in range(n)])
        l &= np.array([_pat(a, ("hammer", "bullish_engulfing"), i) for i in range(n)])
    ema = p.get("ema")
    if ema == "macro_align":
        s &= (mac == "bearish_stack"); l &= (mac == "bullish_stack")
    elif ema == "macro_not_bull":
        s &= (mac != "bullish_stack"); l &= (mac != "bearish_stack")
    elif ema == "slope":
        s &= (msl < 0); l &= (msl > 0)
    if p.get("cvd"):
        s &= (cvd == "bear"); l &= (cvd == "bull")
    sl_s = np.maximum(ext_h, vah) + buffer * atr; sl_l = np.minimum(ext_l, val) - buffer * atr
    if target == "poc":
        tp_s = poc; tp_l = poc
    elif target == "opp":
        tp_s = val; tp_l = vah
    elif target == "rr":
        tp_s = c - rr * (sl_s - c); tp_l = c + rr * (c - sl_l)
    else:
        raise ValueError(f"unsupported target: {target}")
    s &= (sl_s > c) & (tp_s < c); l &= (sl_l < c) & (tp_l > c)
    # RR gate per signal; vectorized fee/slip
    fee = 2.0 * float(cost.get("taker_fee_rate", 0.0)) * c; slip = float(cost.get("sl_slippage_buffer", 0.0))
    rr_s = ((c - tp_s) - fee) / (np.maximum(sl_s - c, 0.0) + slip)
    rr_l = ((tp_l - c) - fee) / (np.maximum(c - sl_l, 0.0) + slip)
    s &= (sl_s - c >= 0.25 * atr) & (rr_s >= rrmin)
    l &= (c - sl_l >= 0.25 * atr) & (rr_l >= rrmin)
    out: List[dict] = []
    for i in range(max(0, n - 1)):  # a signal at the last bar has no next bar to fill
        if l[i]: out.append(_rec(a["ts"][i], "vp_value_rejection", "long", c[i], sl_l[i], tp_l[i], risk_pct=float(p.get("risk_pct", 0.5))))
        elif s[i]: out.append(_rec(a["ts"][i], "vp_value_rejection", "short", c[i], sl_s[i], tp_s[i], risk_pct=float(p.get("risk_pct", 0.5))))
    return out


def vp_lvn_breakout(observations: List[dict], dec_cfg: dict, cost: dict, pending: int) -> List[dict]:
    """Scenario 2 state machine (breakout → accepted outside → retest → market entry). Params:
    vol_break, min_break_atr, body_min, accept_bars, max_wait, buffer_atr, target, rr, hvn_buf,
    rr_min, fade, rejection, lvn, ema, cvd.
    """
    p = _p(dec_cfg); a = _extract(observations); n = a["n"]
    c = np.array(a["close"]); o = np.array(a["open"]); h = np.array(a["high"]); lo = np.array(a["low"]); atr = np.array(a["atr"])
    vah = np.array(a["vah"]); val = np.array(a["val"]); vr = np.array(a["vol_ratio"])
    mac = np.array(a["macro_align"]); msl = np.array(a["macro_slope"]); e21 = np.array(a["ema21_slope"]); cvd = np.array(a["cvd"])
    body = np.divide(np.abs(c - o), np.maximum(h - lo, 1e-9))
    vol_break = float(p.get("vol_break", 1.2)); min_break_atr = float(p.get("min_break_atr", 0.0))
    body_min = float(p.get("body_min", 0.0)); accept_bars = int(p.get("accept_bars", 1)); max_wait = int(p.get("max_wait", 16))
    buffer = float(p.get("buffer_atr", 1.0)); target = str(p.get("target", "rr")); rr = float(p.get("rr", 2.0))
    hvn_buf = float(p.get("hvn_buf", 0.25)); rrmin = float(p.get("rr_min", 1.2))
    fade = p.get("fade"); rejection = bool(p.get("rejection", False)); lvn_req = bool(p.get("lvn", False))
    ema = p.get("ema"); cvd_f = bool(p.get("cvd", False))
    long_setup: Optional[list] = None; short_setup: Optional[list] = None
    out: List[dict] = []
    for i in range(n):
        for direction in (1, -1):
            st = long_setup if direction == 1 else short_setup
            if st is None:
                continue
            bi = st[0]
            if direction == 1 and c[i] < vah[i]: long_setup = None; continue
            if direction == -1 and c[i] > val[i]: short_setup = None; continue
            if i - bi > max_wait:
                if direction == 1: long_setup = None
                else: short_setup = None
                continue
            if i > bi:
                if direction == 1 and c[i] > vah[i]: st[2] += 1
                elif direction == -1 and c[i] < val[i]: st[2] += 1
            if i == bi:
                continue
            touch = (lo[i] <= vah[i] and c[i] > vah[i]) if direction == 1 else (h[i] >= val[i] and c[i] < val[i])
            if not touch or st[2] < accept_bars:
                continue
            if fade is not None:
                if fade == 0:
                    if not (vr[i] < st[1]): continue
                elif not (vr[i] < float(fade)):
                    continue
            if rejection:
                if direction == 1 and not _pat(a, ("hammer", "bullish_engulfing"), i): continue
                if direction == -1 and not _pat(a, ("shooting_star", "bearish_engulfing"), i): continue
            if cvd_f:
                if direction == 1 and cvd[i] != "bull": continue
                if direction == -1 and cvd[i] != "bear": continue
            if ema == "macro_align" and ((direction == 1 and mac[i] != "bullish_stack") or (direction == -1 and mac[i] != "bearish_stack")):
                continue
            if ema == "macro_slope" and ((direction == 1 and msl[i] <= 0) or (direction == -1 and msl[i] >= 0)):
                continue
            if ema == "ema21_slope" and ((direction == 1 and e21[i] <= 0) or (direction == -1 and e21[i] >= 0)):
                continue
            if lvn_req:
                if direction == 1:
                    ok = any((vah[i] <= px) and (px <= c[i] + 2 * atr[i]) for px, _ in a["lvn"][i])
                else:
                    ok = any((px <= val[i]) and (px >= c[i] - 2 * atr[i]) for px, _ in a["lvn"][i])
                if not ok: continue
            if direction == 1:
                sl = min(lo[i], vah[i]) - buffer * atr[i]
                if sl >= c[i] or c[i] - sl < 0.25 * atr[i]: continue
                if target == "hvn":
                    targets = [px for px, _ in a["hvn"][i] if px > c[i] + hvn_buf * atr[i]]
                    if not targets: continue
                    tp = min(targets)
                elif target == "rr":
                    tp = c[i] + rr * (c[i] - sl)
                else: raise ValueError(f"unsupported target: {target}")
                if not _rr_valid("long", c[i], sl, tp, atr[i], cost, rrmin): continue
                out.append(_rec(a["ts"][i], "vp_lvn_breakout", "long", c[i], sl, tp, risk_pct=float(p.get("risk_pct", 0.5))))
                long_setup = None
            else:
                sl = max(h[i], val[i]) + buffer * atr[i]
                if sl <= c[i] or sl - c[i] < 0.25 * atr[i]: continue
                if target == "hvn":
                    targets = [px for px, _ in a["hvn"][i] if px < c[i] - hvn_buf * atr[i]]
                    if not targets: continue
                    tp = max(targets)
                elif target == "rr":
                    tp = c[i] - rr * (sl - c[i])
                else: raise ValueError(f"unsupported target: {target}")
                if not _rr_valid("short", c[i], sl, tp, atr[i], cost, rrmin): continue
                out.append(_rec(a["ts"][i], "vp_lvn_breakout", "short", c[i], sl, tp, risk_pct=float(p.get("risk_pct", 0.5))))
                short_setup = None
        if i < n - 1:
            if c[i] > vah[i] + min_break_atr * atr[i] and c[i] > o[i] and body[i] >= body_min and vr[i] >= vol_break:
                long_setup = [i, float(vr[i]), 1]
            if c[i] < val[i] - min_break_atr * atr[i] and c[i] < o[i] and body[i] >= body_min and vr[i] >= vol_break:
                short_setup = [i, float(vr[i]), 1]
    return out
