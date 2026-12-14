import pytest

"""Backtest：纸面成交模拟 + 回放器单元测试（合成数据）。"""
from src.backtest.read import stub_read
from src.backtest.runner import run_backtest, summarize
from src.backtest.simulator import simulate_order
from src.pipeline.data import Candle
from src.pipeline.distill import FeaturePack
from src.pipeline.read import MarketRead
from src.strategies.base import LONG, Action, OrderPlan


def _bar(open_, high, low, close, t=0):
    return Candle(open_time=t, open=open_, high=high, low=low, close=close,
                  volume=1.0, close_time=t + 1)


def test_limit_no_fill():
    r = simulate_order(OrderPlan("LONG", "limit", 100, 110, 95), [_bar(101, 102, 101.5, 101.8)])
    assert not r.filled and r.exit_reason == "no_fill"


def test_limit_fill_tp():
    bars = [_bar(101, 102, 99, 101, 0), _bar(101, 111, 100, 110, 1)]
    r = simulate_order(OrderPlan("LONG", "limit", 100, 110, 95), bars)
    assert r.filled and r.exit_reason == "tp" and r.pnl_r > 0


def test_limit_fill_sl():
    bars = [_bar(101, 102, 99, 101, 0), _bar(99, 100, 94, 95, 1)]
    r = simulate_order(OrderPlan("LONG", "limit", 100, 110, 95), bars)
    assert r.filled and r.exit_reason == "sl" and r.pnl_r < 0


def test_short_limit_tp():
    bars = [_bar(104, 106, 103, 105, 0), _bar(105, 105.5, 99, 100, 1)]
    r = simulate_order(OrderPlan("SHORT", "limit", 105, 100, 108), bars)
    assert r.filled and r.exit_reason == "tp" and r.pnl_r > 0


def test_market_fills_at_entry():
    r = simulate_order(OrderPlan("LONG", "market", 100, 110, 95), [_bar(100, 111, 99, 110)])
    assert r.filled and r.bars_to_fill == 0


def _candles(n, interval_ms, slope=0.05):
    out = []
    for i in range(n):
        base = 100 + i * slope
        out.append(Candle(
            open_time=i * interval_ms, open=base, high=base + 0.5, low=base - 0.5,
            close=base + 0.2, volume=100.0, close_time=i * interval_ms + interval_ms - 1,
            quote_volume=100 * base, taker_buy_quote=60 * base,
        ))
    return out


class _AlwaysLong:
    id = "fake"
    version = "v1"

    def evaluate(self, ctx):
        price = ctx.features.micro["last"]["close"]
        order = OrderPlan(direction=LONG, kind="market", entry=price,
                          tp=price * 1.02, sl=price * 0.99)
        return Action(strategy_id="fake", direction=LONG, order=order, strategy_version="v1")


def test_run_backtest_records_trades(tmp_path):
    macro = _candles(260, 3600_000)
    micro = _candles(1040, 900_000)
    trades = run_backtest(
        "XAUTUSDT", macro, micro, [_AlwaysLong()],
        lambda features: MarketRead("TREND_UP", "LONG_MARKET", "test"),
        warmup=900, step=70,
    )
    assert len(trades) >= 1
    summary = summarize(trades)
    assert summary["orders"] >= 1
    assert "by_strategy" in summary
    from src.backtest.runner import persist_backtest
    base = persist_backtest(trades, summary, "XAUTUSDT", {"data": {"root": str(tmp_path)}})
    assert (base / "trades.json").exists()
    assert (base / "summary.json").exists()


def test_stub_read_returns_valid_enums():
    pack = FeaturePack(
        symbol="XAUTUSDT", distilled_at="",
        macro={"indicators": {"trend_intensity": 0.6}, "structure": {"poc": 100.0}},
        micro={"last": {"close": 101.0}},
        regime={"IS_TREND": True}, derived={},
    )
    read = stub_read(pack)
    assert read.macro == "TREND_UP" and read.micro == "LONG_LIMIT"


def test_feature_cache_roundtrip(tmp_path):
    from src.backtest.features import load_or_build

    macro = _candles(260, 3600_000)
    micro = _candles(1040, 900_000)
    cfg = {"data": {"root": str(tmp_path)}}
    d1 = load_or_build("XAUTUSDT", cfg, macro, micro, step=70, warmup=900)
    d2 = load_or_build("XAUTUSDT", cfg, macro, micro, step=70, warmup=900)
    assert len(d1) > 0
    assert len(d1) == len(d2)
    assert d1[0].timestamp == d2[0].timestamp
    assert d1[0].features.symbol == "XAUTUSDT"


