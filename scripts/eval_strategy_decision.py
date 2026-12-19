#!/usr/bin/env python3
"""一次性离线 baseline eval：Step2 Observation → Step4 strategy_decision（0 LLM）→ 固定 SL/TP 模拟。

- 只读已有 observation / strategy_decision artifacts + Step1 raw micro bars；不调 LLM、不接 workflow/CI。
- v0 模拟：limit entry（pending_timeout_min）、固定 SL/TP、fee（2×taker_fee_rate）、sl_slippage_buffer；
  同 bar 同时触及按保守 SL first；一次最多 1 个 pending/open；未成交超时取消；期末未平仓单独计不入 closed。
- 输出：按 branch 的订单/成交/closed/胜率/avg R/net R/gross R/fee drag/max DD/hold 原因；小样本/无 edge 结论。
"""
from __future__ import annotations

import argparse
import os
import sys
from collections import Counter
from pathlib import Path
from typing import Dict, List

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.pipeline.data import load_system_config  # noqa: E402
from src.pipeline.strategy_decision.config import cost_model, load_decision_config  # noqa: E402
from src.store import artifacts  # noqa: E402
from src.store.history import load_klines  # noqa: E402
from src.store.paths import data_root_for  # noqa: E402


def _index(bars: List[dict]) -> Dict[int, int]:
    return {int(b["open_time"]): i for i, b in enumerate(bars)}


