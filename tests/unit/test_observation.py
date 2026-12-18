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


def test_snapshot_generator_observation_json_and_png(tmp_path):
    """Snapshot generator = Observation JSON metadata + 可选 overlay PNG；旧文本 digest/raw 源代码已删除。"""
    from src.pipeline import snapshot as snapshot_mod
    from src.pipeline.snapshot import render_snapshot
    cfg = _root(tmp_path)
    assert not hasattr(snapshot_mod, "observation_digest")
    assert not hasattr(snapshot_mod, "build_raw_from_window")
    # 1) 无 PNG：仅 metadata；observation 内存构建、不落盘；不返回任何 text 字段
    sn = render_snapshot(SYM, TS, cfg)
    assert sn["available"] is True and sn["observation_built"] is True and sn["png"]["macro"] is None
    assert sn["preset"] == "structure" and sn["observation_key"]
    assert not any(k in sn for k in ("observation_text", "macro_text", "micro_text", "global_text"))
    assert not (tmp_path / SYM / "observation").exists()
    # 2) 需要图才 runtime 生成（显式 out_dir；不落数据根）
    out = tmp_path / "snap"
    sn_png = render_snapshot(SYM, TS, cfg, render_png=True, out_dir=str(out))
    assert sn_png["available"] is True and sn_png["ephemeral"] is False and sn_png["preset"] == "structure"
    for k in ("macro", "micro"):
        assert sn_png["png"][k] and Path(sn_png["png"][k]).is_file()
        assert "_structure.png" in sn_png["png"][k]
    assert not (tmp_path / SYM / "runs").exists() and not (tmp_path / SYM / "snapshots").exists()
    with pytest.raises(ValueError):
        render_snapshot(SYM, TS, cfg, preset="nope")
    # 3) write_observation=True 才落 observation artifact
    sn_w = render_snapshot(SYM, TS, cfg, write_observation=True)
    assert sn_w["available"] and (tmp_path / SYM / "observation").is_dir()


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


def test_overlay_presets_and_charts(tmp_path):
    """presets 选择正确；overlay chart 从 Observation 渲染 PNG（不写数据根）；liquidation/旧 trendline 不画。"""
    from src.pipeline.obs_chart import build_overlay_spec, render_observation_chart
    from src.store.history import window_at
    cfg = _root(tmp_path)
    rec = obs_stage.build_observation_artifact(SYM, TS, cfg, write=False)
    specs = {p: build_overlay_spec(p) for p in ("structure", "volatility", "levels", "events")}
    for p, sp in specs.items():
        assert sp["vp"] is True and sp["liquidation_heatmap"] is False and sp["legacy_trendline"] is False
    assert specs["structure"]["ema"] == [8, 21, 55] and specs["structure"]["bands_per_side"] == 1 and specs["structure"]["bb"] is False
    assert specs["volatility"]["bb"] is True and specs["volatility"]["ema"] == []
    assert specs["levels"]["bands_per_side"] == 3 and specs["levels"]["fib"] and specs["levels"]["round"] and specs["levels"]["prior_day"]
    assert specs["events"]["divergences"] is True and "bos" in specs["events"]["structure_events"]
    with pytest.raises(ValueError):
        build_overlay_spec("nope")
    out = tmp_path / "charts"
    win = window_at(SYM, TS, cfg)
    for p in ("structure", "volatility", "levels", "events"):
        chart = render_observation_chart(SYM, TS, win, rec, preset=p, out_dir=str(out))
        assert chart["preset"] == p and chart["macro"] and chart["micro"]
        for k in ("macro", "micro"):
            fp = Path(chart[k])
            assert fp.is_file() and fp.stat().st_size > 5000 and f"_{p}.png" in fp.name
    assert (out / f"{SYM}_15m_20261215T120000Z_structure.png").is_file()
    assert (out / f"{SYM}_15m_20261215T120000Z_structure.png").read_bytes() != (out / f"{SYM}_15m_20261215T120000Z_volatility.png").read_bytes()
    assert not (tmp_path / SYM / "charts").exists()        # 不写数据根


