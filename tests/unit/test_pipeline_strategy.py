"""策略插件契约 + VP 策略单元测试。"""
from src.pipeline.distill import FeaturePack
from src.pipeline.read import MarketRead
from src.strategies.base import LONG, SHORT, MarketContext, load_strategy


def _pack(price=100.0, atr=4.0, micro_poc=97.0, micro_vah=103.0, micro_val=90.0,
          macro_poc=95.0, macro_vah=120.0, macro_val=80.0):
    """micro 结构用于入场锚点，macro 结构用于大目标。"""
    return FeaturePack(
        symbol="XAUTUSDT", distilled_at="",
        macro={"indicators": {"atr": atr},
               "structure": {"poc": macro_poc, "vah": macro_vah, "val": macro_val, "hvn": [], "lvn": []}},
        micro={"last": {"close": price}, "indicators": {"atr": atr},
               "structure": {"poc": micro_poc, "vah": micro_vah, "val": micro_val}},
        regime={}, derived={},
    )


def _ctx(features, macro, micro):
    return MarketContext(
        symbol="XAUTUSDT", raw=None, features=features,
        read=MarketRead(macro, micro, "synthetic"),
    )


def test_loader_builds_vp_strategy():
    strat = load_strategy("vp_structure")
    assert strat.id == "vp_structure"


def test_vp_long_limit_order():
    strat = load_strategy("vp_structure")
    action = strat.evaluate(_ctx(_pack(), "TREND_UP", "LONG_LIMIT"))
    assert action.direction == LONG
    assert action.order is not None
    assert action.order.kind == "limit"
    assert action.order.entry == 97.0   # micro 结构（不是 macro 的 95）
    assert action.order.tp == 120.0     # macro 大目标
    assert action.order.sl < action.order.entry < action.order.tp
    assert action.order.rr >= 1.2


def test_vp_short_limit_order():
    strat = load_strategy("vp_structure")
    pack = _pack(price=100.0, atr=4.0, micro_poc=90.0, micro_vah=103.0, micro_val=85.0,
                 macro_poc=95.0, macro_vah=120.0, macro_val=80.0)
    action = strat.evaluate(_ctx(pack, "TREND_DOWN", "SHORT_LIMIT"))
    assert action.direction == SHORT
    assert action.order is not None
    assert action.order.entry == 103.0  # micro 最近阻力
    assert action.order.tp == 95.0      # macro 最近下方目标
    assert action.order.entry > action.order.tp
    assert action.order.sl > action.order.entry


def test_vp_market_entry():
    strat = load_strategy("vp_structure")
    action = strat.evaluate(_ctx(_pack(), "TREND_UP", "LONG_MARKET"))
    assert action.direction == LONG
    assert action.order is not None
    assert action.order.kind == "market"
    assert abs(action.order.entry - 100.0) < 1e-9


def test_vp_holds():
    strat = load_strategy("vp_structure")
    assert strat.evaluate(_ctx(_pack(), "TREND_UP", "HOLD")).is_hold
    assert strat.evaluate(_ctx(_pack(), "CHAOS", "LONG_LIMIT")).is_hold
    assert strat.evaluate(_ctx(_pack(), "COILING", "LONG_LIMIT")).is_hold
    assert strat.evaluate(_ctx(_pack(), "TREND_DOWN", "LONG_LIMIT")).is_hold
    # no structure anchors at all → HOLD
    empty = FeaturePack(symbol="XAUTUSDT", distilled_at="",
                        macro={"indicators": {"atr": 4.0}, "structure": {}},
                        micro={"last": {"close": 100.0}}, regime={}, derived={})
    assert strat.evaluate(_ctx(empty, "TREND_UP", "LONG_LIMIT")).is_hold
