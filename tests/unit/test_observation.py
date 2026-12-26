"""Step 2 Observation v1：结构/分组/levels/divergences/positioning/质量/内容寻址/round-trip。"""
from __future__ import annotations

import datetime as dt
import json
import math

import pytest
from pathlib import Path

from src.pipeline.data import load_system_config
from src.pipeline.observation import build_observation, load_observation_config, observation_config_hash
from src.stages import observation as obs_stage
from src.store import artifacts, manifest
from src.store.history import window_at
from src.store.io import write_jsonl
from src.store.paths import derived_path, klines_path

SYM = "BTCUSDT"
TS = int(dt.datetime(2026, 12, 15, 12, 0, tzinfo=dt.timezone.utc).timestamp() * 1000)
M15, H1, HOUR, DAY = 900_000, 3_600_000, 3_600_000, 86_400_000


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    for k in ("TIMEFRAME_PROFILE", "DATA_ROOT", "BINARY_STAR_PROFILE", "BINARY_STAR_DATA_ROOT"):
        monkeypatch.delenv(k, raising=False)
    yield


def _cfg(tmp_path):
    cfg = load_system_config()
    return {**cfg, "data": {**cfg["data"], "root": str(tmp_path)}}


def _bar(t, o, h, l, c, vol=100.0, taker_ratio=0.55):
    qv = vol * c
    return {"open_time": int(t), "open": o, "high": h, "low": l, "close": c, "volume": vol,
            "close_time": int(t) + M15 - 1, "quote_volume": qv, "trades": 100,
            "taker_buy_base": vol * taker_ratio, "taker_buy_quote": qv * taker_ratio}


def _root(tmp_path, *, with_extras=True):
    cfg = _cfg(tmp_path)
    manifest.ensure_manifest(SYM, cfg)
    # micro 15m：260 bars（60h 窗口 + 余量），最后 open_time = TS
    micro = []
    for i in range(260):
        t = TS - (259 - i) * M15
        base = 59000 + i * 3.0 + math.sin(i / 8.0) * 120
        # 末端制造上影/回落，保证 pattern/divergence 逻辑有输入
        o = base; c = base + (6 if i % 2 == 0 else -4); h = max(o, c) + 8; l = min(o, c) - 6
        micro.append(_bar(t, o, h, l, c, vol=100 + (i % 5) * 20, taker_ratio=0.52 + 0.06 * math.sin(i / 9.0)))
    write_jsonl(klines_path(SYM, "15m", cfg), micro)
    # macro 1h：350 bars，末尾 open_time = TS - 1h（macro 须已收盘）
    macro = []
    for i in range(350):
        t = TS - H1 - (349 - i) * H1
        base = 58500 + i * 2.0 + math.sin(i / 10.0) * 200
        o = base; c = base + (10 if i % 2 == 0 else -8); h = max(o, c) + 20; l = min(o, c) - 18
        b = _bar(t, o, h, l, c, vol=1000 + (i % 4) * 150, taker_ratio=0.53 + 0.05 * math.sin(i / 7.0))
        b["close_time"] = t + H1 - 1
        macro.append(b)
    write_jsonl(klines_path(SYM, "1h", cfg), macro)
    # derived：OI/LS/taker/top 小时序列 200h；funding 8h；截止 TS
    def hour_range(hours):
        return [TS - (hours - 1 - i) * HOUR for i in range(hours)]
    hourly = hour_range(200)
    write_jsonl(derived_path(SYM, "open_interest", cfg),
                [{"ts": t, "open_interest": 90000 + i * 50 + (i % 10) * 20} for i, t in enumerate(hourly)])
    write_jsonl(derived_path(SYM, "long_short_ratio", cfg),
                [{"ts": t, "long_short_ratio": 1.1 + 0.4 * math.sin(i / 15.0)} for i, t in enumerate(hourly)])
    if with_extras:
        write_jsonl(derived_path(SYM, "taker_long_short_ratio", cfg),
                    [{"ts": t, "long_short_ratio": 1.05 + 0.2 * math.sin(i / 9.0)} for i, t in enumerate(hourly)])
        write_jsonl(derived_path(SYM, "top_long_short_accounts", cfg),
                    [{"ts": t, "long_short_ratio": 1.3 + 0.3 * math.cos(i / 11.0)} for i, t in enumerate(hourly)])
    write_jsonl(derived_path(SYM, "funding_rate", cfg),
                [{"ts": TS - (60 - i) * 8 * HOUR, "funding_rate": 0.0001 if i % 3 else -0.0002} for i in range(61)])
    return cfg


