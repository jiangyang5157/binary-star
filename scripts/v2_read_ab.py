#!/usr/bin/env python3
"""小型配对 A/B：同 ts 的 legacy read（已有）vs v2 read（新调；v2 feature + 摘要化 v2 digest）。

- 数据：legacy root `backtest/BTCUSDT`（已有 LLM reads）；v2 shadow `/tmp/bs_15m_1h_v2`（feature v2 + read）；
- 选 N 个配对 ts（均匀取样，要求 legacy read 与 v2 feature 都存在且有 48h 前向）；
- 指标：macro/micro 标签分布、HOLD/neutral 率、方向准确率 vs base（4h/24h/48h）、legacy↔v2 一致率、
  fallback、tokens、耗时；仅描述性、小样本、无交易/费用推断。
"""
from __future__ import annotations
import argparse, glob, json, os, statistics, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path: sys.path.insert(0, str(ROOT))
LEGACY = ROOT / "backtest" / "BTCUSDT"
V2_ROOT = Path("/tmp/bs_15m_1h_v2")
V2 = V2_ROOT / "BTCUSDT"


def _legacy_reads():
    out = {}
    for f in glob.glob(str(LEGACY / "read" / "*.json")):
        try:
            d = json.load(open(f, encoding="utf-8"))
            out[int(d["ts"])] = d
        except Exception:
            pass
    return out


def _forward(ts, bars, hours):
    import bisect
    ts_list = [b["open_time"] for b in bars]
    i = bisect.bisect_right(ts_list, ts) - 1
    j = bisect.bisect_right(ts_list, ts + hours * 3_600_000) - 1
    if i < 0 or j <= i: return None
    return bars[j]["close"] / bars[i]["close"] - 1.0


def _dir_macro(m):
    return 1 if m == "TREND_UP" else (-1 if m == "TREND_DOWN" else 0)


