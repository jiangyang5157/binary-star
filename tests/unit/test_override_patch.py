"""统一 override patcher：单文件写回 strategy/execution/exit_policy/外部 domain + 校验/备份。"""
from __future__ import annotations

import shutil
from pathlib import Path

import pytest
import yaml

from src.execution.exit_policy import load_exit_policy
from src.pipeline import override_patch
from src.pipeline.symbol_config import load_symbol_config
from src.strategies.base import load_strategy_config, strategy_hash

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def proj(tmp_path, monkeypatch):
    p = tmp_path / "proj"; p.mkdir()
    shutil.copytree(ROOT / "config", p / "config")
    (p / "src").mkdir(); shutil.copytree(ROOT / "src" / "strategies", p / "src" / "strategies")
    for f in (p / "config" / "strategies").glob("*/overrides/*.yaml"):
        f.unlink()
    for f in (p / "config" / "strategies").glob("*/symbols/*.yaml"):
        f.unlink()
    import src.execution.exit_policy as ep
    import src.pipeline.overrides as ov
    import src.pipeline.profile as prof
    import src.pipeline.symbol_config as sc
    import src.strategies.base as base
    for m in (base, ep, ov, prof, sc):
        monkeypatch.setattr(m, "resolve_project_root", lambda _p=p: str(_p))
    return p


def test_patch_single_file_all_domains(proj):
    h0 = strategy_hash("vp_trend", "BTCUSDT")
    res = override_patch.patch_override("BTCUSDT", "vp_trend", {
        "strategy": {"min_rr": 1.4},
        "execution": {"sl_slippage_buffer": 5.0},
        "exit_policy": {"breakeven_r": 1.2, "trail": {"start_r": 0.7}},
        "read": {"prompt_variant": "base"},
    }, root=proj)
    assert res["file"] == "config/strategies/vp_trend/overrides/BTCUSDT.yaml"
    assert set(res["written"]) == {"strategy", "execution", "exit_policy", "read"}
    p = proj / res["file"]
    doc = yaml.safe_load(p.read_text(encoding="utf-8"))
    assert doc["schema"] == 1 and doc["symbol"] == "BTCUSDT"
    assert "meta" not in doc   # 空 meta 不落盘；不写迁移/历史备注
    assert doc["overrides"]["execution"]["sl_slippage_buffer"] == 5.0
    assert load_strategy_config("vp_trend", "BTCUSDT")["min_rr"] == 1.4
    assert strategy_hash("vp_trend", "BTCUSDT") != h0
    assert load_symbol_config("BTCUSDT", "vp_trend")["sl_slippage_buffer"] == 5.0
    ep = load_exit_policy(symbol="BTCUSDT", strategy="vp_trend")
    assert ep.breakeven_r == 1.2 and ep.trail_start_r == 0.7 and ep.trail_distance_r == 1.0
    # 其它 symbol / global / legacy 不动
    assert load_strategy_config("vp_trend", "XAUTUSDT")["min_rr"] == 1
    assert not (proj / "config" / "strategies" / "vp_trend" / "overrides" / "XAUTUSDT.yaml").exists()


def test_second_patch_merges_and_skips_same(proj):
    override_patch.patch_override("XAUTUSDT", "vp_trend", {"strategy": {"min_rr": 1.4}}, root=proj)
    res = override_patch.patch_override("XAUTUSDT", "vp_trend", {
        "strategy": {"min_rr": 1.4, "structural_buffer_atr": 0.9},
        "exit_policy": {"breakeven_r": 1.6},
    }, root=proj)
    assert res["written"]["strategy"] == {"structural_buffer_atr": {"old": None, "new": 0.9}}
    assert res["skipped"]["strategy"] == ["min_rr"]
    assert res["backup"] == "config/strategies/vp_trend/overrides/XAUTUSDT.yaml.bak"
    cfg = load_strategy_config("vp_trend", "XAUTUSDT")
    assert cfg["min_rr"] == 1.4 and cfg["structural_buffer_atr"] == 0.9
    assert load_exit_policy(symbol="XAUTUSDT", strategy="vp_trend").breakeven_r == 1.6
    # 重复同样内容 → 无变化
    with pytest.raises(ValueError):
        override_patch.patch_override("XAUTUSDT", "vp_trend", {"strategy": {"min_rr": 1.4, "structural_buffer_atr": 0.9}, "exit_policy": {"breakeven_r": 1.6}}, root=proj)


@pytest.mark.parametrize("domains,msg", [
    ({"strategy": {"not_a_param": 1}}, "未知/不可写"),
    ({"execution": {"bad": 1}}, "未知字段"),
    ({"exit_policy": {"bad": 1}}, "未知字段"),
    ({"Bad-Domain": {"x": 1}}, "非法/保留"),
    ({"": {"x": 1}}, "非法/保留"),
])
def test_validation_errors(proj, domains, msg):
    with pytest.raises(ValueError, match=msg):
        override_patch.patch_override("BTCUSDT", "vp_trend", domains, root=proj)
    # 失败不落盘
    assert not (proj / "config" / "strategies" / "vp_trend" / "overrides" / "BTCUSDT.yaml").exists()


def test_unknown_external_domain_allowed(proj):
    res = override_patch.patch_override("BTCUSDT", "vp_trend", {"notification": {"channel": "x"}}, root=proj)
    assert res["written"]["notification"]["channel"]["new"] == "x"
    doc = yaml.safe_load((proj / res["file"]).read_text(encoding="utf-8"))
    assert doc["overrides"]["notification"] == {"channel": "x"}


def test_existing_meta_is_preserved(proj):
    """meta 可选：已有真实结构化 meta 保留；空 meta 不新增。"""
    p = proj / "config" / "strategies" / "vp_trend" / "overrides" / "BTCUSDT.yaml"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text('schema: 1\nsymbol: BTCUSDT\nmeta:\n  rationale: "wider buffer for BTC volatility"\noverrides:\n  strategy:\n    min_rr: 1.4\n', encoding="utf-8")
    override_patch.patch_override("BTCUSDT", "vp_trend", {"strategy": {"min_rr": 1.5}}, root=proj)
    doc = yaml.safe_load(p.read_text(encoding="utf-8"))
    assert doc["meta"] == {"rationale": "wider buffer for BTC volatility"}
    assert doc["overrides"]["strategy"]["min_rr"] == 1.5