def test_non_default_profile_1h_4h_observation_and_chart(tmp_path, monkeypatch):
    """大/小周期切换：1h_4h profile 下观测窗口/字段/键/overlay 图按 profile 自动切换（无 15m/1h 残留假设）。"""
    from src.pipeline.profile import active_profile, validate_timeframe_pair
    from src.pipeline.snapshot import render_snapshot
    from src.store.history import window_at, window_bars
    monkeypatch.setenv("TIMEFRAME_PROFILE", "1h_4h")
    cfg = load_system_config()
    cfg = {**cfg, "data": {**cfg["data"], "root": str(tmp_path)}}
    assert active_profile(cfg)["id"] == "1h_4h"
    assert window_bars(cfg) == (240, 210)          # micro 240h=240 bars; macro 840h/4h=210 bars
    assert validate_timeframe_pair("1h", "4h") == (60.0, 240.0)
    manifest.ensure_manifest(SYM, cfg)
    # micro 1h: 260 bars，最后 open_time=TS；macro 4h: 230 bars，最后 open_time=TS-4h（已收盘）
    H4 = 4 * H1
    micro = []
    for i in range(260):
        t = TS - (259 - i) * H1
        base = 59000 + i * 2.0 + math.sin(i / 8.0) * 120
        o = base; c = base + (6 if i % 2 == 0 else -4); h = max(o, c) + 8; l = min(o, c) - 6
        b = _bar(t, o, h, l, c, vol=400 + (i % 5) * 20); b["close_time"] = t + H1 - 1
        micro.append(b)
    write_jsonl(klines_path(SYM, "1h", cfg), micro)
    macro = []
    for i in range(230):
        t = TS - H4 - (229 - i) * H4
        base = 58500 + i * 3.0 + math.sin(i / 10.0) * 200
        o = base; c = base + (10 if i % 2 == 0 else -8); h = max(o, c) + 20; l = min(o, c) - 18
        b = _bar(t, o, h, l, c, vol=1600 + (i % 4) * 150); b["close_time"] = t + H4 - 1
        macro.append(b)
    write_jsonl(klines_path(SYM, "4h", cfg), macro)
    hourly = [TS - (199 - i) * HOUR for i in range(200)]
    write_jsonl(derived_path(SYM, "open_interest", cfg), [{"ts": t, "open_interest": 90000 + i * 50} for i, t in enumerate(hourly)])
    write_jsonl(derived_path(SYM, "long_short_ratio", cfg), [{"ts": t, "long_short_ratio": 1.1 + 0.3 * math.sin(i / 15.0)} for i, t in enumerate(hourly)])
    write_jsonl(derived_path(SYM, "funding_rate", cfg), [{"ts": TS - (60 - i) * 8 * HOUR, "funding_rate": 0.0001} for i in range(61)])
    win = window_at(SYM, TS, cfg)
    assert win is not None and len(win["micro"]) == 240 and len(win["macro"]) == 210
    rec = obs_stage.build_observation_artifact(SYM, TS, cfg, write=False)
    assert rec is not None
    assert rec["timeframes"]["micro"]["interval"] == "1h" and rec["timeframes"]["macro"]["interval"] == "4h"
    assert rec["timeframes"]["micro"]["available"] and rec["timeframes"]["macro"]["available"]
    assert rec["levels"]["fibonacci"] and rec["regime"]["flags"]
    # overlay 图按 profile 的 1h/4h 渲染（macro/micro 各一张），不落盘 observation
    out = tmp_path / "charts"
    sn = render_snapshot(SYM, TS, cfg, render_png=True, out_dir=str(out), preset="structure")
    assert sn["available"] is True and sn["observation_built"] is True
    names = {Path(sn["png"]["micro"]).name, Path(sn["png"]["macro"]).name}
    assert any("_1h_" in n and "_structure.png" in n for n in names)
    assert any("_4h_" in n and "_structure.png" in n for n in names)
    assert all(Path(p).is_file() and Path(p).stat().st_size > 5000 for p in sn["png"].values())
    assert not (tmp_path / SYM / "observation").exists()


# ── Step 3 observation_read tests ────────────────────────────────
class _FakeReadClient:
    """Fake vision LLM client for observation_read tests."""

    def __init__(self, texts):
        self.texts = list(texts); self.calls = 0; self.begins = 0
        self.visual_parts = None; self.last_kwargs = {}; self.last_contents = None; self.model = None

    @property
    def visual_mode(self):
        from src.infrastructure.ai_client import VisualMode
        return VisualMode.IMAGE

    def begin_session(self, system_instruction=None, visual_parts=None, model=None):
        self.begins += 1; self.visual_parts = visual_parts or []; self.model = model

    def end_session(self):
        pass

    def generate_content(self, model=None, contents=None, **kwargs):
        from src.infrastructure.ai_client import AIResponse
        self.calls += 1; self.last_kwargs = dict(kwargs); self.last_contents = contents; self.model = model
        text = self.texts[min(self.calls - 1, len(self.texts) - 1)]
        return AIResponse(text=text, usage=None, finish_reason="stop")


