"""策略 bundle：kind / prompt（config.prompt 或 prompt.md）/ prompt 进 strategy_hash；read 的 v2 上下文。"""
from __future__ import annotations

import shutil
from pathlib import Path

import pytest
import yaml

from src.pipeline.distill import FeaturePack
from src.pipeline.read import _feature_context
from src.strategies.base import load_strategy_config, load_strategy_prompt, strategy_hash, strategy_kind

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def proj(tmp_path, monkeypatch):
    p = tmp_path / "proj"; p.mkdir()
    shutil.copytree(ROOT / "config", p / "config")
    (p / "src").mkdir(); shutil.copytree(ROOT / "src" / "strategies", p / "src" / "strategies")
    for f in (p / "config" / "strategies").glob("*/overrides/*.yaml*"):
        f.unlink()
    import src.pipeline.profile as prof
    import src.strategies.base as base
    for m in (base, prof):
        monkeypatch.setattr(m, "resolve_project_root", lambda _p=p: str(_p))
    return p


def test_kind_default_rule_and_prompt_absent(proj):
    assert strategy_kind("vp_trend") == "rule"
    assert load_strategy_prompt("vp_trend") == ""


def test_prompt_md_and_kind_and_hash(proj):
    sd = proj / "config" / "strategies" / "vp_trend"
    h0 = strategy_hash("vp_trend", "BTCUSDT")
    (sd / "prompt.md").write_text("You are a trend pullback classifier. Output JSON.", encoding="utf-8")
    cfg = yaml.safe_load((sd / "config.yaml").read_text(encoding="utf-8")); cfg["kind"] = "classifier"
    (sd / "config.yaml").write_text(yaml.safe_dump(cfg, sort_keys=False), encoding="utf-8")
    assert strategy_kind("vp_trend", "BTCUSDT") == "classifier"
    assert "trend pullback" in load_strategy_prompt("vp_trend")
    h1 = strategy_hash("vp_trend", "BTCUSDT")
    assert h1 != h0
    # 改 prompt → hash 变；改回 → hash 恢复
    (sd / "prompt.md").write_text("Different prompt.", encoding="utf-8")
    assert strategy_hash("vp_trend", "BTCUSDT") != h1
    (sd / "prompt.md").write_text("You are a trend pullback classifier. Output JSON.", encoding="utf-8")
    assert strategy_hash("vp_trend", "BTCUSDT") == h1


def test_prompt_custom_path_and_traversal_rejected(proj):
    sd = proj / "config" / "strategies" / "vp_trend"
    (sd / "classifier_brief.md").write_text("custom brief", encoding="utf-8")
    cfg = yaml.safe_load((sd / "config.yaml").read_text(encoding="utf-8")); cfg["prompt"] = "classifier_brief.md"
    (sd / "config.yaml").write_text(yaml.safe_dump(cfg, sort_keys=False), encoding="utf-8")
    assert load_strategy_prompt("vp_trend") == "custom brief"
    cfg["prompt"] = "../../../secret.md"
    (sd / "config.yaml").write_text(yaml.safe_dump(cfg, sort_keys=False), encoding="utf-8")
    with pytest.raises(ValueError, match="策略目录内"):
        load_strategy_prompt("vp_trend")


def test_read_feature_context_includes_v2_only_when_present():
    base = dict(symbol="BTCUSDT", distilled_at="", macro={"structure": {}, "indicators": {}},
                micro={"structure": {}, "indicators": {}}, regime={}, derived={})
    legacy = _feature_context(FeaturePack(**base))
    assert "v2" not in legacy
    raw_v2 = {"version": 2, "flow": {"available": True, "volatility": {"rv24": 0.01}},
              "derived_series": {"oi": {"last": 1.0}}, "vp": {"macro": {"zones": []}, "micro": {}, "prior": {"available": False}}}
    v2 = _feature_context(FeaturePack(**base, v2=raw_v2))
    assert v2["v2"]["version"] == 2 and v2["v2"]["flow"]["rv24"] == 0.01
    assert v2["v2"]["derived_series"]["oi"]["last"] == 1.0 and v2["macro"] == legacy["macro"]
