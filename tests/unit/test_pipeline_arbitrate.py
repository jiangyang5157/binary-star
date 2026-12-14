"""Step 5 仲裁 + 多策略集成测试。"""
from src.pipeline.arbitrate import arbitrate, read_direction
from src.pipeline.distill import FeaturePack
from src.pipeline.read import MarketRead
from src.strategies.base import LONG, SHORT, Action, MarketContext, OrderPlan, load_strategy


def _action(strategy_id, direction, rr_entry, rr_tp, rr_sl, kind="limit"):
    order = OrderPlan(direction=direction, kind=kind,
                      entry=rr_entry, tp=rr_tp, sl=rr_sl)
    return Action(strategy_id=strategy_id, direction=direction, order=order)


def _pack(price=100.0, atr=4.0, micro_poc=97.0, micro_vah=103.0, micro_val=90.0,
          macro_poc=95.0, macro_vah=120.0, macro_val=80.0):
    return FeaturePack(
        symbol="XAUTUSDT", distilled_at="",
        macro={"indicators": {"atr": atr},
               "structure": {"poc": macro_poc, "vah": macro_vah, "val": macro_val, "hvn": [], "lvn": []}},
        micro={"last": {"close": price}, "indicators": {"atr": atr},
               "structure": {"poc": micro_poc, "vah": micro_vah, "val": micro_val}},
        regime={}, derived={},
    )


# ── arbitrate unit ──────────────────────────────────────────────────────

def test_read_direction():
    assert read_direction(MarketRead("RANGE", "LONG_LIMIT", "")) == LONG
    assert read_direction(MarketRead("RANGE", "SHORT_MARKET", "")) == SHORT
    assert read_direction(MarketRead("RANGE", "HOLD", "")) is None


def test_arbitrate_picks_highest_rr():
    actions = [
        _action("a", LONG, 100, 110, 95),   # rr = 2.0
        _action("b", LONG, 100, 120, 95),   # rr = 4.0
        _action("c", LONG, 100, 105, 95),   # rr = 1.0
    ]
    best = arbitrate(actions, MarketRead("RANGE", "LONG_LIMIT", ""))
    assert best.strategy_id == "b"


def test_arbitrate_drops_hold_and_opposite_direction():
    actions = [
        Action.hold("h"),
        _action("short", SHORT, 100, 90, 105),  # 反向，丢弃
        _action("long", LONG, 100, 110, 95),
    ]
    best = arbitrate(actions, MarketRead("RANGE", "LONG_LIMIT", ""))
    assert best.strategy_id == "long"


def test_arbitrate_none_when_hold_or_no_candidates():
    assert arbitrate([_action("a", LONG, 100, 110, 95)], MarketRead("RANGE", "HOLD", "")) is None
    assert arbitrate([], MarketRead("RANGE", "LONG_LIMIT", "")) is None


# ── multi-strategy integration ─────────────────────────────────────────

def _ctx(pack, macro, micro):
    return MarketContext(symbol="XAUTUSDT", raw=None, features=pack,
                         read=MarketRead(macro, micro, "synthetic"))


def test_trend_context_only_vp_structure_trades():
    vp = load_strategy("vp_structure")
    vf = load_strategy("value_fade")
    ctx = _ctx(_pack(), "TREND_UP", "LONG_LIMIT")
    vp_action, vf_action = vp.evaluate(ctx), vf.evaluate(ctx)
    assert not vp_action.is_hold
    assert vf_action.is_hold
    best = arbitrate([vp_action, vf_action], ctx.read)
    assert best.strategy_id == "vp_structure"


def test_range_context_only_value_fade_trades():
    vp = load_strategy("vp_structure")
    vf = load_strategy("value_fade")
    ctx = _ctx(_pack(price=92.0, macro_poc=100.0, macro_vah=110.0, macro_val=90.0), "RANGE", "LONG_LIMIT")
    vp_action, vf_action = vp.evaluate(ctx), vf.evaluate(ctx)
    assert vp_action.is_hold
    assert not vf_action.is_hold
    best = arbitrate([vp_action, vf_action], ctx.read)
    assert best.strategy_id == "value_fade"
