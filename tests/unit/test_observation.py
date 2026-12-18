"""Step 2 Observation v1：结构/分组/levels/divergences/positioning/质量/内容寻址/round-trip。"""
from __future__ import annotations

import datetime as dt
import json
import math

import pytest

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
    assert rec["levels"]["price"] > 0
    for b in rec["levels"]["support"]:
        assert b["side"] == "support" and b["high"] < rec["levels"]["price"] and b["dist_atr"] >= 0
    for b in rec["levels"]["resistance"]:
        assert b["side"] == "resistance" and b["low"] > rec["levels"]["price"] and b["dist_atr"] >= 0
    if rec["levels"]["nearest_support"]:
        assert rec["levels"]["nearest_support"] == rec["levels"]["support"][0]
    assert rec["levels"]["prior_day"] is not None and rec["levels"]["prior_day"]["high"] > rec["levels"]["prior_day"]["low"]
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
