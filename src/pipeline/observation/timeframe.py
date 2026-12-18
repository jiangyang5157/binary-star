"""单个 timeframe 的观测计算：trend / momentum / volatility / volume / vp / divergences / patterns / events。"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Optional

import pandas as pd

from src.pipeline import indicators as ind
from src.pipeline.observation import divergence as divmod
from src.pipeline.observation import vp as vpmod


def rnd(x, nd=4):
    if x is None:
        return None
    try:
        f = float(x)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(f):
        return None
    return round(f, nd)


def _df(candles) -> pd.DataFrame:
    rows = []
    for c in candles:
        if isinstance(c, dict):
            rows.append(dict(c))
        else:
            rows.append({k: getattr(c, k, None) for k in (
                "open_time", "open", "high", "low", "close", "volume", "quote_volume",
                "trades", "taker_buy_base", "taker_buy_quote", "close_time")})
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame(rows).sort_values("open_time").reset_index(drop=True)
    for col in ("open", "high", "low", "close", "volume", "quote_volume", "taker_buy_quote"):
        if col not in df:
            df[col] = 0.0 if col != "quote_volume" and col != "taker_buy_quote" else None
        df[col] = pd.to_numeric(df[col], errors="coerce")
    if df["quote_volume"].isna().all():
        df["quote_volume"] = df["close"] * df["volume"]
    if df["taker_buy_quote"].isna().all():
        df["taker_buy_quote"] = 0.0
    for col in ("volume", "quote_volume", "taker_buy_quote"):
        df[col] = df[col].fillna(0.0)
    return df


def _last(s: pd.Series):
    s = s.dropna()
    return float(s.iloc[-1]) if len(s) else None


def _prev(s: pd.Series, k: int):
    s = s.dropna()
    return float(s.iloc[-1 - k]) if len(s) > k else None


def _last_ts(df: pd.DataFrame) -> int:
    return int(df["open_time"].iloc[-1])


def _bars_for_hours(hours: float, interval_min: float) -> int:
    return max(1, int(round(hours * 60.0 / interval_min)))


def _pct_series(close: pd.Series, k: int) -> pd.Series:
    return (close / close.shift(k) - 1.0) * 100.0


def _zone_rsi(v, ob, os_):
    if v is None:
        return None
    return "overbought" if v >= ob else ("oversold" if v <= os_ else "neutral")


def _cross_info(a: pd.Series, b: pd.Series, price_ts: List[int], max_scan: int = 80):
    """最近一次 a 与 b 交叉的方向与 bars_ago。"""
    diff = (a - b).dropna()
    if len(diff) < 2:
        return {"state": None, "bars_ago": None, "last_cross_ts": None}
    state = "bull" if diff.iloc[-1] > 0 else "bear"
    sign = (diff > 0).astype(int)
    bars = None
    for k in range(1, min(len(sign), max_scan + 1)):
        if sign.iloc[-1 - k] != sign.iloc[-1]:
            bars = k
            break
    idx = len(price_ts) - 1 - bars if bars is not None else None
    return {"state": state, "bars_ago": bars,
            "last_cross_ts": int(price_ts[idx]) if idx is not None and 0 <= idx < len(price_ts) else None}


def _trend_block(df: pd.DataFrame, ts: List[int], atr: float, cfg: dict) -> dict:
    t = cfg.get("trend") or {}
    close = df["close"]; high = df["high"]; low = df["low"]
    price = float(close.iloc[-1])
    emas = {}
    ema_series = {}
    for p in t.get("ema_periods", [8, 21, 55, 200]):
        s = ind.ema(close, int(p)); ema_series[str(p)] = s
        v = _last(s)
        sb = int(t.get("slope_bars", 5))
        prev = _prev(s, sb)
        emas[str(p)] = {
            "value": rnd(v, 6),
            "dist_pct": rnd((price / v - 1) * 100, 4) if v else None,
            "dist_atr": rnd((price - v) / atr, 3) if (v is not None and atr > 0) else None,
            "slope_atr": rnd((v - prev) / (sb * atr), 4) if (v is not None and prev is not None and atr > 0) else None,
        }
    periods = sorted(int(p) for p in t.get("ema_periods", [8, 21, 55, 200]))
    vals = [emas[str(p)]["value"] for p in periods if str(p) in emas]
    stack = "mixed"
    if len(vals) == len(periods) and all(v is not None for v in vals):
        if all(vals[i] > vals[i + 1] for i in range(len(vals) - 1)):
            stack = "bullish"
        elif all(vals[i] < vals[i + 1] for i in range(len(vals) - 1)):
            stack = "bearish"
    price_vs = "above" if (len(vals) and vals[-1] is not None and price > vals[-1]) else ("below" if vals else None)
    alignment = "mixed"
    if stack == "bullish" and price_vs == "above":
        alignment = "bullish_stack"
    elif stack == "bearish" and price_vs == "below":
        alignment = "bearish_stack"
    crosses = {}
    pairs = [(periods[i], periods[i + 1]) for i in range(len(periods) - 1)]
    for a, b in pairs:
        if str(a) in ema_series and str(b) in ema_series:
            crosses[f"{a}x{b}"] = _cross_info(ema_series[str(a)], ema_series[str(b)], ts)
    adx_s, pdi_s, mdi_s = ind.adx(high, low, close, int(t.get("adx_period", 14)))
    adx_v, pdi_v, mdi_v = _last(adx_s), _last(pdi_s), _last(mdi_s)
    thresh = float(t.get("adx_trend", 22.0))
    adx_state = "trending" if (adx_v is not None and adx_v >= thresh) else "weak"
    adx_dir = "bull" if (pdi_v is not None and mdi_v is not None and pdi_v > mdi_v) else "bear"
    er = _last(ind.efficiency_ratio(close, int(t.get("efficiency_lookback", 20))))
    lr_look = int(t.get("linreg_lookback", 50))
    slope, r2, nlr = ind.linreg_stats(close, lr_look)
    linreg = None
    if slope is not None:
        linreg = {"lookback": nlr, "slope_per_bar": rnd(slope, 6),
                  "slope_per_bar_atr": rnd(slope / atr, 5) if atr > 0 else None,
                  "slope_atr_total": rnd(slope * nlr / atr, 3) if atr > 0 else None,
                  "r2": rnd(r2, 4),
                  "direction": "up" if slope * nlr / (atr or 1) > 0.5 else ("down" if slope * nlr / (atr or 1) < -0.5 else "flat")}
    # swings
    sw_l = int(t.get("swing_left", 3)); sw_r = int(t.get("swing_right", 3))
    sw_look = int(t.get("swing_lookback", 180))
    hi_idx = [i for i in ind.pivot_indices(high, sw_l, sw_r, mode="high") if i >= len(df) - sw_look]
    lo_idx = [i for i in ind.pivot_indices(low, sw_l, sw_r, mode="low") if i >= len(df) - sw_look]
    n = len(df)
    highs = [{"ts": ts[i], "price": rnd(float(high.iloc[i]), 6), "age_bars": n - 1 - i} for i in hi_idx[-5:]]
    lows = [{"ts": ts[i], "price": rnd(float(low.iloc[i]), 6), "age_bars": n - 1 - i} for i in lo_idx[-5:]]
    structure = "mixed"; broke_high = broke_low = None
    if len(highs) >= 2 and len(lows) >= 2:
        hh = highs[-1]["price"] > highs[-2]["price"]; hl = lows[-1]["price"] > lows[-2]["price"]
        lh = highs[-1]["price"] < highs[-2]["price"]; ll = lows[-1]["price"] < lows[-2]["price"]
        if hh and hl:
            structure = "HH_HL"
        elif lh and ll:
            structure = "LH_LL"
    if highs:
        broke_high = bool(price > highs[-1]["price"])
    if lows:
        broke_low = bool(price < lows[-1]["price"])
    return {
        "ema": emas, "ema_stack": stack, "price_vs_ema_long": price_vs, "alignment": alignment,
        "crosses": crosses,
        "adx": {"value": rnd(adx_v, 3), "plus_di": rnd(pdi_v, 3), "minus_di": rnd(mdi_v, 3),
                "state": adx_state, "direction": adx_dir},
        "efficiency_ratio": rnd(er, 4), "linreg": linreg,
        "swings": {"structure": structure, "highs": highs, "lows": lows,
                   "broke_last_high": broke_high, "broke_last_low": broke_low},
        "direction_hint": ("up" if (stack == "bullish" or (er or 0) > 0.25) and (er or 0) >= -0.2 else
                           ("down" if (stack == "bearish" or (er or 0) < -0.25) and (er or 0) <= 0.2 else "flat")),
    }


def _momentum_block(df: pd.DataFrame, atr: float, cfg: dict, ts=None) -> dict:
    m = cfg.get("momentum") or {}
    close = df["close"]; high = df["high"]; low = df["low"]; vol = df["volume"]
    rsis = {}; rsi_series = {}
    for p in m.get("rsi_periods", [7, 14, 21]):
        s = ind.rsi(close, int(p)); rsi_series[str(p)] = s
        v = _last(s); prev = _prev(s, 3)
        rsis[str(p)] = {"value": rnd(v, 2), "zone": _zone_rsi(v, float(m.get("rsi_overbought", 70)), float(m.get("rsi_oversold", 30))),
                        "slope_3": rnd((v - prev) if (v is not None and prev is not None) else None, 2),
                        "percentile": rnd(ind.percentile_rank(s), 1)}
    macd_cfg = m.get("macd") or {}
    macd_s, sig_s, hist_s = ind.macd(close, int(macd_cfg.get("fast", 12)), int(macd_cfg.get("slow", 26)), int(macd_cfg.get("signal", 9)))
    macd_v, sig_v, hist_v = _last(macd_s), _last(sig_s), _last(hist_s)
    hist_prev = _prev(hist_s, 3)
    macd_info = {
        "macd": rnd(macd_v, 6), "signal": rnd(sig_v, 6), "hist": rnd(hist_v, 6),
        "hist_slope_3": rnd((hist_v - hist_prev) if (hist_v is not None and hist_prev is not None) else None, 6),
        "state": ("bullish" if macd_v is not None and sig_v is not None and macd_v > sig_v else "bearish"),
        "cross": _cross_info(macd_s, sig_s, list(ts or []), 80),
        "hist_percentile": rnd(ind.percentile_rank(hist_s), 1),
    }
    st = m.get("stochastic") or {}
    k_s, d_s = ind.stochastic(high, low, close, int(st.get("k_period", 14)), int(st.get("k_smooth", 3)), int(st.get("d_smooth", 3)))
    k_v, d_v = _last(k_s), _last(d_s)
    stoch = {"k": rnd(k_v, 2), "d": rnd(d_v, 2),
             "zone": ("overbought" if k_v is not None and k_v >= float(st.get("overbought", 80)) else
                      ("oversold" if k_v is not None and k_v <= float(st.get("oversold", 20)) else "neutral")),
             "state": ("bullish" if k_v is not None and d_v is not None and k_v > d_v else "bearish"),
             "k_slope_3": rnd((k_v - _prev(k_s, 3)) if (k_v is not None and _prev(k_s, 3) is not None) else None, 2)}
    kdj_cfg = m.get("kdj") or {}
    kd_k, kd_d, kd_j = ind.kdj(high, low, close, int(kdj_cfg.get("period", 9)), int(kdj_cfg.get("k_smooth", 3)), int(kdj_cfg.get("d_smooth", 3)))
    cci_v = _last(ind.cci(high, low, close, int(m.get("cci_period", 20))))
    wr_v = _last(ind.williams_r(high, low, close, int(m.get("williams_r_period", 14))))
    mfi_s = ind.mfi(high, low, close, vol, int(m.get("mfi_period", 14)))
    mfi_v = _last(mfi_s); mfi_prev = _prev(mfi_s, 3)
    rocs = {}
    for k in m.get("roc_periods", [4, 8, 24]):
        rocs[str(k)] = rnd(_last(_pct_series(close, int(k))), 3)
    return {
        "rsi": rsis,
        "macd": macd_info,
        "stochastic": stoch,
        "kdj": {"k": rnd(_last(kd_k), 2), "d": rnd(_last(kd_d), 2), "j": rnd(_last(kd_j), 2)},
        "cci": {"value": rnd(cci_v, 2),
                "zone": ("overbought" if cci_v is not None and cci_v > 100 else ("oversold" if cci_v is not None and cci_v < -100 else "neutral"))},
        "williams_r": {"value": rnd(wr_v, 2),
                       "zone": ("overbought" if wr_v is not None and wr_v > -20 else ("oversold" if wr_v is not None and wr_v < -80 else "neutral"))},
        "mfi": {"value": rnd(mfi_v, 2),
                "zone": ("overbought" if mfi_v is not None and mfi_v >= 80 else ("oversold" if mfi_v is not None and mfi_v <= 20 else "neutral")),
                "slope_3": rnd((mfi_v - mfi_prev) if (mfi_v is not None and mfi_prev is not None) else None, 2)},
        "roc_pct": rocs,
        "_series": {"rsi14": rsi_series.get("14", ind.rsi(close, 14)), "macd_hist": hist_s},
    }


def _volatility_block(df: pd.DataFrame, atr: float, cfg: dict, interval_min: float) -> dict:
    v = cfg.get("volatility") or {}
    high, low, close = df["high"], df["low"], df["close"]
    price = float(close.iloc[-1])
    atr_s = ind.atr(high, low, close, int(v.get("atr_period", 14)))
    base_bars = int(v.get("atr_baseline_bars", 50))
    atr_base = _last(atr_s.rolling(base_bars).mean())
    atr_prev = _prev(atr_s, 5)
    atr_info = {
        "value": rnd(atr, 6), "pct_of_price": rnd(atr / price * 100, 4) if price else None,
        "percentile": rnd(ind.percentile_rank(atr_s), 1), "z": rnd(ind.zscore(atr_s), 3),
        "change_5": rnd((atr - atr_prev) / atr_prev * 100, 3) if (atr_prev) else None,
        "baseline": rnd(atr_base, 6),
        "expansion_index": rnd(atr / atr_base, 4) if (atr_base) else None,
    }
    bb_cfg = v.get("bollinger") or {}
    up, mid, lo, width = ind.bollinger(close, int(bb_cfg.get("period", 20)), float(bb_cfg.get("std_dev", 2.0)))
    up_v, mid_v, lo_v, w_v = _last(up), _last(mid), _last(lo), _last(width)
    width_pct = _last(width / mid * 100)
    pct_b = ((close.iloc[-1] - lo.iloc[-1]) / (up.iloc[-1] - lo.iloc[-1])) if (up.notna().iloc[-1] and up.iloc[-1] != lo.iloc[-1]) else None
    bb = {"upper": rnd(up_v, 6), "mid": rnd(mid_v, 6), "lower": rnd(lo_v, 6), "width": rnd(w_v, 6),
          "width_pct": rnd(width_pct, 4), "percent_b": rnd(pct_b, 4),
          "bandwidth_percentile": rnd(ind.percentile_rank(width), 1)}
    kc_cfg = v.get("keltner") or {}
    k_up, k_mid, k_lo, k_w = ind.keltner(high, low, close, int(kc_cfg.get("period", 20)), float(kc_cfg.get("multiplier", 1.5)))
    kc = {"upper": rnd(_last(k_up), 6), "mid": rnd(_last(k_mid), 6), "lower": rnd(_last(k_lo), 6), "width": rnd(_last(k_w), 6)}
    sq = (w_v / _last(k_w)) if (w_v is not None and _last(k_w)) else None
    d_cfg = v.get("donchian_period", 20)
    d_up, d_mid, d_lo, d_w = ind.donchian(high, low, int(d_cfg))
    d_up_v, d_lo_v = _last(d_up), _last(d_lo)
    d_pos = ((price - d_lo_v) / (d_up_v - d_lo_v)) if (d_up_v is not None and d_lo_v is not None and d_up_v != d_lo_v) else None
    d_prev_up = float(d_up.shift(1).iloc[-1]) if len(d_up) > 1 and pd.notna(d_up.shift(1).iloc[-1]) else None
    d_prev_lo = float(d_lo.shift(1).iloc[-1]) if len(d_lo) > 1 and pd.notna(d_lo.shift(1).iloc[-1]) else None
    donch = {"upper": rnd(d_up_v, 6), "mid": rnd(_last(d_mid), 6), "lower": rnd(d_lo_v, 6),
             "width_atr": rnd((d_up_v - d_lo_v) / atr, 3) if (d_up_v is not None and d_lo_v is not None and atr > 0) else None,
             "position": rnd(d_pos, 4),
             "broke_upper": bool(d_prev_up is not None and price > d_prev_up),
             "broke_lower": bool(d_prev_lo is not None and price < d_prev_lo)}
    rv = {}
    lr = ind.log_returns(close)
    for h in v.get("realized_vol_hours", [24, 72]):
        bars = _bars_for_hours(float(h), interval_min)
        if len(lr.dropna()) >= max(5, bars):
            val = float(lr.tail(bars).std(ddof=0) * 100.0)
            rv[f"{int(h)}h"] = {"value_pct": rnd(val, 4), "percentile": rnd(ind.percentile_rank(lr.rolling(bars).std(ddof=0)), 1)}
        else:
            rv[f"{int(h)}h"] = {"value_pct": None, "percentile": None, "note": "insufficient_bars"}
    hh24 = high.tail(_bars_for_hours(24, interval_min)); ll24 = low.tail(_bars_for_hours(24, interval_min))
    rng24 = float(hh24.max() - ll24.min()) if len(hh24) and len(ll24) else None
    exp = atr_info["expansion_index"]
    vol_state = "normal"
    if exp is not None:
        if exp >= float(v.get("extreme_ratio", 2.2)):
            vol_state = "extreme"
        elif exp >= float(v.get("expansion_ratio", 1.25)):
            vol_state = "expanding"
        elif exp <= 0.8:
            vol_state = "compressing"
    return {
        "atr": atr_info, "bollinger": bb, "keltner": kc,
        "squeeze": {"ratio": rnd(sq, 4), "state": ("squeeze" if sq is not None and sq < float(v.get("squeeze_threshold", 1.0)) else "normal")},
        "donchian": donch, "realized_vol": rv,
        "range_24h": {"range": rnd(rng24, 6), "range_atr": rnd(rng24 / atr, 3) if (rng24 is not None and atr > 0) else None,
                      "position": rnd((price - float(ll24.min())) / rng24, 4) if (rng24 and rng24 > 0 and len(ll24)) else None},
        "state": vol_state,
    }


def _volume_block(df: pd.DataFrame, cfg: dict, interval_min: float) -> dict:
    v = cfg.get("volume") or {}
    close, high, low = df["close"], df["high"], df["low"]
    vol, qv, tbq = df["volume"], df["quote_volume"], df["taker_buy_quote"]
    price = float(close.iloc[-1])
    ma_bars = [int(x) for x in (v.get("ma_bars") or [20, 50])]
    mas = {f"ma{b}": rnd(_last(vol.rolling(b).mean()), 4) for b in ma_bars}
    v_ma = _last(vol.rolling(ma_bars[0]).mean()) if ma_bars else None
    v_last = _last(vol)
    z_bars = int(v.get("z_bars", 60))
    vol_info = {
        "volume": rnd(v_last, 4), "quote_volume": rnd(_last(qv), 2), "trades": _last(df["trades"]) if "trades" in df else None,
        "avg_trade_quote": rnd(float(qv.iloc[-1]) / float(df["trades"].iloc[-1]), 2) if ("trades" in df and df["trades"].iloc[-1] and float(df["trades"].iloc[-1]) > 0) else None,
        "ma": mas, "ratio_vs_ma": rnd(v_last / v_ma, 3) if (v_last is not None and v_ma) else None,
        "z": rnd(ind.zscore(vol, _last(vol), z_bars), 3), "percentile": rnd(ind.percentile_rank(vol, _last(vol), z_bars), 1),
        "taker_buy_ratio": rnd(_last(tbq) / _last(qv), 4) if (_last(qv)) else None,
        "large_trade_z": rnd(ind.zscore((qv / df["trades"].replace(0, float("nan"))), None, int(v.get("large_trade_bars", 30))), 3) if "trades" in df else None,
    }
    net = 2 * tbq - qv
    cvds = {}
    for w in v.get("cvd_windows", [4, 8, 24, 48]):
        w = int(w)
        num = float(net.tail(w).sum()); den = float(qv.tail(w).sum())
        cvds[str(w)] = rnd(num / den, 4) if den > 0 else None
    cvd_8 = cvds.get("8")
    cvd_info = {"ratio": cvds, "state": ("bull" if cvd_8 is not None and cvd_8 > 0.05 else ("bear" if cvd_8 is not None and cvd_8 < -0.05 else "neutral")),
                "net_quote_24": rnd(float(net.tail(_bars_for_hours(24, interval_min)).sum()), 2)}
    obv_s = ind.obv(close, vol)
    obv_bars = int(v.get("obv_slope_bars", 20))
    obv_prev = _prev(obv_s, obv_bars)
    obv_slope = (float(obv_s.iloc[-1]) - obv_prev) / (obv_bars * (_last(vol.rolling(obv_bars).mean()) or 1)) if (obv_prev is not None and _last(vol.rolling(obv_bars).mean())) else None
    obv_info = {"slope_norm": rnd(obv_slope, 4), "state": ("rising" if (obv_slope or 0) > 0.05 else ("falling" if (obv_slope or 0) < -0.05 else "flat")),
                "percentile": rnd(ind.percentile_rank(obv_s), 1)}
    cmf_v = _last(ind.cmf(high, low, close, vol, int(v.get("cmf_period", 20))))
    cmf_info = {"value": rnd(cmf_v, 4), "zone": ("buying" if cmf_v is not None and cmf_v > 0.1 else ("selling" if cmf_v is not None and cmf_v < -0.1 else "neutral"))}
    vwaps = {}
    for h in v.get("vwap_hours", [6, 24, 72]):
        bars = _bars_for_hours(float(h), interval_min)
        if len(df) >= max(5, bars):
            s = ind.vwap(high, low, close, vol, bars); vv = _last(s)
            vwaps[f"{int(h)}h"] = {"value": rnd(vv, 6), "dist_pct": rnd((price / vv - 1) * 100, 4) if vv else None,
                                   "dist_atr": rnd((price - vv) / max(_last(ind.atr(high, low, close, 14)) or 1e-9, 1e-9), 3) if vv else None,
                                   "state": ("above" if (vv is not None and price > vv) else "below")}
        else:
            vwaps[f"{int(h)}h"] = {"value": None, "note": "insufficient_bars"}
    # price-volume correlation (returns vs volume change)
    ret = close.pct_change(); vchg = vol.pct_change()
    corr = None
    try:
        if len(df) >= 22:
            c = ret.tail(20).corr(vchg.tail(20)); corr = rnd(c, 3) if c == c else None
    except Exception:  # noqa: BLE001
        pass
    return {
        "volume": vol_info, "cvd": cvd_info, "obv": obv_info, "cmf": cmf_info,
        "vwap": vwaps, "price_volume_corr_20": corr,
        "_series": {"obv": obv_s, "cvd_cum": net.cumsum()},
    }


def _patterns(df: pd.DataFrame, ts: List[int], cfg: dict) -> List[dict]:
    lb = int((cfg.get("patterns") or {}).get("lookback_bars", 6))
    n = len(df)
    out = []
    for ago in range(0, min(lb, n - 1)):
        i = n - 1 - ago
        o, h, l, c = (float(df[k].iloc[i]) for k in ("open", "high", "low", "close"))
        po, ph, pl, pc = (float(df[k].iloc[i - 1]) for k in ("open", "high", "low", "close"))
        rng = h - l
        body = abs(c - o); up = h - max(o, c); lo = min(o, c) - l
        if rng <= 0:
            continue
        if body <= 0.1 * rng:
            out.append({"name": "doji", "side": "neutral", "bars_ago": ago, "strength": rnd(1 - body / rng, 2)})
        if lo >= 2 * body and up <= 0.25 * rng:
            out.append({"name": "hammer", "side": "bull", "bars_ago": ago, "strength": rnd(lo / rng, 2)})
        if up >= 2 * body and lo <= 0.25 * rng:
            out.append({"name": "shooting_star", "side": "bear", "bars_ago": ago, "strength": rnd(up / rng, 2)})
        if c > o and pc < po and c >= po and o <= pc:
            out.append({"name": "bullish_engulfing", "side": "bull", "bars_ago": ago, "strength": None})
        if c < o and pc > po and c <= po and o >= pc:
            out.append({"name": "bearish_engulfing", "side": "bear", "bars_ago": ago, "strength": None})
        if h <= ph and l >= pl:
            out.append({"name": "inside_bar", "side": "neutral", "bars_ago": ago, "strength": None})
        if h > ph and l < pl:
            out.append({"name": "outside_bar", "side": "neutral", "bars_ago": ago, "strength": None})
    return out[:12]


def _events(df: pd.DataFrame, ts: List[int], blocks: dict, divergences: List[dict], cfg: dict,
            interval_min: float) -> List[dict]:
    look = int((cfg.get("events") or {}).get("lookback_bars", 24))
    n = len(df)
    out = []
    close = df["close"]

    def add(etype, age, **kw):
        if age is None or age > look:
            return
        idx = n - 1 - int(age)
        out.append({"type": etype, "bars_ago": int(age), "ts": ts[idx] if 0 <= idx < len(ts) else None, **kw})

    # EMA/MACD crosses from cross info
    for pair, ci in (blocks["trend"].get("crosses") or {}).items():
        if ci.get("bars_ago") is not None:
            add("ema_cross", ci["bars_ago"], pair=pair, side=ci.get("state"))
    mc = (blocks["momentum"].get("macd") or {}).get("cross") or {}
    if mc.get("bars_ago") is not None:
        add("macd_cross", mc["bars_ago"], side=mc.get("state"))
    # RSI threshold crosses
    rsi_s = blocks["momentum"]["_series"]["rsi14"]
    ob = float((cfg.get("thresholds") or {}).get("rsi_overbought", 70)); os_ = float((cfg.get("thresholds") or {}).get("rsi_oversold", 30))
    for k in range(1, min(look, n) + 1):
        a, b = float(rsi_s.iloc[-1 - k]), float(rsi_s.iloc[-2 - k]) if n > k + 1 else float("nan")
        if a == a and b == b:
            if b < ob <= a:
                add("rsi_threshold", k, level="overbought", value=rnd(a, 2))
            elif b > os_ >= a:
                add("rsi_threshold", k, level="oversold", value=rnd(a, 2))
    # Donchian breakout
    dc = blocks["volatility"]["donchian"]
    if dc.get("broke_upper"):
        add("donchian_break", 0, side="up")
    if dc.get("broke_lower"):
        add("donchian_break", 0, side="down")
    # volume surge
    vs = blocks["volume"]["volume"]
    if vs.get("ratio_vs_ma") and vs["ratio_vs_ma"] >= float((cfg.get("thresholds") or {}).get("volume_surge", 1.5)):
        add("volume_surge", 0, ratio=vs["ratio_vs_ma"])
    # divergence events
    for d in divergences:
        add("divergence", d.get("age_bars"), indicator=d.get("indicator"), side=d.get("side"), kind=d.get("kind"))
    # de-dup & sort
    seen = set(); res = []
    for e in sorted(out, key=lambda x: (x["bars_ago"], x["type"])):
        key = (e["type"], e["bars_ago"], e.get("pair"), e.get("indicator"), e.get("side"), e.get("level"))
        if key in seen:
            continue
        seen.add(key); res.append(e)
    return res[:20]


def build_timeframe(candles, interval: str, interval_min: float, cfg: dict) -> dict:
    """一个 timeframe 的完整观测块。candles 为升序 Candle/dict 列表（已收盘）。"""
    df = _df(candles)
    if len(df) < 30:
        return {"available": False, "interval": interval, "reason": f"too_few_bars:{len(df)}"}
    ts = [int(x) for x in df["open_time"].tolist()]
    close = df["close"]; price = float(close.iloc[-1])
    atr_s = ind.atr(df["high"], df["low"], close, int((cfg.get("volatility") or {}).get("atr_period", 14)))
    atr = _last(atr_s) or 0.0
    if atr <= 0:
        atr = max(price * 1e-4, 1e-9)
    # price / candle last bar
    b = df.iloc[-1]
    o, h, l, c = float(b["open"]), float(b["high"]), float(b["low"]), float(b["close"])
    rng = h - l
    prev_c = float(close.iloc[-2]) if len(df) > 1 else None
    qv = _last(df["quote_volume"]); tb = _last(df["taker_buy_quote"])
    price_block = {
        "open": rnd(o, 6), "high": rnd(h, 6), "low": rnd(l, 6), "close": rnd(c, 6),
        "volume": rnd(float(b["volume"]), 4), "quote_volume": rnd(float(qv), 2) if qv is not None else None,
        "trades": int(b["trades"]) if pd.notna(b.get("trades")) else None,
        "return_1_pct": rnd((c / prev_c - 1) * 100, 4) if prev_c else None,
        "range_atr": rnd(rng / atr, 3), "gap_atr": rnd((o - prev_c) / atr, 3) if prev_c else None,
        "clv": rnd((c - l) / rng, 4) if rng > 0 else None,
        "body_ratio": rnd(abs(c - o) / rng, 3) if rng > 0 else None,
        "upper_wick_ratio": rnd((h - max(o, c)) / rng, 3) if rng > 0 else None,
        "lower_wick_ratio": rnd((min(o, c) - l) / rng, 3) if rng > 0 else None,
        "wick_skew": rnd((min(o, c) - l - (h - max(o, c))) / rng, 3) if rng > 0 else None,
    }
    trend = _trend_block(df, ts, atr, cfg)
    momentum = _momentum_block(df, atr, cfg, ts)
    volatility = _volatility_block(df, atr, cfg, interval_min)
    volume = _volume_block(df, cfg, interval_min)
    # VP
    touch_n = min(len(df), 120 if interval_min <= 15 else 60)
    vp = vpmod.vp_snapshot(candles, cfg, price, touch_candles=candles[-touch_n:])
    vp["rolling_24h"] = vpmod.rolling_vp(candles, cfg, price, int(round(interval_min * 60_000)))
    # divergences: rsi14 / macd hist / obv / cvd cumulative
    dc = cfg.get("divergence") or {}
    osc_map = {
        "rsi": momentum["_series"]["rsi14"],
        "macd_hist": momentum["_series"]["macd_hist"],
        "obv": volume["_series"]["obv"],
        "cvd": volume["_series"]["cvd_cum"],
    }
    divergences: List[dict] = []
    for name in dc.get("indicators", ["rsi", "macd_hist", "obv", "cvd"]):
        s = osc_map.get(name)
        if s is None:
            continue
        for d in divmod.detect_divergences(df["low"], df["high"], s, ts, name, cfg):
            divergences.append(d)
    # remove internal series
    momentum = {k: v for k, v in momentum.items() if not k.startswith("_")}
    volume = {k: v for k, v in volume.items() if not k.startswith("_")}
    patterns = _patterns(df, ts, cfg)
    events = _events(df, ts, {"trend": trend, "momentum": {**momentum, "_series": {"rsi14": osc_map["rsi"]}},
                              "volatility": volatility, "volume": {**volume, "_series": {"obv": osc_map["obv"]}}},
                     divergences, cfg, interval_min)
    return {
        "available": True, "interval": interval, "bars": len(df), "last_ts": ts[-1],
        "price": price_block,
        "trend": {k: v for k, v in trend.items() if k != "direction_hint"},
        "momentum": momentum,
        "volatility": volatility,
        "volume": volume,
        "vp": vp,
        "divergences": divergences,
        "patterns": patterns,
        "events": events,
        "_meta": {"atr": atr, "direction_hint": trend.get("direction_hint"), "n": len(df)},
    }
