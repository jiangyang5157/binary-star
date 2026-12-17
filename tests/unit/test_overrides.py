"""A′ overrides：单一 instruments.yaml + strategies/<name>/overrides/<SYM>.yaml 的域解析/优先级/兼容。"""
from __future__ import annotations

import shutil
from pathlib import Path

import pytest
import yaml

from src.execution.exit_policy import audit_cost_params, load_exit_policy
from src.pipeline import overrides
from src.pipeline.symbol_config import all_symbols, load_symbol_config
from src.store import keys
from src.strategies.base import load_strategy_config, strategy_hash

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def proj(tmp_path, monkeypatch):
    p = tmp_path / "proj"; p.mkdir()
    shutil.copytree(ROOT / "config", p / "config")
    (p / "src").mkdir(); shutil.copytree(ROOT / "src" / "strategies", p / "src" / "strategies")
    # 清掉真实策略 override/legacy 文件，保证测试基线
    for f in (p / "config" / "strategies").glob("*/overrides/*.yaml"):
        f.unlink()
    for f in (p / "config" / "strategies").glob("*/symbols/*.yaml"):
        f.unlink()
    import src.execution.exit_policy as ep
    import src.pipeline.overrides as ov
    import src.pipeline.profile as prof
    import src.pipeline.symbol_config as sc
    import src.strategies.base as base
    for mod in (base, ep, ov, prof, sc):
        monkeypatch.setattr(mod, "resolve_project_root", lambda _p=p: str(_p))
    return p


def _write_override(p: Path, strategy: str, symbol: str, doc: dict, default: bool = False):
    d = p / "config" / "strategies" / strategy / "overrides"; d.mkdir(parents=True, exist_ok=True)
    (d / ("default.yaml" if default else f"{symbol}.yaml")).write_text(yaml.safe_dump(doc, sort_keys=False), encoding="utf-8")


def test_instruments_registry_and_legacy_symbol_compat(proj):
    assert all_symbols() == ["BTCUSDT", "XAUTUSDT"]
    cfg = load_symbol_config("BTCUSDT")
    assert cfg["precision_qty"] == 4 and cfg["sl_slippage_buffer"] == 10.0 and cfg["min_order_qty"] == 0.001
    # 旧 config/symbols 仍作为兼容层被读取（不改旧行为）
    (proj / "config" / "symbols").mkdir(parents=True, exist_ok=True)
    (proj / "config" / "symbols" / "BTCUSDT.yaml").write_text(yaml.safe_dump({"symbol": "BTCUSDT", "sl_slippage_buffer": 7.0}), encoding="utf-8")
    assert load_symbol_config("BTCUSDT")["sl_slippage_buffer"] == 7.0
    # 旧 strategy symbols 覆盖仍生效
    (proj / "config" / "strategies" / "vp_trend" / "symbols").mkdir(parents=True, exist_ok=True)
    (proj / "config" / "strategies" / "vp_trend" / "symbols" / "BTCUSDT.yaml").write_text(yaml.safe_dump({"min_rr": 1.6}), encoding="utf-8")
    assert load_strategy_config("vp_trend", "BTCUSDT")["min_rr"] == 1.6


def test_override_domains_and_passthrough(proj):
    _write_override(proj, "vp_trend", "BTCUSDT", {
        "schema": 1, "symbol": "BTCUSDT", "meta": {"note": "t"},
        "overrides": {
            "strategy": {"min_rr": 1.8},
            "execution": {"sl_slippage_buffer": 5.0},
            "exit_policy": {"breakeven_r": 0.8, "trail": {"start_r": 0.6}},
            "read": {"prompt_variant": "base"},
            "custom_ext": {"foo": 1},
        },
    })
    doc = overrides.load_override_doc("vp_trend", "BTCUSDT")
    assert doc["symbol"] == "BTCUSDT" and doc["hash"]
    assert overrides.resolve_override("vp_trend", "BTCUSDT", "custom_ext") == {"foo": 1}
    assert overrides.known_override_symbols("vp_trend") == ["BTCUSDT"]
    assert load_strategy_config("vp_trend", "BTCUSDT")["min_rr"] == 1.8
    assert load_symbol_config("BTCUSDT", "vp_trend")["sl_slippage_buffer"] == 5.0
    assert load_exit_policy(symbol="BTCUSDT", strategy="vp_trend").breakeven_r == 0.8
    assert load_exit_policy(symbol="BTCUSDT", strategy="vp_trend").trail_start_r == 0.6
    # 无 strategy 时不受新 override 影响（兼容）
    assert load_symbol_config("BTCUSDT")["sl_slippage_buffer"] == 10.0
    assert load_exit_policy(symbol="BTCUSDT").breakeven_r == 1.0