def _add_peer(tmp_path):
    """写 XAUTUSDT peer klines（BTC 的缩放/相关序列），供跨品种相关/比值测试。"""
    cfg = _cfg(tmp_path)
    manifest.ensure_manifest("XAUTUSDT", cfg)
    micro = []
    for i in range(260):
        t = TS - (259 - i) * M15
        base = 3600 + i * 0.18 + math.sin(i / 8.0 + 0.4) * 7.5
        o = base; c = base + (0.35 if i % 2 == 0 else -0.25); h = max(o, c) + 0.5; l = min(o, c) - 0.4
        b = _bar(t, o, h, l, c, vol=500 + (i % 5) * 40, taker_ratio=0.5)
        micro.append(b)
    write_jsonl(klines_path("XAUTUSDT", "15m", cfg), micro)
    macro = []
    for i in range(350):
        t = TS - H1 - (349 - i) * H1
        base = 3580 + i * 0.12 + math.sin(i / 10.0 + 0.4) * 12
        o = base; c = base + (0.6 if i % 2 == 0 else -0.5); h = max(o, c) + 1.2; l = min(o, c) - 1.0
        b = _bar(t, o, h, l, c, vol=2000 + (i % 4) * 100, taker_ratio=0.5)
        b["close_time"] = t + H1 - 1
        macro.append(b)
    write_jsonl(klines_path("XAUTUSDT", "1h", cfg), macro)
    return cfg


def _assert_finite(x):
    if isinstance(x, dict):
        for v in x.values(): _assert_finite(v)
    elif isinstance(x, list):
        for v in x: _assert_finite(v)
    elif isinstance(x, float):
        assert math.isfinite(x), x


def test_build_observation_groups_and_fields(tmp_path):
    cfg = _root(tmp_path)
    rec = obs_stage.build_observation_artifact(SYM, TS, cfg)
    assert rec is not None
    assert rec["schema"] == "observation/v1" and rec["schema_version"] == 1
    assert rec["symbol"] == SYM and rec["ts"] == TS
    assert rec["key"] and rec["stage"] == "observation"
    assert set(rec["timeframes"]) == {"micro", "macro"}
    for tfname, iv in (("micro", "15m"), ("macro", "1h")):
        t = rec["timeframes"][tfname]
        assert t["available"] is True and t["interval"] == iv
        assert set(t["trend"]["ema"]) == {"8", "21", "55", "200"}
        assert set(t["momentum"]["rsi"]) == {"7", "14", "21"}
        assert t["trend"]["ema"]["8"]["value"] is not None
        assert "macd" in t["momentum"] and t["momentum"]["stochastic"]["k"] is not None
        assert t["volatility"]["atr"]["value"] > 0 and "bollinger" in t["volatility"]
        assert t["volume"]["cvd"]["ratio"] and "vwap" in t["volume"]
        assert t["vp"]["available"] and t["vp"]["poc"] is not None
        assert isinstance(t["divergences"], list) and isinstance(t["patterns"], list) and isinstance(t["events"], list)
        assert set(t["momentum"]["stoch_rsi"]) >= {"k", "d", "zone", "state"}
        assert "utc_day" in t["volume"]["vwap"] and "session" in t["volume"]["vwap"]
        assert "market_structure" in t["trend"] and "bias" in t["trend"]["market_structure"]
        assert t["vp"]["rolling_24h"]["available"] is True
    assert rec["levels"]["price"] > 0
    for b in rec["levels"]["support"]:
        assert b["side"] == "support" and b["high"] < rec["levels"]["price"] and b["dist_atr"] >= 0
    for b in rec["levels"]["resistance"]:
        assert b["side"] == "resistance" and b["low"] > rec["levels"]["price"] and b["dist_atr"] >= 0
    if rec["levels"]["nearest_support"]:
        assert rec["levels"]["nearest_support"] == rec["levels"]["support"][0]
    assert rec["levels"]["prior_day"] is not None and rec["levels"]["prior_day"]["high"] > rec["levels"]["prior_day"]["low"]
    assert rec["levels"]["prior_day"]["vwap"] is not None
    fib = rec["levels"]["fibonacci"]
    assert fib and fib["basis"] in ("up", "down") and fib["retracements"]
    rnd = rec["levels"]["round_numbers"]
    assert rnd and rnd["levels"]
    assert rec["levels"]["bands_total"] > 0
    p = rec["positioning"]
    assert p["open_interest"]["available"] and p["open_interest"]["delta_pct"]["24h"] is not None
    assert p["long_short_ratio"]["available"] and p["long_short_ratio"]["z_168h"] is not None
    assert p["taker_long_short_ratio"]["available"] and p["top_long_short_accounts"]["available"]
    assert p["funding_rate"]["available"] and p["liquidations"]["available"] is False
    assert p["oi_price_regime"] != "unavailable"
    le = rec["liquidation_estimates"]
    assert le["available"] is True and le["estimated"] is True
    assert le["method"] == "synthetic_leverage_clusters_v1"
    assert set(le) >= {"counts", "long_liquidation", "short_liquidation", "reason"}
    assert rec["quality"]["derived"]["liquidation_estimates"] is True
    assert rec["regime"]["flags"] and rec["regime"]["cross_timeframe"]["trend_alignment"]
    assert rec["regime"]["labels"]
    assert rec["quality"]["ok"] is True
    assert "liquidations" in rec["quality"]["missing"]
    # 无 peer 时 cross 明确不可用（不阻塞）
    assert rec["cross_asset"]["peers"][0]["available"] is False
    assert "micro" in rec["params"] or rec["params"]
    # JSON-safe / 无 NaN/Inf
    _assert_finite(rec)
    json.dumps(rec, allow_nan=False)


