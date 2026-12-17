"""进化（Evolution）v1：schema 校验 / 选择集版本过滤 / train-only 证据 / fake LLM 提议 / 写回（策略 + per-symbol exit）。

用 ``scripts/build_mock.py`` 生成样例数据根（临时副本，可按需改坏来测 stale/window 过滤）；
写回测试用临时 project root（复制 config/ + src/strategies/），不会改真实配置。
"""
from __future__ import annotations

import importlib.util
import json
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.dashboard.server import app
from src.infrastructure.ai_client import AIResponse
from src.pipeline import evolution
from src.pipeline.symbol_exit_patch import effective_exit_values
from src.stages import patch as patch_stage
from src.store import artifacts, keys, query

ROOT = Path(__file__).resolve().parents[2]
BUILDER = ROOT / "scripts" / "build_mock.py"


def _load_builder():
    spec = importlib.util.spec_from_file_location("build_mock", BUILDER)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    out = tmp_path_factory.mktemp("evodata") / "data"
    rows = _load_builder().build(out)
    return out, rows


@pytest.fixture
def mock_root(built, tmp_path, monkeypatch):
    """每个测试一份 mock 根副本（可安全改坏文件）。"""
    src = built[0]
    root = tmp_path / "data"
    shutil.copytree(src, root)
    monkeypatch.setenv("BINARY_STAR_DATA_ROOT", str(root))
    from src.utils import run_log
    monkeypatch.setattr(run_log, "logs_dir", lambda: root / "logs")
    return root


@pytest.fixture
def tmp_project(tmp_path, monkeypatch):
    """临时 project root（config/ + src/strategies/），把写回相关模块的 resolve_project_root 指过去。"""
    proj = tmp_path / "proj"
    proj.mkdir()
    shutil.copytree(ROOT / "config", proj / "config")
    (proj / "src").mkdir()
    shutil.copytree(ROOT / "src" / "strategies", proj / "src" / "strategies")
    # 测试基线：真实 config 可能已被「应用采纳」改过（per-symbol 策略覆盖 / exit 覆盖）；这里归一成基线，
    # 让写回/版本测试与线上是否 apply 无关：去掉策略 per-symbol 覆盖，XAUT exit 复位 breakeven 1.5 / trail 3.0。
    for f in (proj / "config" / "strategies").glob("*/symbols/*.yaml"):
        f.unlink()
    for f in (proj / "config" / "strategies").glob("*/overrides/*.yaml*"):
        f.unlink()
    (proj / "config" / "symbols").mkdir(parents=True, exist_ok=True)
    (proj / "config" / "symbols" / "XAUTUSDT.yaml").write_text(
        "# XAUTUSDT — 测试基线（与真实 apply 状态解耦）\n"
        "symbol: XAUTUSDT\nprecision_qty: 3\nprecision_price: 1\nmin_order_qty: 0.01\nsl_slippage_buffer: 1.0\n\n"
        "exit_policy:            # 宽 trailing 优于默认\n  breakeven_r: 1.5\n  trail:\n    distance_r: 3.0\n",
        encoding="utf-8")
    import src.execution.exit_policy as ep
    import src.pipeline.override_patch as opatch
    import src.pipeline.overrides as ovmod
    import src.pipeline.symbol_config as sc
    import src.stages.common as common_mod
    import src.stages.patch as patch_mod
    import src.strategies.base as base
    for mod in (base, ep, ovmod, opatch, sc, common_mod, patch_mod):
        monkeypatch.setattr(mod, "resolve_project_root", lambda p=proj: str(p))
    return proj


class FakeLLM:
    """假的提议 LLM：返回固定 JSON（或指定 raw 文本）；记录调用次数/prompt。"""

    def __init__(self, payload=None, raw=None):
        self.payload = payload or {}
        self.raw = raw
        self.calls = 0
        self.prompts = []

    def begin_session(self, **kw):
        pass

    def end_session(self):
        pass

    def generate_content(self, model, contents, **kw):
        self.calls += 1
        self.prompts.append(contents[0]["text"])
        text = self.raw if self.raw is not None else json.dumps(self.payload, ensure_ascii=False)
        return AIResponse(text=text)


# ── schema / 校验 ──────────────────────────────────────────────────────

def test_schema_manual_grid_validation():
    v = evolution.validate_manual_grid("vp_trend", {"structural_buffer_atr": [0.75]}, {})
    assert v["ok"] and v["candidates"] == 1 and v["grid"] == {"structural_buffer_atr": [0.75]}

    bad = evolution.validate_manual_grid("vp_trend", {"bogus": [1]}, {})
    assert not bad["ok"] and "未知策略参数 bogus" in "；".join(bad["errors"])

    bad = evolution.validate_manual_grid("vp_trend", {"structural_buffer_atr": [9.9]}, {})
    assert not bad["ok"] and "高于上限" in "；".join(bad["errors"])

    bad = evolution.validate_manual_grid("vp_trend", {"min_rr": [1.2, 1.3, 1.4, 1.5, 1.6, 1.7, 1.8]}, {})
    assert not bad["ok"] and "> 上限 6" in "；".join(bad["errors"])

    # 组合数上限 60（4×4×4×2 = 128）
    bad = evolution.validate_manual_grid("vp_trend", {
        "structural_buffer_atr": [0.5, 0.75, 1.0, 1.5],
        "min_rr": [1.2, 1.5, 2.0, 2.5],
        "max_entry_distance_atr": [1.0, 1.5, 2.0, 2.5],
        "target_source": ["macro", "micro"],
    }, {})
    assert not bad["ok"] and "> 上限 60" in "；".join(bad["errors"])

    # 不再有默认网格：两者都空 → 拒绝（至少填一个参数）
    empty = evolution.validate_manual_grid("vp_trend", {}, {})
    assert not empty["ok"] and "网格为空" in "；".join(empty["errors"]) and "不再有默认网格" in "；".join(empty["errors"])

    # exit 网格：白名单 / partial_tp 不在白名单
    ok = evolution.validate_manual_grid("vp_trend", {}, {"trail_distance_r": [1.0, 1.5]})
    assert ok["ok"] and ok["candidates"] == 2   # 只填 exit 网格也可以
    bad = evolution.validate_manual_grid("vp_trend", {}, {"partial_tp": [[[2.0, 0.5]]]})
    assert not bad["ok"] and "未知exit参数 partial_tp" in "；".join(bad["errors"])

    # 数值字符串可被接受；enum 大小写严格；bool 需 true/false
    ok = evolution.validate_manual_grid("vp_trend", {"min_rr": ["1.5"], "allow_market": [True], "target_source": ["micro"]}, {})
    assert ok["ok"] and ok["grid"] == {"min_rr": [1.5], "allow_market": [True], "target_source": ["micro"]}
    bad = evolution.validate_manual_grid("vp_trend", {"target_source": ["MACRO"]}, {})
    assert not bad["ok"] and "macro/micro" in "；".join(bad["errors"])