def _simulate_symbol(symbol: str, decisions: List[dict], cfg: dict, dec_cfg: dict, exit_overlay: dict | None = None) -> dict:
    micro_iv = str((cfg["data"]["timeframes"]["micro"] or {}).get("interval", "15m"))
    bars = load_klines(symbol, micro_iv, cfg)
    idx = _index(bars)
    cost = cost_model(symbol)
    fee_rate = float(cost["taker_fee_rate"]); slip = float(cost["sl_slippage_buffer"])
    trades: List[dict] = []
    hold_reasons: Counter = Counter()
    branch_counts: Counter = Counter()
    pending_timeout = 0; open_end = 0; skipped_busy = 0
    enter_signals = 0
    branch_enter: Counter = Counter()
    branch_timeout: Counter = Counter(); branch_busy: Counter = Counter(); branch_open_end: Counter = Counter()
    busy_until_idx = -1
    for d in decisions:
        branch = str(d.get("branch") or "none")
        branch_counts[branch] += 1
        action = (d.get("decision") or {}).get("action")
        if action != "enter":
            for c in (d.get("decision") or {}).get("reason_codes") or ["hold"]:
                hold_reasons[str(c)] += 1
            continue
        enter_signals += 1
        branch_enter[branch] += 1
        ts = int(d["ts"])
        start = idx.get(ts)
        if start is None:
            continue
        if start <= busy_until_idx:
            skipped_busy += 1; branch_busy[branch] += 1
            continue
        oi = d["decision"]["order_intent"]
        side = d["decision"]["side"]; entry_ref = float(oi["entry"]); sl = float(oi["stop_loss"]); tp = float(oi["take_profit"])
        order_type = str(oi.get("order_type") or "limit").lower()
        fill_i = None
        if order_type == "market":
            # market: next micro bar open (no lookahead; decision at ts close)
            if start + 1 < len(bars):
                fill_i = start + 1
                entry = float(bars[fill_i]["open"])
            else:
                pending_timeout += 1; branch_timeout[branch] += 1
                busy_until_idx = len(bars) - 1
                continue
        else:
            # limit: fill at explicit limit_price when provided; legacy vp uses entry as limit
            entry = float(oi.get("limit_price") or entry_ref)
            pto = int(oi.get("pending_timeout_min") or 120)
            deadline = ts + pto * 60_000
            for j in range(start + 1, len(bars)):
                b = bars[j]
                if int(b["open_time"]) > deadline:
                    break
                if side == "long" and float(b["low"]) <= entry:
                    fill_i = j; break
                if side == "short" and float(b["high"]) >= entry:
                    fill_i = j; break
            if fill_i is None:
                pending_timeout += 1; branch_timeout[branch] += 1
                busy_until_idx = max(busy_until_idx, max([j for j in range(start + 1, len(bars)) if int(bars[j]["open_time"]) <= deadline] or [start]))
                continue
        risk_unit = abs(entry - sl) + slip
        overlay = exit_overlay or {}
        omode = str(overlay.get("mode") or "none")
        if omode not in ("none", "be", "atr_trail"):
            raise ValueError(f"unsupported exit_overlay mode: {omode}")
        activation_r = float(overlay.get("activation_r") or 0.0)
        trail_atr = float(overlay.get("trail_atr") or 0.0)
        floor_r = float(overlay.get("floor_r") or 0.0)
        keep_tp = bool(overlay.get("keep_tp", True))
        use_tp = (tp is not None) and (omode == "none" or keep_tp)
        _ep = dec_cfg.get("ema_adx_band") or dec_cfg.get("ema_trend") or {}
        _atr_stop = float(_ep.get("atr_stop") or 0.0)
        # 初始 ATR：用 signal close 参考价的 SL 还原（ATR 是 signal bar 已知；实际 entry 为下一根 open）
        atr_entry = (abs(entry_ref - sl) / _atr_stop) if _atr_stop > 0 else abs(entry_ref - sl)
        if omode == "atr_trail" and trail_atr <= 0:
            raise ValueError("atr_trail 需要 trail_atr>0")
        stop = sl; stop_moved = False; extreme = entry; trail_active = False
        exit_price = None; exit_reason = None; closed_i = None; exit_stop = None
        # 所有 trailing 更新只用“已经收盘的 bar”，下一根 bar 才生效（无 intrabar/未来）
        for j in range(fill_i, len(bars)):
            b = bars[j]
            if side == "long":
                # gap-through: 若 next bar open 已跳过 stop，按 open（再减 slip）成交，而不是 stop 价
                gap_stop = float(b["open"]) <= stop
                hit_sl = gap_stop or float(b["low"]) <= stop
                hit_tp = use_tp and float(b["high"]) >= tp
                if hit_sl:
                    exit_price = (float(b["open"]) - slip) if gap_stop else (stop - slip)
                    exit_reason = "trail" if stop_moved else "sl"; exit_stop = stop; closed_i = j; break
                if hit_tp:
                    exit_price = tp; exit_reason = "tp"; exit_stop = stop; closed_i = j; break
                if omode != "none":
                    extreme = max(extreme, float(b["high"]))
            else:
                gap_stop = float(b["open"]) >= stop
                hit_sl = gap_stop or float(b["high"]) >= stop
                hit_tp = use_tp and float(b["low"]) <= tp
                if hit_sl:
                    exit_price = (float(b["open"]) + slip) if gap_stop else (stop + slip)
                    exit_reason = "trail" if stop_moved else "sl"; exit_stop = stop; closed_i = j; break
                if hit_tp:
                    exit_price = tp; exit_reason = "tp"; exit_stop = stop; closed_i = j; break
                if omode != "none":
                    extreme = min(extreme, float(b["low"]))
            if omode != "none":
                favorable = (extreme - entry) if side == "long" else (entry - extreme)
                if not trail_active and favorable >= activation_r * risk_unit:
                    trail_active = True
                if trail_active:
                    if omode == "be":
                        cand = entry
                    else:
                        cand = (extreme - trail_atr * atr_entry) if side == "long" else (extreme + trail_atr * atr_entry)
                    if floor_r > 0:
                        floor_px = entry + floor_r * risk_unit if side == "long" else entry - floor_r * risk_unit
                        cand = max(cand, floor_px) if side == "long" else min(cand, floor_px)
                    new_stop = max(stop, cand) if side == "long" else min(stop, cand)
                    if (side == "long" and new_stop > stop + 1e-12) or (side == "short" and new_stop < stop - 1e-12):
                        stop = new_stop; stop_moved = True
        if exit_price is None:
            open_end += 1; branch_open_end[branch] += 1
            busy_until_idx = len(bars) - 1
            continue
        busy_until_idx = closed_i
        fee = 2.0 * fee_rate * entry
        gross = (exit_price - entry) if side == "long" else (entry - exit_price)
        net = gross - fee
        r = net / risk_unit
        trades.append({"ts": ts, "branch": branch, "side": side, "order_type": order_type,
                       "entry": entry, "exit": exit_price, "sl": sl, "tp": tp,
                       "exit_stop": float(exit_stop if exit_stop is not None else stop),
                       "trail_active": bool(trail_active), "exit_overlay": omode,
                       "fill_ts": int(bars[fill_i]["open_time"]), "exit_ts": int(bars[closed_i]["open_time"]),
                       "exit_reason": exit_reason, "gross": gross, "fee": fee, "net": net,
                       "r": r, "risk_unit": risk_unit, "bars_held": closed_i - fill_i + 1,
                       "fill_wait_bars": fill_i - start})
    return {"trades": trades, "hold_reasons": hold_reasons, "branch_counts": branch_counts,
            "pending_timeout": pending_timeout, "open_end": open_end, "skipped_busy": skipped_busy,
            "enter_signals": enter_signals, "branch_enter": branch_enter,
            "branch_timeout": branch_timeout, "branch_busy": branch_busy, "branch_open_end": branch_open_end}