def test_fetch_history_window_is_stable(tmp_path):
    from src.backtest.data import fetch_history
    from src.backtest.history import merge_candles

    cfg = {"data": {"root": str(tmp_path), "quote_currency": "USDT",
                    "timeframes": {"macro": {"interval": "1h"}, "micro": {"interval": "15m"}}},
           "network": {"binance": {}}}
    merge_candles("XAUTUSDT", "1h", _candles(50, 3600_000), cfg)
    merge_candles("XAUTUSDT", "15m", _candles(200, 900_000), cfg)
    _, _, micro_a = fetch_history("XAUTUSDT", cfg=cfg, days=2, refresh=False)
    _, _, micro_b = fetch_history("XAUTUSDT", cfg=cfg, days=2, refresh=False)
    assert [c.open_time for c in micro_a] == [c.open_time for c in micro_b]


def test_features_key_ignores_distilled_at():
    """重建特征（distilled_at 变）不应让 read 缓存失联。"""
    from src.backtest.llm_compare import _features_key
    from src.pipeline.distill import FeaturePack

    a = FeaturePack(symbol="X", distilled_at="2026-01-01T00:00:00",
                    macro={}, micro={}, regime={}, derived={})
    b = FeaturePack(symbol="X", distilled_at="2026-01-02T00:00:00",
                    macro={}, micro={}, regime={}, derived={})
    assert _features_key(a) == _features_key(b)


def test_build_audit_per_strategy(tmp_path):
    from src.backtest.audit import build_audit
    from src.backtest.features import load_or_build

    macro = _candles(260, 3600_000)
    micro = _candles(1040, 900_000)
    cfg = {"data": {"root": str(tmp_path)}}
    decisions = load_or_build("XAUTUSDT", cfg, macro, micro, step=70, warmup=900)
    report = build_audit("XAUTUSDT", macro, micro, decisions, [_AlwaysLong()],
                         lambda f: MarketRead("TREND_UP", "LONG_MARKET", "t"), cfg=cfg)
    assert report["decisions"] == len(decisions)
    assert "fake" in report["by_strategy"]
    assert report["by_strategy"]["fake"]["strategy_version"] == "v1"


def test_patch_config_value_preserves_comment(tmp_path):
    from src.backtest.evolve import patch_config_value

    path = tmp_path / "c.yaml"
    path.write_text("a: 1\nstructural_buffer_atr: 0.75  # note\nb: 2\n", encoding="utf-8")
    assert patch_config_value(path, "structural_buffer_atr", 2.5)
    assert "structural_buffer_atr: 2.5  # note" in path.read_text(encoding="utf-8")


def test_fitness_requires_min_fills():
    from src.backtest.evolve import _fitness

    assert _fitness({"fills": 3, "total_r": 10.0}, 5) == float("-inf")
    assert _fitness({"fills": 5, "total_r": 10.0}, 5) == 10.0


def test_simulator_records_mae_mfe():
    bars = [_bar(101, 102, 99, 101, 0), _bar(99, 111, 94, 110, 1)]
    r = simulate_order(OrderPlan("LONG", "limit", 100, 110, 95), bars)
    assert r.exit_reason == "sl"
    assert r.mae_r == pytest.approx(6 / 5, abs=0.01)     # entry 100 -> low 94
    assert r.mfe_r == pytest.approx(11 / 5, abs=0.01)    # entry 100 -> high 111


def test_exit_policy_trailing_and_breakeven():
    from src.execution.exit_policy import ExitPolicyConfig, ExitState, step

    cfg = ExitPolicyConfig(breakeven_r=1.0, trail_start_r=1.0, trail_distance_r=1.0, partial_tp=[])
    state = ExitState(direction="LONG", entry=100.0, risk=5.0, sl=95.0, tp=120.0,
                      best=100.0, worst=100.0)
    res = step(state, _bar(100, 115, 99, 114), cfg, fee=0.0)
    assert not res.exited
    # 3R 有利：trailing SL = 115 - 1R(5) = 110（覆盖 breakeven 的 100）
    assert state.sl == pytest.approx(110.0)