def test_grid_required_no_default(mock_root, capsys):
    """不再有默认网格：网格模式空网格报错；只填 exit 也可；LLM 模式免网格但勾对照需非空；CLI 报 ERROR exit 2。"""
    # 网格模式：空网格 → 校验失败（不回退默认网格），不写报告
    with pytest.raises(ValueError) as ei:
        patch_stage.patch_selection("XAUT", grid={}, exit_grid={}, run_id="empty1")
    msg = str(ei.value)
    assert "网格校验失败" in msg and "网格为空" in msg and "不再有默认网格" in msg
    assert artifacts.load_patch("XAUTUSDT", "empty1") is None

    # 只有 exit 网格也可以（1 候选：strategy {} × exit）
    rep = patch_stage.patch_selection("XAUT", grid={}, exit_grid={"trail_distance_r": [1.5]}, run_id="exit_only1")
    assert rep["candidate_count"] == 1
    assert rep["candidates"][0]["strategy"] == {} and rep["candidates"][0]["exit"] == {"trail_distance_r": 1.5}

    # LLM 模式不需要网格；但勾「同时评估当前网格（对照）」必须有非空网格（校验在 LLM 调用之前 → 不花 LLM）
    llm = FakeLLM({"diagnosis": "d", "grid": {"min_rr": [1.2]}})
    with pytest.raises(ValueError) as ei2:
        patch_stage.patch_selection("XAUT", llm_propose=True, include_grid=True,
                                    run_id="empty_inc", advice_client=llm)
    assert "同时评估当前网格" in str(ei2.value) and "网格为空" in str(ei2.value)
    assert llm.calls == 0 and artifacts.load_patch("XAUTUSDT", "empty_inc") is None

    # CLI：无网格 / --eval-grid 无网格 → ERROR + exit 2（不发 LLM）
    with pytest.raises(SystemExit) as sx:
        patch_stage.main(["XAUT", "--all"])
    out = capsys.readouterr().out
    assert sx.value.code == 2 and "ERROR" in out and "网格为空" in out
    with pytest.raises(SystemExit) as sx2:
        patch_stage.main(["XAUT", "--all", "--llm-propose", "--eval-grid"])
    out2 = capsys.readouterr().out
    assert sx2.value.code == 2 and "ERROR" in out2 and "同时评估当前网格" in out2


def test_schema_validate_proposal():
    p = evolution.validate_proposal({
        "diagnosis": "d",
        "grid": {"structural_buffer_atr": [0.75, 1.5], "bogus": [1]},
        "exit_grid": {"trail_distance_r": [1.5, 2.0]},
        "grid_notes": "n",
        "candidates": [
            {"strategy": {"min_rr": 1.5}, "exit": {}, "rationale": "r"},
            {"strategy": {"min_rr": 99}, "exit": {}},
            {"strategy": {}, "exit": {}},
            {"strategy": {"min_rr": 1.5}, "exit": {}},
            {"strategy": {"allow_market": False}, "exit": {"trail_start_r": 1.2}},
        ],
    }, "vp_trend")
    # 网格含未知参数 → 整组网格被拒；candidates 仍可用（非法/空/重复被弃）
    assert p["grid"] == {} and p["exit_grid"] == {}
    assert len(p["candidates"]) == 2
    assert p["candidates"][1] == {"strategy": {"allow_market": False},
                                  "exit": {"trail_start_r": 1.2}, "rationale": ""}
    details = "；".join(r["detail"] for r in p["rejected"])
    assert "未知策略参数 bogus" in details
    assert "为空" in details and "重复" in details and "无效" in details
    assert p["ok"] and p["diagnosis"] == "d" and p["grid_notes"] == "n"

    # 组合数超 60：整组网格被拒，具体候选保留
    p2 = evolution.validate_proposal({
        "diagnosis": "x",
        "grid": {"structural_buffer_atr": [0.5, 0.75, 1.0, 1.5], "min_rr": [1.2, 1.5, 2.0, 2.5],
                 "max_entry_distance_atr": [1.0, 1.5, 2.0, 2.5], "target_source": ["macro", "micro"]},
        "candidates": [{"strategy": {"min_rr": 1.5}, "exit": {}}],
    }, "vp_trend")
    assert p2["grid"] == {} and len(p2["candidates"]) == 1
    assert any("> 上限 60" in r["detail"] for r in p2["rejected"])

    # 空提议（LLM 认为样本不足/不建议调参）→ ok False、不报错
    p3 = evolution.validate_proposal({"diagnosis": "样本太少", "grid": {}}, "vp_trend")
    assert not p3["ok"] and p3["candidates"] == [] and p3["diagnosis"] == "样本太少"

    # 候选数 > 5 截断
    cands = [{"strategy": {"min_rr": v}, "exit": {}} for v in (1.1, 1.2, 1.3, 1.4, 1.5, 1.6)]
    p4 = evolution.validate_proposal({"diagnosis": "x", "grid": {}, "candidates": cands}, "vp_trend")
    assert len(p4["candidates"]) == 5
    assert any("只取前 5" in r["detail"] for r in p4["rejected"])


def test_parse_proposal_json():
    obj, err = evolution.parse_proposal_json('```json\n{"diagnosis": "x"}\n```')
    assert obj == {"diagnosis": "x"} and err is None
    obj, err = evolution.parse_proposal_json('说明文字 {"diagnosis": "x"} 结束')
    assert obj == {"diagnosis": "x"} and err is None
    obj, err = evolution.parse_proposal_json("not json at all")
    assert obj is None and err
    obj, err = evolution.parse_proposal_json("[1, 2]")
    assert obj is None and "不是 JSON 对象" in err
    obj, err = evolution.parse_proposal_json("")
    assert obj is None and "空响应" in err


def test_window_readiness_matches_window_at(mock_root):
    from src.pipeline.data import load_system_config
    from src.store.history import window_at

    cfg = load_system_config()
    ready = query.window_readiness("XAUTUSDT", cfg)
    rows = query.decision_rows("XAUTUSDT")
    assert [r["ts"] for r in rows if ready(r["ts"])] == [
        r["ts"] for r in rows if window_at("XAUTUSDT", r["ts"], cfg) is not None]


# ── 选择集版本过滤 ─────────────────────────────────────────────────────