def _valid_read(*, obs=None, **over):
    base = {
        "bias": "bearish", "horizon": "both", "confidence": 0.62,
        "scenario": "trend pullback near support",
        "summary": "Macro trend is down and micro structure is LH_LL; price sits above a prior-day support band with weak momentum.",
        "timeframe_alignment": "bearish_aligned",
        "key_levels": [{"label": "nearest support", "price": 59000.0, "role": "support", "source": "levels.nearest_support.center"}],
        "risks": ["ATR expansion could invalidate the pullback"],
        "evidence": [{"observation_path": "timeframes.macro.trend.alignment", "note": "macro alignment is bearish"}],
        "caveats": ["old reference root lacks taker/top LS and liquidations"],
    }
    if obs is not None:
        # 让 fake read 对合成 Observation 通过 grounding：price 取自真实 close / band center
        close = float(obs["timeframes"]["micro"]["price"]["close"])
        base["key_levels"] = [{"label": "latest close", "price": close, "role": "other", "source": "timeframes.micro.price.close"}]
    base.update(over)
    return base


def test_observation_read_schema_strictness():
    """Step3 read schema：字段/枚举/confidence 0–1/evidence 必填；额外 action/order 字段直接拒绝。"""
    from src.pipeline.observation_read import validate_read_payload
    good = _valid_read()
    assert validate_read_payload(good) is good
    # 新上限：scenario 42 words / summary 2–10 sentences / key_levels 21 / evidence 21 / caveats 10 / risks 10
    lvl = lambda i: {"label": f"level {i}", "price": 100.0 + i, "role": "support", "source": "levels.support"}
    ev = lambda i: {"observation_path": "regime.labels", "note": f"evidence {i}"}
    good_max = _valid_read(scenario=" ".join(["word"] * 42), summary=" ".join(["Sentence."] * 10),
                            key_levels=[lvl(i) for i in range(21)], evidence=[ev(i) for i in range(21)],
                            caveats=["caveat"] * 10, risks=["risk"] * 10)
    assert validate_read_payload(good_max) is good_max
    bads = [
        {**good, "scenario": " ".join(["word"] * 43)},
        {**good, "key_levels": [lvl(i) for i in range(22)]},
        {**good, "evidence": [ev(i) for i in range(22)]},
        {**good, "caveats": ["c"] * 11}, {**good, "risks": ["r"] * 11},
        {**good, "action": "sell"}, {**good, "order": {"side": "short"}},
        {**good, "confidence": 1.0}, {**good, "confidence": -0.01}, {**good, "confidence": True},
        {**good, "bias": "long"}, {**good, "horizon": "1h"}, {**good, "timeframe_alignment": "aligned"},
        {**good, "evidence": []}, {**good, "evidence": [{"observation_path": "x"}]},
        {**good, "key_levels": [{"label": "x", "price": 1.0, "role": "support"}]},
        {**good, "key_levels": [{"label": "x", "price": "59000", "role": "support", "source": "x"}]},
        {**good, "risks": "not-a-list"},
        {k: v for k, v in good.items() if k != "caveats"},
    ]
    for bad in bads:
        with pytest.raises(ValueError):
            validate_read_payload(bad)