def test_observation_key_reuse_roundtrip_and_isolation(tmp_path):
    cfg = _root(tmp_path)
    rec = obs_stage.build_observation_artifact(SYM, TS, cfg)
    key = rec["key"]
    # 幂等：重复 build 复用同一 key/内容；不写旧 feature/read/decision
    rec2 = obs_stage.build_observation_artifact(SYM, TS, cfg)
    assert rec2["key"] == key and rec2["created_at"] == rec["created_at"]
    loaded = artifacts.load_artifact("observation", SYM, TS, key, cfg)
    assert loaded is not None and loaded["key"] == key
    assert artifacts.load_artifact("feature", SYM, TS, key, cfg) is None
    assert not (tmp_path / SYM / "feature").exists()
    # 配置变更 → 新版本/key
    cfg2 = load_observation_config()
    cfg2["trend"]["ema_periods"] = [8, 21, 55]
    assert observation_config_hash(cfg2) != rec["version"]["config_hash"]
    rec3 = obs_stage.build_observation_artifact(SYM, TS, cfg, obs_cfg=cfg2)
    assert rec3["key"] != key and rec3["version"]["config_hash"] == observation_config_hash(cfg2)


def test_optional_derived_missing_is_graceful(tmp_path):
    cfg = _root(tmp_path, with_extras=False)
    rec = obs_stage.build_observation_artifact(SYM, TS, cfg)
    assert rec is not None and rec["quality"]["ok"] is True
    p = rec["positioning"]
    assert p["taker_long_short_ratio"]["available"] is False
    assert p["top_long_short_accounts"]["available"] is False
    assert p["open_interest"]["available"] is True
    assert "taker_long_short_ratio" in rec["quality"]["missing"]
    assert rec["regime"]["flags"]["optional_derived_missing"] is True
    assert rec["quality"]["derived"]["liquidations"] is False
    assert rec["liquidation_estimates"]["available"] is False
    assert rec["liquidation_estimates"]["reason"] == "missing_taker_long_short_ratio"