def test_precedence_profile_defaults_legacy_symbol_new_override(proj, monkeypatch):
    import src.pipeline.profile as prof
    orig = prof.active_profile
    def fake(cfg=None, profile_id=None):
        p = orig(cfg, profile_id); p = dict(p); p["strategy_defaults"] = {"vp_trend": {"min_rr": 1.4}}; return p
    monkeypatch.setattr(prof, "active_profile", fake)
    # global config min_rr=1
    assert load_strategy_config("vp_trend", "BTCUSDT")["min_rr"] == 1.4
    (proj / "config" / "strategies" / "vp_trend" / "symbols").mkdir(parents=True, exist_ok=True)
    (proj / "config" / "strategies" / "vp_trend" / "symbols" / "BTCUSDT.yaml").write_text(yaml.safe_dump({"min_rr": 1.6}), encoding="utf-8")
    assert load_strategy_config("vp_trend", "BTCUSDT")["min_rr"] == 1.6
    _write_override(proj, "vp_trend", "BTCUSDT", {"schema": 1, "symbol": "BTCUSDT", "overrides": {"strategy": {"min_rr": 1.8}}})
    assert load_strategy_config("vp_trend", "BTCUSDT")["min_rr"] == 1.8
    # strategy_hash 包含生效覆盖；新 override 改变 hash，清理后恢复
    h_with = strategy_hash("vp_trend", "BTCUSDT")
    _write_override(proj, "vp_trend", "BTCUSDT", {"schema": 1, "symbol": "BTCUSDT", "overrides": {}})
    assert strategy_hash("vp_trend", "BTCUSDT") != h_with


def test_default_override_layer_and_exit_execution_keys(proj):
    _write_override(proj, "vp_trend", "BTCUSDT", {"schema": 1, "symbol": "BTCUSDT", "overrides": {"strategy": {"min_rr": 1.5}, "exit_policy": {"breakeven_r": 1.2}}}, default=True)
    _write_override(proj, "vp_trend", "BTCUSDT", {"schema": 1, "symbol": "BTCUSDT", "overrides": {"strategy": {"min_rr": 1.9}, "execution": {"sl_slippage_buffer": 3.0}}})
    assert load_strategy_config("vp_trend", "BTCUSDT")["min_rr"] == 1.9
    assert load_exit_policy(symbol="BTCUSDT", strategy="vp_trend").breakeven_r == 1.2
    fee_b, buf_b = audit_cost_params("BTCUSDT", strategy="vp_trend")
    assert buf_b == 3.0 and fee_b == 0.001
    assert keys.exit_policy_hash("BTCUSDT", strategy="vp_trend") != keys.exit_policy_hash("BTCUSDT")
    assert keys.audit_params_hash("BTCUSDT", strategy="vp_trend") != keys.audit_params_hash("BTCUSDT")
    assert overrides.effective_override_hash("vp_trend", "BTCUSDT")


@pytest.mark.parametrize("doc", [
    {"schema": 2, "overrides": {}},
    {"schema": 1, "symbol": "XAUTUSDT", "overrides": {}},  # mismatch with filename
    {"schema": 1, "overrides": {"bad-domain": {}}},
    {"schema": 1, "overrides": {"schema": {}}},
    {"schema": 1, "overrides": {"execution": {"unknown": 1}}},
    {"schema": 1, "overrides": {"exit_policy": {"trail": 1}}},
])
def test_override_validation_errors(proj, doc):
    _write_override(proj, "vp_trend", "BTCUSDT", doc)
    with pytest.raises(ValueError):
        overrides.load_override_doc("vp_trend", "BTCUSDT")