def test_observation_read_fake_client_artifact_key_and_reuse(tmp_path):
    """Step3 e2e（fake vision client）：输入=Observation+2 PNG；key 完整；artifact 落盘；复用/失败/配置变更。"""
    from src.pipeline.observation_read import SCHEMA, ObservationReadError, load_read_config, validate_read_payload
    from src.stages import observation_read as or_stage
    cfg = _root(tmp_path)
    _add_peer(tmp_path)
    obs = obs_stage.build_observation_artifact(SYM, TS, cfg, write=False)
    rc = load_read_config()
    client = _FakeReadClient([json.dumps(_valid_read(obs=obs))])
    rec = or_stage.build_observation_read(SYM, TS, cfg, rc, client=client, write=True)
    assert rec is not None and rec["schema"] == SCHEMA and rec["stage"] == "observation_read"
    assert rec["read"]["bias"] == "bearish" and rec["read"]["confidence"] == 0.62
    assert validate_read_payload(rec["read"]) is rec["read"]
    assert rec["observation_key"] and rec["observation_ref"].startswith("observation/")
    assert rec["observation_persisted"] is False        # 内存构建，不替 Step2 落盘
    assert not (tmp_path / SYM / "observation").exists()
    # 输入确实是 2 张 PNG（macro/micro）+ Observation JSON prompt；不是旧 feature
    assert client.calls == 1 and client.begins == 1 and len(client.visual_parts) == 2
    assert [v.label.split()[0] for v in client.visual_parts] == ["macro", "micro"]
    assert client.last_kwargs["response_json"] is True and client.last_kwargs["temperature"] == rc["temperature"]
    assert client.last_kwargs["max_output_tokens"] == rc["max_output_tokens"]
    prompt = rec["llm"]["prompt_text"]
    assert rec["observation_key"] in prompt and "<<OBSERVATION_JSON>>" not in prompt
    assert '"created_at"' not in prompt          # 易变元数据不进 prompt/key
    assert "market_read" not in prompt and "FeaturePack" not in prompt
    assert "bias" in prompt and "action" in prompt  # rules mention forbidden action
    assert "conflicting" in prompt and "mixed" in prompt and "unclear" in prompt
    assert "horizon=\"both\"" in prompt and "≤42 words" in prompt and "1–21 entries" in prompt
    # artifact 在 observation_read/（新目录；不是旧 read/）
    p = artifacts.artifact_path("observation_read", SYM, TS, rec["key"], cfg)
    assert p.is_file() and (tmp_path / SYM / "observation_read").is_dir() and not (tmp_path / SYM / "read").exists()
    assert artifacts.load_artifact("observation_read", SYM, TS, rec["key"], cfg)["read"] == rec["read"]
    # 复用：第二次不调 LLM
    client2 = _FakeReadClient([json.dumps(_valid_read(obs=obs, bias="bullish"))])
    rec2 = or_stage.build_observation_read(SYM, TS, cfg, rc, client=client2, write=True)
    assert rec2["key"] == rec["key"] and rec2["read"]["bias"] == "bearish" and client2.calls == 0
    # 配置变更（temperature）→ 新 key → 重新调用
    rc2 = dict(rc); rc2["temperature"] = 0.4
    client3 = _FakeReadClient([json.dumps(_valid_read(obs=obs))])
    rec3 = or_stage.build_observation_read(SYM, TS, cfg, rc2, client=client3, write=True)
    assert rec3["key"] != rec["key"] and client3.calls == 1
    # 失败（schema 不合法）：retries=1 → 2 次尝试后抛错，不为该 ts 写失败 artifact
    ts_bad = TS - M15
    bad_client = _FakeReadClient([json.dumps(_valid_read(obs=obs, action="sell")), json.dumps(_valid_read(obs=obs, action="sell"))])
    n_before = len(list((tmp_path / SYM / "observation_read").glob("*.json")))
    with pytest.raises(ObservationReadError):
        or_stage.build_observation_read(SYM, ts_bad, cfg, rc, client=bad_client, write=True, force=True)
    assert bad_client.calls == 2
    assert len(list((tmp_path / SYM / "observation_read").glob("*.json"))) == n_before
    # 重试后成功：attempts=2
    ts_retry = TS - 2 * M15
    obs_retry = obs_stage.build_observation_artifact(SYM, ts_retry, cfg, write=False)
    retry_client = _FakeReadClient(["not json", json.dumps(_valid_read(obs=obs_retry, bias="neutral", confidence=0.5))])
    rec4 = or_stage.build_observation_read(SYM, ts_retry, cfg, rc, client=retry_client, write=True)
    assert rec4["read"]["bias"] == "neutral" and rec4["llm"]["attempts"] == 2 and retry_client.calls == 2
    # dry-run / run stats：已有两条 valid → reused；新 ts 只 would_call；不改 artifact
    st = or_stage.run(SYM, [TS, TS - M15, TS - 3 * M15, TS - 30 * M15], cfg, rc, client=None, write=False, dry_run=True, log=False)
    assert st["reused"] == 1 and st["would_call"] == 2 and st["failed"] == 0 and st["skipped"] == 1