def test_cross_asset_structure_fib_round_and_peer_key(tmp_path):
    cfg = _root(tmp_path)
    _add_peer(tmp_path)
    rec = obs_stage.build_observation_artifact(SYM, TS, cfg)
    ca = rec["cross_asset"]
    assert ca["available"] is True and ca["peers"][0]["symbol"] == "XAUTUSDT"
    peer = ca["peers"][0]
    assert peer["available"] is True and peer["ratio"] > 0 and peer["peer_price"] > 0
    c24 = peer["correlation"]["micro"]["24h"]
    c72 = peer["correlation"]["macro"]["72h"]
    assert c24["available"] and c24["corr"] is not None and c72["available"]
    assert peer["ratio_change_pct"]["24h"]["available"] and peer["ratio_percentile_168h"] is not None
    assert peer["lead_lag"]["available"] and peer["lead_lag"]["best_lag"] is not None
    # fib / round 进入 bands 与 dedicated 字段
    bands = rec["levels"]["support"] + rec["levels"]["resistance"] + rec["levels"]["at_price"]
    assert any("fib" in b["sources"] for b in bands) and any("round" in b["sources"] for b in bands)
    # 结构：BOS/CHoCH 字段存在；events 含 structure 类型（若近期发生）
    for tfname in ("micro", "macro"):
        ms = rec["timeframes"][tfname]["trend"]["market_structure"]
        assert ms["bias"] in ("bullish", "bearish", "neutral") and "events" in ms
    # peer 数据变化 → observation key 变化（peer hash 进 key）
    key1 = rec["key"]
    path = klines_path("XAUTUSDT", "15m", cfg)
    rows = [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines()]
    rows[-1]["close"] = rows[-1]["close"] + 5.0
    write_jsonl(path, rows)
    rec2 = obs_stage.build_observation_artifact(SYM, TS, cfg)
    assert rec2["key"] != key1
    assert rec2["cross_asset"]["peers"][0]["ratio"] != peer["ratio"]
    # 关闭跨品种：不读 peer、key 不依赖 peer 数据（改 peer 不影响 key）
    cfg_off = load_observation_config(); cfg_off["cross"]["enabled"] = False
    rec3 = obs_stage.build_observation_artifact(SYM, TS, cfg, obs_cfg=cfg_off, write=False)
    assert rec3["cross_asset"]["enabled"] is False and rec3["cross_asset"]["peers"] == []
    rows[-1]["close"] = rows[-1]["close"] + 5.0; write_jsonl(path, rows)
    rec4 = obs_stage.build_observation_artifact(SYM, TS, cfg, obs_cfg=cfg_off, write=False)
    assert rec4["key"] == rec3["key"]



def test_history_cache_and_batch_workers(tmp_path):
    """HistoryCache 与磁盘窗口一致；批处理（workers）结果与单 ts 完全一致；重复 run 复用；可按 timeframe 覆盖配置。"""
    from src.store.history import HistoryCache, window_at
    cfg = _root(tmp_path)
    ts_list = [TS - 2 * M15, TS - M15, TS]
    cache = HistoryCache(cfg)
    for ts in ts_list:
        assert window_at(SYM, ts, cfg, cache=cache) == window_at(SYM, ts, cfg)
    # 单 ts（不落盘）作为基准
    singles = {ts: obs_stage.build_observation_artifact(SYM, ts, cfg, write=False) for ts in ts_list}
    assert all(singles[ts] is not None for ts in ts_list)
    assert not (tmp_path / SYM / "observation").exists()
    st = obs_stage.run(SYM, ts_list, cfg, write=True, log=False, workers=2)
    assert st["built"] == 3 and st["reused"] == 0 and st["failed"] == 0
    assert st["parallel_mode"] == "sequential" and st["workers"] == 1   # 小批量自动单进程（缓存仍生效）
    assert st["cache"]["misses"] >= 1
    for ts in ts_list:
        rec = artifacts.load_artifact("observation", SYM, ts, singles[ts]["key"], cfg)
        assert rec is not None
        a = dict(rec); b = dict(singles[ts])
        a.pop("created_at", None); b.pop("created_at", None)
        assert json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)
    # 第二次：全部复用，不再构建
    st2 = obs_stage.run(SYM, ts_list, cfg, write=True, log=False, workers=2)
    assert st2["built"] == 0 and st2["reused"] == 3 and st2["failed"] == 0
    # 按 timeframe 覆盖配置：micro 只留 RSI7，macro 仍用默认 7/14/21；同窗口不同 obs key
    cfg2 = load_observation_config()
    cfg2["micro"] = {"momentum": {"rsi_periods": [7]}}
    rec2 = obs_stage.build_observation_artifact(SYM, TS, cfg, obs_cfg=cfg2, write=False)
    assert set(rec2["timeframes"]["micro"]["momentum"]["rsi"]) == {"7"}
    assert set(rec2["timeframes"]["macro"]["momentum"]["rsi"]) == {"7", "14", "21"}
    assert rec2["key"] != singles[TS]["key"]


