"""Step 2 — 通用数据蒸馏 / 特征工程（策略无关）。

把 M1 的 `RawMarketData` 蒸馏成一份 `FeaturePack`：结构（VP/POC/VAH/VAL/HVN/LVN）、
常用指标（EMA/RSI/KDJ/ATR/BB/KC/trend）、量能与资金流（CVD/vol participation）、
以及 12 个 regime 布尔值。VP 复用 `src/analyzer/volume_profile.py`。
"""
from __future__ import annotations

import math
import os
import statistics
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import pandas as pd
import yaml

from src.analyzer.volume_profile import VolumeProfileAnalyzer, VolumeProfileConfig
from src.pipeline import indicators as ind
from src.pipeline.data import Candle, RawMarketData
from src.utils.path_utils import resolve_project_root


@dataclass
class FeaturePack:
    """Step 2 输出：一个 symbol 的完整蒸馏特征包。"""

    symbol: str
    distilled_at: str
    macro: Dict[str, Any]
    micro: Dict[str, Any]
    regime: Dict[str, bool]
    derived: Dict[str, Any] = field(default_factory=dict)
    v2: Optional[Dict[str, Any]] = None


def load_distill_config(path: Optional[str] = None) -> dict:
    """特征/蒸馏配置：默认 → 当前 Timeframe Profile 的 effective distill；显式自定义路径（测试/工具）→ 按文件读。"""
    if path in (None, "config/distill.yaml"):
        from src.pipeline import profile as _profile
        return _profile.active_profile()["distill"]
    root = resolve_project_root()
    with open(os.path.join(root, path), encoding="utf-8") as f:
        cfg = yaml.safe_load(f) or {}
    if "indicators" not in cfg or "regime" not in cfg:
        raise ValueError("distill.yaml 缺少 indicators / regime 段")
    w = cfg.get("window") or {}
    cfg["window"] = {"macro_bars": int(w.get("macro_bars", 336)),
                     "micro_bars": int(w.get("micro_bars", 240))}
    return cfg


def _candles_to_df(candles: List[Candle]) -> pd.DataFrame:
    if not candles:
        return pd.DataFrame()
    return pd.DataFrame([vars(c) for c in candles])


def _last(series: Optional[pd.Series]) -> Optional[float]:
    if series is None or len(series) == 0:
        return None
    value = float(series.iloc[-1])
    return None if pd.isna(value) else value


def _get(obj: Any, key: str) -> Any:
    if obj is None:
        return None
    if isinstance(obj, dict):
        return obj.get(key)
    return getattr(obj, key, None)


def _pct(hist, x):
    if x is None or not hist:
        return None
    return sum(1 for y in hist if y <= x) / len(hist)


def _z(hist, x):
    if x is None or len(hist) < 5:
        return None
    mu = statistics.mean(hist); sd = statistics.pstdev(hist)
    return (x - mu) / sd if sd > 0 else None


def _ts_series(rows, key):
    out = []
    for r in rows or []:
        t, v = _get(r, "ts"), _get(r, key)
        if t is not None and v is not None:
            out.append((int(t), float(v)))
    out.sort(); return out


def _at(series, t):
    val = None
    for tt, vv in series:
        if tt <= t:
            val = vv
        else:
            break
    return val


def _change(series, t, hours):
    cur, prev = _at(series, t), _at(series, t - int(hours * 3_600_000))
    return ((cur - prev) / abs(prev)) if (cur is not None and prev not in (None, 0)) else None