def test_exit_policy_partial_tp():
    from src.execution.exit_policy import ExitPolicyConfig, ExitState, step

    cfg = ExitPolicyConfig(breakeven_r=1.0, trail_start_r=0.0, trail_distance_r=0.0,
                           partial_tp=[(2.0, 0.5)])
    state = ExitState(direction="LONG", entry=100.0, risk=5.0, sl=95.0, tp=200.0,
                      best=100.0, worst=100.0)
    res = step(state, _bar(100, 111, 100, 110), cfg, fee=0.0)
    assert res.partial_qty == pytest.approx(0.5)
    assert state.qty == pytest.approx(0.5)


def test_audit_signature_shape_and_stability():
    """Audit 输入指纹：策略版本 + exit 参数 + 数据集大小 + 窗口起点，且确定性。"""
    from src.backtest.audit import current_signature, is_up_to_date

    sig = current_signature("XAUTUSDT", ["vp_trend", "vp_range"])
    assert set(sig) >= {"strategies", "exit_policy", "reads", "window_start"}
    assert set(sig["strategies"]) == {"vp_trend", "vp_range"}
    assert sig == current_signature("XAUTUSDT", ["vp_trend", "vp_range"])
    up, latest = is_up_to_date("XAUTUSDT", ["vp_trend", "vp_range"])
    assert isinstance(up, bool)


def test_incremental_audit_recomputes_when_future_bars_grow(tmp_path):
    """未来数据不足时 outcome 不能算终局；补足后要重算（不能因 key 相同而跳过）。"""
    import json
    from src.backtest.audit import build_audit
    from src.backtest.features import load_or_build

    macro = _candles(260, 3600_000)
    micro = _candles(1040, 900_000)
    cfg = {"data": {"root": str(tmp_path)}}

    def _reasons(rec):
        return [((v or {}).get("result") or {}).get("exit_reason")
                for v in (rec.get("trades") or {}).values() if v]

    # 只给到 930 根 → index=900 的决策点只有 29 根未来 bar：成交后到数据末尾还没碰 TP/SL → open（未决）
    short = load_or_build("XAUTUSDT", cfg, macro, micro[:930], step=70, warmup=900)
    build_audit("XAUTUSDT", macro, micro[:930], short, [_AlwaysLong()],
                lambda f: MarketRead("TREND_UP", "LONG_MARKET", "t"), cfg=cfg)
    out = tmp_path / "XAUTUSDT" / "audit" / "outcomes.jsonl"
    rec_short = {json.loads(l)["key"]: json.loads(l) for l in out.read_text().splitlines() if l.strip()}
    assert any("open" in _reasons(r) and r.get("resolved") is False for r in rec_short.values())

    # 补足未来数据（1040 根）再 audit → 同 key 也要重算（open → tp，resolved）
    full = load_or_build("XAUTUSDT", cfg, macro, micro, step=70, warmup=900)
    build_audit("XAUTUSDT", macro, micro, full, [_AlwaysLong()],
                lambda f: MarketRead("TREND_UP", "LONG_MARKET", "t"), cfg=cfg)
    recs = {}
    for l in out.read_text().splitlines():
        if l.strip():
            r = json.loads(l)
            recs[r["key"]] = r
    same_key = set(rec_short) & set(recs)
    assert same_key
    for k in same_key:
        assert recs[k]["resolved"] is True and "open" not in _reasons(recs[k])
        assert recs[k]["fwd"] > rec_short[k]["fwd"]


def test_post_fill_runs_until_sl_tp_or_open():
    """成交后不设固定超时：到数据末尾都没碰 TP/SL → open（不是 timeout）。"""
    bars = [_bar(101, 102, 100.5, 101, 0), _bar(101, 102, 100.5, 101, 1),
            _bar(101, 102, 100.5, 101, 2)]
    r = simulate_order(OrderPlan("LONG", "market", 101, 120, 90), bars)
    assert r.filled and r.exit_reason == "open"
    assert r.pnl_r is None and r.exit_price is None and r.bars_held == 3


def test_pending_timeout_from_macro_config():
    """pending 窗口 = pending_timeout_macro_bars × (macro/micro 周期比)；当前 2×4=8 根。"""
    from src.execution.exit_policy import pending_fill_window, pending_timeout_minutes
    assert pending_fill_window() == 8
    assert pending_timeout_minutes() == 120
