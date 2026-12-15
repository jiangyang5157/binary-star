"""
Analyzer Module:
Mathematical and visual processing of raw market data.
- Volume Profile: Calculating support/resistance based on horizontal volume distribution.
- Chart Generator: Creating candlestick images with overlays for the AI analysis.

注意：``ChartGenerator`` 延迟导入（``__getattr__``）——它依赖 matplotlib/mplfinance，
而 volume_profile 是回测/特征/策略的常用依赖；之前 ``import src.analyzer.volume_profile``
会因为包 __init__ 把 matplotlib 整条链拉起来（冷启动/无字体缓存时可多花十几秒）。
"""
from .volume_profile import VolumeProfileAnalyzer

__all__ = ["VolumeProfileAnalyzer", "ChartGenerator"]


def __getattr__(name):
    if name == "ChartGenerator":
        from .chart_generator import ChartGenerator
        return ChartGenerator
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