def _zones_from_profile(profile, nodes, atr, price, touch_candles, vp_cfg):
    """HVN/LVN -> support/resistance zones with width/strength/touches (current window)."""
    bins = profile.get("profile_data") or []
    if not bins or atr <= 0:
        return []
    prices = [float(b["price"]) for b in bins]; vols = [float(b["volume"]) for b in bins]
    mx = max(vols) if vols else 0.0; tot = sum(vols) or 1.0
    step = (prices[1] - prices[0]) if len(prices) > 1 else 0.0
    tbs = [(float(getattr(c, "high", 0)), float(getattr(c, "low", 0)), float(getattr(c, "close", 0))) for c in (touch_candles or [])]
    out = []
    for kind, key, thr in (("HVN", "hvn", vp_cfg.high_volume_node_detection_threshold),
                           ("LVN", "lvn", vp_cfg.low_volume_node_detection_threshold)):
        for nd in (nodes.get(key) or []):
            c = float(nd.get("price") or 0)
            if c <= 0: continue
            i = min(range(len(prices)), key=lambda k: abs(prices[k] - c)); lo = hi = i
            if kind == "HVN":
                while lo > 0 and vols[lo - 1] >= thr * mx: lo -= 1
                while hi + 1 < len(vols) and vols[hi + 1] >= thr * mx: hi += 1
            else:
                while lo > 0 and vols[lo - 1] <= thr * mx: lo -= 1
                while hi + 1 < len(vols) and vols[hi + 1] <= thr * mx: hi += 1
            lo = max(0, min(lo, i - 1)); hi = min(len(prices) - 1, max(hi, i + 1))
            zlo = float(prices[lo] - step / 2); zhi = float(prices[hi] + step / 2); width = max(zhi - zlo, step)
            touches = holds = breaks = 0; last_res = None
            for h, l, cl in tbs:
                if l <= zhi and h >= zlo:
                    touches += 1
                    if cl > zhi: holds += 1; last_res = "hold"
                    elif cl < zlo: breaks += 1; last_res = "break"
                    else: last_res = "inside"
            side = "support" if zhi < price else ("resistance" if zlo > price else "at_price")
            out.append({"type": kind, "low": round(zlo, 6), "high": round(zhi, 6), "center": round(c, 6),
                        "width_atr": round(width / atr, 3), "strength": round(float(nd.get("strength") or 0), 3),
                        "volume_share": round(float(sum(vols[lo:hi + 1]) / tot), 4), "side": side,
                        "dist_atr": round((price - (zlo + zhi) / 2) / atr, 2), "touches": touches,
                        "holds": holds, "breaks": breaks, "last_touch": last_res,
                        "role": ("broken" if breaks > holds else side)})
    return out


def _nearest(zones, price, side):
    c = [z for z in zones if z["side"] == side and ((z["high"] < price) if side == "support" else (z["low"] > price))]
    if not c: return None
    return min(c, key=lambda z: (price - z["high"]) if side == "support" else (z["low"] - price))


def _flow_v2(candles, micro_feat):
    cs = [c for c in (candles or []) if getattr(c, "close", None)]
    if len(cs) < 30:
        return {"available": False}
    b = cs[-1]; n = len(cs)
    def ret(k): return (b.close / cs[-1 - k].close - 1.0) if n > k and cs[-1 - k].close else None
    def cvd(k):
        qv = sum(float(getattr(x, "quote_volume", 0) or 0) for x in cs[-k:])
        tb = sum(float(getattr(x, "taker_buy_quote", 0) or 0) for x in cs[-k:])
        return (2 * tb / qv - 1.0) if qv > 0 else None
    rng = b.high - b.low
    clv = (b.close - b.low) / rng if rng > 0 else None
    upper = (b.high - max(b.open, b.close)) / rng if rng > 0 else None
    lower = (min(b.open, b.close) - b.low) / rng if rng > 0 else None
    body = abs(b.close - b.open) / rng if rng > 0 else None
    avgs = [float(x.quote_volume or 0) / x.trades for x in cs[-31:-1] if (x.trades or 0) > 0 and (x.quote_volume or 0) > 0]
    cur_avg = (float(b.quote_volume or 0) / b.trades) if (b.trades or 0) > 0 else None
    lt_z = None
    if cur_avg is not None and len(avgs) >= 10:
        mu = statistics.mean(avgs); sd = statistics.pstdev(avgs)
        lt_z = (cur_avg - mu) / sd if sd > 0 else None
    qvs = [float(x.quote_volume or 0) for x in cs[-31:-1]]
    vol_z = ((float(b.quote_volume or 0) - statistics.mean(qvs)) / statistics.pstdev(qvs)) if len(qvs) >= 10 and statistics.pstdev(qvs) > 0 else None
    rets = [math.log(cs[k].close / cs[k - 1].close) for k in range(max(1, n - 24), n) if cs[k].close > 0 and cs[k - 1].close > 0]
    rv24 = statistics.pstdev(rets) if len(rets) >= 5 else None
    highs = [x.high for x in cs[-24:]]; lows = [x.low for x in cs[-24:]]
    rng24 = (max(highs) - min(lows)) if highs and lows else None
    atr = float((micro_feat.get("indicators") or {}).get("atr") or 0)
    c4, c8, c24 = cvd(4), cvd(8), cvd(24); r4, r8, r24 = ret(4), ret(8), ret(24)
    div = None
    if c8 is not None and r8 is not None and c8 != 0 and r8 != 0:
        div = "bull_div" if (r8 < 0 and c8 > 0) else ("bear_div" if (r8 > 0 and c8 < 0) else None)
    return {"available": True, "ret": {"1": ret(1), "4": r4, "8": r8, "24": r24},
            "taker": {"last": ((2 * float(b.taker_buy_quote or 0) / float(b.quote_volume) - 1) if (b.quote_volume or 0) > 0 else None),
                      "cvd_4": c4, "cvd_8": c8, "cvd_24": c24, "divergence_8": div},
            "large_trade": {"z": lt_z, "avg_quote": cur_avg}, "volume": {"z": vol_z},
            "candle": {"clv": clv, "upper": upper, "lower": lower, "body": body, "wick_skew": (lower - upper) if (lower is not None and upper is not None) else None},
            "volatility": {"rv24": rv24, "range24_atr": (rng24 / atr) if (rng24 and atr) else None,
                           "range_pos": ((b.close - min(lows)) / rng24) if (rng24 and rng24 > 0) else None},
            "rsi": (micro_feat.get("indicators") or {}).get("rsi")}