def test_batch_process_parallel_equivalence(tmp_path):
    """批量 process 模式（fork）与单 ts 输出完全一致；失败计数/复用正常。"""
    cfg = _root(tmp_path)
    ts_list = [TS - k * M15 for k in (0, 2, 4, 6, 8, 10, 12, 14)]
    singles = {ts: obs_stage.build_observation_artifact(SYM, ts, cfg, write=False) for ts in ts_list}
    assert all(singles[ts] is not None for ts in ts_list)
    st = obs_stage.run(SYM, ts_list, cfg, write=True, log=False, workers=2)
    assert st["built"] == len(ts_list) and st["failed"] == 0
    assert st["parallel_mode"] in ("process", "sequential")   # 非 POSIX 环境可退回 sequential
    for ts in ts_list:
        rec = artifacts.load_artifact("observation", SYM, ts, singles[ts]["key"], cfg)
        assert rec is not None
        a = dict(rec); b = dict(singles[ts]); a.pop("created_at", None); b.pop("created_at", None)
        assert json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)
    st2 = obs_stage.run(SYM, ts_list, cfg, write=True, log=False, workers=2)
    assert st2["built"] == 0 and st2["reused"] == len(ts_list) and st2["failed"] == 0


def test_per_timeframe_override_scope_and_thresholds(tmp_path):
    """micro:/macro: 覆盖只影响该 timeframe 的指标/结构/阈值（含 regime flags），不污染另一周期。"""
    cfg = _root(tmp_path)
    cfg2 = load_observation_config()
    cfg2["micro"] = {"thresholds": {"volume_surge": 0.0}, "momentum": {"rsi_periods": [7]}}
    cfg2["macro"] = {"thresholds": {"volume_surge": 999.0}, "trend": {"swing_lookback": 60},
                     "divergence": {"lookback_bars": 40}}
    rec = obs_stage.build_observation_artifact(SYM, TS, cfg, obs_cfg=cfg2, write=False)
    assert set(rec["timeframes"]["micro"]["momentum"]["rsi"]) == {"7"}
    assert set(rec["timeframes"]["macro"]["momentum"]["rsi"]) == {"7", "14", "21"}
    flags = rec["regime"]["flags"]
    assert flags["micro_volume_surge"] is True          # micro threshold=0 → surge
    assert flags["macro_volume_surge"] is False         # macro threshold=999 → no surge
    assert rec["timeframes"]["macro"]["trend"]["swings"]["structure"] in ("HH_HL", "LH_LL", "mixed")
    # 非法覆盖类型 → 校验报错
    bad = load_observation_config(); bad["micro"] = "not-a-dict"
    with pytest.raises(ValueError):
        from src.pipeline.observation.config import validate_observation_config
        validate_observation_config(bad)


