#!/usr/bin/env python3
"""单策略 shadow baseline（0 LLM；在 backtest 根的临时副本上重放单策略 decision+audit）。

- 复制 `backtest/BTCUSDT` → `/tmp/bs_single_baseline/BTCUSDT`（不改主根）；
- 复用已有 reads；对每个策略分别 `build_decision(..., [name], single=True)` → `audit_decision(ensure=False)`；
- 用 eval_v2 单仓位口径评估 vp_trend / vp_range；与实际 legacy 多策略结果并排参考（多策略旧 results 不重算）。
"""
from __future__ import annotations
import collections, json, os, shutil, statistics, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path: sys.path.insert(0, str(ROOT))
SRC = ROOT / "backtest" / "BTCUSDT"
DST_ROOT = Path("/tmp/bs_single_baseline")
DST = DST_ROOT / "BTCUSDT"


def _boot(pnls, n=2000, seed=7):
    import random
    if not pnls: return {"lo": None, "hi": None, "p": None}
    rng = random.Random(seed); m = len(pnls); vals = []
    for _ in range(n): vals.append(sum(pnls[rng.randrange(m)] for _ in range(m)))
    vals.sort()
    return {"lo": round(vals[int(0.025 * n)], 2), "hi": round(vals[int(0.975 * n) - 1], 2), "p": round(sum(1 for x in vals if x > 0) / n, 3)}


def _weekly(acc, t0, t1, k=4):
    out = []
    for i in range(k):
        lo = t0 + i * (t1 - t0 + 1) // k; hi = t0 + (i + 1) * (t1 - t0 + 1) // k if i < k - 1 else t1 + 1
        out.append(round(sum(float(r["result"]["pnl_r"]) for r in acc if lo <= r["ts"] < hi and (r.get("result") or {}).get("exit_reason") in ("tp", "sl") and r["result"].get("pnl_r") is not None), 2))
    return out