def _derived_series_v2(raw):
    oi = _ts_series(raw.open_interest, "open_interest"); ls = _ts_series(raw.long_short_ratio, "long_short_ratio"); fr = _ts_series(raw.funding_rate, "funding_rate")
    t = max([x[0] for x in oi + ls + fr], default=0)
    t = t or 0
    last = lambda s: (s[-1][1] if s else None)
    hist = lambda s, hours: [v for tt, v in s if t - hours * 3_600_000 <= tt <= t]
    oi_d = {str(h): _change(oi, t, h) for h in (1, 4, 24)}
    ls_d = {str(h): _change(ls, t, h) for h in (1, 4, 24)}
    oi_hist = hist(oi, 168); ls_hist = hist(ls, 168); fr_hist = hist(fr, 168)
    fr24 = [v for tt, v in fr if t - 24 * 3_600_000 <= tt <= t]
    liq = [x for x in (raw.liquidations or []) if (_get(x, "ts") or 0) and t - 24 * 3_600_000 <= int(_get(x, "ts")) <= t]
    oi_l = last(oi); ls_l = last(ls); fr_l = last(fr)
    return {"oi": {"last": oi_l, "delta_pct": oi_d, "pct": _pct(oi_hist, oi_l)},
            "ls": {"last": ls_l, "delta_pct": ls_d, "pct": _pct(ls_hist, ls_l), "z": _z(ls_hist, ls_l)},
            "funding": {"last": fr_l, "mean_24h": (statistics.mean(fr24) if fr24 else None), "sum_24h": (sum(fr24) if fr24 else None), "pct": _pct(fr_hist, fr_l)},
            "liquidations": {"available": bool(raw.liquidations), "count_24h": len(liq)}}


