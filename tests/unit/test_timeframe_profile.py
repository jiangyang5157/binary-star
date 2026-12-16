"""Timeframe Profile（P1–P2）：legacy 15m/1h 完全兼容 + sibling profile 解析/键/清单/口径对齐。"""
from __future__ import annotations

import pytest

from src.execution.exit_policy import audit_params, pending_fill_window, pending_timeout_minutes
from src.pipeline import profile as P
from src.pipeline.data import load_system_config
from src.store import keys, manifest, query
from src.store.history import window_bars
from src.strategies.base import load_strategy_config, strategy_hash

# legacy（15m/1h）在引入 profile 架构前的快照；必须保持不变（现存 29.4d 产物/审计继续有效）
LEGACY = {
    "distill_version": "1-0f78ad4b75bd",
    "prompt_hash": "3f92085b5cd7",
    "visual_hash": "dfb0aad19539",
    "strategy_vp_trend": "102f9534a178",
    "strategy_vp_range": "89191ec3b014",
    "audit_params_hash": "0c7a778b689f",
}


@pytest.fixture(autouse=True)
def _legacy_env(monkeypatch):
    monkeypatch.delenv("BINARY_STAR_PROFILE", raising=False)
    monkeypatch.delenv("BINARY_STAR_DATA_ROOT", raising=False)
    yield


def test_legacy_hashes_and_behavior_unchanged():
    cfg = load_system_config()
    assert cfg["data"]["profile"] == ""
    assert P.active_profile(cfg)["legacy"] is True
    assert keys.AUDIT_VERSION == "3"
    assert keys.distill_version() == LEGACY["distill_version"]
    assert keys.prompt_hash() == LEGACY["prompt_hash"]
    assert keys.visual_hash() == LEGACY["visual_hash"]
    assert strategy_hash("vp_trend", "BTCUSDT") == LEGACY["strategy_vp_trend"]
    assert strategy_hash("vp_range", "BTCUSDT") == LEGACY["strategy_vp_range"]
    assert keys.audit_params_hash("BTCUSDT") == LEGACY["audit_params_hash"]
    # legacy 窗口/pending/派生 lookback 保持旧值
    assert window_bars(cfg) == (240, 336)
    assert pending_timeout_minutes(cfg) == 120.0
    assert pending_fill_window(cfg) == 8
    assert load_strategy_config("vp_range", "BTCUSDT")["quality_lookback_bars"] == 32
    assert audit_params("BTCUSDT")["profile"] == ""
    assert audit_params("BTCUSDT")["fill_window"] == 8


def test_swing_profile_resolution(monkeypatch):
    monkeypatch.setenv("BINARY_STAR_PROFILE", "swing_1h_4h")
    prof = P.active_profile()
    assert prof["legacy"] is False and prof["id"] == "swing_1h_4h"
    assert (prof["micro"], prof["macro"]) == ("1h", "4h")
    assert prof["windows"] == {"micro_bars": 240, "macro_bars": 210}
    assert prof["decision_interval_minutes"] == 240.0 and prof["grid_step"] == 4
    assert prof["pending_timeout_minutes"] == 240.0
    assert prof["derived_lookbacks"] == {"open_interest": 4, "long_short_ratio": 1, "funding_rate": 1}
    assert prof["strategy_overrides"]["vp_range"] == {"quality_lookback_bars": 8}
    assert prof["read_mode"] == "llm"
    assert len(prof["profile_hash"]) == 12

    cfg = load_system_config()
    assert cfg["data"]["profile"] == "swing_1h_4h"
    tf = cfg["data"]["timeframes"]
    assert tf["micro"]["interval"] == "1h" and tf["micro"]["limit"] == 240
    assert tf["macro"]["interval"] == "4h" and tf["macro"]["limit"] == 210
    assert cfg["data"]["grid_step"] == 4
    assert window_bars(cfg) == (240, 210)
    assert pending_timeout_minutes(cfg) == 240.0
    assert pending_fill_window(cfg) == 4
    assert P.decision_interval_minutes("BTCUSDT", cfg) == 240.0
    assert load_strategy_config("vp_range", "BTCUSDT")["quality_lookback_bars"] == 8