def main():
    import argparse
    ap = argparse.ArgumentParser(); ap.add_argument("--every", type=int, default=16); args = ap.parse_args()
    every = max(1, int(args.every))
    if DST.exists(): shutil.rmtree(DST_ROOT)
    shutil.copytree(SRC, DST)
    os.environ["BINARY_STAR_DATA_ROOT"] = str(DST_ROOT)
    os.environ.pop("BINARY_STAR_PROFILE", None)
    from src.pipeline import eval_v2
    from src.pipeline.data import load_system_config
    from src.execution.exit_policy import pending_fill_window, audit_cost_params, load_exit_policy
    from src.stages.simulate import simulate_order
    from src.strategies.base import OrderPlan
    from dataclasses import asdict
    from src.stages import audit as audit_stage, common, decision
    from src.store import artifacts, keys
    from src.utils import run_log
    run_log.logs_dir = lambda: DST_ROOT / "logs"
    cfg = load_system_config(); sym = "BTCUSDT"
    micro_ms = common.micro_ms_of(cfg); fill = pending_fill_window(cfg); fee, buf = audit_cost_params(sym)
    policy = load_exit_policy(symbol=sym)
    read_ts = sorted({int(d["ts"]) for f in (SRC / "read").glob("*.json") for d in [json.load(open(f, encoding="utf-8"))]})
    ts_list = [t for t in read_ts if t <= max(read_ts) - 2 * 86_400_000][::every]  # 每 every 个 read ts 取 1；留前向空间
    raw15 = [json.loads(l) for l in open(DST / "history" / "15m.jsonl", encoding="utf-8")]; raw15.sort(key=lambda b: b["open_time"])
    idx15 = {b["open_time"]: i for i, b in enumerate(raw15)}
    L = ["# 单策略 shadow baseline（0 LLM；backtest/BTCUSDT 临时副本重放）", "",
         f"> 2026-12-18 · `scripts/single_strategy_baseline.py --every {every}`；复制 `backtest/BTCUSDT` → `{DST_ROOT}`（主根未动）；复用已有 reads（模型/read 不变）；每个策略单独 `build_decision(single=True)` → `simulate_order`（不写 audit）；同 audit v3 口径（fee 0.001/边 + SL buffer + 单仓位 accepted）。ts={len(ts_list)}（每 {every} 个 read ts 取 1；留 48h 前向；直接 simulate 不写 audit）。**0 LLM 调用**。", ""]
    for st in ("vp_trend", "vp_range"):
        t0 = time.time(); rows = []; reasons = collections.Counter(); chosen_n = 0; audit_status = collections.Counter()
        for ts in ts_list:
            dec = decision.build_decision(sym, ts, [st], cfg, client=None, single=True)
            if dec is None:
                rows.append({"ts": ts, "order": None, "result": None}); reasons["no_decision"] += 1; continue
            order = (dec.get("chosen") or {}).get("order")
            if not order:
                rows.append({"ts": ts, "order": None, "result": None}); reasons["hold"] += 1; continue
            chosen_n += 1
            i = idx15.get(ts)
            if i is None:
                rows.append({"ts": ts, "order": order, "result": None}); continue
            fwd = raw15[i + 1:i + 1 + 600]
            cds = [__import__("src.pipeline.data", fromlist=["Candle"]).Candle(open_time=b["open_time"], open=b["open"], high=b["high"], low=b["low"], close=b["close"], volume=b.get("volume", 0.0), close_time=b.get("close_time", b["open_time"] + 900_000)) for b in fwd]
            o = OrderPlan(direction=order["direction"], kind=order.get("kind", "limit"), entry=float(order["entry"]), sl=float(order["sl"]), tp=float(order["tp"]))
            rr = asdict(simulate_order(o, cds, fee, fill, exit_policy=policy, sl_slippage_buffer=buf))
            rows.append({"ts": ts, "order": order, "result": rr})
        ev = eval_v2.evaluate(rows, ts_list, fill, micro_ms, fee, n_folds=3)
        acc, _sk = eval_v2.filter_single_position(rows, fill, micro_ms)
        pnls = [float(r["result"]["pnl_r"]) for r in acc if (r.get("result") or {}).get("exit_reason") in ("tp", "sl") and r["result"].get("pnl_r") is not None]
        zero = eval_v2.evaluate([], ts_list, fill, micro_ms, fee, n_folds=3); gate = eval_v2.gate_check(ev, zero)
        a = ev["accepted"]; test = ev["split"]["test"]
        L += [f"## {st}", "",
              f"- decisions={len(ts_list)} · chosen={chosen_n} · hold/other={dict(reasons)} · audit status={dict(audit_status)} · elapsed={time.time()-t0:.0f}s",
              f"- accepted orders/closed：**{a['orders']}/{a['closed']}** · net **{a['total_r']:+.2f}R** · gross {a['gross_r']:+.2f} / fee {a['fee_r']:+.2f} · win {((a['win_rate'] or 0)*100):.1f}% · TP/SL/no_fill/open {a['tp']}/{a['sl']}/{a['no_fill']}/{a['open']}",
              f"- train/test：{ev['split']['train']['total_r']:+.2f} / **{test['total_r']:+.2f}**（test closed {test['closed']}）· 3 折 {[round(f['total_r'],2) for f in ev['folds']]} · 4 周窗 {_weekly(acc, ts_list[0], ts_list[-1])}",
              f"- bootstrap：{_boot(pnls)} · 零基线门禁：**{'PASS' if gate['accepted'] else 'FAIL'}**（过 {[k for k,v in gate['checks'].items() if v]}；不过 {[k for k,v in gate['checks'].items() if not v]}）", ""]
    L += ["## 读法", "",
          "- 这是**单策略决策在已有 legacy read 下的基线**（0 LLM），用于后续单策略/LLM/新特征对比；不改变主根/旧 artifacts。",
          "- 与之前 legacy 多策略基线（同一 backtest 根、LLM read、vp_trend/vp_range 仲裁）：BTC accepted 单仓位 net **−22.19R**（报告 `validation-p0-2-*`/`validation-p0-5-*` 口径）；两策略都会受同一 read 与费用结构约束。",
          "- 若单策略各自仍为负/门禁 FAIL → 说明切单策略本身不产生 edge；后续只有选择层（新信号/LLM classifier/非方向）或成本结构才能改变结论。", ""]
    Path("docs/notes/exp-single-strategy-baseline.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L), flush=True)


if __name__ == "__main__":
    main()
