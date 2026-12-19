"""Timeframe Profile：显式 15m_1h（legacy 键不变）+ 1h_4h（profile 键/清单/口径）+ CLI/rule-read。"""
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
    monkeypatch.delenv("TIMEFRAME_PROFILE", raising=False)
    monkeypatch.delenv("DATA_ROOT", raising=False)
    yield


def test_legacy_hashes_and_behavior_unchanged():
    cfg = load_system_config()
    assert cfg["data"]["profile"] == "15m_1h"
    assert P.list_profiles() == ["15m_1h", "15m_1h_m15", "15m_1h_v2", "1h_4h", "1h_4h_v2"]
    prof = P.active_profile(cfg)
    assert prof["legacy"] is True and prof["id"] == "15m_1h" and prof["key_profile"] == ""
    # 根目录不再保留 distill.yaml / timeframes / grid_step（单一来源 = profile 目录）
    assert not (P._root() / "config" / "distill.yaml").exists()
    import yaml as _yaml
    raw_sys = _yaml.safe_load((P._root() / "config" / "system.yaml").read_text(encoding="utf-8"))
    assert "timeframes" not in raw_sys["data"] and "grid_step" not in raw_sys["data"]
    assert raw_sys["data"]["profile"] == "15m_1h"
    assert cfg["data"]["grid_step"] == 2   # 15m_1h: 30m / 15m = 2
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
    assert prof["strategy_overrides"]["vp_range"] == {"quality_lookback_bars": 32}
    assert audit_params("BTCUSDT")["profile"] == ""
    assert audit_params("BTCUSDT")["fill_window"] == 8


def test_1h_4h_profile_resolution(monkeypatch):
    monkeypatch.setenv("TIMEFRAME_PROFILE", "1h_4h")
    prof = P.active_profile()
    assert prof["legacy"] is False and prof["id"] == "1h_4h" and prof["key_profile"] == "1h_4h"
    assert (prof["micro"], prof["macro"]) == ("1h", "4h")
    assert prof["windows"] == {"micro_bars": 240, "macro_bars": 210}
    assert prof["decision_interval_minutes"] == 240.0 and prof["grid_step"] == 4
    assert prof["pending_timeout_minutes"] == 240.0
    assert prof["derived_lookbacks"] == {"open_interest": 4, "long_short_ratio": 1, "funding_rate": 1}
    assert prof["strategy_overrides"]["vp_range"] == {"quality_lookback_bars": 8}
    assert prof["read_mode"] == "rule_momentum"
    assert len(prof["profile_hash"]) == 12 and len(prof["scheme_hash"]) == 12

    cfg = load_system_config()
    assert cfg["data"]["profile"] == "1h_4h"
    tf = cfg["data"]["timeframes"]
    assert tf["micro"]["interval"] == "1h" and tf["micro"]["limit"] == 240
    assert tf["macro"]["interval"] == "4h" and tf["macro"]["limit"] == 210
    assert cfg["data"]["grid_step"] == 4
    assert window_bars(cfg) == (240, 210)
    assert pending_timeout_minutes(cfg) == 240.0
    assert pending_fill_window(cfg) == 4
    assert P.decision_interval_minutes("BTCUSDT", cfg) == 240.0
    assert load_strategy_config("vp_range", "BTCUSDT")["quality_lookback_bars"] == 8