def test_selective_heuristic_knobs(tmp_path):
    """选择性配置化旋钮：Fib basis / round tiers / level weights / pattern thresholds / cross state thresholds / 校验。"""
    from src.pipeline.observation.config import validate_observation_config
    from src.pipeline.observation.timeframe import _patterns
    import pandas as pd
    cfg = _root(tmp_path)
    _add_peer(tmp_path)
    base = obs_stage.build_observation_artifact(SYM, TS, cfg, write=False)
    base_fib = [b for b in (base["levels"]["support"] + base["levels"]["resistance"] + base["levels"]["at_price"]) if "fib" in b["sources"]]
    assert base_fib
    cfg2 = load_observation_config()
    cfg2["levels"]["fibonacci"]["basis"] = "down"
    cfg2["levels"]["weights"]["fib"] = 10.0
    cfg2["levels"]["round_numbers"]["tiers"] = [{"min_price": 0, "major": 250, "minor": 125}]
    cfg2["cross"]["state_corr_high"] = 0.0; cfg2["cross"]["state_corr_medium"] = 0.0
    rec = obs_stage.build_observation_artifact(SYM, TS, cfg, obs_cfg=cfg2, write=False)
    assert rec["levels"]["fibonacci"]["basis"] == "down"
    for r in rec["levels"]["round_numbers"]["levels"]:
        assert abs(r["value"] / 125.0 - round(r["value"] / 125.0)) < 1e-6
    new_fib = [b for b in (rec["levels"]["support"] + rec["levels"]["resistance"] + rec["levels"]["at_price"]) if "fib" in b["sources"]]
    assert new_fib and max(b["score"] for b in new_fib) > max(b["score"] for b in base_fib)   # fib 权重↑
    assert rec["cross_asset"]["peers"][0]["state"] == "highly_correlated"
    # pattern 阈值：默认 0.85 不触发 marubozu；覆盖 0.5 触发
    df = pd.DataFrame([
        {"open": 100.0, "high": 100.5, "low": 99.5, "close": 100.1},
        {"open": 100.0, "high": 101.2, "low": 99.8, "close": 100.8},
    ])
    c0 = load_observation_config()
    assert "marubozu" not in {x["name"] for x in _patterns(df, [0, 1], c0)}
    c1 = load_observation_config(); c1["patterns"]["thresholds"]["marubozu_body_ratio"] = 0.5
    assert "marubozu" in {x["name"] for x in _patterns(df, [0, 1], c1)}
    # 校验：非法旋钮报错
    bads = []
    b = load_observation_config(); b["levels"]["weights"]["fib"] = -1; bads.append(b)
    b = load_observation_config(); b["levels"]["fibonacci"]["basis"] = "sideways"; bads.append(b)
    b = load_observation_config(); b["levels"]["round_numbers"]["tiers"] = [{"min_price": 0}]; bads.append(b)
    b = load_observation_config(); b["cross"]["state_corr_high"] = 0.3; b["cross"]["state_corr_medium"] = 0.6; bads.append(b)
    b = load_observation_config(); b["volume_profile"]["touch_bars"] = 0; bads.append(b)
    b = load_observation_config(); b["patterns"]["thresholds"]["doji_body_ratio"] = 0; bads.append(b)
    for bad in bads:
        with pytest.raises(ValueError):
            validate_observation_config(bad)


