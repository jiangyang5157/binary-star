"""新数据架构（store + stages）的端到端单元测试（合成数据根，无网络/无真实 LLM）。"""
from __future__ import annotations

import json

import pytest

from src.infrastructure.ai_client import AIResponse, VisualMode
from src.pipeline.data import load_system_config
from src.stages import audit as audit_stage
from src.stages import common, decision, feature, read, run
from src.store import artifacts, keys, manifest
from src.store.history import load_klines, window_at, window_hashes
from src.store.io import write_jsonl

SYMBOL = "XAUTUSDT"
START = 1796083200000          # 2026-12-01T00:00:00Z
MICRO_MS = 900_000             # 15m
MACRO_MS = 3_600_000           # 1h
DAYS = 15


class FakeLLM:
    """假 LLM：记录调用次数；返回固定 read JSON。"""

    visual_mode = VisualMode.NONE

    def __init__(self, payload=None):
        self.calls = 0
        self.payload = payload or {"macro": "TREND_UP", "micro": "LONG_LIMIT",
                                   "macro_confidence": "high", "reasoning": "smoke"}

    def begin_session(self, **kwargs):
        pass

    def end_session(self):
        pass

    def generate_content(self, model, contents, **kwargs):
        self.calls += 1
        return AIResponse(text=json.dumps(self.payload))


def _bar(t, o, h, l, c, iv, i):
    return {"open_time": t, "open": o, "high": h, "low": l, "close": c,
            "volume": 100.0 + i % 50, "close_time": t + iv - 1}


def build_synth_root(tmp_path, symbol=SYMBOL, days=DAYS):
    """合成 history：15m/1h klines（walk）+ hourly OI/LS + 8h funding + 2 liquidations。"""
    cfg = load_system_config()
    cfg = {**cfg, "data": {**cfg["data"], "root": str(tmp_path)}}
    micro, macro = [], []
    price = 3600.0
    n_micro = days * 96
    for i in range(n_micro):
        t = START + i * MICRO_MS
        o = price
        c = round(o + (((i * 37) % 17) - 8) * 0.5, 3)
        h = round(max(o, c) + 0.6, 3)
        l = round(min(o, c) - 0.6, 3)
        micro.append(_bar(t, o, h, l, c, MICRO_MS, i))
        price = c
    for h_i in range(days * 24):
        chunk = micro[h_i * 4: h_i * 4 + 4]
        t = START + h_i * MACRO_MS
        macro.append(_bar(t, chunk[0]["open"], max(b["high"] for b in chunk),
                          min(b["low"] for b in chunk), chunk[-1]["close"], MACRO_MS, h_i))
    oi = [{"ts": START + h_i * MACRO_MS, "open_interest": 100000.0 + (h_i % 7) * 100.0}
          for h_i in range(days * 24)]
    ls = [{"ts": START + h_i * MACRO_MS, "long_short_ratio": round(1.1 + (h_i % 5) * 0.05, 4)}
          for h_i in range(days * 24)]
    fr = [{"ts": START + i * 8 * MACRO_MS, "funding_rate": round(0.0001 * ((i % 3) - 1), 6)}
          for i in range(days * 3)]
    liq = [{"ts": START + 5 * MACRO_MS, "price": 3600.0, "qty": 1.0, "side": "SELL"},
           {"ts": START + 9 * MACRO_MS, "price": 3610.0, "qty": 2.0, "side": "BUY"}]
    write_jsonl(tmp_path / symbol / "history" / "15m.jsonl", micro)
    write_jsonl(tmp_path / symbol / "history" / "1h.jsonl", macro)
    write_jsonl(tmp_path / symbol / "history" / "derived" / "open_interest.jsonl", oi)
    write_jsonl(tmp_path / symbol / "history" / "derived" / "long_short_ratio.jsonl", ls)
    write_jsonl(tmp_path / symbol / "history" / "derived" / "funding_rate.jsonl", fr)
    write_jsonl(tmp_path / symbol / "history" / "derived" / "liquidations.jsonl", liq)
    return cfg


# 第一个合法网格 ts：ts + 15m - 1h ≥ START + 335h → ts ≥ START + 336h（14 天）
FIRST_TS = START + 14 * 86_400_000


@pytest.fixture
def root(tmp_path):
    cfg = build_synth_root(tmp_path)
    manifest.ensure_manifest(SYMBOL, cfg)
    return cfg