def _dir_micro(m):
    if m in ("LONG_LIMIT", "LONG_MARKET"): return 1
    if m in ("SHORT_LIMIT", "SHORT_MARKET"): return -1
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=20)
    ap.add_argument("--report", default="docs/notes/exp-v2-read-ab.md")
    ap.add_argument("--out", default="/tmp/v2_read_ab.json")
    args = ap.parse_args()
    bars = [json.loads(l) for l in open(V2_ROOT / "BTCUSDT" / "history" / "1h.jsonl", encoding="utf-8")]
    bars.sort(key=lambda b: b["open_time"])
    hist = [json.loads(l) for l in open(V2_ROOT / "BTCUSDT" / "history" / "15m.jsonl", encoding="utf-8")]
    hist.sort(key=lambda b: b["open_time"])
    leg = _legacy_reads()
    feats = sorted(int(json.load(open(f))["ts"]) for f in glob.glob(str(V2 / "feature" / "*.json")))
    # base rates over the 29d window (30m grid approx: every 2nd 15m bar)
    grid = [b["open_time"] for b in hist[::2] if b["open_time"] in set(leg)]
    base = {}
    for h in (4, 24, 48):
        vs = [x for x in (_forward(t, bars, h) for t in grid) if x is not None]
        up = sum(1 for x in vs if x > 0) / len(vs) if vs else 0
        base[h] = max(up, 1 - up)
    paired_all = sorted(t for t in feats if t in leg)
    # 只保留有 48h 前向的
    paired_all = [t for t in paired_all if _forward(t, bars, 48) is not None]
    if len(paired_all) > args.n:
        idx = [round(i * (len(paired_all) - 1) / (args.n - 1)) for i in range(args.n)]
        chosen = [paired_all[i] for i in sorted(set(idx))]
    else:
        chosen = paired_all
    os.environ["BINARY_STAR_PROFILE"] = "15m_1h_v2"
    os.environ["BINARY_STAR_DATA_ROOT"] = str(V2_ROOT)
    from src.pipeline.data import load_system_config
    from src.stages.read import build_read
    from src.utils import run_log
    run_log.logs_dir = lambda: V2_ROOT / "logs"
    cfg = load_system_config()
    from dotenv import load_dotenv
    load_dotenv(str(ROOT / ".env"))
    rows = []; t0 = time.time()
    for k, ts in enumerate(chosen):
        lr = leg[ts].get("read") or {}
        t = time.time(); rec = build_read("BTCUSDT", int(ts), cfg, force=False); el = round(time.time() - t, 1)
        vr = (rec or {}).get("read") or {}; llm = (rec or {}).get("llm") or {}
        row = {"ts": int(ts), "legacy": {"macro": lr.get("macro"), "micro": lr.get("micro"), "conf": lr.get("macro_confidence"), "fallback": bool(lr.get("fallback"))},
               "v2": {"macro": vr.get("macro"), "micro": vr.get("micro"), "conf": vr.get("macro_confidence"), "fallback": bool(vr.get("fallback")),
                      "usage": llm.get("usage"), "attempts": llm.get("attempts"), "elapsed_s": el, "prompt_chars": llm.get("prompt_chars")},
               "fwd": {str(h): _forward(int(ts), bars, h) for h in (4, 24, 48)}}
        rows.append(row)
        print(f"[{k+1}/{len(chosen)}] {ts} legacy={lr.get('macro')}/{lr.get('micro')} v2={vr.get('macro')}/{vr.get('micro')} el={el}s", flush=True)
    json.dump(rows, open(args.out, "w"), ensure_ascii=False, indent=1)

    def acc(rows_, key, part, h, dirfn):
        vs = [(dirfn(r[key][part]), r["fwd"][str(h)]) for r in rows_ if r["fwd"].get(str(h)) is not None]
        vs = [(d, f) for d, f in vs if d != 0]
        if not vs: return None
        ok = sum(1 for d, f in vs if (d > 0) == (f > 0))
        return {"n": len(vs), "acc": ok / len(vs)}
    def dist(rows_, key, part):
        from collections import Counter
        return dict(Counter(r[key][part] for r in rows_))
    L = ["# v2 read 小型配对 A/B（legacy 已有 read vs v2 新 read；BTC 29d、v2 digest 摘要化）", "",
         f"> 2026-12-18 · `scripts/v2_read_ab.py` · N={len(rows)} 配对 ts（均匀取样，需 48h 前向）· v2 profile `15m_1h_v2`（`/tmp/bs_15m_1h_v2`）；legacy 用 `backtest/BTCUSDT/read` 已有 LLM read；同 prompt `config/prompts/market_read.md`（hash 同）、同模型；v2 digest 已摘要化（P0/P1 + nearest S/R + zone 摘要）。**小样本描述性 A/B，不是策略回测、无费用/交易推断**。", ""]
    for h in (4, 24, 48):
        L += [f"- base 多数方向（{h}h，29d 30m 网格）：**{base[h]*100:.1f}%**"]
    L += ["", "## 标签分布 / HOLD 率", "", "| 来源 | macro 分布 | micro 分布 | macro neutral% | micro HOLD% | fallback |", "|---|---|---|---:|---:|---:|"]
    for key, name in (("legacy", "legacy read"), ("v2", "v2 read")):
        md = dist(rows, key, "macro"); mid = dist(rows, key, "micro")
        mn = sum(n for k, n in md.items() if k not in ("TREND_UP", "TREND_DOWN")) / len(rows) * 100
        mh = mid.get("HOLD", 0) / len(rows) * 100
        fb = sum(1 for r in rows if r[key]["fallback"])
        L.append(f"| {name} | {md} | {mid} | {mn:.0f}% | {mh:.0f}% | {fb} |")
    L += ["", "## 方向准确率（仅在非中性标签上；macro: TREND_UP/DOWN；micro: LONG/SHORT）", "", "| 来源 | 指标 | horizon | n | 准确率 | vs base |", "|---|---|---:|---:|---:|---:|"]
    for key, name in (("legacy", "legacy read"), ("v2", "v2 read")):
        for part, dirfn, label in (("macro", _dir_macro, "macro"), ("micro", _dir_micro, "micro")):
            for h in (4, 24, 48):
                a = acc(rows, key, part, h, dirfn)
                if a: L.append(f"| {name} | {label} | {h}h | {a['n']} | {a['acc']*100:.1f}% | {a['acc']*100 - base[h]*100:+.1f}pp |")
    ag_m = sum(1 for r in rows if r["legacy"]["macro"] == r["v2"]["macro"]) / len(rows) * 100
    ag_mi = sum(1 for r in rows if r["legacy"]["micro"] == r["v2"]["micro"]) / len(rows) * 100
    tok_in = sum(int((r["v2"]["usage"] or {}).get("in") or 0) for r in rows)
    tok_out = sum(int((r["v2"]["usage"] or {}).get("out") or 0) for r in rows)
    els = [r["v2"]["elapsed_s"] for r in rows]
    L += ["", "## 一致率 / 成本", "",
          f"- macro 一致率 {ag_m:.0f}%；micro 一致率 {ag_mi:.0f}%",
          f"- v2 tokens in/out = {tok_in}/{tok_out}（avg {tok_in//max(1,len(rows))}/{tok_out//max(1,len(rows))}）；p50 prompt_chars={statistics.median([r['v2']['prompt_chars'] or 0 for r in rows]):.0f}；avg elapsed={statistics.mean(els):.1f}s；fallback={sum(1 for r in rows if r['v2']['fallback'])}",
          f"- legacy 旧 reads 无 usage/trace（不可比 tokens）；v2 新 reads 带完整 llm trace。", ""]
    Path(args.report).write_text("\n".join(L) + "\n", encoding="utf-8")
    print("written", args.report, "N", len(rows), flush=True)


if __name__ == "__main__":
    main()
