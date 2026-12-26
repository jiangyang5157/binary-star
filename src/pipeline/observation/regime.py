"""观测状态（regime flags）/ 跨周期对齐 / 标签：描述性，不做交易决策。"""
from __future__ import annotations

from typing import Dict, List, Optional


def _trend_dir(tf: dict) -> str:
    tr = tf.get("trend") or {}
    al = tr.get("alignment")
    if al == "bullish_stack":
        return "up"
    if al == "bearish_stack":
        return "down"
    er = tr.get("efficiency_ratio")
    if er is not None and er > 0.25:
        return "up"
    if er is not None and er < -0.25:
        return "down"
    return "flat"


def _momentum_dir(tf: dict) -> str:
    mo = tf.get("momentum") or {}
    rsi = ((mo.get("rsi") or {}).get("14") or {}).get("value")
    macd_state = (mo.get("macd") or {}).get("state")
    votes = 0
    if rsi is not None:
        votes += 1 if rsi > 55 else (-1 if rsi < 45 else 0)
    if macd_state == "bullish":
        votes += 1
    elif macd_state == "bearish":
        votes -= 1
    return "up" if votes > 0 else ("down" if votes < 0 else "flat")


def _align(a: str, b: str) -> str:
    if a == b and a in ("up", "down"):
        return "aligned_up" if a == "up" else "aligned_down"
    if a in ("up", "down") and b in ("up", "down") and a != b:
        return "conflict"
    return "mixed"


def _tf_flags(tf: dict, prefix: str, th: dict, tf_cfg: Optional[dict] = None) -> Dict[str, bool]:
    tr = tf.get("trend") or {}; mo = tf.get("momentum") or {}; vo = tf.get("volatility") or {}; vm = tf.get("volume") or {}
    rsi14 = ((mo.get("rsi") or {}).get("14") or {}).get("value")
    stoch_k = (mo.get("stochastic") or {}).get("k")
    divs = tf.get("divergences") or []
    d = _trend_dir(tf)
    er = tr.get("efficiency_ratio"); adx_v = (tr.get("adx") or {}).get("value")
    exp = (vo.get("atr") or {}).get("expansion_index")
    dc = vo.get("donchian") or {}
    sw = tr.get("swings") or {}
    vol_ratio = (vm.get("volume") or {}).get("ratio_vs_ma")
    cvd_state = (vm.get("cvd") or {}).get("state")
    adx_thr = float(((tf_cfg or {}).get("trend") or {}).get("adx_trend", 22.0))
    exp_thr = float(((tf_cfg or {}).get("volatility") or {}).get("expansion_ratio", th.get("expansion_ratio", 1.25)))
    return {
        f"{prefix}_trend_up": d == "up",
        f"{prefix}_trend_down": d == "down",
        f"{prefix}_trend_range": d == "flat",
        f"{prefix}_trending": (adx_v is not None and adx_v >= adx_thr) or (er is not None and abs(er) >= 0.2),
        f"{prefix}_trend_strong": (adx_v is not None and adx_v >= 30.0) or (er is not None and abs(er) >= 0.4),
        f"{prefix}_squeeze": (vo.get("squeeze") or {}).get("state") == "squeeze",
        f"{prefix}_expanding": exp is not None and exp >= exp_thr,
        f"{prefix}_high_vol": (vo.get("state") == "extreme"),
        f"{prefix}_low_vol": exp is not None and exp <= 0.8,
        f"{prefix}_overbought": (rsi14 is not None and rsi14 >= float(th.get("rsi_overbought", 70.0))) or (stoch_k is not None and stoch_k >= float(th.get("stoch_overbought", 80.0))),
        f"{prefix}_oversold": (rsi14 is not None and rsi14 <= float(th.get("rsi_oversold", 30.0))) or (stoch_k is not None and stoch_k <= float(th.get("stoch_oversold", 20.0))),
        f"{prefix}_volume_surge": vol_ratio is not None and vol_ratio >= float(th.get("volume_surge", 1.5)),
        f"{prefix}_bull_flow": cvd_state == "bull",
        f"{prefix}_bear_flow": cvd_state == "bear",
        f"{prefix}_breakout_up": bool(sw.get("broke_last_high")) or bool(dc.get("broke_upper")),
        f"{prefix}_breakout_down": bool(sw.get("broke_last_low")) or bool(dc.get("broke_lower")),
        f"{prefix}_divergence_bull": any(x.get("side") == "bull" for x in divs),
        f"{prefix}_divergence_bear": any(x.get("side") == "bear" for x in divs),
    }


