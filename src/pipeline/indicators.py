"""纯技术指标函数（pipeline 自持，无策略/旧配置耦合）。

公式对齐旧实现（`market_regime.IndicatorEngine` / `volume_profile.MarketDataPreprocessor`），
新增 EMA / RSI / KDJ / CVD，供 Step 2 蒸馏使用。
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def atr(high: pd.Series, low: pd.Series, close: pd.Series, period: int = 14) -> pd.Series:
    """Average True Range（rolling mean，对齐旧 prepare_dataframe）。"""
    tr = pd.concat(
        [high - low, (high - close.shift()).abs(), (low - close.shift()).abs()],
        axis=1,
    ).max(axis=1)
    return tr.rolling(period).mean()


def ema(series: pd.Series, period: int) -> pd.Series:
    return series.ewm(span=period, adjust=False).mean()


def rsi(close: pd.Series, period: int = 14) -> pd.Series:
    delta = close.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / period, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / period, adjust=False).mean()
    flat = (gain <= 1e-15) & (loss <= 1e-15)
    rs = gain / (loss + 1e-12)
    out = 100 - 100 / (1 + rs)
    return out.where(~flat, 50.0)


def kdj(high: pd.Series, low: pd.Series, close: pd.Series,
        period: int = 9, k_smooth: int = 3, d_smooth: int = 3):
    """KDJ（RSV 的平滑 K/D/J）。返回 (k, d, j)。"""
    low_n = low.rolling(period).min()
    high_n = high.rolling(period).max()
    span = high_n - low_n
    rsv = ((close - low_n) / (span + 1e-12) * 100).where(span > 1e-15, 50.0)
    k = rsv.ewm(alpha=1 / k_smooth, adjust=False).mean()
    d = k.ewm(alpha=1 / d_smooth, adjust=False).mean()
    j = 3 * k - 2 * d
    return k, d, j


def bollinger(close: pd.Series, period: int = 20, std_dev: float = 2.0):
    """Bollinger Bands。返回 (upper, mid, lower, width)。"""
    mid = close.rolling(period).mean()
    std = close.rolling(period).std()
    upper = mid + std_dev * std
    lower = mid - std_dev * std
    return upper, mid, lower, upper - lower


def keltner(high: pd.Series, low: pd.Series, close: pd.Series,
            period: int = 20, multiplier: float = 1.5):
    """Keltner Channels（EMA 中心线 + ATR 通道）。返回 (upper, mid, lower, width)。"""
    mid = close.ewm(span=period, adjust=False).mean()
    a = atr(high, low, close, period)
    upper = mid + multiplier * a
    lower = mid - multiplier * a
    return upper, mid, lower, upper - lower


def efficiency_ratio(close: pd.Series, lookback: int = 20) -> pd.Series:
    """Signed Efficiency Ratio = 净位移 / 路径长度（旧 trend_intensity）。"""
    net = close.diff(lookback)
    path = close.diff().abs().rolling(lookback).sum()
    return net / (path + 1e-9)


def cvd_intensity_ratio(quote_volume: pd.Series, taker_buy_quote: pd.Series,
                        window: int = 48) -> pd.Series:
    """净吃单流强度 ∈ [-1, 1]：滚动 sum(net taker) / sum(quote volume)。"""
    net = 2 * taker_buy_quote - quote_volume
    num = net.rolling(window).sum()
    den = quote_volume.rolling(window).sum()
    return num / (den + 1e-12)


# ── Step 2 Observation 扩展指标（纯函数；不影响旧 feature/read 行为） ──────────

def macd(close: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9):
    """MACD。返回 (macd, signal, hist)。"""
    line = ema(close, fast) - ema(close, slow)
    sig = ema(line, signal)
    return line, sig, line - sig


def stochastic(high: pd.Series, low: pd.Series, close: pd.Series,
               k_period: int = 14, k_smooth: int = 3, d_smooth: int = 3):
    """Stochastic %K/%D（0..100）。返回 (k, d)。"""
    ll = low.rolling(k_period).min()
    hh = high.rolling(k_period).max()
    span = hh - ll
    raw = ((close - ll) / (span + 1e-12) * 100).where(span > 1e-15, 50.0)
    k = raw.ewm(alpha=1 / k_smooth, adjust=False).mean()
    d = k.ewm(alpha=1 / d_smooth, adjust=False).mean()
    return k, d


def adx(high: pd.Series, low: pd.Series, close: pd.Series, period: int = 14):
    """ADX / +DI / -DI（Wilder 平滑）。返回 (adx, plus_di, minus_di)。"""
    up = high.diff()
    dn = -low.diff()
    plus_dm = up.where((up > dn) & (up > 0), 0.0)
    minus_dm = dn.where((dn > up) & (dn > 0), 0.0)
    tr = pd.concat([high - low, (high - close.shift()).abs(), (low - close.shift()).abs()], axis=1).max(axis=1)
    atr_w = tr.ewm(alpha=1 / period, adjust=False).mean()
    pdi = 100 * plus_dm.ewm(alpha=1 / period, adjust=False).mean() / (atr_w + 1e-12)
    mdi = 100 * minus_dm.ewm(alpha=1 / period, adjust=False).mean() / (atr_w + 1e-12)
    dx = 100 * (pdi - mdi).abs() / (pdi + mdi + 1e-12)
    return dx.ewm(alpha=1 / period, adjust=False).mean(), pdi, mdi


def cci(high: pd.Series, low: pd.Series, close: pd.Series, period: int = 20) -> pd.Series:
    """Commodity Channel Index（±100 为超买/超卖参考；真窗口均值绝对偏差 MAD）。"""
    tp = (high + low + close) / 3.0
    ma = tp.rolling(period).mean()
    md = tp.rolling(period).apply(lambda x: float(np.abs(x - x.mean()).mean()), raw=True)
    return ((tp - ma) / (0.015 * md + 1e-12)).where(md > 1e-15, 0.0)


def williams_r(high: pd.Series, low: pd.Series, close: pd.Series, period: int = 14) -> pd.Series:
    """Williams %R（-100..0；<-80 超卖、>-20 超买）。"""
    hh = high.rolling(period).max()
    ll = low.rolling(period).min()
    span = hh - ll
    return (-100 * (hh - close) / (span + 1e-12)).where(span > 1e-15, -50.0)


def mfi(high: pd.Series, low: pd.Series, close: pd.Series, volume: pd.Series, period: int = 14) -> pd.Series:
    """Money Flow Index（0..100；量价加权 RSI）。"""
    tp = (high + low + close) / 3
    mf = tp * volume
    up = tp.diff() > 0
    dn = tp.diff() < 0
    pos = mf.where(up, 0.0).rolling(period).sum()
    neg = mf.where(dn, 0.0).rolling(period).sum()
    flat = (pos <= 1e-15) & (neg <= 1e-15)
    ratio = pos / (neg + 1e-12)
    return (100 - 100 / (1 + ratio)).where(~flat, 50.0)


def obv(close: pd.Series, volume: pd.Series) -> pd.Series:
    """On-Balance Volume。"""
    direction = close.diff().apply(lambda x: 1.0 if x > 0 else (-1.0 if x < 0 else 0.0))
    return (direction * volume.fillna(0)).cumsum()


def cmf(high: pd.Series, low: pd.Series, close: pd.Series, volume: pd.Series, period: int = 20) -> pd.Series:
    """Chaikin Money Flow ∈ [-1,1]。"""
    mfm = ((close - low) - (high - close)) / (high - low + 1e-12)
    mfv = mfm * volume.fillna(0)
    return mfv.rolling(period).sum() / (volume.fillna(0).rolling(period).sum() + 1e-12)


def vwap(high: pd.Series, low: pd.Series, close: pd.Series, volume: pd.Series, window: int) -> pd.Series:
    """滚动 VWAP（window 根 bar）。"""
    tp = (high + low + close) / 3
    pv = (tp * volume.fillna(0)).rolling(window).sum()
    v = volume.fillna(0).rolling(window).sum()
    return pv / (v + 1e-12)


def donchian(high: pd.Series, low: pd.Series, period: int = 20):
    """Donchian Channel。返回 (upper, mid, lower, width)。"""
    upper = high.rolling(period).max()
    lower = low.rolling(period).min()
    mid = (upper + lower) / 2
    return upper, mid, lower, upper - lower


def log_returns(close: pd.Series) -> pd.Series:
    import numpy as np
    return np.log(close / close.shift())


def linreg_stats(series: pd.Series, window: int):
    """最后 window 个有效值的线性回归 → (slope_per_bar, r2, n)。数据不足返回 (None, None, n)。"""
    import numpy as np
    s = series.dropna().tail(window)
    n = len(s)
    if n < 3:
        return None, None, n
    x = np.arange(n, dtype=float)
    y = s.to_numpy(dtype=float)
    slope, intercept = np.polyfit(x, y, 1)
    yhat = slope * x + intercept
    ss_res = float(((y - yhat) ** 2).sum())
    ss_tot = float(((y - y.mean()) ** 2).sum())
    r2 = 1.0 - ss_res / ss_tot if ss_tot > 0 else 1.0
    return float(slope), float(r2), n


def percentile_rank(series: pd.Series, value=None, lookback: int = 240):
    """value（默认最后一个有效值）在最近 lookback 个有效值中的百分位（0..100）。"""
    s = series.dropna().tail(lookback)
    if len(s) == 0:
        return None
    if value is None:
        value = s.iloc[-1]
    if value is None:
        return None
    return float((s <= value).sum()) / len(s) * 100.0


def zscore(series: pd.Series, value=None, lookback: int = 240):
    """value 在最近 lookback 个有效值中的 z-score（总体标准差）。"""
    s = series.dropna().tail(lookback)
    if len(s) < 2:
        return None
    if value is None:
        value = s.iloc[-1]
    if value is None:
        return None
    mu = float(s.mean()); sd = float(s.std(ddof=0))
    return (float(value) - mu) / sd if sd > 0 else None


def pivot_indices(series: pd.Series, left: int = 3, right: int = 3, mode: str = "high"):
    """局部极值点索引：mode=high（局部最大）/low（局部最小）。plateau 仅取最靠右的极值点。"""
    vals = series.to_numpy(dtype=float)
    n = len(vals)
    out = []
    for i in range(left, n - right):
        win = vals[i - left:i + right + 1]
        if np.isnan(win).any():
            continue
        v = vals[i]
        right_win = vals[i + 1:i + right + 1]
        if mode == "high" and v == win.max() and (right == 0 or (right_win < v).all()):
            out.append(i)
        elif mode == "low" and v == win.min() and (right == 0 or (right_win > v).all()):
            out.append(i)
    return out


def stoch_rsi(close: pd.Series, rsi_period: int = 14, stoch_period: int = 14,
              k_smooth: int = 3, d_smooth: int = 3):
    """Stochastic RSI（0..100）。返回 (k, d)。"""
    r = rsi(close, rsi_period)
    ll = r.rolling(stoch_period).min()
    hh = r.rolling(stoch_period).max()
    span = hh - ll
    raw = ((r - ll) / span.replace(0, np.nan) * 100.0).fillna(50.0)
    k = raw.ewm(alpha=1 / k_smooth, adjust=False).mean()
    d = k.ewm(alpha=1 / d_smooth, adjust=False).mean()
    return k, d