def test_manifest_has_no_anchor_and_verifies(root):
    m = manifest.load_manifest(SYMBOL, root)
    assert m["schema"] == 1 and m["symbol"] == SYMBOL
    assert m["timeframes"] == {"macro": "1h", "micro": "15m"}
    assert "anchor_ms" not in m and "window" not in m
    assert m["default_grid_step"] == 2   # 15m_1h profile: decision 30m / micro 15m
    assert manifest.verify_manifest(SYMBOL, root)["symbol"] == SYMBOL
    bad = {**root, "data": {**root["data"], "timeframes": {
        "macro": {"interval": "4h"}, "micro": {"interval": "15m"}}}}
    with pytest.raises(manifest.ManifestMismatch):
        manifest.verify_manifest(SYMBOL, bad)


def test_grid_is_epoch_aligned_and_window_full(root):
    ts_list = common.grid_ts(SYMBOL, root)
    assert FIRST_TS in ts_list
    assert all(t % (2 * MICRO_MS) == 0 for t in ts_list)        # epoch 对齐（step=2）
    assert min(ts_list) == FIRST_TS
    # 回填 14 天旧数据：已有 ts 的窗口 hash 不变（有界窗口）；网格只在更早处新增
    from src.store.history import load_derived
    hashes_before = {t: window_hashes(window_at(SYMBOL, t, root)) for t in ts_list[:2]}
    shift = -14 * 86_400_000
    for name in ("15m", "1h"):
        old = load_klines(SYMBOL, name, root)
        earlier = [dict(b, open_time=b["open_time"] + shift) for b in old[:200]]
        write_jsonl(root["data"]["root"] + f"/{SYMBOL}/history/{name}.jsonl",
                    sorted(earlier + old, key=lambda b: b["open_time"]))
    for kind in ("open_interest", "long_short_ratio", "funding_rate"):
        old = load_derived(SYMBOL, kind, root)
        earlier = [dict(r, ts=r["ts"] + shift) for r in old[:200]]
        write_jsonl(root["data"]["root"] + f"/{SYMBOL}/history/derived/{kind}.jsonl",
                    sorted(earlier + old, key=lambda r: r["ts"]))
    ts2 = common.grid_ts(SYMBOL, root)
    assert set(ts_list) <= set(ts2)
    assert min(ts2) < FIRST_TS
    hashes_after = {t: window_hashes(window_at(SYMBOL, t, root)) for t in ts_list[:2]}
    assert hashes_after == hashes_before


def test_window_uses_closed_macro_bars_only(root):
    w = window_at(SYMBOL, FIRST_TS, root)
    assert w is not None
    assert len(w["micro"]) == 240 and len(w["macro"]) == 336
    assert w["micro"][-1]["open_time"] == FIRST_TS
    # macro 只含已收盘 bar：最后一根 open_time == FIRST_TS - 1h（在 ts+15m 时已收盘）
    assert w["macro"][-1]["open_time"] == FIRST_TS - MACRO_MS
    assert w["meta"]["start_ms"] == w["micro"][0]["open_time"]
    # 再往前 2 根 → 已收盘 macro 只有 335 根 → 窗口不完整
    assert window_at(SYMBOL, FIRST_TS - 2 * MICRO_MS, root) is None


def test_feature_key_and_reuse(root):
    rec = feature.build_feature(SYMBOL, FIRST_TS, root)
    assert rec is not None
    w = window_at(SYMBOL, FIRST_TS, root)
    kh, dh = window_hashes(w)
    assert rec["key"] == keys.H("feature", SYMBOL, FIRST_TS, kh, dh, keys.distill_version())
    assert rec["window"]["klines_hash"] == kh and rec["window"]["micro_bars"] == 240
    assert rec["distill_version"] == keys.distill_version()
    assert set(rec["features"]) == {"macro", "micro", "regime", "derived"}
    assert feature.existing_feature(SYMBOL, FIRST_TS, root)["key"] == rec["key"]
    again = feature.build_feature(SYMBOL, FIRST_TS, root)
    assert again["created_at"] == rec["created_at"]        # 复用，不重算


