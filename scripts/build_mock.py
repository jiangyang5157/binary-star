"""生成 ``mock/`` 数据根样例（真实 key 公式 + 真实 schema；价格/数值为示意）。

用法： ``python3 scripts/build_mock.py``（会清空并重建 ``mock/``；不改 ``data/``）。
mock 是设计样例 + dashboard/测试 fixture：与真实代码的 key 公式/窗口规则一致，
但窗口缩到 4 micro / 2 macro、特征 payload 精简、价格为示意。
"""
import hashlib
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
MOCK = ROOT / "mock"
# 只重建生成物（保留 README.md：它是手写文档）
if MOCK.exists() and "--keep" not in sys.argv:
    for child in MOCK.iterdir():
        if child.name == "README.md":
            continue
        if child.is_dir():
            shutil.rmtree(child)
        else:
            child.unlink()
TS_BASE = 1797206400000  # 2026-12-14T00:00:00Z
MICRO = 900_000
MACRO = 3_600_000
MODEL = "deepseek-flash"
DISTILL_VERSION = "1"
READ_VERSION = "1"
DECISION_VERSION = "1"
AUDIT_VERSION = "1"
EVOLVE_VERSION = "1"
WINDOW_MICRO = 4
WINDOW_MACRO = 2
NOTE = "mock 样例：窗口缩到 4 micro / 2 macro（生产 240 / 336）；特征 payload 精简；价格为示意"


def H(*parts) -> str:
    payload = json.dumps(parts, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode()).hexdigest()[:12]


def canon(obj) -> str:
    return hashlib.sha256(
        json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    ).hexdigest()[:12]


def iso(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).isoformat()