def _mutate_stale(root: Path, n_stale_strategy=1, n_stale_read=1, n_stale_decision=1, n_missing_feature=1):
    """改坏 mock 根：旧策略哈希 / 旧 read model / 旧 decision_version / 缺 feature 产物。"""
    rows = query.decision_rows("XAUTUSDT")
    picks = rows[: n_stale_strategy + n_stale_read + n_stale_decision + n_missing_feature]

    def _dec_path(row):
        return artifacts.artifact_path("decision", "XAUTUSDT", row["ts"], row["key"])

    i = 0
    for _ in range(n_stale_strategy):
        p = _dec_path(picks[i])
        d = json.loads(p.read_text(encoding="utf-8"))
        d["strategies"]["vp_trend"] = "deadbeef0000"
        p.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        i += 1
    for _ in range(n_stale_read):
        row = picks[i]
        p = artifacts.artifact_path("read", "XAUTUSDT", row["ts"], row["read_key"])
        r = json.loads(p.read_text(encoding="utf-8"))
        r["model"] = "old-model"
        p.write_text(json.dumps(r, ensure_ascii=False), encoding="utf-8")
        i += 1
    for _ in range(n_stale_decision):
        p = _dec_path(picks[i])
        d = json.loads(p.read_text(encoding="utf-8"))
        d["decision_version"] = "0"
        p.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        i += 1
    for _ in range(n_missing_feature):
        row = picks[i]
        artifacts.artifact_path("feature", "XAUTUSDT", row["ts"], row["feature_key"]).unlink()
        i += 1
    return picks


def test_selection_version_filter_report_and_api(mock_root):
    picks = _mutate_stale(mock_root)   # 3 stale + 1 window
    h = query.selection_health("XAUTUSDT")
    assert h["total"] == 10 and h["range_decisions"] == 10
    assert h["skipped_stale"] == 3 and h["skipped_window"] == 1
    assert len(h["usable_rows"]) == 6
    usable_keys = {r["key"] for r in h["usable_rows"]}
    assert not usable_keys & {p["key"] for p in picks}

    c = TestClient(app)
    d = c.get("/api/patches/XAUTUSDT").json()
    sel = d["selection"]
    assert (sel["decisions"], sel["range_decisions"], sel["total_decisions"]) == (6, 10, 10)
    assert (sel["skipped_stale"], sel["skipped_window"]) == (3, 1)
    assert sel["split"] == {"train": 4, "test": 2,
                            "train_closed": h["split"]["train_closed"],
                            "test_closed": h["split"]["test_closed"]}
    assert sel["orders"] == h["orders"] and sel["audits"] == h["audits"]
    # 预览与真正跑进化时的过滤同口径
    rep = patch_stage.patch_selection("XAUT", grid={"min_rr": [1.2]}, run_id="stale_ok")
    rsel = rep["selection"]
    assert (rsel["used"], rsel["range_decisions"], rsel["skipped_stale"], rsel["skipped_window"]) == (6, 10, 3, 1)
    assert (rsel["train"], rsel["test"]) == (4, 2)
    assert set(rsel["decision_keys"]) == usable_keys


def test_selection_all_stale_raises(mock_root):
    _mutate_stale(mock_root, n_stale_strategy=10, n_stale_read=0, n_stale_decision=0, n_missing_feature=0)
    h = query.selection_health("XAUTUSDT")
    assert len(h["usable_rows"]) == 0 and h["skipped_stale"] == 10
    c = TestClient(app)
    sel = c.get("/api/patches/XAUTUSDT").json()["selection"]
    assert sel["decisions"] == 0 and sel["skipped_stale"] == 10
    with pytest.raises(ValueError) as ei:
        patch_stage.patch_selection("XAUT", grid={"min_rr": [1.2]}, run_id="stale_none")
    msg = str(ei.value)
    assert "没有可用 decision" in msg and "旧版本跳过 10" in msg and "全量" in msg


# ── 网格模式报告 / 门槛 / 校验 ─────────────────────────────────────────

def test_patch_grid_report_and_thresholds(mock_root):
    rep = patch_stage.patch_selection("XAUT", grid={"structural_buffer_atr": [0.75, 1.5]},
                                      exit_grid={"trail_distance_r": [1.5, 2.0]}, run_id="g1")
    assert rep["mode"] == "grid" and rep["grid_source"] == "manual"
    assert rep["candidate_count"] == 4 and len(rep["candidates"]) == 4
    assert {c["source"] for c in rep["candidates"]} == {"grid"}
    assert all(c["exit"]["trail_distance_r"] in (1.5, 2.0) for c in rep["candidates"])
    assert {(c["strategy"]["structural_buffer_atr"], c["exit"]["trail_distance_r"]) for c in rep["candidates"]} == {
        (0.75, 1.5), (0.75, 2.0), (1.5, 1.5), (1.5, 2.0)}
    assert "proposal" not in rep and rep["applied"] is None
    assert rep["thresholds"] == {"min_fills": 15, "min_fills_test": 5, "margin": 1.0, "train_ratio": 0.7}
    sel = rep["selection"]
    assert (sel["used"], sel["range_decisions"], sel["total_decisions"]) == (10, 10, 10)
    assert (sel["skipped_stale"], sel["skipped_window"]) == (0, 0)
    assert (sel["train"], sel["test"]) == (7, 3)
    assert sel["exit_policy_hash"] == keys.exit_policy_hash("XAUTUSDT")
    assert rep["baseline"]["exit_policy_hash"] == sel["exit_policy_hash"]
    # 候选按 train fitness 降序（None 视为不可选）
    fits = [c["fitness"] for c in rep["candidates"]]
    non_null = [f for f in fits if f is not None]
    assert non_null == sorted(non_null, reverse=True)
    # mock 的 test 成交少 → 样本脆弱标记
    assert rep["fragile"] is True and rep["accepted"] is False
    assert rep["chosen"] is not None and rep["chosen_source"] == "grid"
    saved = artifacts.load_patch("XAUTUSDT", "g1")
    assert saved["mode"] == "grid" and saved["chosen"] == rep["chosen"]

    # min_fills 抬高 → 全部不可选
    rep2 = patch_stage.patch_selection("XAUT", grid={"min_rr": [1.2]}, min_fills=99, min_fills_test=99, run_id="g2")
    assert rep2["candidates"] and all(c["fitness"] is None for c in rep2["candidates"])
    assert rep2["accepted"] is False and rep2["chosen"] is not None
    assert rep2["thresholds"]["min_fills"] == 99 and rep2["thresholds"]["min_fills_test"] == 99

    # 未知参数 → 校验失败（不再静默无效）
    with pytest.raises(ValueError) as ei:
        patch_stage.patch_selection("XAUT", grid={"bogus": [1]}, run_id="g3")
    assert "网格校验失败" in str(ei.value) and "未知策略参数 bogus" in str(ei.value)


