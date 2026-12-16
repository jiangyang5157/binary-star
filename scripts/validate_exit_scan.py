#!/usr/bin/env python3
"""探索性 P1-0a：exit 参数扫描（只读、0 LLM；不改配置/不写数据）。

背景：P0-2 发现 BTC 保护性/追踪止损被扫占比高（moved 75/102，76% 之后 24h 回 TP），
当前 BTC exit 为 breakeven 1.0 / trail.start 0.5 / trail.distance 1.0（trail 从 0.5R 就启动）。
本脚本用**当前订单**（不改策略/read）重放不同 exit policy，比较成本后（fee 0.001/边 + SL buffer）
及单仓位近似下的表现。

限制：只改 exit、不改策略入场；28 天单样本；结果仅作方向性预研，不构成验证通过。
"""
from __future__ import annotations

import argparse
import bisect
import datetime as _dt
import os
import sys
from dataclasses import replace
from pathlib import Path
from typing import Dict, List, Optional

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = Path(__file__).resolve().parent
for p in (str(ROOT), str(SCRIPTS)):
    if p not in sys.path:
        sys.path.insert(0, p)

from src.execution.exit_policy import load_exit_policy, pending_fill_window  # noqa: E402
from src.pipeline.data import load_system_config  # noqa: E402
from src.pipeline.symbol_config import load_symbol_config  # noqa: E402
from src.stages import common  # noqa: E402
from src.stages.audit import latest_decisions  # noqa: E402
from src.store import artifacts, keys  # noqa: E402
from src.store.history import load_klines, to_candles  # noqa: E402
from src.strategies.base import OrderPlan  # noqa: E402
from src.utils.path_utils import data_root_rel  # noqa: E402

from validate_costs import FEE_LIVE, _run_scenario  # noqa: E402


def _order_plan(d: dict) -> Optional[OrderPlan]:
    o = (d.get("chosen") or {}).get("order") or {}
    if not o:
        return None
    try:
        return OrderPlan(direction=o["direction"], kind=o["kind"],
                         entry=float(o["entry"]), tp=float(o["tp"]), sl=float(o["sl"]))
    except Exception:
        return None


def _policies(base):
    """候选 exit 策略（共同候选 + 保留 base）。"""
    cur = (base.breakeven_r, base.trail_start_r, base.trail_distance_r, tuple(base.partial_tp or ()))
    out = [("base", base)]
    def add(name, be=None, st=None, dist=None, pt="keep"):
        if be is None: be = base.breakeven_r
        if st is None: st = base.trail_start_r
        if dist is None: dist = base.trail_distance_r
        p = replace(base, breakeven_r=be, trail_start_r=st, trail_distance_r=dist,
                    partial_tp=list(base.partial_tp or ()) if pt == "keep" else list(pt or ()))
        out.append((name, p))
    add("no_be", be=0.0)
    add("no_trail", st=0.0, dist=0.0)
    add("no_be_no_trail", be=0.0, st=0.0, dist=0.0)
    add("no_partial", pt=[])
    add("partial_1.5_0.5", pt=[(1.5, 0.5)])
    add("partial_2.5_0.5", pt=[(2.5, 0.5)])
    add("loose_1.5_1.5_1.5", be=1.5, st=1.5, dist=1.5)
    add("loose_2_2_2", be=2.0, st=2.0, dist=2.0)
    add("loose_3_3_3", be=3.0, st=3.0, dist=3.0)
    add("loose_2_2_2_no_partial", be=2.0, st=2.0, dist=2.0, pt=[])
    add("loose_3_3_3_no_partial", be=3.0, st=3.0, dist=3.0, pt=[])
    if (base.trail_start_r, base.trail_distance_r) != (1.5, 2.0):   # 常见「较宽」组合
        add("wide_start1.5_dist2", be=1.5, st=1.5, dist=2.0)
    return out


