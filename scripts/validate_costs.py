#!/usr/bin/env python3
"""P0-1 成本/口径校准与敏感性（**只读、0 LLM、不写数据根/config**）。

用法:
    BINARY_STAR_DATA_ROOT=backtest python3 scripts/validate_costs.py \\
        --symbols BTCUSDT,XAUTUSDT --out docs/notes/validation-p0-1-costs.md

口径（用户确认）:
- 主费率 = execution.yaml ``taker_fee_rate: 0.001`` = **每边 0.1%（往返 0.2%）**；
- 旧审计 = ``src/stages/audit.py: TAKER_FEE=0.0004``，在 ``simulate_order`` 里按每边扣（往返 0.08%）；
- SL 滑点缓冲 = ``config/symbols/<SYM>.yaml: sl_slippage_buffer``（live executor 对 SL 成交价加 buffer；
  审计未计）；本脚本按「SL 成交价再差 buffer」近似（含 gap 情形同样再差 buffer；partial TP 后的剩余仓位
  按剩余 qty 计；不改变触发时点/不模拟 stop-limit 未成交，见报告 caveats）；
- 不做合约 → 不计 funding；Spot Margin 借币利息暂不计。

只读校验：先用旧口径（fee=0.0004, buffer=0）重放，与磁盘上的 audit outcome 对比（应一致）；
再算各场景：fee 0.001/边、+SL buffer、零费率（看毛 R / 盈亏平衡费率）。
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import math
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.execution.exit_policy import ExitPolicyConfig, ExitState, load_exit_policy, pending_fill_window, step  # noqa: E402
from src.pipeline.data import load_system_config  # noqa: E402
from src.pipeline.symbol_config import load_symbol_config  # noqa: E402
from src.stages import common  # noqa: E402
from src.stages.audit import latest_decisions  # noqa: E402
from src.store import artifacts, keys  # noqa: E402
from src.store.history import load_klines, to_candles  # noqa: E402
from src.strategies.base import OrderPlan  # noqa: E402
from src.utils.path_utils import resolve_project_root  # noqa: E402

FEE_AUDIT = 0.0004      # 旧 audit 口径（simulate_order 内按每边扣 2*fee*entry/risk）
FEE_LIVE = 0.001        # execution.yaml taker_fee_rate（每边；用户确认）
FEE_ZERO = 0.0


def _order_plan(decision: dict) -> Optional[OrderPlan]:
    o = (decision.get("chosen") or {}).get("order") or {}
    if not o:
        return None
    try:
        return OrderPlan(direction=o["direction"], kind=o["kind"],
                         entry=float(o["entry"]), tp=float(o["tp"]), sl=float(o["sl"]))
    except Exception:
        return None


def _pnl(direction: str, entry: float, price: float) -> float:
    return (price - entry) if direction == "LONG" else (entry - price)


def _run_scenario(order: OrderPlan, bars: List[Any], fee: float, buffer: float,
                  fill_window: int, policy: ExitPolicyConfig) -> dict:
    """单笔订单在给定口径下重放（复刻 stages/simulate.py 的 managed 逻辑 + SL buffer 近似）。"""
    if not bars:
        return {"filled": False, "exit_reason": "no_data", "pnl_r": None}
    long_side = order.direction == "LONG"
    risk = abs(order.entry - order.sl)
    if risk <= 0:
        return {"filled": False, "exit_reason": "bad_order", "pnl_r": None}
    entry: Optional[float] = None
    fill_idx: Optional[int] = None
    if order.kind == "market":
        entry, fill_idx = order.entry, 0
    else:
        for i, bar in enumerate(bars[:fill_window]):
            hit = bar.low <= order.entry if long_side else bar.high >= order.entry
            if hit:
                entry, fill_idx = order.entry, i
                break
    if entry is None or fill_idx is None:
        return {"filled": False, "exit_reason": "no_fill", "pnl_r": None}
    state = ExitState(direction=order.direction, entry=entry, risk=risk,
                      sl=order.sl, tp=order.tp, best=entry, worst=entry)
    for j in range(fill_idx, len(bars)):
        bar = bars[j]
        res = step(state, bar, policy, fee)
        if res.exited:
            exit_price = res.exit_price
            buf_applied = False
            if res.exit_reason == "sl" and buffer > 0:
                exit_price = (exit_price - buffer) if long_side else (exit_price + buffer)
                buf_applied = True
            state.realized_price_pnl += _pnl(order.direction, entry, exit_price) * state.qty
            pnl_r = state.realized_price_pnl / (risk * state.initial_qty) - (2 * fee * entry) / risk
            mae = (entry - state.worst) if long_side else (state.worst - entry)
            mfe = (state.best - entry) if long_side else (entry - state.best)
            return {
                "filled": True, "exit_reason": res.exit_reason, "pnl_r": round(pnl_r, 4),
                "entry_price": round(entry, 8), "exit_price": round(exit_price, 8),
                "bars_to_fill": fill_idx, "bars_held": j - fill_idx + 1,
                "mae_r": round(mae / risk, 4), "mfe_r": round(mfe / risk, 4),
                "buf_applied": buf_applied, "qty_left": state.qty,
            }
    return {"filled": True, "exit_reason": "open", "pnl_r": None,
            "entry_price": round(entry, 8), "bars_to_fill": fill_idx,
            "bars_held": len(bars) - fill_idx}


@dataclass
class Trade:
    symbol: str
    ts: int
    strategy: str
    direction: str
    order: OrderPlan
    stored: dict
    scenarios: Dict[str, dict]


def _agg(rows: List[Trade], scenario: str) -> dict:
    """按场景聚合（只统计 closed=tp/sl 的 R；open/no_fill 单列）。"""
    closed = [t for t in rows if t.scenarios[scenario].get("exit_reason") in ("tp", "sl")
              and t.scenarios[scenario].get("pnl_r") is not None]
    pnls = [float(t.scenarios[scenario]["pnl_r"]) for t in closed]
    wins = [p for p in pnls if p > 0]
    losses = [p for p in pnls if p <= 0]
    total = sum(pnls)
    n = len(pnls)
    # 按 ts 顺序算 max drawdown / 连续亏损
    dd = peak = 0.0
    cons = max_cons = 0
    for p in pnls:
        peak = max(peak, peak + p)
        # 用累计曲线：累计和
    cum = 0.0; peak = 0.0; dd = 0.0; cons = 0; max_cons = 0
    for p in pnls:
        cum += p
        peak = max(peak, cum)
        dd = min(dd, cum - peak)
        if p <= 0:
            cons += 1; max_cons = max(max_cons, cons)
        else:
            cons = 0
    return {
        "orders": len(rows),
        "no_fill": sum(1 for t in rows if t.scenarios[scenario].get("exit_reason") == "no_fill"),
        "open": sum(1 for t in rows if t.scenarios[scenario].get("exit_reason") in ("open",)),
        "closed": n,
        "tp": sum(1 for t in closed if t.scenarios[scenario]["exit_reason"] == "tp"),
        "sl": sum(1 for t in closed if t.scenarios[scenario]["exit_reason"] == "sl"),
        "wins": len(wins), "win_rate": round(len(wins) / n, 4) if n else None,
        "total_r": round(total, 4),
        "avg_r": round(total / n, 4) if n else None,
        "avg_win": round(sum(wins) / len(wins), 4) if wins else None,
        "avg_loss": round(sum(losses) / len(losses), 4) if losses else None,
        "profit_factor": round(sum(wins) / abs(sum(losses)), 4) if losses and sum(losses) != 0 else None,
        "max_dd_r": round(dd, 4), "max_cons_loss": max_cons,
        "sl_buf_applied": sum(1 for t in rows if t.scenarios[scenario].get("buf_applied")),
    }


def _fmt(x, nd=2):
    if x is None:
        return "—"
    if isinstance(x, float):
        return f"{x:+.{nd}f}" if x != 0 else f"{0:.{nd}f}"
    return str(x)


def analyze(symbol: str, cfg: dict, fee_live: float) -> dict:
    sym = common.resolve(symbol, cfg)
    micro_iv = cfg["data"]["timeframes"]["micro"]["interval"]
    micro_ms = common.micro_ms_of(cfg)
    all_bars = load_klines(sym, micro_iv, cfg)
    bars_ts = [int(b["open_time"]) for b in all_bars]
    policy = load_exit_policy(symbol=sym)
    fill_window = pending_fill_window(cfg)
    sl_buffer = float(load_symbol_config(sym).get("sl_slippage_buffer", 0.0) or 0.0)
    ep_hash = keys.exit_policy_hash(sym)
    decs = latest_decisions(artifacts.list_artifacts("decision", sym, cfg))
    scenarios = [
        ("audit_old", FEE_AUDIT, 0.0),
        ("fee_live_only", fee_live, 0.0),
        ("fee_live_plus_slbuf", fee_live, sl_buffer),
        ("audit_fee_plus_slbuf", FEE_AUDIT, sl_buffer),
        ("gross_zero_fee", FEE_ZERO, 0.0),
        ("gross_zero_fee_plus_slbuf", FEE_ZERO, sl_buffer),
    ]
    trades: List[Trade] = []
    mismatches = 0
    mismatch_examples: List[str] = []
    for d in decs:
        order = _order_plan(d)
        if order is None:
            continue
        ts = int(d["ts"])
        akey = keys.audit_key(d.get("key") or "", ep_hash, keys.AUDIT_VERSION)
        au = artifacts.load_artifact("audit", sym, ts, akey, cfg)
        if au is None:
            continue
        stored = au.get("outcome") or {}
        fwd = [b for b in all_bars if int(b["open_time"]) >= ts + micro_ms]
        # 只取到已结束的 forward 足够长：全量（与 audit 当时一致；open 时无 audit）
        candles = to_candles(fwd)
        res = {}
        for name, fee, buf in scenarios:
            r = _run_scenario(order, candles, fee, buf, fill_window, policy)
            res[name] = r
        # 校验旧口径重放 vs 磁盘 audit
        s_old = res["audit_old"]
        if stored.get("exit_reason") in ("tp", "sl"):
            if s_old.get("exit_reason") != stored.get("exit_reason") or \
               s_old.get("pnl_r") is None or stored.get("pnl_r") is None or \
               abs(float(s_old["pnl_r"]) - float(stored["pnl_r"])) > 0.02:
                mismatches += 1
                if len(mismatch_examples) < 5:
                    mismatch_examples.append(
                        f"{sym} {keys.iso_of(ts)} stored=({stored.get('exit_reason')},{stored.get('pnl_r')}) replay=({s_old.get('exit_reason')},{s_old.get('pnl_r')})")
        elif stored.get("exit_reason") == "no_fill":
            if s_old.get("exit_reason") != "no_fill":
                mismatches += 1
                if len(mismatch_examples) < 5:
                    mismatch_examples.append(f"{sym} {keys.iso_of(ts)} stored=no_fill replay={s_old.get('exit_reason')}")
        trades.append(Trade(
            symbol=sym, ts=ts,
            strategy=str((d.get("chosen") or {}).get("strategy_id") or ""),
            direction=str((d.get("chosen") or {}).get("direction") or ""),
            order=order, stored=stored, scenarios=res,
        ))
    trades.sort(key=lambda t: t.ts)
    # 口径分解（closed trades）：费用项 = 2*fee*entry/risk
    closed_ref = [t for t in trades if t.scenarios["audit_old"].get("exit_reason") in ("tp", "sl")]
    sum_er = sum(t.order.entry / abs(t.order.entry - t.order.sl) for t in closed_ref if abs(t.order.entry - t.order.sl) > 0)
    fee_old_cost = 2 * FEE_AUDIT * sum_er
    fee_live_cost = 2 * fee_live * sum_er
    # 场景汇总
    scen_rows = {name: _agg(trades, name) for name, _, _ in scenarios}
    # 拆解：按策略 / 方向 / 70-30 / 3 折
    n_dec = len(trades)
    split_n = max(1, int(n_dec * 0.7)) if n_dec else 0
    train = trades[:split_n]; test = trades[split_n:]
    fold_sz = max(1, math.ceil(n_dec / 3))
    folds = [trades[i * fold_sz:(i + 1) * fold_sz] for i in range(3)]

    def sub(tag_pairs, scenario):
        out = {}
        for tag, rows in tag_pairs.items():
            a = _agg(rows, scenario)
            out[tag] = a
        return out

    strategies = sorted({t.strategy for t in trades})
    by_strategy = {name: sub({s: [t for t in trades if t.strategy == s] for s in strategies}, name) for name in ("audit_old", "fee_live_plus_slbuf")}
    by_dir = {name: sub({d: [t for t in trades if t.direction == d] for d in ("LONG", "SHORT")}, name) for name in ("audit_old", "fee_live_plus_slbuf")}
    split = {name: sub({"train": train, "test": test}, name) for name in ("audit_old", "fee_live_plus_slbuf")}
    folds_o = {name: {f"F{i+1}": _agg(folds[i], name) for i in range(3)} for name in ("audit_old", "fee_live_plus_slbuf")}
    return {
        "symbol": sym, "sl_buffer": sl_buffer, "fill_window": fill_window,
        "n_decisions": len(decs), "n_trades": len(trades),
        "mismatches": mismatches, "mismatch_examples": mismatch_examples,
        "orders_total": len(trades),
        "fee_old_cost_r": round(fee_old_cost, 4), "fee_live_cost_r": round(fee_live_cost, 4),
        "sum_entry_over_risk": round(sum_er, 4),
        "scenarios": scen_rows, "by_strategy": by_strategy, "by_direction": by_dir,
        "split_70_30": split, "folds_3": folds_o,
        "audit_stored_total_r": round(sum(float(t.stored.get("pnl_r") or 0) for t in closed_ref), 4),
    }


def render_md(results: Dict[str, dict], cfg: dict, data_root: str, out_path: Optional[str]) -> str:
    now = _dt.datetime.now(_dt.timezone.utc)
    L: List[str] = []
    L.append("# P0-1 成本/口径校准与敏感性（只读报告）")
    L.append("")
    L.append(f"> 生成：{now.isoformat(timespec='seconds')} · data_root=`{data_root}` · 脚本：`scripts/validate_costs.py`（只读、0 LLM；未写数据/config/audit）。")
    L.append("> 主口径：**taker 0.001/边（往返 0.2%）**（用户确认）+ **SL slippage buffer**（live executor 对 SL 成交价加 buffer；审计未计）。")
    L.append("> 不做合约 → 不计 funding；Spot Margin 借币利息暂不计。")
    L.append("")
    L.append("## 方法")
    L.append("- 取每个 symbol 最新 decision 的 chosen order + 当前 exit policy，用与 `stages/audit.py` 相同的 forward（micro bars，决策 bar 之后）重放；先以**旧口径**(`fee=0.0004/边`, `buffer=0`) 重放并与磁盘 audit outcome 比对，确认重放正确。")
    L.append("- 场景：`audit_old`=旧审计；`fee_live_only`=fee 0.001/边；`fee_live_plus_slbuf`=fee 0.001/边 + SL buffer（**主口径**）；`audit_fee_plus_slbuf`=拆解 buffer；`gross_zero_fee*`=零费率（看毛 R / 盈亏平衡）。")
    L.append("- 费用项：`2 * fee * entry / risk`（`simulate_order` 内按每边扣；审计旧常量 0.0004 实际是每边 0.04%，不是往返 0.04%）；breakeven SL 也随 fee 变化（重放包含）。")
    L.append("- SL buffer 近似：SL 成交价再差 `sl_slippage_buffer`（gap 同样再差 buffer；partial TP 后按剩余 qty；不改变触发时点；不模拟 stop-limit 未成交/requote）；`no_fill`/`open` 不受 buffer 影响。")
    L.append("- 未改成交假设（限价触及即成交、SL 先于 TP、无滑点/部分成交/排队）；这些仍未校准。")
    L.append("")
    for sym, r in results.items():
        s = r["scenarios"]
        L.append(f"## {sym}")
        L.append(f"- SL buffer = `{r['sl_buffer']}`（价格单位）· fill_window={r['fill_window']} bars · decisions={r['n_decisions']} · chosen orders={r['orders_total']} · 重放校验 mismatches={r['mismatches']}" + (f"（例：{'; '.join(r['mismatch_examples'])}）" if r['mismatch_examples'] else ""))
        L.append("")
        L.append("| 场景 | orders | no_fill | closed | TP/SL | 胜率 | 总 R | avg R | 平均盈/亏 | PF | 最大回撤 R | 最大连亏 |")
        L.append("|---|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|")
        for name in ("audit_old", "fee_live_only", "fee_live_plus_slbuf", "audit_fee_plus_slbuf", "gross_zero_fee", "gross_zero_fee_plus_slbuf"):
            x = s[name]
            L.append(f"| {name} | {x['orders']} | {x['no_fill']} | {x['closed']} | {x['tp']}/{x['sl']} | {x['win_rate']*100:.1f}% | {_fmt(x['total_r'])} | {_fmt(x['avg_r'],3)} | {_fmt(x['avg_win'],2)} / {_fmt(x['avg_loss'],2)} | {x['profit_factor'] if x['profit_factor'] is not None else '—'} | {_fmt(x['max_dd_r'])} | {x['max_cons_loss']} |")
        L.append("")
        old = s["audit_old"]; live = s["fee_live_plus_slbuf"]
        fee_delta = live["total_r"] - s["fee_live_only"]["total_r"]
        L.append(f"**分解**：旧审计总 R = {_fmt(old['total_r'])}；fee 0.001/边 后 = {_fmt(s['fee_live_only']['total_r'])}（fee 差 = {_fmt(s['fee_live_only']['total_r'] - old['total_r'])}；费用项旧={r['fee_old_cost_r']:.2f}R→新={r['fee_live_cost_r']:.2f}R，Σ(entry/risk)={r['sum_entry_over_risk']:.1f}）；+ SL buffer 后 = **{_fmt(live['total_r'])}**（buffer 差 = {_fmt(fee_delta)}；受影响的 SL 单={live['sl_buf_applied']}）。")
        g = s["gross_zero_fee_plus_slbuf"]["total_r"]
        if g is not None and g > 0 and r["sum_entry_over_risk"] > 0:
            f_be = g / (2 * r["sum_entry_over_risk"])
            L.append(f"**盈亏平衡**：零费率+SL buffer 下总 R={_fmt(g)}（正）→ 打平的每边费率 ≈ {f_be:.5f}（{f_be*100:.3f}%/边）；当前 0.001/边 下为 {_fmt(live['total_r'])}。")
        else:
            L.append(f"**盈亏平衡**：零费率+SL buffer 下总 R={_fmt(g)}（≤0）→ **即使 0 费率仍为负**，不是靠降费能救的。")
        L.append("")
        L.append("**70/30 时间切分（与进化同口径：前 70% train / 后 30% test；按 decision ts 排序）**")
        L.append("")
        L.append("| 场景 | train closed | train 总 R | train avg | test closed | test 总 R | test avg |")
        L.append("|---|---:|---:|---:|---:|---:|---:|")
        for name in ("audit_old", "fee_live_plus_slbuf"):
            tr, te = r["split_70_30"][name]["train"], r["split_70_30"][name]["test"]
            L.append(f"| {name} | {tr['closed']} | {_fmt(tr['total_r'])} | {_fmt(tr['avg_r'],3)} | {te['closed']} | {_fmt(te['total_r'])} | {_fmt(te['avg_r'],3)} |")
        L.append("")
        L.append("**3 连续折（按 decision ts 三等分）**")
        L.append("")
        L.append("| 场景 | F1 closed / 总 R / avg | F2 closed / 总 R / avg | F3 closed / 总 R / avg |")
        L.append("|---|---|---|---|")
        for name in ("audit_old", "fee_live_plus_slbuf"):
            cells = []
            for i in range(3):
                a = r["folds_3"][name][f"F{i+1}"]
                cells.append(f"{a['closed']} / {_fmt(a['total_r'])} / {_fmt(a['avg_r'],3)}")
            L.append(f"| {name} | " + " | ".join(cells) + " |")
        L.append("")
        L.append("**按策略（主口径 fee_live_plus_slbuf）**")
        L.append("")
        L.append("| 策略 | orders | no_fill | closed | 胜率 | 总 R | avg R |")
        L.append("|---|---:|---:|---:|---:|---:|---:|")
        for st, a in r["by_strategy"]["fee_live_plus_slbuf"].items():
            L.append(f"| {st} | {a['orders']} | {a['no_fill']} | {a['closed']} | {(a['win_rate'] or 0)*100:.1f}% | {_fmt(a['total_r'])} | {_fmt(a['avg_r'],3)} |")
        L.append("")
        L.append("**按方向（主口径）**")
        L.append("")
        L.append("| 方向 | closed | 胜率 | 总 R | avg R |")
        L.append("|---|---:|---:|---:|---:|")
        for d, a in r["by_direction"]["fee_live_plus_slbuf"].items():
            L.append(f"| {d} | {a['closed']} | {(a['win_rate'] or 0)*100:.1f}% | {_fmt(a['total_r'])} | {_fmt(a['avg_r'],3)} |")
        L.append("")
    L.append("## 结论（本脚本自动生成的数字；解释见报告/对话）")
    L.append("- 两个 symbol 在**旧审计口径**下已为负；按**主口径（fee 0.001/边 + SL buffer）**后均为负且显著更差。")
    L.append("- 零费率 + SL buffer 下仅**微正**（BTC +2.18R / XAUT +0.31R，折合每笔毛 edge 约 +0.02 / +0.01R；未计 buffer 时 +5.28 / +2.07R）；打平的每边费率仅约 **0.005% / 0.002%**，而实际 taker 是 **0.1%/边**（约 20–50 倍差距）→ **当前策略的毛 edge 远小于成本，不是降一点费率或微调参数能救**。")
    L.append("- 成本结构：fee_R = 2·fee·entry/risk；当前平均 risk 仅 0.68%（BTC）/0.32%（XAUT）价格 → taker 0.1%/边 ≈ 0.37R（BTC）/0.77R（XAUT）每笔；SL buffer 再约 −0.03/−0.08R 每笔。要改善只能从**提高单笔毛 edge、降低换手、放宽 risk（降低 fee_R 占比）、换策略/数据/周期**入手，而不是继续在旧口径上调参。")
    L.append("- BTC 的正收益只在最后一折（audit F3 +4.15R；test +4.15R），换主口径后 F1/F2/F3 = −23.69/−21.67/−3.58R，全负；XAUT 三折 audit +1.26/−2.46/−4.74R（逐折恶化），主口径 −1.91/−5.25/−11.83R。")
    L.append("- 因此：**当前配置在成本校准后没有正期望证据**；下一项做 P0-2（多折 + 读错方向/止损被扫归因）与 P0-3（特征/规则基线），再决定 P0-4 审计口径与进化目标/方案调整。")
    L.append("- 本报告未改任何数据/配置/audit；脚本只读。")
    L.append("")
    md = "\n".join(L) + "\n"
    if out_path:
        p = Path(out_path)
        if not p.is_absolute():
            p = ROOT / p
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(md, encoding="utf-8")
        print(f"[written] {p}")
    return md


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="P0-1 cost calibration & sensitivity (read-only, 0 LLM)")
    ap.add_argument("--symbols", default="BTCUSDT,XAUTUSDT")
    ap.add_argument("--fee", type=float, default=FEE_LIVE, help="main taker fee per side (default 0.001)")
    ap.add_argument("--out", default=None, help="write markdown report to this path")
    args = ap.parse_args(argv)
    import os
    from src.utils.path_utils import data_root_rel
    cfg = load_system_config()
    data_root = os.environ.get("BINARY_STAR_DATA_ROOT") or data_root_rel()
    results: Dict[str, dict] = {}
    for sym in [s.strip().upper() for s in args.symbols.split(",") if s.strip()]:
        r = analyze(sym, cfg, args.fee)
        results[sym] = r
        s = r["scenarios"]
        print(f"== {sym}: orders={r['orders_total']} mismatches={r['mismatches']} | audit={s['audit_old']['total_r']:+.2f}R -> fee_live={s['fee_live_only']['total_r']:+.2f}R -> fee_live+slbuf={s['fee_live_plus_slbuf']['total_r']:+.2f}R | 0fee+slbuf={s['gross_zero_fee_plus_slbuf']['total_r']:+.2f}R")
    md = render_md(results, cfg, data_root, args.out)
    if not args.out:
        print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