def _timeframe_features(candles: List[Candle], ind_cfg: dict,
                        vp_cfg: VolumeProfileConfig, v2: bool = False,
                        touch_candles: Optional[List[Candle]] = None) -> Dict[str, Any]:
    analyzer = VolumeProfileAnalyzer(config=vp_cfg)
    df = analyzer.process_klines(candles)
    if df.empty:
        return {"empty": True}

    atr_last = _last(df["atr"]) or 0.0
    profile = analyzer.calculate_profile(df)
    nodes = analyzer.find_significant_nodes(profile, atr=atr_last) if atr_last > 0 else {"hvn": [], "lvn": []}

    emas = {str(p): _last(ind.ema(df["close"], p)) for p in ind_cfg["ema_periods"]}
    kdj_cfg = ind_cfg["kdj"]
    k, d, j = ind.kdj(df["high"], df["low"], df["close"],
                      period=kdj_cfg["period"], k_smooth=kdj_cfg["k_smooth"], d_smooth=kdj_cfg["d_smooth"])
    bb_u, bb_m, bb_l, bb_w = ind.bollinger(df["close"], ind_cfg["bollinger"]["period"], ind_cfg["bollinger"]["std_dev"])
    kc_u, kc_m, kc_l, kc_w = ind.keltner(df["high"], df["low"], df["close"],
                                         ind_cfg["keltner"]["period"], ind_cfg["keltner"]["multiplier"])
    trend = _last(ind.efficiency_ratio(df["close"], ind_cfg["trend_lookback"]))
    vol_ma = df["volume"].rolling(ind_cfg["volume_ma_period"]).mean()
    vol_part = _last(df["volume"] / vol_ma) if _last(vol_ma) else None
    cvd = _last(ind.cvd_intensity_ratio(
        df["quote_volume"].fillna(0), df["taker_buy_quote"].fillna(0), ind_cfg["cvd_window"]))

    atr_base = _last(df["atr"].rolling(ind_cfg["volatility_baseline_window"]).mean())
    vol_exp = (atr_last / atr_base) if atr_base and atr_base > 0 else None
    bb_w_last = _last(bb_w)
    kc_w_last = _last(kc_w)
    squeeze = (bb_w_last / kc_w_last) if (bb_w_last is not None and kc_w_last) else None

    structure = {
        "poc": profile.get("poc"),
        "vah": profile.get("vah"),
        "val": profile.get("val"),
        "hvn": nodes.get("hvn", []),
        "lvn": nodes.get("lvn", []),
    }
    if v2:
        zones = _zones_from_profile(profile, nodes, atr_last, float(_last(df["close"]) or 0), touch_candles, vp_cfg)
        structure.update({"zones": zones, "nearest_support": _nearest(zones, float(_last(df["close"]) or 0), "support"),
                          "nearest_resistance": _nearest(zones, float(_last(df["close"]) or 0), "resistance"),
                          "va_width_atr": round((float(profile.get("vah") or 0) - float(profile.get("val") or 0)) / atr_last, 2) if atr_last else None})
    return {
        "empty": False,
        "last": {
            "close": _last(df["close"]),
            "open_time": int(df.index[-1].timestamp() * 1000),
            "volume": _last(df["volume"]),
        },
        "indicators": {
            "ema": emas,
            "rsi": _last(ind.rsi(df["close"], ind_cfg["rsi_period"])),
            "kdj": {"k": _last(k), "d": _last(d), "j": _last(j)},
            "atr": atr_last,
            "bb": {"upper": _last(bb_u), "mid": _last(bb_m), "lower": _last(bb_l), "width": bb_w_last},
            "kc": {"upper": _last(kc_u), "mid": _last(kc_m), "lower": _last(kc_l), "width": kc_w_last},
            "trend_intensity": trend,
            "volume_participation_ratio": vol_part,
            "cvd_intensity_ratio": cvd,
            "volatility_expansion_index": vol_exp,
            "squeeze_factor": squeeze,
        },
        "structure": structure,
    }


def _digest_derived(raw: RawMarketData) -> Dict[str, Any]:
    """衍生数据摘要（只留标量，JSON 安全；兼容 dataclass 与落盘 dict）。"""
    def last_value(lst: List[Any], key: str) -> Any:
        return _get(lst[-1], key) if lst else None

    oi, ls, fr, liq = raw.open_interest, raw.long_short_ratio, raw.funding_rate, raw.liquidations
    oi_delta = None
    if len(oi) >= 2:
        prev, cur = _get(oi[-2], "open_interest"), _get(oi[-1], "open_interest")
        if prev and cur and prev > 0:
            oi_delta = (cur - prev) / prev * 100

    return {
        "open_interest": {"count": len(oi), "last": last_value(oi, "open_interest"), "delta_pct": oi_delta},
        "long_short_ratio": {"count": len(ls), "last": last_value(ls, "long_short_ratio")},
        "funding_rate": {"count": len(fr), "last": last_value(fr, "funding_rate")},
        "liquidations": {"count": len(liq)},
    }