def analyze_symbol(sym: str, cfg: dict) -> dict:
    sym = common.resolve(sym, cfg)
    micro_iv = cfg["data"]["timeframes"]["micro"]["interval"]
    micro_ms = common.micro_ms_of(cfg)
    bars = load_klines(sym, micro_iv, cfg)
    bar_ts = [int(b["open_time"]) for b in bars]
    policy = load_exit_policy(symbol=sym)
    fill_window = pending_fill_window(cfg)
    sl_buffer = float(load_symbol_config(sym).get("sl_slippage_buffer", 0.0) or 0.0)
    ep_hash = keys.exit_policy_hash(sym)
    decs = latest_decisions(artifacts.list_artifacts("decision", sym, cfg))
    dec_ts = [int(d["ts"]) for d in decs]
    split_ts = dec_ts[max(0, int(len(dec_ts) * 0.7) - 1)] if dec_ts else 0
    # 取 orders + forward candles 一次
    items = []
    for d in decs:
        order = _order_plan(d)
        if order is None:
            continue
        ts = int(d["ts"])
        fwd = to_candles(bars[bisect.bisect_left(bar_ts, ts + micro_ms):])
        items.append((ts, order, fwd))
    rows = []
    for name, pol in _policies(policy):
        orders = []
        gross_total = 0.0
        for ts, order, fwd in items:
            r = _run_scenario(order, fwd, FEE_LIVE, sl_buffer, fill_window, pol)
            g = _run_scenario(order, fwd, 0.0, 0.0, fill_window, pol)
            reason = r.get("exit_reason")
            if reason == "no_fill":
                busy = ts + fill_window * micro_ms
            elif reason in ("tp", "sl") and r.get("bars_to_fill") is not None and r.get("bars_held") is not None:
                busy = ts + micro_ms * (1 + int(r["bars_to_fill"]) + int(r["bars_held"]))
            else:
                busy = ts + micro_ms
            orders.append({"ts": ts, "reason": reason, "net": r.get("pnl_r"), "gross": g.get("pnl_r"),
                           "busy": busy, "moved": None, "exit_price": r.get("exit_price")})
            if reason in ("tp", "sl") and g.get("pnl_r") is not None:
                gross_total += float(g["pnl_r"])
        # 单仓位近似
        acc, skipped, busy = [], [], 0
        for o in sorted(orders, key=lambda x: x["ts"]):
            if o["ts"] < busy:
                skipped.append(o)
            else:
                acc.append(o); busy = max(busy, o["busy"])
        cl = [o for o in orders if o["reason"] in ("tp", "sl") and o["net"] is not None]
        acc_cl = [o for o in acc if o["reason"] in ("tp", "sl") and o["net"] is not None]
        test_cl = [o for o in cl if o["ts"] > split_ts]
        train_cl = [o for o in cl if o["ts"] <= split_ts]
        def s(rows):
            return round(sum(float(o["net"]) for o in rows), 3) if rows else 0.0
        rows.append({
            "name": name, "be": pol.breakeven_r, "st": pol.trail_start_r, "dist": pol.trail_distance_r,
            "pt": str(pol.partial_tp or []),
            "closed": len(cl), "tp": sum(1 for o in cl if o["reason"] == "tp"),
            "sl": sum(1 for o in cl if o["reason"] == "sl"),
            "no_fill": sum(1 for o in orders if o["reason"] == "no_fill"),
            "wins": sum(1 for o in cl if (o["net"] or 0) > 0),
            "gross_r": round(gross_total, 3), "net_r": s(cl),
            "train_r": s(train_cl), "test_r": s(test_cl),
            "avg": round(s(cl) / len(cl), 3) if cl else None,
            "acc": len(acc), "acc_net_r": s(acc_cl),
            "skipped_net_r": s([o for o in skipped if o["reason"] in ("tp", "sl")]),
        })
    return {"symbol": sym, "rows": rows, "base": {"be": policy.breakeven_r, "st": policy.trail_start_r,
                                                   "dist": policy.trail_distance_r, "pt": list(policy.partial_tp or [])}}


