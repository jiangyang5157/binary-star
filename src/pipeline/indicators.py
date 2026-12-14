"""纯技术指标函数（pipeline 自持，无策略/旧配置耦合）。

公式对齐旧实现（`market_regime.IndicatorEngine` / `volume_profile.MarketDataPreprocessor`），
新增 EMA / RSI / KDJ / CVD，供 Step 2 蒸馏使用。
"""
from __future__ import annotations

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
    rs = gain / (loss + 1e-12)
    return 100 - 100 / (1 + rs)


def kdj(high: pd.Series, low: pd.Series, close: pd.Series,
        period: int = 9, k_smooth: int = 3, d_smooth: int = 3):
    """KDJ（RSV 的平滑 K/D/J）。返回 (k, d, j)。"""
    low_n = low.rolling(period).min()
    high_n = high.rolling(period).max()
    rsv = (close - low_n) / (high_n - low_n + 1e-12) * 100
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