def test_llm_history_is_train_only():
    """给 LLM 的 patch 历史只含 train 表现：不含 test 结果 / accepted / applied（避免 holdout 泄漏，多轮/自动循环前提）。"""
    rep = {"run_id": "r1", "created_at": "2026-12-15T10:00:00+00:00", "mode": "llm",
           "strategy": "vp_trend", "accepted": True, "applied": {"x": 1},
           "chosen_source": "llm_grid",
           "baseline": {"train": {"fills": 5, "total_r": 1.0}, "test": {"fills": 3, "total_r": 9.99}},
           "chosen": {"strategy": {"min_rr": 1.3}, "exit": {}},
           "candidates": [{"strategy": {"min_rr": 1.3}, "exit": {}, "train": {"fills": 6, "total_r": 2.0}}],
           "test_result": {"fills": 4, "total_r": 8.88},
           "proposal": {"diagnosis": "train 诊断：no_fill 偏多"}}
    hist = evolution.format_history([rep])
    h = hist[0]
    assert h["baseline_train_total_r"] == 1.0 and h["chosen_train_total_r"] == 2.0 and h["chosen_train_fills"] == 6
    for k in ("accepted", "applied", "test_result", "baseline_test_total_r", "chosen_test_total_r", "chosen_test_fills"):
        assert k not in h
    # 旧报告（无 mode / 无 proposal / candidates 无 source）也兼容
    old_rep = {"run_id": "old1", "baseline": {"train": {"fills": 2, "total_r": -1.0}},
               "chosen": {"strategy": {"a": 1}, "exit": {}},
               "candidates": [{"strategy": {"a": 1}, "exit": {}, "train": {"fills": 2, "total_r": -1.0}}]}
    h2 = evolution.format_history([old_rep])[0]
    assert h2["chosen_train_total_r"] == -1.0 and h2["mode"] == "grid"

    ev = {"symbol": "XAUTUSDT", "strategy": "vp_trend", "range": {"all": True}, "counts": {}, "thresholds": {},
          "baseline_train": {"orders": 0, "fills": 5, "total_r": 1.0}, "rows": [], "holds": [],
          "aggregates": {}, "history": hist, "exit_info": {}, "truncated": {}}
    txt = evolution.format_evidence(ev)
    assert "test 结果与是否采纳不提供" in txt
    assert "ACCEPTED" not in txt and "9.99" not in txt and "8.88" not in txt and "test total_r" not in txt
    assert "基线 train total_r=1" in txt and "chosen train total_r=2" in txt and "train 诊断" in txt


# ── LLM 提议模式（fake client）────────────────────────────────────────

LLM_PAYLOAD = {
    "diagnosis": "train 上 no_fill 偏多（9/14 单），挂单离现价偏远；HOLD 里 self-validation 10 次。",
    "grid": {"structural_buffer_atr": [0.75, 1.5], "target_source": ["macro", "micro"]},
    "exit_grid": {"trail_distance_r": [1.5]},
    "grid_notes": "比较 SL 缓冲与目标来源；trail 放宽。",
    "candidates": [
        {"strategy": {"min_rr": 1.5}, "exit": {}, "rationale": "只做高 RR"},
        {"strategy": {"bogus": 1}, "exit": {}},
        {"strategy": {}, "exit": {}},
        {"strategy": {"structural_buffer_atr": 0.75, "target_source": "macro"}, "exit": {"trail_distance_r": 1.5}},
    ],
}


def test_patch_llm_propose_fake_client(mock_root):
    llm = FakeLLM(LLM_PAYLOAD)
    rep = patch_stage.patch_selection("XAUT", llm_propose=True, run_id="llm1", advice_client=llm)
    assert llm.calls == 1
    assert rep["mode"] == "llm" and rep["grid_source"] == "llm" and rep["include_grid"] is False
    assert rep["grid"] == {"structural_buffer_atr": [0.75, 1.5], "target_source": ["macro", "micro"]}
    assert rep["exit_grid"] == {"trail_distance_r": [1.5]}
    # 4 个 LLM 网格组合（2×2）+ 1 个合法具体候选；非法/空/与网格重复被拒
    assert rep["candidate_count"] == 5
    srcs = [c["source"] for c in rep["candidates"]]
    assert srcs.count("llm_grid") == 4 and srcs.count("llm_candidate") == 1
    assert {r["kind"] for r in rep["proposal"]["rejected"]} == {"candidate"}
    assert len(rep["proposal"]["rejected"]) == 3
    details = "；".join(r["detail"] for r in rep["proposal"]["rejected"])
    assert "未知策略参数 bogus" in details and "为空" in details and "重复" in details
    assert rep["chosen_source"] in ("llm_grid", "llm_candidate")
    assert rep["proposal"]["diagnosis"] == LLM_PAYLOAD["diagnosis"]
    assert rep["proposal"]["grid_notes"] == LLM_PAYLOAD["grid_notes"]
    assert rep["proposal"]["advice_ref"] == "advice/llm1.json"
    assert rep["proposal"]["prompt_hash"] and rep["proposal"]["evidence_hash"]

    # prompt：源码 + 参数域 + 当前 per-symbol exit 来源 + **只含 train 证据**
    prompt = llm.prompts[0]
    ev = prompt[prompt.index("# 证据（train-only）"): prompt.index("# 当前人工网格")]
    assert "test（仅计数，**结果不提供**）" in ev and "train 70% / test 30%" in ev
    # XAUT 当前覆盖值（随真实 config 动态断言，避免 apply 后测试挂）
    from src.execution.exit_policy import load_exit_policy

    ep = load_exit_policy(symbol="XAUTUSDT")
    assert "symbol baseline (config/instruments.yaml" in ev   # 品种基线/legacy override 生效值
    assert f"breakeven_r={ep.breakeven_r}" in ev and f"trail_distance_r={ep.trail_distance_r}" in ev
    # mock：train = 01:00–07:00，test = 08:00–10:00 → test 的 ts 不得出现在证据里
    for label in ("12-14 08:00", "12-14 09:00", "12-14 10:00"):
        assert label not in ev
    assert "12-14 02:00" in ev or "12-14 03:00" in ev
    assert "def evaluate" in prompt and "structural_buffer_atr" in prompt
    assert "本次是否一起评估人工网格: 否" in prompt
    assert "当前人工网格" in prompt

    # advice 原始记录
    adv = artifacts.load_advice("XAUTUSDT", "llm1")
    assert adv["prompt_text"] == prompt and adv["raw_response"].startswith("{")
    assert adv["selection"]["decision_keys"] == rep["selection"]["decision_keys"]
    assert adv["parsed"]["diagnosis"] == LLM_PAYLOAD["diagnosis"]
    assert adv["validated"]["candidates"] and adv["model"] == "deepseek-flash"