def test_step2_audit_fixes_choch_vp_patterns_liquidation_regime_indicators():
    """Verify Step 2 correctness fixes: CHoCH bias, dict VP touches, patterns, RSI k=0, flat indicators, swept liqs."""
    import pandas as pd
    from src.pipeline import indicators as ind
    from src.pipeline.observation.liquidation_estimates import build_liquidation_estimates
    from src.pipeline.observation.regime import build_regime
    from src.pipeline.observation.timeframe import _events, _patterns
    from src.pipeline.observation.vp import vp_cfg_from, zones_from_profile

    # 1. Flat-bar indicators return neutral 50 / -50 / 0 instead of false oversold/overbought
    flat = pd.Series([100.0] * 30)
    assert float(ind.rsi(flat, 14).iloc[-1]) == pytest.approx(50.0)
    assert float(ind.williams_r(flat, flat, flat, 14).iloc[-1]) == pytest.approx(-50.0)
    assert float(ind.mfi(flat, flat, flat, pd.Series([10.0] * 30), 14).iloc[-1]) == pytest.approx(50.0)
    assert float(ind.cci(flat, flat, flat, 20).iloc[-1]) == pytest.approx(0.0)

    # 2. Plateau pivot_indices emits ONLY rightmost bar
    plateau = pd.Series([1.0, 2.0, 5.0, 5.0, 5.0, 2.0, 1.0])
    assert ind.pivot_indices(plateau, left=2, right=2, mode="high") == [4]

    # 3. VP zones_from_profile reads dict bars AND uses correct resistance hold/break polarity
    profile = {"profile_data": [{"price": 90.0, "volume": 10.0}, {"price": 100.0, "volume": 100.0},
                                {"price": 110.0, "volume": 100.0}, {"price": 120.0, "volume": 10.0}]}
    nodes = {"hvn": [{"price": 110.0, "strength": 1.0}], "lvn": []}
    touch_bars = [
        {"high": 112.0, "low": 104.0, "close": 92.0},  # touched resistance zone [95, 125], rejected below -> hold
        {"high": 128.0, "low": 105.0, "close": 128.0}, # broke above resistance zone -> break
    ]
    z = zones_from_profile(profile, nodes, atr=5.0, price=90.0, touch_candles=touch_bars, vp_cfg=vp_cfg_from({}))
    assert len(z) == 1 and z[0]["side"] == "resistance"
    assert z[0]["touches"] == 2 and z[0]["holds"] == 1 and z[0]["breaks"] == 1

    # 4. Patterns detect current bar (ago=0) harami/tweezer & no negative-index wrap on three_white_soldiers
    df_tw = pd.DataFrame([
        {"open": 100.0, "high": 105.0, "low": 99.0, "close": 104.0},
        {"open": 104.0, "high": 105.0, "low": 98.0, "close": 99.0},
    ])
    pats = _patterns(df_tw, [0, 1], load_observation_config())
    assert any(p["name"] == "tweezer_top" and p["side"] == "bear" and p["bars_ago"] == 0 for p in pats)

    # 5. RSI threshold event checks current bar k=0 without IndexError when look > n
    rsi_vals = pd.Series([50.0, 65.0, 72.0])
    evs = _events(
        pd.DataFrame({"open": [1, 2, 3], "high": [2, 3, 4], "low": [1, 2, 3], "close": [2, 3, 4]}),
        [1000, 2000, 3000],
        {"trend": {"market_structure": {"events": []}, "crosses": {}},
         "momentum": {"macd": {}, "_series": {"rsi14": rsi_vals}},
         "volatility": {"donchian": {}},
         "volume": {"volume": {}}},
        [],
        {"events": {"lookback_bars": 24}, "thresholds": {"rsi_overbought": 70, "rsi_oversold": 30}},
        15.0,
    )
    assert any(e["type"] == "rsi_threshold" and e["bars_ago"] == 0 and e["level"] == "overbought" for e in evs)

    # 6. Regime respects per-tf trend.adx_trend & volatility.expansion_ratio
    tf_stub = {"trend": {"adx": {"value": 25.0}}, "volatility": {"atr": {"expansion_index": 1.3}}, "momentum": {}, "volume": {}}
    reg = build_regime(
        tf_stub, tf_stub, {}, {}, load_observation_config(),
        micro_cfg={"trend": {"adx_trend": 30.0}, "volatility": {"expansion_ratio": 1.5}},
        macro_cfg={"trend": {"adx_trend": 20.0}, "volatility": {"expansion_ratio": 1.2}},
    )
    assert reg["flags"]["micro_trending"] is False and reg["flags"]["macro_trending"] is True
    assert reg["flags"]["micro_expanding"] is False and reg["flags"]["macro_expanding"] is True

    # 7. Liquidation estimates sweep already-liquidated stops & carry hourly OI expansion to 15m surge bars
    t0 = 1_700_000_000_000
    bars = [
        {"open_time": t0 + i * M15, "close": 100.0, "high": 100.5, "low": 99.5, "volume": 1.0}
        for i in range(28)
    ]
    # Surge on a :15 bar (i=25) with hourly OI rising at i=24 (1h boundary), then swept at i=26 vs unswept
    bars[25]["volume"] = 100.0
    oi = [{"ts": t0 + i * H1, "open_interest": 1000.0 + i * 50.0} for i in range(8)]
    tk = [{"ts": t0 + i * H1, "long_short_ratio": 1.2} for i in range(8)]
    cfg_liq = {**load_observation_config()["liquidation_estimates"], "lookback_bars": 28, "volume_moving_average_period": 5}
    res_unswept = build_liquidation_estimates(bars, {"open_interest": oi, "taker_long_short_ratio": tk}, bars[-1]["open_time"], 100.0, 2.0, cfg_liq)
    assert res_unswept["counts"]["long"] == 2  # 50x (@98) & 25x (@96) both active
    bars_swept = [dict(b) for b in bars]
    bars_swept[26]["low"] = 97.0  # sweeps 50x long stop @ 98.0, leaves 25x @ 96.0!
    res_swept = build_liquidation_estimates(bars_swept, {"open_interest": oi, "taker_long_short_ratio": tk}, bars[-1]["open_time"], 100.0, 2.0, cfg_liq)
    assert res_swept["counts"]["long"] == 1 and res_swept["long_liquidation"][0]["price"] < 97.0