def test_observation_read_config_validation():
    """Step3 read config：temperature/images/preset/response_format/retries/prompt 合法性校验。"""
    from src.pipeline.observation_read import load_read_config, validate_read_config
    rc = load_read_config()
    assert rc["schema"] == 1 and rc["images"] is True and rc["image_preset"] == "structure"
    for field, val in [("temperature", 2.0), ("images", False), ("image_preset", "bad"),
                       ("response_format", "text"), ("retries", 9), ("prompt", "nope.md"),
                       ("schema", 2), ("max_output_tokens", 10)]:
        bad = dict(rc); bad[field] = val
        with pytest.raises(ValueError):
            validate_read_config(bad)


def test_observation_read_grounding_and_retry_feedback(tmp_path):
    """grounding：evidence 路径/key_levels source 解析 + price 匹配；失败反馈重试；dict source 支持。"""
    from src.pipeline.observation_read import ObservationReadError, load_read_config, validate_read_grounding
    from src.stages import observation_read as or_stage
    cfg = _root(tmp_path)
    obs = obs_stage.build_observation_artifact(SYM, TS, cfg, write=False)
    good = _valid_read(obs=obs)
    assert validate_read_grounding(good, obs)["evidence_ok"] >= 1
    bad_path = json.loads(json.dumps(good)); bad_path["evidence"][0]["observation_path"] = "timeframes.micro.market_structure.events[0]"
    with pytest.raises(ValueError, match="observation_path does not resolve"):
        validate_read_grounding(bad_path, obs)
    bad_src = json.loads(json.dumps(good)); bad_src["key_levels"][0]["source"] = "timeframes.micro.market_structure.events[0].level"
    with pytest.raises(ValueError, match="source does not resolve"):
        validate_read_grounding(bad_src, obs)
    bad_price = json.loads(json.dumps(good)); bad_price["key_levels"][0]["price"] = float(good["key_levels"][0]["price"]) + 100.0
    with pytest.raises(ValueError, match="does not match"):
        validate_read_grounding(bad_price, obs)
    # source 可以指向 dict（value/level/center/price 之一）
    nr = obs["levels"].get("nearest_resistance") or obs["levels"].get("nearest_support")
    assert nr and nr.get("center") is not None
    dsrc = json.loads(json.dumps(good)); dsrc["key_levels"] = [{"label": "band", "price": float(nr["center"]), "role": "resistance", "source": "levels.nearest_resistance" if nr is obs["levels"].get("nearest_resistance") else "levels.nearest_support"}]
    assert validate_read_grounding(dsrc, obs)["key_levels_ok"] == 1
    # dotted key：Fibonacci `retracements["0.618"]` 等 key 本身含点，resolver 必须能解析（真实 live 曾误拒）
    fib = (obs["levels"].get("fibonacci") or {}).get("retracements") or {}
    if fib:
        k = next(iter(fib)); lv = float(fib[k]["level"])
        fib_read = json.loads(json.dumps(good))
        fib_read["key_levels"] = [{"label": "fib", "price": lv, "role": "other", "source": f"levels.fibonacci.retracements.{k}.level"}]
        assert validate_read_grounding(fib_read, obs)["key_levels_ok"] == 1
    # 失败反馈重试：首轮 invalid evidence path → correction 消息 → 第二轮 valid，attempts=2
    rc = load_read_config()
    bad = json.loads(json.dumps(good)); bad["evidence"][0]["observation_path"] = "timeframes.micro.market_structure.events[0]"
    client = _FakeReadClient([json.dumps(bad), json.dumps(good)])
    rec = or_stage.build_observation_read(SYM, TS, cfg, rc, client=client, write=True)
    assert rec["read"] == good and rec["llm"]["attempts"] == 2 and client.calls == 2
    assert rec["llm"]["attempt_errors"] and "does not resolve" in rec["llm"]["attempt_errors"][0]
    assert "# RETRY CORRECTION" in client.last_contents[0]["text"]
    assert "does not resolve" in client.last_contents[0]["text"]
    # 永远 grounding 失败 → 重试 2 次后抛错，不写 artifact
    before = len(list((tmp_path / SYM / "observation_read").glob("*.json")))
    bad_client = _FakeReadClient([json.dumps(bad), json.dumps(bad)])
    with pytest.raises(ObservationReadError):
        or_stage.build_observation_read(SYM, TS, cfg, rc, client=bad_client, write=True, force=True)
    assert bad_client.calls == 2
    assert len(list((tmp_path / SYM / "observation_read").glob("*.json"))) == before