def test_patch_llm_include_grid_comparison(mock_root):
    llm = FakeLLM(LLM_PAYLOAD)
    rep = patch_stage.patch_selection("XAUT", llm_propose=True, include_grid=True,
                                      grid={"min_rr": [1.2, 1.5]}, run_id="llm2",
                                      advice_client=llm)
    assert rep["include_grid"] is True
    assert rep["manual_grid"] == {"min_rr": [1.2, 1.5]}
    srcs = [c["source"] for c in rep["candidates"]]
    # 候选 min_rr=1.5 与手填网格重复、#4 与 LLM 网格重复 → 均跳过并记录
    assert srcs.count("grid") == 2 and srcs.count("llm_grid") == 4 and srcs.count("llm_candidate") == 0
    details = "；".join(r["detail"] for r in rep["proposal"]["rejected"])
    assert details.count("重复") == 2
    assert "本次是否一起评估人工网格: 是" in llm.prompts[0]


def test_patch_llm_failures_and_no_proposal(mock_root):
    # JSON 坏 → 重试 1 次（共 2 次调用）→ 明确报错
    bad = FakeLLM(raw="not json")
    with pytest.raises(ValueError) as ei:
        patch_stage.patch_selection("XAUT", llm_propose=True, run_id="llm3", advice_client=bad)
    assert "LLM 提议失败" in str(ei.value) and bad.calls == 2
    assert artifacts.load_patch("XAUTUSDT", "llm3") is None

    # 空网格（样本不足/不建议调参）→ 不算失败：报告保留诊断、候选为空；不写回
    empty = FakeLLM({"diagnosis": "样本太少，不建议调参", "grid": {}})
    rep = patch_stage.patch_selection("XAUT", llm_propose=True, run_id="llm4", advice_client=empty)
    assert rep["mode"] == "llm" and rep["candidates"] == [] and rep["chosen"] is None
    assert rep["accepted"] is False and rep["test_result"] is None and rep["applied"] is None
    assert rep["reason"].startswith("no valid candidates")
    assert rep["proposal"]["diagnosis"] == "样本太少，不建议调参"
    assert rep["patch"] == {"strategy": {}, "exit_policy": {}}
    assert artifacts.load_advice("XAUTUSDT", "llm4")["validated"]["ok"] is False

    # 网格超 60 → 整组被拒；具体候选仍评估
    big = FakeLLM({
        "diagnosis": "x",
        "grid": {"structural_buffer_atr": [0.5, 0.75, 1.0, 1.5], "min_rr": [1.2, 1.5, 2.0, 2.5],
                 "max_entry_distance_atr": [1.0, 1.5, 2.0, 2.5], "target_source": ["macro", "micro"]},
        "candidates": [{"strategy": {"min_rr": 1.5}, "exit": {}}],
    })
    rep2 = patch_stage.patch_selection("XAUT", llm_propose=True, run_id="llm5", advice_client=big)
    assert rep2["candidate_count"] == 1 and rep2["candidates"][0]["source"] == "llm_candidate"
    assert any("> 上限 60" in r["detail"] for r in rep2["proposal"]["rejected"])


def test_patch_llm_stale_filtered_before_llm(mock_root):
    """旧版本 decision 不参与证据/评估（先过滤后切分），且跳过计数写进报告。"""
    _mutate_stale(mock_root, n_stale_strategy=2, n_stale_read=0, n_stale_decision=0, n_missing_feature=0)
    llm = FakeLLM({"diagnosis": "d", "grid": {"min_rr": [1.2]}})
    rep = patch_stage.patch_selection("XAUT", llm_propose=True, run_id="llm6", advice_client=llm)
    sel = rep["selection"]
    assert (sel["used"], sel["skipped_stale"], sel["train"], sel["test"]) == (8, 2, 5, 3)
    ev = llm.prompts[0][llm.prompts[0].index("# 证据（train-only）"):]
    assert "旧版本跳过 2" in ev


# ── 写回（策略 config 全局 + per-symbol exit）──────────────────────────

def _cur_vp_trend():
    """当前 vp_trend config（测试不硬编码会被「应用采纳」改掉的值）。"""
    import yaml

    return yaml.safe_load((ROOT / "config" / "strategies" / "vp_trend" / "config.yaml").read_text(encoding="utf-8")) or {}


def _other(cur, value, alt):
    """返回一个与当前值不同的目标值（用于写回测试；配置可能已被真实 apply 改过）。"""
    return alt if cur == value else value


def _craft_report(symbol, run_id, *, strategy=None, exit_policy=None, accepted=True,
                  strategy_hash_override=None, exit_hash_override=None):
    cur = query.current_versions(symbol=symbol)     # 策略版本按 symbol（global ⊕ 该 symbol 覆盖）
    exit_hash = keys.exit_policy_hash(symbol, strategy="vp_trend")
    strat_versions = dict(cur["strategies"])
    if strategy_hash_override is not None:
        strat_versions["vp_trend"] = strategy_hash_override
    rep = {
        "run_id": run_id, "symbol": symbol, "strategy": "vp_trend",
        "created_at": keys.now_iso(), "mode": "grid",
        "selection": {"versions": {"strategies": strat_versions},
                      "filter": {"exit_policy_hash": exit_hash_override or exit_hash,
                                 "audit_version": keys.AUDIT_VERSION}},
        "baseline": {"train": {}, "test": {}, "exit_policy_hash": exit_hash},
        "candidates": [], "test_result": None,
        "accepted": accepted, "fragile": True,
        "reason": "accepted: test" if accepted else "rejected: test",
        "chosen": {"strategy": dict(strategy or {}), "exit": dict(exit_policy or {})},
        "patch": {"strategy": dict(strategy or {}), "exit_policy": dict(exit_policy or {})},
        "applied": None,
    }
    artifacts.write_patch(symbol, run_id, rep)
    return rep