def test_1h_4h_changes_keys_and_read_profile(monkeypatch):
    legacy_dv = keys.distill_version()
    legacy_sr = strategy_hash("vp_range", "BTCUSDT")
    legacy_ap = keys.audit_params_hash("BTCUSDT")
    legacy_read = keys.read_key("f" * 12, "model-x", "p" * 12, "v" * 12)
    monkeypatch.setenv("TIMEFRAME_PROFILE", "1h_4h")
    cfg = load_system_config()
    assert keys.distill_version() != legacy_dv
    assert strategy_hash("vp_range", "BTCUSDT") != legacy_sr       # quality lookback 8 vs 32
    assert keys.audit_params_hash("BTCUSDT") != legacy_ap         # fill_window 4 + profile
    sw_read = keys.read_key("f" * 12, "model-x", "p" * 12, "v" * 12)
    assert sw_read != legacy_read
    assert audit_params("BTCUSDT")["profile"] == "1h_4h"
    assert audit_params("BTCUSDT")["fill_window"] == 4
    # 旧 LLM read_meta（无 profile）在新 rule profile 下 stale；新 rule read_meta 不 stale
    cur = query.current_versions(cfg, "BTCUSDT")
    assert cur["read"]["model"] == "rule_momentum"
    assert cur["read"]["prompt_hash"] == "" and cur["read"]["visual_hash"] == ""
    old_meta = {"model": keys.model_of(cfg), "prompt_hash": keys.prompt_hash(),
                "visual_hash": keys.visual_hash(), "read_version": keys.READ_VERSION,
                "distill_version": legacy_dv}
    assert "read" in query.stale_reasons({}, old_meta, cur=cur)
    new_meta = {"model": "rule_momentum", "prompt_hash": "", "visual_hash": "",
                "read_version": keys.RULE_READ_VERSION,
                "profile": "1h_4h", "profile_hash": P.active_profile(cfg)["profile_hash"],
                "distill_version": keys.distill_version()}
    assert query.stale_reasons({}, new_meta, cur=cur) == []
    # read_key_for 走 rule key（0 LLM、与 legacy/LLM key 不同）
    from src.stages.read import read_key_for
    rk = read_key_for("f" * 12, cfg)
    assert rk["model"] == "rule_momentum" and rk["key"] == keys.rule_read_key("f" * 12, P.active_profile(cfg)["profile_hash"])
    assert rk["key"] != legacy_read


def test_manifest_profile_isolation(monkeypatch, tmp_path):
    monkeypatch.setenv("TIMEFRAME_PROFILE", "1h_4h")
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    cfg = load_system_config()
    m = manifest.ensure_manifest("BTCUSDT", cfg)
    assert m["profile"] == "1h_4h" and m["profile_hash"] == P.active_profile(cfg)["profile_hash"]
    assert m["scheme_hash"] == P.active_profile(cfg)["scheme_hash"]
    assert m["default_grid_step"] == 4 and m["decision_interval_minutes"] == 240.0
    assert manifest.verify_manifest("BTCUSDT", cfg)["profile"] == "1h_4h"
    # 同一数据根切回 legacy → 拒绝（必须为 profile 新建数据根）
    monkeypatch.delenv("TIMEFRAME_PROFILE", raising=False)
    with pytest.raises(manifest.ManifestMismatch):
        manifest.verify_manifest("BTCUSDT", load_system_config())
    # legacy 数据根（无 profile）用 1h_4h profile → 拒绝
    monkeypatch.delenv("DATA_ROOT", raising=False)
    monkeypatch.setenv("TIMEFRAME_PROFILE", "1h_4h")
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
    (bad / "distill.yaml").write_text((root / "config" / "timeframes" / "1h_4h" / "distill.yaml").read_text(encoding="utf-8"), encoding="utf-8")
    monkeypatch.setenv("TIMEFRAME_PROFILE", "bad")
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


def test_rule_read_mode_and_manifest_scheme(monkeypatch, tmp_path):
    """rule_momentum read（0 LLM）：确定性合成；read_key/current_versions 走 rule；distill/策略变化不改 scheme。"""
    from src.pipeline.distill import FeaturePack
    from src.pipeline.read import rule_market_read
    from src.stages.read import read_key_for

    monkeypatch.setenv("TIMEFRAME_PROFILE", "1h_4h")
    cfg = load_system_config()
    pack = FeaturePack(
        symbol="BTCUSDT", distilled_at="2026-01-01T00:00:00+00:00",
        macro={"indicators": {"ema": {"9": 110.0, "21": 105.0, "50": 100.0}}},
        micro={"last": {"close": 106.0}, "indicators": {"ema": {"9": 105.0, "21": 104.0}, "rsi": 55.0}},
        regime={"IS_TREND": True, "IS_TREND_STRONG": False}, derived={},
    )
    rd = rule_market_read(pack, "rule_momentum")
    assert rd.macro == "TREND_UP" and rd.micro == "LONG_LIMIT" and rd.macro_confidence == "medium"
    pack_hold = FeaturePack(symbol="BTCUSDT", distilled_at="x",
                            macro=pack.macro, micro={"last": {"close": 106.0}, "indicators": {"ema": {"9": 100.0, "21": 104.0}, "rsi": 40.0}},
                            regime={"IS_TREND": True}, derived={})
    assert rule_market_read(pack_hold, "rule_momentum").micro == "HOLD"
    rk = read_key_for("f" * 12, cfg)
    assert rk["model"] == "rule_momentum" and rk["read_version"] == keys.RULE_READ_VERSION
    assert rk["prompt_hash"] == "" and rk["visual_hash"] == ""
    # 数据根只绑定 scheme_hash：profile_hash 元数据过期（例如 distill 重校准）不要求新根，verify 会刷新
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    cfg = load_system_config()
    m = manifest.ensure_manifest("BTCUSDT", cfg)
    import json as _json
    mp = manifest.manifest_path("BTCUSDT", cfg)
    m["profile_hash"] = "stale0000000"; mp.write_text(_json.dumps(m), encoding="utf-8")
    m2 = manifest.verify_manifest("BTCUSDT", cfg)
    assert m2["profile_hash"] == P.active_profile(cfg)["profile_hash"]