def build_regime(micro: dict, macro: dict, positioning: dict, levels: dict, cfg: dict,
                 micro_cfg: Optional[dict] = None, macro_cfg: Optional[dict] = None) -> dict:
    """regime flags。per-timeframe `thresholds` 覆盖会用于该 timeframe 的 flags；全局块仍用 base cfg。"""
    th = cfg.get("thresholds") or {}
    mth = {**th, **((micro_cfg or {}).get("thresholds") or {})}
    Mth = {**th, **((macro_cfg or {}).get("thresholds") or {})}
    flags: Dict[str, bool] = {}
    flags.update(_tf_flags(micro, "micro", mth, micro_cfg or cfg))
    flags.update(_tf_flags(macro, "macro", Mth, macro_cfg or cfg))
    # cross-timeframe
    md, md_dir = _trend_dir(micro), _trend_dir(macro)
    m_mom, m_mom_dir = _momentum_dir(micro), _momentum_dir(macro)
    micro_vol_state = (micro.get("volatility") or {}).get("state")
    macro_vol_state = (macro.get("volatility") or {}).get("state")
    micro_loc = ((micro.get("vp") or {}).get("price_location"))
    macro_loc = ((macro.get("vp") or {}).get("price_location"))
    cross = {
        "trend_direction": {"micro": md, "macro": md_dir},
        "trend_alignment": _align(md, md_dir),
        "momentum_direction": {"micro": m_mom, "macro": m_mom_dir},
        "momentum_alignment": _align(m_mom, m_mom_dir),
        "volatility_state": {"micro": micro_vol_state, "macro": macro_vol_state},
        "volatility_alignment": ("same" if micro_vol_state == macro_vol_state else "divergent"),
        "structure_location": {"micro": micro_loc, "macro": macro_loc},
        "structure_alignment": ("same" if micro_loc == macro_loc else ("mixed" if None in (micro_loc, macro_loc) else "divergent")),
    }
    # levels proximity
    ns = levels.get("nearest_support"); nr = levels.get("nearest_resistance")
    near_th = float(th.get("near_level_atr", 0.75))
    flags["near_support"] = bool(ns and ns.get("dist_atr") is not None and ns["dist_atr"] <= near_th)
    flags["near_resistance"] = bool(nr and nr.get("dist_atr") is not None and nr["dist_atr"] <= near_th)
    flags["at_price_level"] = bool(levels.get("at_price"))
    # positioning
    pos = positioning or {}
    oi = pos.get("oi_price_regime")
    flags["oi_long_buildup"] = oi == "long_buildup"
    flags["oi_short_buildup"] = oi == "short_buildup"
    flags["oi_short_covering"] = oi == "short_covering"
    flags["oi_long_unwind"] = oi == "long_unwind"
    for name in ("long_short_ratio", "taker_long_short_ratio", "top_long_short_accounts"):
        block = pos.get(name) or {}
        flags[f"{name}_long_crowded"] = block.get("crowding") == "long_crowded"
        flags[f"{name}_short_crowded"] = block.get("crowding") == "short_crowded"
    flags["crowded_long"] = any(flags.get(f"{n}_long_crowded") for n in ("long_short_ratio", "taker_long_short_ratio", "top_long_short_accounts"))
    flags["crowded_short"] = any(flags.get(f"{n}_short_crowded") for n in ("long_short_ratio", "taker_long_short_ratio", "top_long_short_accounts"))
    fr_state = (pos.get("funding_rate") or {}).get("state")
    flags["funding_high"] = fr_state == "high"
    flags["funding_low"] = fr_state == "low"
    flags["liquidation_data_missing"] = not bool((pos.get("liquidations") or {}).get("available"))
    flags["optional_derived_missing"] = any(
        not (pos.get(k) or {}).get("available") for k in ("taker_long_short_ratio", "top_long_short_accounts"))

    # human-readable labels (ordered)
    labels: List[str] = []
    for p in ("macro", "micro"):
        d = _trend_dir(macro if p == "macro" else micro)
        labels.append(f"{p}_trend_{d}")
        if flags.get(f"{p}_trend_strong"):
            labels.append(f"{p}_trend_strong")
        if flags.get(f"{p}_squeeze"):
            labels.append(f"{p}_squeeze")
        if flags.get(f"{p}_expanding"):
            labels.append(f"{p}_expanding")
        if flags.get(f"{p}_high_vol"):
            labels.append(f"{p}_high_vol")
        if flags.get(f"{p}_low_vol"):
            labels.append(f"{p}_low_vol")
        if flags.get(f"{p}_overbought"):
            labels.append(f"{p}_overbought")
        if flags.get(f"{p}_oversold"):
            labels.append(f"{p}_oversold")
        if flags.get(f"{p}_volume_surge"):
            labels.append(f"{p}_volume_surge")
        if flags.get(f"{p}_bull_flow"):
            labels.append(f"{p}_bull_flow")
        if flags.get(f"{p}_bear_flow"):
            labels.append(f"{p}_bear_flow")
        if flags.get(f"{p}_divergence_bull"):
            labels.append(f"{p}_divergence_bull")
        if flags.get(f"{p}_divergence_bear"):
            labels.append(f"{p}_divergence_bear")
        if flags.get(f"{p}_breakout_up"):
            labels.append(f"{p}_breakout_up")
        if flags.get(f"{p}_breakout_down"):
            labels.append(f"{p}_breakout_down")
    if flags.get("near_support"):
        labels.append("near_support")
    if flags.get("near_resistance"):
        labels.append("near_resistance")
    if flags.get("crowded_long"):
        labels.append("crowded_long")
    if flags.get("crowded_short"):
        labels.append("crowded_short")
    if flags.get("funding_high"):
        labels.append("funding_high")
    if flags.get("funding_low"):
        labels.append("funding_low")
    if flags.get("oi_long_buildup") or flags.get("oi_short_buildup") or flags.get("oi_long_unwind") or flags.get("oi_short_covering"):
        labels.append(f"oi_price_{oi}")
    labels.append(f"trend_alignment_{cross['trend_alignment']}")
    labels.append(f"momentum_alignment_{cross['momentum_alignment']}")
    return {"flags": flags, "cross_timeframe": cross, "labels": labels}