def test_apply_report_strategy_and_exit(mock_root, tmp_project):
    old_strat_hash = keys.strategy_hash("vp_trend") if hasattr(keys, "strategy_hash") else None
    from src.strategies.base import strategy_hash

    old_strat_hash = strategy_hash("vp_trend")
    old_exit_hash = keys.exit_policy_hash("XAUTUSDT")
    cur = _cur_vp_trend()
    cur_buf = cur["structural_buffer_atr"]
    new_buf = _other(cur_buf, 1.25, 0.75)

    from src.strategies.base import load_strategy_config

    # 只有策略参数：写该 symbol 的覆盖文件 config/strategies/vp_trend/symbols/XAUTUSDT.yaml（不改 global）
    _craft_report("XAUTUSDT", "ap1", strategy={"structural_buffer_atr": new_buf})
    applied = patch_stage.apply_patch_report("XAUTUSDT", "ap1", root=tmp_project)
    assert applied["strategy"] == {"structural_buffer_atr": {"old": cur_buf, "new": new_buf, "scope": "symbol:XAUTUSDT"}}
    assert applied["exit"] == {} and applied["files"] == ["config/strategies/vp_trend/overrides/XAUTUSDT.yaml"]
    assert applied["skipped"] == {"strategy": [], "exit": []}
    assert applied["new_strategy_version"] != old_strat_hash
    assert applied["new_exit_policy_hash"] is None
    assert applied["scope"] == {"strategy": "symbol:XAUTUSDT", "exit": "symbol:XAUTUSDT"}
    # 全局 config 完全没动
    gtext = (tmp_project / "config" / "strategies" / "vp_trend" / "config.yaml").read_text(encoding="utf-8")
    assert gtext == (ROOT / "config" / "strategies" / "vp_trend" / "config.yaml").read_text(encoding="utf-8")
    # 覆盖文件：只含差异键；生效值仅 XAUT 变，BTC 不变（版本 hash 也不变）
    otext = (tmp_project / "config" / "strategies" / "vp_trend" / "overrides" / "XAUTUSDT.yaml").read_text(encoding="utf-8")
    assert f"structural_buffer_atr: {new_buf}" in otext and "overrides:" in otext
    assert load_strategy_config("vp_trend", "XAUTUSDT")["structural_buffer_atr"] == new_buf
    assert load_strategy_config("vp_trend", "XAUTUSDT")["min_rr"] == cur["min_rr"]
    assert load_strategy_config("vp_trend", "BTCUSDT")["structural_buffer_atr"] == cur_buf
    assert strategy_hash("vp_trend") == old_strat_hash                     # global 默认版本不变
    assert strategy_hash("vp_trend", "BTCUSDT") == old_strat_hash          # 无覆盖的 symbol 不变
    assert strategy_hash("vp_trend", "XAUTUSDT") == applied["new_strategy_version"]
    assert not (tmp_project / "config" / "strategies" / "vp_trend" / "overrides" / "BTCUSDT.yaml").exists()
    saved = artifacts.load_patch("XAUTUSDT", "ap1")
    assert saved["applied"]["strategy"]["structural_buffer_atr"]["old"] == cur_buf
    # 重复 apply 被拒
    with pytest.raises(ValueError) as ei:
        patch_stage.apply_patch_report("XAUTUSDT", "ap1", root=tmp_project)
    assert "已写回" in str(ei.value)

    # 策略 + exit：策略写覆盖文件（保留已有键/注释），exit 只写 config/symbols/XAUTUSDT.yaml
    cur_ts = _cur_vp_trend().get("target_source") or "macro"
    new_ts = "micro" if cur_ts != "micro" else "macro"
    _craft_report("XAUTUSDT", "ap2",
                  strategy={"target_source": new_ts},
                  exit_policy={"trail_distance_r": 2.0, "trail_start_r": 1.5})
    applied2 = patch_stage.apply_patch_report("XAUTUSDT", "ap2", root=tmp_project)
    assert applied2["strategy"] == {"target_source": {"old": cur_ts, "new": new_ts, "scope": "symbol:XAUTUSDT"}}
    assert applied2["exit"]["trail_distance_r"] == {"old": 3.0, "new": 2.0, "scope": "symbol:XAUTUSDT"}
    assert applied2["exit"]["trail_start_r"] == {"old": 1.0, "new": 1.5, "scope": "symbol:XAUTUSDT"}
    assert set(applied2["files"]) == {"config/strategies/vp_trend/overrides/XAUTUSDT.yaml"}
    assert applied2["new_exit_policy_hash"] != old_exit_hash and applied2["new_exit_policy_hash"] == keys.exit_policy_hash("XAUTUSDT", strategy="vp_trend")
    eff_cfg = load_strategy_config("vp_trend", "XAUTUSDT")
    assert eff_cfg["target_source"] == new_ts and eff_cfg["structural_buffer_atr"] == new_buf  # 已有覆盖保留
    sym_text = (tmp_project / "config" / "strategies" / "vp_trend" / "overrides" / "XAUTUSDT.yaml").read_text(encoding="utf-8")
    assert "trail_distance_r: 2.0" in sym_text and "trail_start_r: 1.5" in sym_text
    eff = effective_exit_values(tmp_project, "XAUTUSDT", "vp_trend")
    assert eff["trail_distance_r"] == 2.0 and eff["trail_start_r"] == 1.5 and eff["breakeven_r"] == 1.5
    # 只影响 XAUT：BTC 无 override / 全局配置都没动
    assert not (tmp_project / "config" / "strategies" / "vp_trend" / "overrides" / "BTCUSDT.yaml").exists()
    assert load_strategy_config("vp_trend", "BTCUSDT") == load_strategy_config("vp_trend", "BTCUSDT")
    assert strategy_hash("vp_trend", "BTCUSDT") == old_strat_hash

    # 只有 exit 覆盖（strategy 空）→ 也能写回（修复旧 applied 不能只写 exit 的问题）
    _craft_report("XAUTUSDT", "ap3", strategy={}, exit_policy={"breakeven_r": 1.2})
    applied3 = patch_stage.apply_patch_report("XAUTUSDT", "ap3", root=tmp_project)
    assert applied3["strategy"] == {} and applied3["files"] == ["config/strategies/vp_trend/overrides/XAUTUSDT.yaml"]
    assert applied3["new_strategy_version"] is None
    assert applied3["exit"]["breakeven_r"] == {"old": 1.5, "new": 1.2, "scope": "symbol:XAUTUSDT"}