def test_profile_switch_helpers_research_and_print_env(monkeypatch, capsys):
    """周期切换元数据：约定根/研究标记/写回能力/--print-env（不写 system.yaml）。"""
    assert P.default_data_root("15m_1h") == "backtest"
    assert P.default_data_root("1h_4h") == "backtest_1h_4h"
    assert P.default_data_root("15m_1h_v2") == "/tmp/bs_15m_1h_v2"
    legacy = P.active_profile(profile_id="15m_1h")
    assert legacy["writeback"] is True and legacy["research"] is False
    v2 = P.active_profile(profile_id="15m_1h_v2")
    assert v2["research"] is True and v2["writeback"] is False and v2["shadow_root"] == "/tmp/bs_15m_1h_v2"
    sys_bf = (P._root() / "config" / "system.yaml").read_text(encoding="utf-8")
    rc = P._cli(["use", "1h_4h", "--print-env"])
    out = capsys.readouterr().out
    assert rc == 0 and "export TIMEFRAME_PROFILE=1h_4h" in out and "DATA_ROOT=backtest_1h_4h" in out
    assert (P._root() / "config" / "system.yaml").read_text(encoding="utf-8") == sys_bf   # 不写配置


def test_profile_status_readonly(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("TIMEFRAME_PROFILE", "1h_4h")
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    rc = P._cli(["status"])
    out = capsys.readouterr().out
    assert rc == 0
    assert "profile=1h_4h" in out and "source=env TIMEFRAME_PROFILE" in out
    assert "writeback=False" in out and "research=False" in out
    assert "数据根无已注册 symbol history" in out   # 空根：只提示，不失败


def test_history_cli_env_and_registry(monkeypatch):
    from src.pipeline.data import load_system_config
    from src.stages import history as hist_cli
    from src.stages import common
    from src.pipeline.symbol_config import all_symbols

    import os
    from types import SimpleNamespace
    from src.utils import env_switch
    saved = {k: os.environ.get(k) for k in ("TIMEFRAME_PROFILE", "DATA_ROOT")}
    os.environ.pop("TIMEFRAME_PROFILE", None); os.environ.pop("DATA_ROOT", None)
    try:
        env_switch.apply_switch_args(SimpleNamespace(timeframe="1h_4h", data_root=None))
        assert os.environ["TIMEFRAME_PROFILE"] == "1h_4h"
        assert os.environ["DATA_ROOT"] == "backtest_1h_4h"
        env_switch.apply_switch_args(SimpleNamespace(timeframe=None, data_root="/tmp/custom_root"))
        assert os.environ["DATA_ROOT"] == "/tmp/custom_root"
        cfg = load_system_config()
        known = sorted(all_symbols())
        assert hist_cli._resolve_registered("BTC", cfg, known) == "BTCUSDT"
        with pytest.raises(ValueError, match="未知 symbol"):
            hist_cli._resolve_registered("FOO", cfg, known)
    finally:
        for k, v in saved.items():
            if v is None: os.environ.pop(k, None)
            else: os.environ[k] = v


def test_decision_micro_bars_config_and_15m_grid():
    """micro × N 可配置：30m baseline N=2；15m research grid N=1；1h_4h N=4。"""
    a = P.active_profile(profile_id="15m_1h")
    b = P.active_profile(profile_id="15m_1h_m15")
    c = P.active_profile(profile_id="1h_4h")
    assert (a["decision_micro_bars"], a["grid_step"], a["decision_interval_minutes"]) == (2, 2, 30.0)
    assert (b["decision_micro_bars"], b["grid_step"], b["decision_interval_minutes"]) == (1, 1, 15.0)
    assert (c["decision_micro_bars"], c["grid_step"], c["decision_interval_minutes"]) == (4, 4, 240.0)
    assert b["id"] == "15m_1h_m15" and b["key_era"] == "profile"
