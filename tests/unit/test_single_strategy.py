"""P2a：单策略解析 + 单策略 decision/run（旧多策略 API 仍兼容）。"""
from __future__ import annotations

import importlib.util
import shutil
from pathlib import Path

import pytest

from src.pipeline.data import load_system_config
from src.stages import common, decision, run
from src.store import keys

ROOT = Path(__file__).resolve().parents[2]
BUILDER = ROOT / "scripts" / "build_mock.py"


def _load_builder():
    spec = importlib.util.spec_from_file_location("build_mock", BUILDER)
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod); return mod


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    out = tmp_path_factory.mktemp("onedata") / "data"
    rows = _load_builder().build(out)
    return out, rows


@pytest.fixture
def data_root(built, tmp_path, monkeypatch):
    root = tmp_path / "data"; shutil.copytree(built[0], root)
    monkeypatch.setenv("BINARY_STAR_DATA_ROOT", str(root))
    from src.utils import run_log
    monkeypatch.setattr(run_log, "logs_dir", lambda: root / "logs")
    return root


def test_resolve_strategy_rules():
    # 当前 repo 两个策略都 enabled → 不显式指定应报错
    with pytest.raises(ValueError, match="多个策略已启用"):
        common.resolve_strategy("BTCUSDT")
    assert common.resolve_strategy("BTCUSDT", "vp_trend") == "vp_trend"
    assert common.resolve_strategy("BTCUSDT", "vp_range") == "vp_range"
    with pytest.raises(ValueError, match="只能选一个"):
        common.resolve_strategy("BTCUSDT", "vp_trend,vp_range")
    with pytest.raises(ValueError, match="未启用|不存在"):
        common.resolve_strategy("BTCUSDT", "not_a_strategy")


def test_single_decision_payload_and_key_differs_from_multi(data_root):
    import json
    import os
    # 用已有 mock decision 的 ts/read 快速重建单策略 decision（复用 mock 已生成的 feature/read）
    fname = next(iter(sorted(os.listdir(data_root / "BTCUSDT" / "decision"))))
    d0 = json.load(open(data_root / "BTCUSDT" / "decision" / fname))
    ts = int(d0["ts"])
    cfg = load_system_config()
    # 多策略 key
    multi_key = d0.get("key")
    single = decision.build_decision("BTCUSDT", ts, ["vp_trend"], cfg, client=None, single=True)
    assert single is not None
    assert single["strategy"] == "vp_trend" and single["mode"] == "single"
    assert list(single["strategies"].keys()) == ["vp_trend"]
    assert len(single["actions"]) == 1
    assert single["key"] == keys.decision_key(single["read_key"], {"vp_trend": single["strategies"]["vp_trend"]})
    assert single["key"] != multi_key
    # 单策略 run_one 走同一路径
    res = run.run_one("BTCUSDT", ts, ["vp_trend"], cfg, client=None, ensure=False, single=True)
    assert res["decision"] and res["decision"].get("strategy") == "vp_trend"
    assert res["actions"] and len(res["actions"]) == 1


def test_single_run_audit_chain_and_legacy_multi_still_works(data_root):
    """单策略 run_one + audit 走通；同 ts 旧多策略 build_decision 仍可读（兼容期）。"""
    import json
    import os
    fname = next(iter(sorted(os.listdir(data_root / "BTCUSDT" / "decision"))))
    ts = int(json.load(open(data_root / "BTCUSDT" / "decision" / fname))["ts"])
    cfg = load_system_config()
    res = run.run_one("BTCUSDT", ts, ["vp_trend"], cfg, client=None, ensure=False, do_audit=True, single=True)
    assert res["decision"] and res["decision"].get("mode") == "single"
    assert "audit" in res and res["audit"].get("status") in ("hold", "resolved", "open", "pending", "written")
    # 旧多策略路径（兼容期）仍可构建
    multi = decision.build_decision("BTCUSDT", ts, ["vp_trend", "vp_range"], cfg, client=None)
    assert multi is not None and "strategy" not in multi and set(multi["strategies"]) == {"vp_trend", "vp_range"}


def test_dashboard_plan_accepts_single_strategy(data_root):
    """P2c：dashboard run/backtest plan 支持单 strategy 参数；非法/未启用 400。"""
    from fastapi.testclient import TestClient
    from src.dashboard.server import app

    import json
    import os
    fname = next(iter(sorted(os.listdir(data_root / "BTCUSDT" / "decision"))))
    ts = int(json.load(open(data_root / "BTCUSDT" / "decision" / fname))["ts"])
    c = TestClient(app)
    r = c.get("/api/run/plan/BTC", params={"ts": ts, "strategy": "vp_trend"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body.get("strategies") == ["vp_trend"]
    bad = c.get("/api/run/plan/BTC", params={"ts": ts, "strategy": "nope"})
    assert bad.status_code == 400
    multi = c.get("/api/run/plan/BTC", params={"ts": ts, "strategy": "vp_trend,vp_range"})
    assert multi.status_code == 400