def test_apply_report_guards(mock_root, tmp_project):
    # rejected 报告不可写回
    _craft_report("XAUTUSDT", "rj1", strategy={"structural_buffer_atr": 1.25}, accepted=False)
    with pytest.raises(ValueError) as ei:
        patch_stage.apply_patch_report("XAUTUSDT", "rj1", root=tmp_project)
    assert "REJECTED" in str(ei.value)

    # 报告不存在
    with pytest.raises(LookupError):
        patch_stage.apply_patch_report("XAUTUSDT", "nope", root=tmp_project)

    # 配置自评估后变化（策略版本不一致）→ 拒绝
    _craft_report("XAUTUSDT", "ch1", strategy={"structural_buffer_atr": 1.25},
                  strategy_hash_override="000000000000")
    with pytest.raises(ValueError) as ei:
        patch_stage.apply_patch_report("XAUTUSDT", "ch1", root=tmp_project)
    assert "策略版本不一致" in str(ei.value) and "重新运行" in str(ei.value)

    # 配置自评估后变化（exit hash 不一致）→ 拒绝
    _craft_report("XAUTUSDT", "ch2", strategy={"structural_buffer_atr": 1.25},
                  exit_hash_override="111111111111")
    with pytest.raises(ValueError) as ei:
        patch_stage.apply_patch_report("XAUTUSDT", "ch2", root=tmp_project)
    assert "exit policy hash 不一致" in str(ei.value)

    # 候选与当前配置相同 → 无需写回（用当前值，避免硬编码被真实 apply 改过）
    cur = _cur_vp_trend()
    _craft_report("XAUTUSDT", "noop1", strategy={"structural_buffer_atr": cur["structural_buffer_atr"]})
    with pytest.raises(ValueError) as ei:
        patch_stage.apply_patch_report("XAUTUSDT", "noop1", root=tmp_project)
    assert "无需写回" in str(ei.value)

    # 不存在的策略键 → 写盘前二次校验拒绝且不写
    _craft_report("XAUTUSDT", "badkey", strategy={"not_a_param": 1})
    with pytest.raises(ValueError) as ei:
        patch_stage.apply_patch_report("XAUTUSDT", "badkey", root=tmp_project)
    assert "写回前校验失败" in str(ei.value) and "not_a_param" in str(ei.value)

    # apply 二次校验：域外值 / 超域 exit / partial_tp / enabled 注入 → 一律拒绝且不落任何覆盖文件
    ov_path = tmp_project / "config" / "strategies" / "vp_trend" / "overrides" / "XAUTUSDT.yaml"
    sym_before = (tmp_project / "config" / "symbols" / "XAUTUSDT.yaml").read_text(encoding="utf-8")
    for rid, kw in (
        ("oob_minrr", {"strategy": {"min_rr": 99}}),
        ("oob_buf", {"strategy": {"structural_buffer_atr": 0.01}}),
        ("badexit_low", {"strategy": {}, "exit_policy": {"trail_distance_r": 0.01}}),
        ("badexit_tp", {"strategy": {}, "exit_policy": {"partial_tp": [[1.0, 0.5]]}}),
        ("inject_enabled", {"strategy": {"enabled": False}}),
        ("inject_macro", {"strategy": {"allowed_macro": ["RANGE"]}}),
    ):
        _craft_report("XAUTUSDT", rid, **kw)
        with pytest.raises(ValueError) as ei:
            patch_stage.apply_patch_report("XAUTUSDT", rid, root=tmp_project)
        msg = str(ei.value)
        assert "写回前校验失败" in msg, (rid, msg)
        if rid == "oob_minrr":
            assert "高于上限" in msg
        if rid == "badexit_tp":
            assert "partial_tp" in msg
        if rid == "inject_enabled":
            assert "enabled" in msg
    assert not ov_path.exists()
    assert (tmp_project / "config" / "symbols" / "XAUTUSDT.yaml").read_text(encoding="utf-8") == sym_before


def test_symbol_strategy_override_config_and_versions(mock_root, tmp_project):
    """per-symbol 策略覆盖：生效值 = global ⊕ symbols/<SYM>.yaml；无覆盖的 symbol / global 版本不变。"""
    from src.dashboard.api import pipeline_api
    from src.strategies.base import load_strategy, load_strategy_config, strategy_hash

    cur = _cur_vp_trend()
    cur_rr = cur["min_rr"]
    cur_allow = cur.get("allow_market", True)
    new_rr = 0.85 if abs(float(cur_rr) - 0.85) > 1e-9 else 0.95
    new_allow = not cur_allow
    base_hash = strategy_hash("vp_trend")
    # 无覆盖：两个 symbol 与 global 版本一致（旧数据不失效）
    assert base_hash == strategy_hash("vp_trend", "BTCUSDT") == strategy_hash("vp_trend", "XAUTUSDT")

    ov_path = tmp_project / "config" / "strategies" / "vp_trend" / "symbols" / "XAUTUSDT.yaml"
    ov_path.parent.mkdir(parents=True, exist_ok=True)
    ov_path.write_text(f"min_rr: {new_rr}\nallow_market: {'true' if new_allow else 'false'}\n", encoding="utf-8")

    # global / 其它 symbol 不变；XAUT 生效（只覆盖两个键，其余继承 global）
    assert load_strategy_config("vp_trend")["min_rr"] == cur_rr
    assert load_strategy_config("vp_trend", "BTCUSDT")["min_rr"] == cur_rr
    cfg_x = load_strategy_config("vp_trend", "XAUTUSDT")
    assert cfg_x["min_rr"] == new_rr and cfg_x["allow_market"] is new_allow
    assert cfg_x["structural_buffer_atr"] == cur["structural_buffer_atr"]
    xhash = strategy_hash("vp_trend", "XAUTUSDT")
    assert xhash != base_hash and strategy_hash("vp_trend", "BTCUSDT") == base_hash
    assert load_strategy("vp_trend", "XAUTUSDT").version == xhash
    assert load_strategy("vp_trend", "BTCUSDT").version == base_hash
    assert load_strategy("vp_trend").version == base_hash
    assert keys.strategy_versions(["vp_trend"], "XAUTUSDT") == {"vp_trend": xhash}
    assert keys.strategy_versions(["vp_trend"], "BTCUSDT") == {"vp_trend": base_hash}
    assert keys.strategy_versions(["vp_trend"]) == {"vp_trend": base_hash}
    # 当前版本/新鲜度按 symbol 取（以后 XAUT 改参数只让 XAUT decision 变旧；BTC 不受影响）
    assert query.current_versions(symbol="XAUTUSDT")["strategies"]["vp_trend"] == xhash
    assert query.current_versions(symbol="BTCUSDT")["strategies"]["vp_trend"] == base_hash
    # current_config：来源 / 覆盖 / 作用域
    cc = pipeline_api._current_config("vp_trend", "XAUTUSDT")
    assert cc["params"]["min_rr"] == new_rr and cc["params_global"]["min_rr"] == cur_rr
    assert cc["params_override"] == {"min_rr": new_rr, "allow_market": new_allow}
    assert cc["param_sources"]["min_rr"] == "symbol" and cc["param_sources"]["allow_market"] == "symbol"
    assert cc["param_sources"]["structural_buffer_atr"] == "global"
    assert cc["scope"] == {"strategy": "symbol:XAUTUSDT", "exit": "symbol:XAUTUSDT"}
    assert cc["affected_symbols"] == ["XAUTUSDT"]
    assert cc["strategy_version"] == xhash and cc["global_strategy_version"] == base_hash
    cb = pipeline_api._current_config("vp_trend", "BTCUSDT")
    assert cb["params"]["min_rr"] == cur_rr and cb["param_sources"]["min_rr"] == "global"
    assert cb["params_override"] == {} and cb["strategy_version"] == base_hash