def render_md(results: Dict[str, dict], data_root: str, out_path: Optional[str]) -> str:
    now = _dt.datetime.now(_dt.timezone.utc)
    L = ["# P1-0a 探索：exit 参数扫描（只读预研，0 LLM）", "",
         f"> 生成：{now.isoformat(timespec='seconds')} · data_root=`{data_root}` · 脚本：`scripts/validate_exit_scan.py`（只读；不改 config/数据/audit）。",
         "> 固定当前策略订单（LLM read + 当前策略参数）；只改 exit policy 重放；净 R = fee 0.001/边 + SL buffer；另列 gross（零费率、无 buffer、同 exit）；`acc` = live 单仓位近似（上一笔 pending/open 内忽略新决策）。",
         "> ⚠️ 探索性：28 天单样本、只改 exit 不改入场、未做多折稳健性；仅用于判断「exit 是否值得进入 v2 搜索空间」，不作为验收依据。", ""]
    for sym, r in results.items():
        b = r["base"]
        L.append(f"## {sym}（当前 exit：breakeven={b['be']} / trail.start={b['st']} / trail.dist={b['dist']} / partial={b['pt']}）")
        L.append("")
        L.append("| 方案 | closed | TP/SL | 胜率 | gross R | net R | train net | test net | avg net | acc 单仓位 net / 跳过 net |")
        L.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---|")
        for x in r["rows"]:
            wr = f"{100.0*x['wins']/x['closed']:.1f}%" if x["closed"] else "—"
            L.append(f"| {x['name']} | {x['closed']} | {x['tp']}/{x['sl']} | {wr} | {x['gross_r']:+.2f} | **{x['net_r']:+.2f}** | {x['train_r']:+.2f} | {x['test_r']:+.2f} | {x['avg']:+.3f} | {x['acc_net_r']:+.2f}（{x['acc']} 单）/ {x['skipped_net_r']:+.2f} |")
        L.append("")
    L += ["## 结论（人工解读；自动数字见上表）",
          "- 看 `net R` / `gross R` / `acc`：若放宽/关闭 breakeven/trailing 能显著改善净 R（尤其 acc 与 test），说明 exit 过紧是主要可改进点，v2 搜索空间应重点包含 exit（并配合成本/单仓位口径）；",
          "- 若 gross R 变化不大而 net R 仍深负 → 主要矛盾不是 exit 而是入场/毛 edge/成本结构；",
          "- 若某个 exit 变好只是把亏损推迟/集中在少数单（看 TP/SL、train/test 差异），警惕过拟合；需多折/更多数据确认。",
          "- 本脚本只读，未改任何配置/数据/audit。", ""]
    md = "\n".join(L) + "\n"
    if out_path:
        p = Path(out_path)
        if not p.is_absolute(): p = ROOT / p
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(md, encoding="utf-8")
        print(f"[written] {p}")
    return md


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Exploratory exit-policy scan (read-only, 0 LLM)")
    ap.add_argument("--symbols", default="BTCUSDT,XAUTUSDT")
    ap.add_argument("--out", default=None)
    args = ap.parse_args(argv)
    cfg = load_system_config()
    data_root = os.environ.get("BINARY_STAR_DATA_ROOT") or data_root_rel()
    results = {}
    for sym in [s.strip().upper() for s in args.symbols.split(",") if s.strip()]:
        r = analyze_symbol(sym, cfg)
        results[sym] = r
        print(f"== {sym} base exit be={r['base']['be']} st={r['base']['st']} dist={r['base']['dist']}")
        for x in r["rows"]:
            print(f"   {x['name']:26s} closed={x['closed']:3d} gross={x['gross_r']:+7.2f} net={x['net_r']:+7.2f} train={x['train_r']:+7.2f} test={x['test_r']:+7.2f} acc={x['acc_net_r']:+7.2f} (acc {x['acc']}/{x['closed']})")
    md = render_md(results, data_root, args.out)
    if not args.out: print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