def tsname(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def dump(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def dump_jsonl(path: Path, rows) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")


# ── 真实版本 hash（策略/蒸馏/exit/prompt）──────────────────────
from src.strategies.base import strategy_hash
from src.execution.exit_policy import load_exit_policy
from dataclasses import asdict

strategy_versions = {"vp_trend": strategy_hash("vp_trend"), "vp_range": strategy_hash("vp_range")}
distill_cfg = yaml.safe_load((ROOT / "config" / "distill.yaml").read_text())
DISTILL_CFG_HASH = canon(distill_cfg)
DISTILL_VERSION_FULL = f"{DISTILL_VERSION}-{DISTILL_CFG_HASH}"
PROMPT_HASH = canon((ROOT / "config" / "prompts" / "market_read.md").read_text())
VISUAL_HASH = canon(yaml.safe_load((ROOT / "config" / "visual.yaml").read_text()))
EXIT_HASH = canon(asdict(load_exit_policy(symbol="XAUTUSDT")))
EXIT_CFG = asdict(load_exit_policy(symbol="XAUTUSDT"))


def build_symbol(symbol, base_price, decisions_spec):
    """decisions_spec: list of dicts {ts, read, actions, chosen, audit}"""
    root = MOCK / symbol
    # ── 1) history（28 micro / 7 macro；derived 少量）──
    micro, macro = [], []
    for i in range(28):
        t = TS_BASE + i * MICRO
        p = base_price - i * 0.6
        micro.append({"open_time": t, "open": round(p, 2), "high": round(p + 1.2, 2),
                      "low": round(p - 1.2, 2), "close": round(p - 0.4, 2), "volume": 100 + i})
    for i in range(-1, 7):          # 23:00 起 → ts=+1h 时已有 2 根**已收盘** macro bar
        t = TS_BASE + i * MACRO
        p = base_price - i * 2.4
        macro.append({"open_time": t, "open": round(p, 2), "high": round(p + 4.0, 2),
                      "low": round(p - 4.0, 2), "close": round(p - 1.6, 2), "volume": 4000 + i})
    dump_jsonl(root / "history" / "15m.jsonl", micro)
    dump_jsonl(root / "history" / "1h.jsonl", macro)
    oi = [{"ts": TS_BASE + i * MACRO, "open_interest": 100000 + i * 500} for i in range(-1, 7)]
    ls = [{"ts": TS_BASE + i * MACRO, "long_short_ratio": round(1.1 + i * 0.03, 3)} for i in range(-1, 7)]
    fr = [{"ts": TS_BASE, "funding_rate": 0.0001}, {"ts": TS_BASE + 8 * MACRO, "funding_rate": 0.00012}]
    liq = [{"ts": TS_BASE + 2 * MACRO, "side": "SELL", "notional": 120000.0}]
    dump_jsonl(root / "history" / "derived" / "open_interest.jsonl", oi)
    dump_jsonl(root / "history" / "derived" / "long_short_ratio.jsonl", ls)
    dump_jsonl(root / "history" / "derived" / "funding_rate.jsonl", fr)
    dump_jsonl(root / "history" / "derived" / "liquidations.jsonl", liq)
    # ── manifest ──
    dump(root / "manifest.json", {
        "schema": 1, "symbol": symbol,
        "timeframes": {"macro": "1h", "micro": "15m"},
        "default_grid_step": 4,
        "created_at": iso(TS_BASE),
        "note": NOTE,
    })

    def window_at(ts):
        # 决策时刻 = ts 那根 micro bar 收盘（ts + MICRO）：
        # micro = open_time <= ts；macro = open_time + MACRO <= ts + MICRO（只含已收盘 macro bar）
        mw = [b for b in micro if b["open_time"] <= ts][-WINDOW_MICRO:]
        maw = [b for b in macro if b["open_time"] + MACRO <= ts + MICRO][-WINDOW_MACRO:]
        oiw = [b for b in oi if b["ts"] <= ts][-2:]
        lsw = [b for b in ls if b["ts"] <= ts][-1:]
        frw = [b for b in fr if b["ts"] <= ts][-1:]
        liqw = [b for b in liq if b["ts"] <= ts]
        dw = {"open_interest": oiw, "long_short_ratio": lsw, "funding_rate": frw,
              "liquidations": {"count": len(liqw), "last": liqw[-1] if liqw else None}}
        return mw, maw, dw

    artifacts = {}
    for spec in decisions_spec:
        ts = spec["ts"]
        mw, maw, dw = window_at(ts)
        klines_hash = H("klines", {"micro": mw, "macro": maw})
        derived_hash = H("derived", dw)
        fkey = H("feature", symbol, ts, klines_hash, derived_hash, DISTILL_VERSION_FULL)
        fstem = f"{tsname(ts)}_{fkey}"
        feature = {
            "key": fkey, "stage": "feature", "symbol": symbol, "ts": ts,
            "window": {"macro_bars": WINDOW_MACRO, "micro_bars": WINDOW_MICRO,
                       "klines_hash": klines_hash, "derived_hash": derived_hash,
                       "start_ms": mw[0]["open_time"], "end_ms": ts},
            "distill_version": DISTILL_VERSION_FULL,
            "features": {
                "macro": {"empty": False,
                          "last": {"close": maw[-1]["close"], "open_time": maw[-1]["open_time"], "volume": maw[-1]["volume"]},
                          "indicators": {"ema": {"9": round(maw[-1]["close"] + 1.1, 2), "21": round(maw[-1]["close"] + 2.3, 2),
                                                 "50": round(maw[-1]["close"] + 3.0, 2), "200": round(maw[-1]["close"] + 4.5, 2)},
                                         "rsi": 42.1, "atr": 12.4, "trend_intensity": -0.31,
                                         "cvd_intensity_ratio": -0.18, "volatility_expansion_index": 0.8, "squeeze_factor": 0.9},
                          "structure": {"poc": round(maw[-1]["close"] - 0.5, 2), "vah": round(maw[-1]["close"] + 2.2, 2),
                                        "val": round(maw[-1]["close"] - 3.4, 2),
                                        "hvn": [{"price": round(maw[-1]["close"] - 1.2, 2), "volume": 1200}], "lvn": []}},
                "micro": {"empty": False,
                          "last": {"close": mw[-1]["close"], "open_time": mw[-1]["open_time"], "volume": mw[-1]["volume"]},
                          "indicators": {"ema": {"9": round(mw[-1]["close"] + 0.3, 2), "21": round(mw[-1]["close"] + 0.6, 2),
                                                 "50": round(mw[-1]["close"] + 0.9, 2), "200": round(mw[-1]["close"] + 1.5, 2)},
                                         "rsi": 38.7, "atr": 3.9, "trend_intensity": -0.22,
                                         "cvd_intensity_ratio": -0.12, "volatility_expansion_index": 0.85, "squeeze_factor": 0.95},
                          "structure": {"poc": round(mw[-1]["close"] - 0.2, 2), "vah": round(mw[-1]["close"] + 1.4, 2),
                                        "val": round(mw[-1]["close"] - 1.8, 2), "hvn": [], "lvn": []}},
                "regime": {"IS_TREND": True, "IS_RANGE": False, "IS_CHAOS": False, "IS_COILING": False,
                           "LONG_SHORT_EXTREME": False, "FUNDING_EXTREME": False},
                "derived": {"open_interest": {"count": len(dw["open_interest"]),
                                              "last": dw["open_interest"][-1]["open_interest"] if dw["open_interest"] else None,
                                              "delta_pct": 0.5},
                            "long_short_ratio": {"count": len(dw["long_short_ratio"]),
                                                 "last": dw["long_short_ratio"][-1]["long_short_ratio"] if dw["long_short_ratio"] else None},
                            "funding_rate": {"count": len(dw["funding_rate"]),
                                             "last": dw["funding_rate"][-1]["funding_rate"] if dw["funding_rate"] else None},
                            "liquidations": {"count": dw["liquidations"]["count"]}},
            },
            "created_at": iso(ts + 20_000),
        }
        dump(root / "feature" / f"{fstem}.json", feature)

        # ── 3) read ──
        rkey = H("read", fkey, MODEL, PROMPT_HASH, VISUAL_HASH, READ_VERSION)
        rstem = f"{tsname(ts)}_{rkey}"
        read = {"key": rkey, "stage": "read", "symbol": symbol, "ts": ts,
                "feature_key": fkey, "feature_ref": f"feature/{fstem}.json",
                "read": spec["read"], "model": MODEL,
                "prompt_hash": PROMPT_HASH, "visual_hash": VISUAL_HASH, "read_version": READ_VERSION,
                "elapsed_ms": spec.get("elapsed_ms", 5200), "created_at": iso(ts + 25_000)}
        dump(root / "read" / f"{rstem}.json", read)

        # ── 4) decision ──
        dkey = H("decision", rkey, strategy_versions, DECISION_VERSION)
        dstem = f"{tsname(ts)}_{dkey}"
        decision = {"key": dkey, "stage": "decision", "symbol": symbol, "ts": ts,
                    "read_key": rkey, "feature_key": fkey,
                    "read_ref": f"read/{rstem}.json", "feature_ref": f"feature/{fstem}.json",
                    "strategies": strategy_versions, "decision_version": DECISION_VERSION,
                    "actions": spec["actions"], "chosen": spec["chosen"],
                    "created_at": iso(ts + 30_000)}
        dump(root / "decision" / f"{dstem}.json", decision)
        artifacts[ts] = {"feature": fkey, "read": rkey, "decision": dkey, "fstem": fstem,
                         "rstem": rstem, "dstem": dstem, "chosen": spec["chosen"]}

        # ── 6) audit（仅 resolved：有 order 且 t1 已定；open/hold 不落盘）──
        audit = spec.get("audit")
        if audit is not None:
            akey = H("audit", dkey, EXIT_HASH, AUDIT_VERSION)
            astem = f"{tsname(ts)}_{akey}"
            a = {"key": akey, "stage": "audit", "symbol": symbol, "ts": ts,
                 "decision_key": dkey, "decision_ref": f"decision/{dstem}.json",
                 "exit_policy_hash": EXIT_HASH, "audit_version": AUDIT_VERSION,
                 "outcome": audit["outcome"], "forward": audit["forward"],
                 "resolved": True, "created_at": iso(ts + audit.get("delay_ms", 4 * 3600_000))}
            dump(root / "audit" / f"{astem}.json", a)
            artifacts[ts]["audit"] = akey
            artifacts[ts]["astem"] = astem
    return artifacts


# ── XAUTUSDT：4 个决策点（hold / tp / open / no_fill）──
def act_hold(strategy, reason, price):
    return {"strategy_id": strategy, "strategy_version": strategy_versions[strategy],
            "hold": True, "direction": None, "order": None, "reference_price": price, "reason": reason}


def act_trend_short(price, entry, tp, sl, rr):
    return {"strategy_id": "vp_trend", "strategy_version": strategy_versions["vp_trend"],
            "hold": False, "direction": "SHORT",
            "order": {"direction": "SHORT", "kind": "limit", "entry": entry, "tp": tp, "sl": sl, "rr": rr},
            "reference_price": price, "reason": ""}


def order_of(a):
    return {"strategy_id": a["strategy_id"], "strategy_version": a["strategy_version"],
            "direction": a["direction"], "reference_price": a["reference_price"], "order": a["order"]}


D = 3600_000
specs = [
    {   # 01:00 — hold（无 order → 无 audit）
        "ts": TS_BASE + 1 * D,
        "read": {"macro": "RANGE", "micro": "HOLD", "macro_confidence": "medium",
                 "reasoning": "1h inside value area; 15m no directional edge."},
        "actions": [act_hold("vp_trend", "LLM micro=HOLD", 3644.6),
                    act_hold("vp_range", "macro RANGE ok; 15m 结构未触及边界", 3644.6)],
        "chosen": None,
    },
    {   # 02:00 — 有 order，成交 → tp（audit resolved）
        "ts": TS_BASE + 2 * D,
        "read": {"macro": "TREND_DOWN", "micro": "SHORT_LIMIT", "macro_confidence": "high",
                 "reasoning": "1h bearish structure; 15m pullback to VAH — short the retest."},
        "actions": [act_trend_short(3638.2, 3652.0, 3628.0, 3660.0, 2.4),
                    act_hold("vp_range", "macro TREND_DOWN not in ['RANGE']", 3638.2)],
        "chosen": order_of(act_trend_short(3638.2, 3652.0, 3628.0, 3660.0, 2.4)),
        "audit": {"outcome": {"filled": True, "exit_reason": "tp", "entry_price": 3652.0,
                              "exit_price": 3628.0, "pnl_r": 2.04, "bars_to_fill": 0,
                              "bars_held": 6, "mae_r": 0.42, "mfe_r": 2.61},
                  "forward": {"start_ms": TS_BASE + 2 * D + 900_000,
                              "end_ms": TS_BASE + 2 * D + 6 * 900_000}},
    },
    {   # 03:00 — 有 order，已成交但未碰 TP/SL → open（不落盘，派生）
        "ts": TS_BASE + 3 * D,
        "read": {"macro": "TREND_DOWN", "micro": "SHORT_LIMIT", "macro_confidence": "medium",
                 "reasoning": "1h still bearish; 15m retest of the broken shelf."},
        "actions": [act_trend_short(3632.0, 3645.0, 3622.0, 3653.0, 2.3),
                    act_hold("vp_range", "macro TREND_DOWN not in ['RANGE']", 3632.0)],
        "chosen": order_of(act_trend_short(3632.0, 3645.0, 3622.0, 3653.0, 2.3)),
    },
    {   # 04:00 — 有 order，限价未成交（fill_window 8 根内未触价）→ no_fill（audit resolved）
        "ts": TS_BASE + 4 * D,
        "read": {"macro": "TREND_DOWN", "micro": "SHORT_LIMIT", "macro_confidence": "medium",
                 "reasoning": "1h bearish; limit above market waiting for a bounce."},
        "actions": [act_trend_short(3626.0, 3672.0, 3652.0, 3680.0, 2.0),
                    act_hold("vp_range", "macro TREND_DOWN not in ['RANGE']", 3626.0)],
        "chosen": order_of(act_trend_short(3626.0, 3672.0, 3652.0, 3680.0, 2.0)),
        "audit": {"outcome": {"filled": False, "exit_reason": "no_fill",
                              "entry_price": None, "exit_price": None, "pnl_r": None,
                              "bars_to_fill": None, "bars_held": None,
                              "mae_r": None, "mfe_r": None},
                  "forward": {"start_ms": TS_BASE + 4 * D + 900_000,
                              "end_ms": TS_BASE + 4 * D + 8 * 900_000},
                  "delay_ms": 2 * D},
    },
]
arts = build_symbol("XAUTUSDT", 3650.0, specs)

# ── live/：loop_state + trades（真实成交引用 decision key）──
t2, t3 = TS_BASE + 2 * D, TS_BASE + 3 * D
live_dir = MOCK / "XAUTUSDT" / "live"
dump(live_dir / "loop_state.json", {
    "symbol": "XAUTUSDT", "running": False, "dry_run": False,
    "cap_usdt": 400.0, "risk_usdt": 4.0, "price": 3627.1,
    "updated_at": iso(TS_BASE + 4 * D + 300_000), "error": "",
    "position": None,
    "last_decision": {"ts": t3, "key": arts[t3]["decision"],
                      "file": f"decision/{arts[t3]['dstem']}.json"},
    "events": [
        {"tick": 12, "price": 3644.6, "event": "hold", "detail": {"reason": "vp_trend: LLM micro=HOLD · vp_range: macro RANGE ok; 15m 结构未触及边界"}},
        {"tick": 13, "price": 3638.2, "event": "enter", "detail": {"direction": "SHORT", "entry": 3652.0, "tp": 3628.0, "sl": 3660.0, "strategy": "vp_trend", "status": "pending"}},
        {"tick": 14, "price": 3652.0, "event": "fill", "detail": {"qty": 0.54, "entry": 3652.0}},
        {"tick": 20, "price": 3627.1, "event": "exit", "detail": {"reason": "tp", "price": 3627.9, "pnl_r": 1.98, "qty": 0.54}},
    ],
})
dump_jsonl(live_dir / "trades.jsonl", [{
    "symbol": "XAUTUSDT", "decision_key": arts[t2]["decision"],
    "decision_ref": f"decision/{arts[t2]['dstem']}.json",
    "ts": t2, "strategy_id": "vp_trend", "strategy_version": strategy_versions["vp_trend"],
    "direction": "SHORT", "entry": 3652.0, "exit_price": 3627.9, "sl": 3660.0, "tp": 3628.0,
    "qty": 0.54, "pnl_r": 1.98, "exit_reason": "tp", "dry_run": False,
    "closed_at": iso(TS_BASE + 2 * D + 5 * 900_000),
    "note": "真实成交（可与 audit 的模拟结果不同：audit exit=3628.0 pnl_r=2.04）",
}])

# ── patch/：进化报告（引用 audit keys）──
a_keys = [arts[TS_BASE + 2 * D]["audit"], arts[TS_BASE + 4 * D]["audit"]]
S1 = {"orders": 2, "fills": 1, "closed": 1, "open": 0, "wins": 1,
      "win_rate": 1.0, "avg_r": 2.04, "total_r": 2.04}
S2 = {"orders": 1, "fills": 1, "closed": 1, "open": 0, "wins": 1,
      "win_rate": 1.0, "avg_r": 1.98, "total_r": 1.98}
S3 = {"orders": 1, "fills": 1, "closed": 1, "open": 0, "wins": 1,
      "win_rate": 1.0, "avg_r": 2.20, "total_r": 2.20}
patch = {
    "run_id": "20261215_120000", "stage": "patch", "symbol": "XAUTUSDT",
    "strategy": "vp_trend", "created_at": "2026-12-15T12:00:00+00:00",
    "evolve_version": EVOLVE_VERSION,
    "selection": {
        "decision_keys": [arts[TS_BASE + 2 * D]["decision"], arts[TS_BASE + 4 * D]["decision"]],
        "audit_keys": a_keys,
        "filter": {"symbol": "XAUTUSDT", "strategy": "vp_trend",
                   "ts_from": TS_BASE + 2 * D, "ts_to": TS_BASE + 4 * D,
                   "exit_policy_hash": EXIT_HASH, "audit_version": AUDIT_VERSION},
        "versions": {"strategies": {"vp_trend": strategy_versions["vp_trend"]},
                     "read_version": READ_VERSION},
    },
    "split": {"train": 2, "test": 1},
    "baseline": {"train": S1, "test": S2, "exit_policy_hash": EXIT_HASH},
    "candidates": [
        {"strategy": {"min_rr": 2.0}, "exit": {"trail_distance_r": 1.5}, "train": S1, "fitness": 2.04},
        {"strategy": {"min_rr": 1.5}, "exit": {"trail_distance_r": 1.0}, "train": S2, "fitness": 1.98},
    ],
    "chosen": {"strategy": {"min_rr": 2.0}, "exit": {"trail_distance_r": 1.5}},
    "test_result": S3,
    "accepted": True,
    "reason": "accepted: best train candidate also beats baseline on the held-out split",
    "patch": {"strategy": {"min_rr": 2.0}, "exit_policy": {"trail_distance_r": 1.5}},
    "applied": None,
    "elapsed_ms": 20000,
    "note": "mock 样例：selection 引用已有 decision/audit；候选只在内存评估（不落盘）",
}
dump(MOCK / "XAUTUSDT" / "patch" / "20261215_120000.json", patch)

# ── BTCUSDT：极小样例（1 个 hold 决策）──
btc_specs = [{
    "ts": TS_BASE + 1 * D,
    "read": {"macro": "RANGE", "micro": "HOLD", "macro_confidence": "low",
             "reasoning": "1h range; 15m no setup."},
    "actions": [act_hold("vp_trend", "LLM micro=HOLD", 47000.0),
                act_hold("vp_range", "macro RANGE ok; 边界未到", 47000.0)],
    "chosen": None,
}]
build_symbol("BTCUSDT", 47000.0, btc_specs)

# ── logs/app.jsonl（统一日志样例；字段与代码实际输出对齐）──
logs = []
t = TS_BASE + 20 * 60_000


def lg(at, level, comp, event, **f):
    logs.append({"ts": iso(at), "level": level, "component": comp, "event": event, **f})


RID = "20261214_000100"
lg(t, "info", "server", "start", version="26.12.12", commit="b2d40f41", data_root="mock", port=8090)
t += 60_000
lg(t, "info", "history", "start", symbol="XAUTUSDT", from_ms=TS_BASE - D, to_ms=TS_BASE + 6 * D, run_id=RID)
lg(t + 2_000, "info", "history", "done", symbol="XAUTUSDT", bars_micro=28, bars_macro=8,
   fetched=36, elapsed_ms=1200, run_id=RID)
t += 5 * 60_000
RID = "20261214_000600"
lg(t, "info", "feature", "start", symbol="XAUTUSDT", count=4, run_id=RID)
lg(t + 3_000, "info", "feature", "done", symbol="XAUTUSDT", built=4, reused=0, skipped=0,
   elapsed_ms=2800, run_id=RID)
t += 5 * 60_000
RID = "20261214_001200"
lg(t, "info", "read", "start", symbol="XAUTUSDT", count=4, dry_run=False, run_id=RID)
for i, (ts, macro, micro, ms) in enumerate([
        (TS_BASE + D, "RANGE", "HOLD", 5200), (TS_BASE + 2 * D, "TREND_DOWN", "SHORT_LIMIT", 6100),
        (TS_BASE + 3 * D, "TREND_DOWN", "SHORT_LIMIT", 4800), (TS_BASE + 4 * D, "TREND_DOWN", "SHORT_LIMIT", 5600)]):
    lg(t + i * 6000, "info", "read", "call", symbol="XAUTUSDT", model=MODEL, elapsed_ms=ms,
       macro=macro, micro=micro, fallback=False, ts=ts, run_id=RID)
lg(t + 30_000, "info", "read", "done", symbol="XAUTUSDT", built=4, reused=0, skipped=0,
   would_call=0, failed=0, dry_run=False, elapsed_ms=27000, run_id=RID)
t += 60_000
lg(t, "info", "decision", "start", symbol="XAUTUSDT", strategies=["vp_trend", "vp_range"],
   count=4, run_id=RID)
lg(t + 800, "info", "decision", "done", symbol="XAUTUSDT", built=4, reused=0, skipped=0,
   failed=0, elapsed_ms=800, run_id=RID)
t += 30 * 60_000
RID = "20261214_004200"
lg(t, "info", "audit", "start", symbol="XAUTUSDT", count=4, run_id=RID)
lg(t + 500, "info", "audit", "outcome", symbol="XAUTUSDT", ts=TS_BASE + 2 * D,
   decision_key=arts[TS_BASE + 2 * D]["decision"], exit_reason="tp", pnl_r=2.04)
lg(t + 900, "info", "audit", "outcome", symbol="XAUTUSDT", ts=TS_BASE + 4 * D,
   decision_key=arts[TS_BASE + 4 * D]["decision"], exit_reason="no_fill", pnl_r=None)
lg(t + 1500, "info", "audit", "done", symbol="XAUTUSDT", hold=1, resolved=2, open=1, pending=0,
   written=2, reused=0, failed=0, elapsed_ms=900, run_id=RID)
t += 30 * 60_000
RID = "20261215_120000"
lg(t, "info", "patch", "start", symbol="XAUTUSDT", strategy="vp_trend", count=2, run_id=RID)
lg(t + 20_000, "info", "patch", "done", symbol="XAUTUSDT", strategy="vp_trend", accepted=True,
   candidates=2, elapsed_ms=20000, run_id=RID)
t += 30 * 60_000
lg(t, "info", "live", "start", symbol="XAUTUSDT", strategies=["vp_trend", "vp_range"],
   dry_run=False, cap=400.0, risk=4.0)
lg(t + 60_000, "info", "live", "hold", symbol="XAUTUSDT", tick=12, px=3644.6,
   reason="vp_trend: LLM micro=HOLD · vp_range: macro RANGE ok; 15m 结构未触及边界")
lg(t + 120_000, "info", "live", "enter", symbol="XAUTUSDT", tick=13, px=3638.2, direction="SHORT",
   entry=3652.0, tp=3628.0, sl=3660.0, strategy="vp_trend", status="pending")
lg(t + 180_000, "info", "live", "fill", symbol="XAUTUSDT", tick=14, px=3652.0, qty=0.54, entry=3652.0)
lg(t + 300_000, "info", "live", "exit", symbol="XAUTUSDT", tick=20, px=3627.1, reason="tp",
   price=3627.9, pnl_r=1.98, qty=0.54)
lg(t + 360_000, "warn", "live", "entry_timeout", symbol="BTCUSDT", tick=9, px=47000.0,
   direction="LONG", entry=46800.0, reason="pending timeout")
lg(t + 420_000, "error", "read", "error", symbol="BTCUSDT", model=MODEL,
   error="HTTP 504: gateway timeout", elapsed_ms=240000)
lg(t + 480_000, "info", "live", "stop", symbol="XAUTUSDT", reason="user")
dump_jsonl(MOCK / "logs" / "app.jsonl", logs)

print("artifact chain (XAUTUSDT):")
for ts, a in sorted(arts.items()):
    print(f"  ts={tsname(ts)}  feature={a['feature']} read={a['read']} decision={a['decision']} "
          f"audit={a.get('audit', '—')} chosen={'yes' if a['chosen'] else 'hold'}")