def test_read_key_cost_control_and_decision_chain(root):
    ts = FIRST_TS
    fake = FakeLLM()
    r1 = read.build_read(SYMBOL, ts, root, client=fake)
    assert r1 is not None and fake.calls == 1
    feat = artifacts.load_artifact("feature", SYMBOL, ts, r1["feature_key"], root)
    assert r1["key"] == keys.H("read", feat["key"], keys.model_of(root),
                               keys.prompt_hash(), keys.visual_hash(), keys.READ_VERSION)
    assert r1["read"]["macro"] == "TREND_UP"
    # 第二次：已存在 → 不再调 LLM
    r2 = read.build_read(SYMBOL, ts, root, client=fake)
    assert r2["key"] == r1["key"] and fake.calls == 1
    # dry-run：不调 LLM，只报 would_call
    st = read.run(SYMBOL, [ts], root, client=fake, dry_run=True)
    assert st["would_call"] == 0 and st["reused"] == 1 and fake.calls == 1

    dec = decision.build_decision(SYMBOL, ts, ["vp_trend", "vp_range"], root, client=fake)
    assert dec is not None
    sv = keys.strategy_versions(["vp_trend", "vp_range"], SYMBOL)   # per-symbol 覆盖：版本按 symbol 取
    assert dec["key"] == keys.H("decision", r1["key"], sv, keys.DECISION_VERSION)
    assert dec["strategies"] == sv and len(dec["actions"]) == 2
    assert dec["read_ref"] == f"read/{keys.ts_name(ts)}_{r1['key']}.json"
    assert dec["feature_ref"] == f"feature/{keys.ts_name(ts)}_{r1['feature_key']}.json"
    assert artifacts.artifact_path("read", SYMBOL, ts, r1["key"], root).is_file()
    assert (artifacts.artifact_path("feature", SYMBOL, ts, r1["feature_key"], root)).is_file()
    assert fake.calls == 1
    # 幂等：同 read/策略版本 → 同 decision，不再触发 LLM
    dec2 = decision.build_decision(SYMBOL, ts, ["vp_trend", "vp_range"], root, client=fake)
    assert dec2["key"] == dec["key"] and fake.calls == 1


def _order_decision(ts, order):
    return {"key": keys.H("test-decision", ts, order), "ts": ts, "symbol": SYMBOL, "chosen": {
        "strategy_id": "vp_trend", "strategy_version": "v", "direction": order["direction"],
        "reference_price": order["entry"], "order": order}}


def test_audit_only_writes_resolved(root):
    ts = FIRST_TS
    # 1) hold → 无 audit
    hold = {"key": "h" * 12, "ts": ts, "symbol": SYMBOL, "chosen": None}
    res_hold = audit_stage.audit_decision(SYMBOL, hold, root, ensure=False)
    assert res_hold["status"] == "hold" and res_hold["audit"] is None
    assert not artifacts.list_artifacts("audit", SYMBOL, root)

    # 2) 构造一个必定 TP 的订单：entry 落在 forward 首根区间内；tp 取未来 8 根可触达的高点
    fwd = load_klines(SYMBOL, "15m", root)
    idx = next(i for i, b in enumerate(fwd) if b["open_time"] == ts + MICRO_MS)
    f0 = fwd[idx]
    entry = f0["open"]
    tp = max(b["high"] for b in fwd[idx:idx + 8]) - 0.1
    sl = min(b["low"] for b in fwd[idx:idx + 8]) - 5.0
    o = {"direction": "LONG", "kind": "limit", "entry": entry, "tp": tp, "sl": sl, "rr": 1.0}
    dec = _order_decision(ts, o)
    res = audit_stage.audit_decision(SYMBOL, dec, root, ensure=False)
    assert res["status"] == "resolved" and res["written"] is True
    assert res["key"] == keys.audit_key(dec["key"], keys.exit_policy_hash(SYMBOL), keys.AUDIT_VERSION, symbol=SYMBOL)
    a = res["audit"]
    assert a["resolved"] is True and a["outcome"]["filled"] is True
    assert a["decision_ref"] == f"decision/{keys.ts_name(ts)}_{dec['key']}.json"
    assert a["outcome"]["exit_reason"] == "tp"
    assert a["forward"]["start_ms"] == ts + MICRO_MS
    # 幂等：再跑一次 → 复用，不重写
    res2 = audit_stage.audit_decision(SYMBOL, dec, root, ensure=False)
    assert res2["status"] == "resolved" and res2["written"] is False and res2["key"] == res["key"]

    # 3) 成交但未触 TP/SL → open，不落盘
    open_order = {"direction": "LONG", "kind": "limit", "entry": entry,
                  "tp": entry + 5000.0, "sl": entry - 5000.0, "rr": 1.0}
    res_open = audit_stage.audit_decision(SYMBOL, _order_decision(ts, open_order), root, ensure=False)
    assert res_open["status"] == "open" and res_open["written"] is False and res_open["audit"] is None

    # 4) no_fill：限价远低于市价，且 forward 足够长（≥ fill_window）→ no_fill，落盘
    far = {"direction": "LONG", "kind": "limit", "entry": f0["low"] - 1000.0,
           "tp": f0["low"] - 900.0, "sl": f0["low"] - 1100.0, "rr": 1.0}
    res_nf = audit_stage.audit_decision(SYMBOL, _order_decision(ts, far), root, ensure=False)
    assert res_nf["status"] == "resolved" and res_nf["audit"]["outcome"]["exit_reason"] == "no_fill"
    assert res_nf["audit"]["outcome"]["filled"] is False
    assert res_nf["audit"]["forward"]["end_ms"] == ts + 8 * MICRO_MS    # fill_window=8