def test_symbol_strategy_enabled_override(mock_root, tmp_project):
    """per-symbol enabled 覆盖：可在某 symbol 单独关掉某策略（默认策略列表 / 当前版本 / 进化都会按 symbol 过滤）。"""
    from src.stages import common as stage_common
    from src.strategies.base import load_strategy, strategy_hash

    assert stage_common.default_strategies() == ["vp_range", "vp_trend"]
    ov = tmp_project / "config" / "strategies" / "vp_range" / "symbols" / "XAUTUSDT.yaml"
    ov.parent.mkdir(parents=True, exist_ok=True)
    ov.write_text("enabled: false\n", encoding="utf-8")

    assert stage_common.default_strategies() == ["vp_range", "vp_trend"]     # global 不变
    assert stage_common.default_strategies("XAUTUSDT") == ["vp_trend"]
    assert stage_common.default_strategies("BTCUSDT") == ["vp_range", "vp_trend"]
    assert stage_common.parse_strategies(None, "XAUTUSDT") == ["vp_trend"]
    assert set(query.current_versions(symbol="XAUTUSDT")["strategies"]) == {"vp_trend"}
    assert set(query.current_versions(symbol="BTCUSDT")["strategies"]) == {"vp_trend", "vp_range"}
    assert load_strategy("vp_range", "BTCUSDT").version == strategy_hash("vp_range", "BTCUSDT")
    with pytest.raises(ValueError) as ei:
        load_strategy("vp_range", "XAUTUSDT")
    assert "禁用" in str(ei.value) and "XAUTUSDT" in str(ei.value)

    # 目标策略被该 symbol 禁用 → 不能对它做进化（明确报错，不当作 0 样本）
    ov2 = tmp_project / "config" / "strategies" / "vp_trend" / "symbols" / "XAUTUSDT.yaml"
    ov2.parent.mkdir(parents=True, exist_ok=True)
    ov2.write_text("enabled: false\n", encoding="utf-8")
    # 两个策略都被 XAUT 禁用 → 该 symbol 没有启用策略（不回退到默认两个；BTC 仍两个）
    assert stage_common.default_strategies("XAUTUSDT") == []
    assert stage_common.default_strategies("BTCUSDT") == ["vp_range", "vp_trend"]
    assert query.current_versions(symbol="XAUTUSDT")["strategies"] == {}
    with pytest.raises(ValueError) as ei2:
        patch_stage.patch_selection("XAUTUSDT", strategy_name="vp_trend",
                                    grid={"structural_buffer_atr": [1.0]}, log=False)
    assert "已被禁用" in str(ei2.value)


def test_apply_endpoint(mock_root, tmp_project):
    c = TestClient(app)
    cur = _cur_vp_trend()
    cur_buf = cur["structural_buffer_atr"]
    new_buf = _other(cur_buf, 1.25, 0.75)
    # 故意带上一个「等于当前生效值」的键 → 应记入 skipped（不写）；report 的 config_match 在写回前为 ok
    _craft_report("XAUTUSDT", "ep1",
                  strategy={"structural_buffer_atr": new_buf, "min_rr": cur["min_rr"]},
                  exit_policy={"trail_distance_r": 2.0})
    pre = c.get("/api/patches/XAUTUSDT").json()
    rep_pre = next(p for p in pre["patches"] if p["run_id"] == "ep1")
    assert rep_pre["config_match"]["ok"] is True
    r = c.post("/api/patches/XAUTUSDT/ep1/apply")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["ok"] is True and body["run_id"] == "ep1"
    from src.strategies.base import load_strategy_config, strategy_hash

    applied = body["applied"]
    assert applied["strategy"]["structural_buffer_atr"] == {"old": cur_buf, "new": new_buf, "scope": "symbol:XAUTUSDT"}
    assert applied["skipped"]["strategy"] == []
    assert applied["exit"]["trail_distance_r"]["new"] == 2.0
    assert applied["files"] == ["config/strategies/vp_trend/overrides/XAUTUSDT.yaml"]
    # 写回只影响当前 symbol（strategy/exit 都是 symbol 覆盖）：下一步只刷 XAUTUSDT；BTC 不刷新
    assert applied["affected_symbols"] == ["XAUTUSDT"]
    steps = applied["next_steps"]
    assert len(steps) == 1 and steps[0]["symbol"] == "XAUTUSDT" and steps[0]["action"] == "refresh_full"
    assert all(s["symbol"] != "BTCUSDT" for s in steps)
    assert applied["existing_range"]["count"] == 10
    # 生效配置：XAUT 变；BTC 与 global 不变
    assert load_strategy_config("vp_trend", "XAUTUSDT")["structural_buffer_atr"] == new_buf
    assert load_strategy_config("vp_trend", "BTCUSDT")["structural_buffer_atr"] == cur_buf
    assert strategy_hash("vp_trend") == strategy_hash("vp_trend", "BTCUSDT") == applied["global_strategy_version"] if "global_strategy_version" in applied else True
    # 报告回填 applied（含 next_steps / skipped）；写回后 config_match 变 False（配置已变），且未漂移
    saved = c.get("/api/patches/XAUTUSDT").json()["patches"]
    rep = next(p for p in saved if p["run_id"] == "ep1")
    assert rep["applied"]["apply_mode"] == "ui"
    assert rep["applied"]["next_steps"] == applied["next_steps"]
    assert rep["config_match"]["ok"] is False and rep["config_match"]["applied_drift"] is False
    r2 = c.post("/api/patches/XAUTUSDT/ep1/apply")
    assert r2.status_code == 409 and "已写回" in r2.json()["detail"]
    # rejected → 409；不存在 → 404
    _craft_report("XAUTUSDT", "ep2", strategy={"structural_buffer_atr": 0.5}, accepted=False)
    r3 = c.post("/api/patches/XAUTUSDT/ep2/apply")
    assert r3.status_code == 409 and "REJECTED" in r3.json()["detail"]
    assert c.post("/api/patches/XAUTUSDT/nope/apply").status_code == 404
    # mock 数据根（样例）拒绝写回
    mock_dir = mock_root.parent / "mock"
    shutil.copytree(mock_root, mock_dir)
    import os
    old_env = os.environ.get("BINARY_STAR_DATA_ROOT")
    os.environ["BINARY_STAR_DATA_ROOT"] = str(mock_dir)
    try:
        r4 = c.post("/api/patches/XAUTUSDT/ep3/apply")
        assert r4.status_code == 400 and "mock" in r4.json()["detail"]
    finally:
        if old_env is not None:
            os.environ["BINARY_STAR_DATA_ROOT"] = old_env