def _stats(trades: List[dict]) -> dict:
    n = len(trades)
    if not n:
        return {"n": 0}
    rs = [t["r"] for t in trades]
    wins = [r for r in rs if r > 0]; losses = [r for r in rs if r <= 0]
    cum = 0.0; peak = 0.0; maxdd = 0.0
    for r in rs:
        cum += r; peak = max(peak, cum); maxdd = min(maxdd, cum - peak)
    # payoff / tail diagnostics（win rate 只是诊断；net R / expectancy / payoff 才是主指标）
    streak = 0; max_streak = 0
    for r in rs:
        if r <= 0:
            streak += 1; max_streak = max(max_streak, streak)
        else:
            streak = 0
    pos_sum = sum(wins); neg_sum = sum(losses)  # neg_sum <= 0
    avg_win = (pos_sum / len(wins) if wins else None)
    avg_loss = (neg_sum / len(losses) if losses else None)
    pf = (pos_sum / abs(neg_sum) if neg_sum < 0 else None)
    payoff = (avg_win / abs(avg_loss) if (avg_win is not None and avg_loss not in (None, 0)) else None)
    return {"n": n, "win_rate": len(wins) / n, "avg_r": sum(rs) / n, "net_r": sum(rs),
            "gross_r": sum(t["gross"] / t["risk_unit"] for t in trades), "fee": sum(t["fee"] / t["risk_unit"] for t in trades),
            "fee_r_per_trade": (sum(t["fee"] / t["risk_unit"] for t in trades) / n),
            "avg_win_r": avg_win, "avg_loss_r": avg_loss, "payoff_ratio": payoff, "profit_factor": pf,
            "worst_trade_r": min(rs), "best_trade_r": max(rs), "max_consec_losses": max_streak,
            "tail_loss_1p5": sum(1 for r in rs if r <= -1.5), "big_win_2r": sum(1 for r in rs if r >= 2.0),
            "max_dd_r": maxdd, "tp_n": sum(1 for t in trades if t["exit_reason"] == "tp"),
            "sl_n": sum(1 for t in trades if t["exit_reason"] == "sl"),
            "trail_n": sum(1 for t in trades if t["exit_reason"] == "trail")}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="离线 eval Step4 strategy_decision baseline（0 LLM）")
    ap.add_argument("--root", default=None)
    ap.add_argument("--symbols", default="")
    ap.add_argument("--out", default=None)
    args = ap.parse_args(argv)
    if args.root:
        os.environ["DATA_ROOT"] = str(Path(args.root).resolve())
    cfg = load_system_config(); dec_cfg = load_decision_config(symbol="BTCUSDT")
    root = data_root_for(cfg)
    symbols = [s.strip().upper() for s in args.symbols.split(",") if s.strip()]
    if not symbols:
        symbols = sorted(p.name for p in root.iterdir() if p.is_dir() and (p / "strategy_decision").is_dir())
    all_trades: List[dict] = []; hold_reasons: Counter = Counter(); branch_counts: Counter = Counter(); branch_enter: Counter = Counter()
    summary = {"pending_timeout": 0, "open_end": 0, "skipped_busy": 0, "enter_signals": 0, "decisions": 0}
    per_sym = {}
    for sym in symbols:
        recs = artifacts.list_artifacts("strategy_decision", sym, cfg)
        sim = _simulate_symbol(sym, recs, cfg, dec_cfg)
        per_sym[sym] = len(recs)
        summary["decisions"] += len(recs)
        summary["enter_signals"] += sim["enter_signals"]; summary["pending_timeout"] += sim["pending_timeout"]
        summary["open_end"] += sim["open_end"]; summary["skipped_busy"] += sim["skipped_busy"]
        all_trades += sim["trades"]; hold_reasons.update(sim["hold_reasons"]); branch_counts.update(sim["branch_counts"]); branch_enter.update(sim["branch_enter"])
    L: List[str] = ["# Step4 vp_regime 0-LLM baseline（一次性离线 eval；0 LLM；不接 workflow/CI）", "",
                    f"> 数据根：`{root}`；symbols={symbols}；decisions={summary['decisions']}；"
                    f"read_mode=none（baseline）；micro={cfg['data']['timeframes']['micro']['interval']}；"
                    f"fee={cost_model(symbols[0])['taker_fee_rate'] if symbols else '—'}/边；sl_slippage_buffer={cost_model(symbols[0])['sl_slippage_buffer'] if symbols else '—'}（symbol-specific）。", "",
                    "## 口径", "",
                    "- 入场：策略 OrderIntent 的 limit entry；从决策 bar 之后起，pending_timeout_min 内触价成交；未成交→timeout。",
                    "- 退出：固定 SL/TP（无 trailing/partial）；同 bar 同时触及 SL/TP 按 **SL first（保守）**；SL 成交价加/减 `sl_slippage_buffer`；TP 按 TP 价；fee=2×taker_fee_rate×entry。",
                    "- R = (gross - fee) / (|entry-sl| + sl_slippage_buffer)；单 symbol 一次最多 1 个 pending/open；持仓/挂单期间的新 signal 跳过（`skipped_busy`）。",
                    "- 期末未平仓/未成交超时单独计数，不进 closed 统计；仅旧根 `15m_1h`；小样本/no edge 结论。", "",
                    "## 1. 汇总", "",
                    f"- decisions：{summary['decisions']}；enter signals：{summary['enter_signals']}；pending timeout：{summary['pending_timeout']}；期末未平仓：{summary['open_end']}；busy 跳过：{summary['skipped_busy']}",
                    f"- 已平仓 trades：**{len(all_trades)}**", ""]
    st = _stats(all_trades)
    if st["n"]:
        L += ["| n | win rate | avg R | net R | gross R | fee R | avg win R | avg loss R | max DD | TP/SL |", "|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|",
              f"| {st['n']} | {st['win_rate']:.1%} | {st['avg_r']:.3f} | {st['net_r']:.3f} | {st['gross_r']:.1f} | {st['fee']:.1f} | {st['avg_win_r'] if st['avg_win_r'] is None else round(st['avg_win_r'], 3)} | {st['avg_loss_r'] if st['avg_loss_r'] is None else round(st['avg_loss_r'], 3)} | {st['max_dd_r']:.2f} | {st['tp_n']}/{st['sl_n']} |", ""]
    else:
        L += ["（无 closed trades）", ""]
    L += ["## 2. 按 branch", "", "| branch | decisions | enter signals | closed | win rate | net R | avg R | fee |", "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for b in ("trend", "range", "none"):
        bs = [t for t in all_trades if t["branch"] == b]
        bst = _stats(bs)
        L.append(f"| {b} | {branch_counts.get(b, 0)} | {branch_enter.get(b, 0)} | {bst.get('n', 0)} | " + (f"{bst['win_rate']:.1%} | {bst['net_r']:.3f} | {bst['avg_r']:.3f} | {bst['fee']:.1f} |" if bst.get("n") else "— | — | — | — |"))
    L += ["", "## 3. hold / skip 原因（前 20）", ""]
    for k, v in hold_reasons.most_common(20):
        L.append(f"- {k}: {v}")
    L += ["", "## 4. 限制", "",
          "- 单向/单一 15m_1h 旧根；无 walk-forward/参数搜索；仅作为 Step4 baseline，不构成 edge 结论；",
          "- 模拟为固定 SL/TP + limit + 保守 SL-first；无 trailing/partial/资金费/执行滑点（除 sl buffer）；",
          "- 尚未做 read_mode=required A/B；Step3 价值需之后同策略 A/B；",
          "- 若某 branch 无 trades，可能是规则太严或旧样本没有相应 regime；下一轮按 hold 原因/信号数调整参数（先验假设，不按结果过拟合）。", ""]
    md = "\n".join(L) + "\n"
    if args.out:
        Path(args.out).write_text(md, encoding="utf-8"); print(f"written {args.out}")
    else:
        print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