def regime_booleans(macro: Dict[str, Any], micro: Dict[str, Any],
                    derived: Dict[str, Any], th: dict) -> Dict[str, bool]:
    """12 个 regime 布尔值（对齐旧 compute_shared_regime_states 的公式）。"""
    mi = macro.get("indicators", {})
    mii = micro.get("indicators", {})
    vol_exp = mi.get("volatility_expansion_index")
    squeeze = mi.get("squeeze_factor")
    trend = mi.get("trend_intensity") or 0.0
    vol_part = mi.get("volume_participation_ratio")
    cvd = mii.get("cvd_intensity_ratio") or 0.0

    ls = (derived.get("long_short_ratio") or {}).get("last")
    oi_delta = (derived.get("open_interest") or {}).get("delta_pct")

    return {
        "IS_EXPANDING": vol_exp is not None and vol_exp > th["volatility_baseline_ratio"],
        "IS_CHAOS": vol_exp is not None and vol_exp > th["volatility_extreme_ratio"],
        "IS_TREND": abs(trend) >= th["trend_intensity_threshold"],
        "IS_TREND_STRONG": abs(trend) > th["trend_intensity_strong"],
        "IS_SQUEEZING": squeeze is not None and squeeze < th["squeeze_threshold"],
        "HAS_VOLUME_SURGE": vol_part is not None and vol_part > th["min_volume_participation_ratio"],
        "HAS_CVD_MOMENTUM": abs(cvd) > th["cvd_intensity_threshold"],
        "HAS_BULL_FLOW": cvd > th["cvd_intensity_threshold"],
        "HAS_BEAR_FLOW": cvd < -th["cvd_intensity_threshold"],
        "HAS_RETAIL_LONG_IMBALANCE": ls is not None and ls > th["long_short_imbalance_ratio"],
        "HAS_RETAIL_SHORT_IMBALANCE": ls is not None and ls < th["short_heavy_imbalance_ratio"],
        "HAS_ABSORPTION_RISK": oi_delta is not None and oi_delta < 0 and abs(cvd) > th["cvd_intensity_extreme"],
    }


def distill(raw: RawMarketData, distill_cfg: Optional[dict] = None) -> FeaturePack:
    distill_cfg = distill_cfg or load_distill_config()
    s_cfg = distill_cfg["structure"]
    vp_cfg = VolumeProfileConfig(
        value_area_ratio=s_cfg["value_area_ratio"],
        atr_period=s_cfg["atr_period"],
        max_volume_node_count=s_cfg["max_volume_node_count"],
        high_volume_node_detection_threshold=s_cfg["high_volume_node_detection_threshold"],
        low_volume_node_detection_threshold=s_cfg["low_volume_node_detection_threshold"],
        min_node_gap_atr=s_cfg["min_node_gap_atr"],
        resolution_bins=s_cfg["resolution_bins"],
    )
    ind_cfg = distill_cfg["indicators"]
    v2 = int(distill_cfg.get("schema_version", 1)) >= 2
    macro = _timeframe_features(raw.macro, ind_cfg, vp_cfg, v2=v2, touch_candles=raw.micro[-120:])
    micro = _timeframe_features(raw.micro, ind_cfg, vp_cfg, v2=v2, touch_candles=raw.micro[-60:])
    derived = _digest_derived(raw)
    regime = {} if macro.get("empty") or micro.get("empty") else regime_booleans(
        macro, micro, derived, distill_cfg["regime"])
    v2_pack = None
    if v2 and not macro.get("empty") and not micro.get("empty"):
        mkeys = ("poc", "vah", "val", "va_width_atr", "zones", "nearest_support", "nearest_resistance")
        v2_pack = {"version": 2, "flow": _flow_v2(raw.micro, micro), "derived_series": _derived_series_v2(raw),
                   "vp": {"macro": {k: (macro.get("structure") or {}).get(k) for k in mkeys},
                          "micro": {k: (micro.get("structure") or {}).get(k) for k in mkeys},
                          "prior": {"available": False, "reason": "prior-window VP is in sidecar distill_v2; feature window has current window only"}}}
    return FeaturePack(
        symbol=raw.symbol,
        distilled_at=datetime.now(timezone.utc).isoformat(),
        macro=macro,
        micro=micro,
        regime=regime,
        derived=derived,
        v2=v2_pack,
    )
