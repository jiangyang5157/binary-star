"""策略插件契约 + VP 策略单元测试。"""
from src.pipeline.distill import FeaturePack
from src.pipeline.read import MarketRead
from src.strategies.base import LONG, SHORT, MarketContext, load_strategy, load_strategy_config


def _vp_cfg():
    """当前 vp_trend 配置（测试随「应用采纳」改配置而自适应，不硬编码 macro/1.2 等值）。"""
    return load_strategy_config("vp_trend")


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
    strat = load_strategy("vp_trend")
    assert strat.id == "vp_trend"


def test_vp_long_limit_order():
    cfg = _vp_cfg()
    strat = load_strategy("vp_trend")
    action = strat.evaluate(_ctx(_pack(), "TREND_UP", "LONG_LIMIT"))
    assert action.direction == LONG
    assert action.order is not None
    assert action.order.kind == "limit"
    assert action.order.entry == 97.0   # micro 结构（不是 macro 的 95）
    assert action.order.tp == (120.0 if cfg.get("target_source") == "macro" else 103.0)  # macro 大目标 / micro 近目标
    assert action.order.sl < action.order.entry < action.order.tp
    assert action.order.rr >= float(cfg.get("min_rr", 1.2))


def test_vp_short_limit_order():
    cfg = _vp_cfg()
    strat = load_strategy("vp_trend")
    pack = _pack(price=100.0, atr=4.0, micro_poc=90.0, micro_vah=103.0, micro_val=85.0,
                 macro_poc=95.0, macro_vah=120.0, macro_val=80.0)
    action = strat.evaluate(_ctx(pack, "TREND_DOWN", "SHORT_LIMIT"))
    assert action.direction == SHORT
    assert action.order is not None
    assert action.order.entry == 103.0  # micro 最近阻力
    assert action.order.tp == (95.0 if cfg.get("target_source") == "macro" else 90.0)  # macro 下方目标 / micro 近目标
    assert action.order.entry > action.order.tp
    assert action.order.sl > action.order.entry


def test_vp_market_entry():
    cfg = _vp_cfg()
    strat = load_strategy("vp_trend")
    action = strat.evaluate(_ctx(_pack(), "TREND_UP", "LONG_MARKET"))
    # 追单：entry=现价；TP 按 target_source（macro 大目标 / micro 近目标）；SL = entry - buffer×ATR
    sl = 100.0 - float(cfg.get("structural_buffer_atr", 0.75)) * 4.0
    tp = 120.0 if cfg.get("target_source") == "macro" else 103.0
    rr = (tp - 100.0) / (100.0 - sl)
    if rr < float(cfg.get("min_rr", 1.2)):
        # 当前配置（如 target_source=micro + 宽止损 + 高 min_rr）下 RR 不足 → 策略自校验拒绝为 HOLD
        assert action.is_hold
        assert "self-validation" in str((action.meta or {}).get("reason", ""))
    else:
        assert action.direction == LONG
        assert action.order is not None
        assert action.order.kind == "market"
        assert abs(action.order.entry - 100.0) < 1e-9


def test_vp_holds():
    strat = load_strategy("vp_trend")
    assert strat.evaluate(_ctx(_pack(), "TREND_UP", "HOLD")).is_hold
    assert strat.evaluate(_ctx(_pack(), "CHAOS", "LONG_LIMIT")).is_hold
    assert strat.evaluate(_ctx(_pack(), "COILING", "LONG_LIMIT")).is_hold
    assert strat.evaluate(_ctx(_pack(), "TREND_DOWN", "LONG_LIMIT")).is_hold
    # no structure anchors at all → HOLD
    empty = FeaturePack(symbol="XAUTUSDT", distilled_at="",
                        macro={"indicators": {"atr": 4.0}, "structure": {}},
                        micro={"last": {"close": 100.0}}, regime={}, derived={})
    assert strat.evaluate(_ctx(empty, "TREND_UP", "LONG_LIMIT")).is_hold