def test_audit_pending_when_forward_too_short(root):
    # 最后一根 bar 作为 ts：没有 forward → pending
    last_ts = START + (DAYS * 96 - 1) * MICRO_MS
    o = {"direction": "LONG", "kind": "limit", "entry": 1.0, "tp": 2.0, "sl": 0.5, "rr": 1.0}
    res = audit_stage.audit_decision(SYMBOL, _order_decision(last_ts, o), root, ensure=False)
    assert res["status"] == "pending" and not res["written"]


def test_run_one_end_to_end(root):
    ts = FIRST_TS
    fake = FakeLLM()
    res = run.run_one(SYMBOL, ts, ["vp_trend", "vp_range"], root, client=fake, ensure=False)
    assert res["feature_key"] and res["read_key"] and res["decision_key"]
    assert res["read"]["macro"] == "TREND_UP"
    assert len(res["actions"]) == 2
    # 网格批量（复用已有 + 新增）
    ts_list = common.grid_ts(SYMBOL, root)[:3]
    st = run.run_many(SYMBOL, ts_list, ["vp_trend", "vp_range"], root, client=fake, log=False)
    assert st["built"] + st["reused"] == 3 and st["failed"] == 0


def test_query_rows_and_performance(root):
    from src.store import query

    ts = FIRST_TS
    fake = FakeLLM()
    run.run_one(SYMBOL, ts, ["vp_trend", "vp_range"], root, client=fake, ensure=False)
    rows = query.decision_rows(SYMBOL, root)
    assert [r["ts"] for r in rows] == [ts]
    r = rows[0]
    assert r["status"] in ("hold", "open") and r["read"]["macro"] == "TREND_UP"
    trades = query.trades_rows([SYMBOL], root)
    perf = query.performance_from(trades, ["vp_trend", "vp_range"], "backtest")
    assert perf["unit"] == "R" and "equity_curve" in perf
    det = query.decision_detail(r["key"], root)
    assert det is not None and det["_run_id"] == r["key"]


def test_run_many_fast_fail_on_credentials(root, monkeypatch, capsys):
    """凭据类错误（DEEPSEEK_API_KEY missing）→ 整批 fast-fail：只跑 1 个 ts、只记 1 条 error、返回 fatal。"""
    calls = []

    def boom(*a, **k):
        calls.append(1)
        raise ValueError("DEEPSEEK_API_KEY not found")

    monkeypatch.setattr(run, "run_one", boom)
    monkeypatch.setattr(run.feature, "existing_feature", lambda *a, **k: None)
    monkeypatch.setattr(run.read, "existing_read", lambda *a, **k: None)
    monkeypatch.setattr(run.decision, "existing_decision", lambda *a, **k: None)
    ts_list = [START + i * MICRO_MS for i in range(4)]
    st = run.run_many("XAUT", ts_list, log=True, progress=True, cfg=load_system_config())
    assert st["fatal"] == "DEEPSEEK_API_KEY not found"
    assert st["failed"] == 1 and st["built"] == 0
    assert len(calls) == 1                       # 剩余 ts 不再尝试
    out = capsys.readouterr().out
    assert "[1/4]" in out and "FATAL" in out
    # 日志只写 1 条 decision/error（不刷 4 条噪音）
    from src.utils.run_log import read_logs
    errs = [r for r in read_logs(limit=50) if r.get("component") == "decision" and r.get("event") == "error"]
    assert len(errs) == 1 and "DEEPSEEK_API_KEY" in errs[0]["error"]


def test_run_many_progress_lines(root, monkeypatch, capsys):
    """progress=True：逐 ts 打印 [i/N] 行（built/reused/skipped）。"""
    monkeypatch.setattr(run, "run_one", lambda *a, **k: {"decision_key": "k", "llm_called": False})
    monkeypatch.setattr(run.feature, "existing_feature", lambda *a, **k: None)
    monkeypatch.setattr(run.read, "existing_read", lambda *a, **k: None)
    monkeypatch.setattr(run.decision, "existing_decision", lambda *a, **k: None)
    ts_list = [START + i * MICRO_MS for i in range(3)]
    st = run.run_many("XAUT", ts_list, log=False, progress=True, cfg=load_system_config())
    out = capsys.readouterr().out
    assert st["built"] == 3 and "fatal" not in st
    assert "[1/3]" in out and "[3/3]" in out and "built" in out