def test_swing_changes_keys_and_read_profile(monkeypatch):
    legacy_dv = keys.distill_version()
    legacy_sr = strategy_hash("vp_range", "BTCUSDT")
    legacy_ap = keys.audit_params_hash("BTCUSDT")
    legacy_read = keys.read_key("f" * 12, "model-x", "p" * 12, "v" * 12)
    monkeypatch.setenv("BINARY_STAR_PROFILE", "swing_1h_4h")
    cfg = load_system_config()
    assert keys.distill_version() != legacy_dv
    assert strategy_hash("vp_range", "BTCUSDT") != legacy_sr       # quality lookback 8 vs 32
    assert keys.audit_params_hash("BTCUSDT") != legacy_ap         # fill_window 4 + profile
    sw_read = keys.read_key("f" * 12, "model-x", "p" * 12, "v" * 12)
    assert sw_read != legacy_read
    assert audit_params("BTCUSDT")["profile"] == "swing_1h_4h"
    assert audit_params("BTCUSDT")["fill_window"] == 4
    # 旧 read_meta（无 profile）在新 profile 下 stale；新 read_meta 不 stale
    cur = query.current_versions(cfg, "BTCUSDT")
    old_meta = {"model": keys.model_of(cfg), "prompt_hash": keys.prompt_hash(),
                "visual_hash": keys.visual_hash(), "read_version": keys.READ_VERSION,
                "distill_version": legacy_dv}
    assert "read" in query.stale_reasons({}, old_meta, cur=cur)
    new_meta = dict(old_meta, profile="swing_1h_4h", profile_hash=P.active_profile(cfg)["profile_hash"],
                    distill_version=keys.distill_version())
    assert query.stale_reasons({}, new_meta, cur=cur) == []


def test_manifest_profile_isolation(monkeypatch, tmp_path):
    monkeypatch.setenv("BINARY_STAR_PROFILE", "swing_1h_4h")
    monkeypatch.setenv("BINARY_STAR_DATA_ROOT", str(tmp_path))
    cfg = load_system_config()
    m = manifest.ensure_manifest("BTCUSDT", cfg)
    assert m["profile"] == "swing_1h_4h" and m["profile_hash"] == P.active_profile(cfg)["profile_hash"]
    assert m["default_grid_step"] == 4 and m["decision_interval_minutes"] == 240.0
    assert manifest.verify_manifest("BTCUSDT", cfg)["profile"] == "swing_1h_4h"
    # 同一数据根切回 legacy → 拒绝（必须为 profile 新建数据根）
    monkeypatch.delenv("BINARY_STAR_PROFILE", raising=False)
    with pytest.raises(manifest.ManifestMismatch):
        manifest.verify_manifest("BTCUSDT", load_system_config())
    # legacy 数据根（无 profile）用 swing profile → 拒绝
    monkeypatch.delenv("BINARY_STAR_DATA_ROOT", raising=False)
    monkeypatch.setenv("BINARY_STAR_PROFILE", "swing_1h_4h")
    with pytest.raises(manifest.ManifestMismatch):
        manifest.verify_manifest("BTCUSDT", load_system_config())


def test_profile_validation_errors(tmp_path, monkeypatch):
    # 直接构造错误 profile：决策间隔不是 micro 整数倍
    import yaml
    root = P._root()
    bad = tmp_path / "badprof"
    bad.mkdir()
    (bad / "profile.yaml").write_text(yaml.safe_dump({
        "schema": 1, "id": "bad", "timeframes": {"micro": "1h", "macro": "4h"},
        "decision_interval_minutes": 150, "windows": {"micro_hours": 240, "macro_hours": 840},
    }), encoding="utf-8")
    (bad / "distill.yaml").write_text((root / "config" / "timeframes" / "swing_1h_4h" / "distill.yaml").read_text(encoding="utf-8"), encoding="utf-8")
    monkeypatch.setenv("BINARY_STAR_PROFILE", "bad")
    # 临时把 bad 目录挂到 config/timeframes 下（仅测试用；结束后自动恢复）
    link = root / "config" / "timeframes" / "bad"
    link.symlink_to(bad, target_is_directory=True)
    try:
        P._CACHE.clear()
        with pytest.raises(ValueError, match="不是整数 bars"):
            P.active_profile()
    finally:
        link.unlink()
        P._CACHE.clear()
