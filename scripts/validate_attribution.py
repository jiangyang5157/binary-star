#!/usr/bin/env python3
"""P0-2 归因分析（只读、0 LLM、不写数据根/config/audit）。

回答：亏损主要是「读错方向/入场错」还是「止损太紧被扫/保护性止损被扫」？
另外：3 折 walk-forward / 70-30 / regime / 方向；以及 live 单仓位 vs 回测全订单的重叠验证（近似）。

用法:
    BINARY_STAR_DATA_ROOT=backtest python3 scripts/validate_attribution.py \\
        --symbols BTCUSDT,XAUTUSDT --out docs/notes/validation-p0-2-attribution.md
"""
from __future__ import annotations

import argparse
import bisect
import datetime as _dt
import math
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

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

from validate_costs import FEE_AUDIT, FEE_LIVE, _run_scenario  # noqa: E402

HORIZONS = (4, 8, 16, 32)   # micro bars (15m): 1h / 2h / 4h / 8h
POST_SL_H = (32, 96)        # after-SL look-ahead: 8h / 24h
MICRO_MS_DEFAULT = 15 * 60 * 1000


def _order_plan(decision: dict) -> Optional[OrderPlan]:
    o = (decision.get("chosen") or {}).get("order") or {}
    if not o:
        return None
    try:
        return OrderPlan(direction=o["direction"], kind=o["kind"],
                         entry=float(o["entry"]), tp=float(o["tp"]), sl=float(o["sl"]))
    except Exception:
        return None


def _atr(features: dict) -> tuple:
    try:
        return float(features["micro"]["indicators"]["atr"]), float(features["macro"]["indicators"]["atr"])
    except Exception:
        return 0.0, 0.0


def _regime_label(reg: dict) -> str:
    reg = reg or {}
    if reg.get("IS_CHAOS"):
        return "chaos"
    if reg.get("IS_TREND_STRONG"):
        return "trend_strong"
    if reg.get("IS_TREND"):
        return "trend"
    if reg.get("IS_SQUEEZING"):
        return "squeeze"
    if reg.get("IS_EXPANDING"):
        return "expanding"
    return "other"


def _macro_dir(macro: str) -> int:
    m = str(macro or "").upper()
    if m == "TREND_UP":
        return 1
    if m == "TREND_DOWN":
        return -1
    return 0


def _median(xs: List[float]) -> Optional[float]:
    if not xs:
        return None
    ys = sorted(xs)
    n = len(ys)
    return ys[n // 2] if n % 2 else (ys[n // 2 - 1] + ys[n // 2]) / 2


def _pct(n: int, d: int) -> str:
    return f"{(100.0 * n / d):.1f}%" if d else "—"


def _fmt(x, nd=2):
    if x is None:
        return "—"
    if isinstance(x, float):
        return f"{x:+.{nd}f}" if x != 0 else f"{0:.{nd}f}"
    return str(x)


def load_symbol_records(sym: str, cfg: dict, fee_live: float) -> dict:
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
    # read 准确率用全部 decisions（有方向的 read）
    read_all: List[dict] = []
    for d in decs:
        read_art = artifacts.load_artifact("read", sym, int(d["ts"]), d.get("read_key") or "", cfg) or {}
        rd = read_art.get("read") or {}
        ts = int(d["ts"])
        i0 = bisect.bisect_left(bar_ts, ts + micro_ms)
        fwd = bars[i0:]
        ref = float(((d.get("chosen") or {}).get("reference_price")) or 0.0)
        if ref <= 0 and fwd:
            ref = float(fwd[0].get("open") or 0.0)
        rets = {}
        for h in HORIZONS:
            rets[h] = (float(fwd[h - 1]["close"]) / ref - 1.0) if (ref > 0 and len(fwd) >= h) else None
        read_all.append({"ts": ts, "macro": rd.get("macro"), "micro": rd.get("micro"),
                         "conf": rd.get("macro_confidence"), "rets": rets})
    trades: List[dict] = []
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
        if stored.get("exit_reason") not in ("tp", "sl", "no_fill"):
            continue
        fwd_bars = bars[bisect.bisect_left(bar_ts, ts + micro_ms):]
        candles = to_candles(fwd_bars)
        live = _run_scenario(order, candles, fee_live, sl_buffer, fill_window, policy)
        risk = abs(order.entry - order.sl)
        long_side = order.direction == "LONG"
        read_art = artifacts.load_artifact("read", sym, ts, d.get("read_key") or "", cfg) or {}
        rd = read_art.get("read") or {}
        feat_art = artifacts.load_artifact("feature", sym, ts, d.get("feature_key") or "", cfg) or {}
        feats = feat_art.get("features") or {}
        atr_micro, atr_macro = _atr(feats)
        regime = _regime_label(feats.get("regime") or {})
        chosen = d.get("chosen") or {}
        ref = float(chosen.get("reference_price") or order.entry)
        rets = {}
        for h in HORIZONS:
            rets[h] = (float(fwd_bars[h - 1]["close"]) / ref - 1.0) if (ref > 0 and len(fwd_bars) >= h) else None
        direction_ok = {h: (None if rets[h] is None else ((rets[h] > 0) if long_side else (rets[h] < 0)))
                        for h in HORIZONS}
        # read.macro directional accuracy（该 decision 的 read）
        md = _macro_dir(rd.get("macro"))
        read_dir_ok = {}
        for h in HORIZONS:
            if md == 0 or rets[h] is None or rets[h] == 0:
                read_dir_ok[h] = None
            else:
                read_dir_ok[h] = (md > 0 and rets[h] > 0) or (md < 0 and rets[h] < 0)
        reason = stored.get("exit_reason")
        mfe = stored.get("mfe_r")
        mae = stored.get("mae_r")
        entry = stored.get("entry_price")
        exit_price = stored.get("exit_price")
        fill_idx = stored.get("bars_to_fill")
        bars_held = stored.get("bars_held")
        # busy interval（live 单仓位：从 decision ts 到 pending 结束/出场）
        if reason == "no_fill":
            busy_until = ts + fill_window * micro_ms
        elif fill_idx is not None and bars_held is not None:
            exit_open = ts + micro_ms * (1 + int(fill_idx) + int(bars_held) - 1)
            busy_until = exit_open + micro_ms   # 出场那根 bar 结束才回到 IDLE
        else:
            busy_until = ts + micro_ms
        # post-SL path
        post = {}
        if reason == "sl" and fill_idx is not None and bars_held is not None and entry is not None:
            exit_open = ts + micro_ms * (1 + int(fill_idx) + int(bars_held) - 1)
            j0 = bisect.bisect_right(bar_ts, exit_open)
            after = bars[j0:]
            for hh in POST_SL_H:
                seg = after[:hh]
                if not seg:
                    post[hh] = None
                    continue
                if long_side:
                    mfe_after = (max(float(b["high"]) for b in seg) - float(exit_price)) / risk if risk > 0 else None
                    hit_tp = any(float(b["high"]) >= order.tp for b in seg)
                else:
                    mfe_after = (float(exit_price) - min(float(b["low"]) for b in seg)) / risk if risk > 0 else None
                    hit_tp = any(float(b["low"]) <= order.tp for b in seg)
                post[hh] = {"tp_hit": bool(hit_tp), "mfe_r": round(mfe_after, 3) if mfe_after is not None else None,
                            "bars": len(seg)}
        # SL 分类（基于 audit 的 exit_price vs 初始 sl / entry）
        tol = max(1e-9, 0.02 * risk)
        sl_kind = None
        sl_bucket = None
        if reason == "sl":
            if long_side:
                if exit_price < order.sl - tol:
                    sl_kind = "gap"
                elif exit_price > order.sl + tol:
                    sl_kind = "moved"
                else:
                    sl_kind = "initial"
            else:
                if exit_price > order.sl + tol:
                    sl_kind = "gap"
                elif exit_price < order.sl - tol:
                    sl_kind = "moved"
                else:
                    sl_kind = "initial"
            if sl_kind == "moved":
                locked_profit = (exit_price > entry) if long_side else (exit_price < entry)
                sl_bucket = "moved_profit_locked" if locked_profit else "moved_loss_reduced"
            else:
                m = float(mfe) if mfe is not None else 0.0
                if m < 0.25:
                    sl_bucket = "initial_dir_wrong"        # 几乎没给有利机会
                elif m < 0.75:
                    sl_bucket = "initial_small_profit"     # 小幅浮盈后回落
                else:
                    sl_bucket = "initial_gave_back"        # 曾明显浮盈后回落
                if sl_kind == "gap":
                    sl_bucket = "gap_" + (sl_bucket or "")
        # strategy-specific ATR：vp_trend 用 micro ATR；vp_range 用 macro ATR
        strat = str(chosen.get("strategy_id") or "")
        atr_use = atr_micro if strat == "vp_trend" else atr_macro
        risk_atr = (risk / atr_use) if (risk > 0 and atr_use and atr_use > 0) else None
        trades.append({
            "ts": ts, "strategy": strat, "direction": order.direction,
            "order": order, "risk": risk, "risk_pct": (risk / order.entry * 100.0) if order.entry else None,
            "risk_atr": risk_atr, "read_macro": rd.get("macro"), "read_micro": rd.get("micro"),
            "regime": regime, "reason": reason, "pnl_audit": stored.get("pnl_r"),
            "pnl_live": live.get("pnl_r"), "mfe_r": mfe, "mae_r": mae,
            "bars_held": bars_held, "fill_idx": fill_idx, "entry": entry, "exit_price": exit_price,
            "tp": order.tp, "sl": order.sl, "ref": ref, "rets": rets,
            "direction_ok": direction_ok, "read_dir_ok": read_dir_ok,
            "sl_kind": sl_kind, "sl_bucket": sl_bucket, "post": post,
            "busy_until": busy_until, "live_exit_reason": live.get("exit_reason"),
            "live_sl_buf": live.get("buf_applied"),
        })
    trades.sort(key=lambda t: t["ts"])
    return {"symbol": sym, "micro_ms": micro_ms, "fill_window": fill_window, "sl_buffer": sl_buffer,
            "trades": trades, "read_all": read_all, "decisions": len(decs),
            "policy": policy, "bars": bars, "bar_ts": bar_ts}


def _r_sum(rows: List[dict], key: str) -> float:
    return sum(float(r[key]) for r in rows if r.get(key) is not None and r.get("reason") in ("tp", "sl"))


def _closed(rows: List[dict]) -> List[dict]:
    return [r for r in rows if r.get("reason") in ("tp", "sl")]


def _brief(rows: List[dict]) -> dict:
    cl = _closed(rows)
    wins = sum(1 for r in cl if (r.get("pnl_audit") or 0) > 0)
    wins_l = sum(1 for r in cl if (r.get("pnl_live") or 0) > 0)
    return {"orders": len(rows), "closed": len(cl),
            "fills": sum(1 for r in rows if r.get("reason") in ("tp", "sl")),
            "no_fill": sum(1 for r in rows if r.get("reason") == "no_fill"),
            "tp": sum(1 for r in cl if r["reason"] == "tp"),
            "sl": sum(1 for r in cl if r["reason"] == "sl"),
            "win_rate_audit": (wins / len(cl)) if cl else None,
            "win_rate_live": (wins_l / len(cl)) if cl else None,
            "audit_r": round(_r_sum(cl, "pnl_audit"), 3) if cl else 0.0,
            "live_r": round(_r_sum(cl, "pnl_live"), 3) if cl else 0.0,
            "avg_audit": round(_r_sum(cl, "pnl_audit") / len(cl), 3) if cl else None,
            "avg_live": round(_r_sum(cl, "pnl_live") / len(cl), 3) if cl else None}


def _read_accuracy(ts_list: List[dict], h: int) -> dict:
    ok = total = 0
    for r in ts_list:
        if r["macro"] == "TREND_UP" and r["rets"][h] is not None:
            total += 1; ok += 1 if r["rets"][h] > 0 else 0
        elif r["macro"] == "TREND_DOWN" and r["rets"][h] is not None:
            total += 1; ok += 1 if r["rets"][h] < 0 else 0
    return {"ok": ok, "total": total, "rate": (ok / total) if total else None}


def analyze_symbol(sym: str, cfg: dict, fee_live: float) -> dict:
    L = load_symbol_records(sym, cfg, fee_live)
    tr = L["trades"]
    cl = _closed(tr)
    # 70/30 & 3 folds：按 **decisions** 的时间序（与进化 selection 同口径：70% 决策位）
    dec_ts = sorted({int(d["ts"]) for d in latest_decisions(artifacts.list_artifacts("decision", L["symbol"], cfg))})
    n_dec = len(dec_ts)
    split_ts = dec_ts[max(0, int(n_dec * 0.7) - 1)] if dec_ts else 0
    train = [t for t in tr if t["ts"] <= split_ts]
    test = [t for t in tr if t["ts"] > split_ts]
    t0, t1 = (dec_ts[0], dec_ts[-1]) if dec_ts else (0, 0)
    span = max(1, t1 - t0 + 1)
    folds = []
    for i in range(3):
        lo = t0 + i * span // 3
        hi = t0 + (i + 1) * span // 3 if i < 2 else t1 + 1
        folds.append([t for t in tr if lo <= t["ts"] < hi])
    # 读取准确率（全部 decisions）
    read_acc = {h: _read_accuracy(L["read_all"], h) for h in HORIZONS}
    # 交易方向准确率 / read 方向准确率（orders 内）
    dir_acc = {}
    for h in HORIZONS:
        vals = [t["direction_ok"][h] for t in tr if t["direction_ok"][h] is not None]
        dir_acc[h] = {"ok": sum(1 for v in vals if v), "total": len(vals),
                      "rate": (sum(1 for v in vals if v) / len(vals)) if vals else None}
    order_read_ok = {}
    for h in HORIZONS:
        vals = [t["read_dir_ok"][h] for t in tr if t["read_dir_ok"][h] is not None]
        order_read_ok[h] = {"ok": sum(1 for v in vals if v), "total": len(vals),
                            "rate": (sum(1 for v in vals if v) / len(vals)) if vals else None}
    # SL 归因
    buckets = ["initial_dir_wrong", "initial_small_profit", "initial_gave_back",
               "moved_loss_reduced", "moved_profit_locked", "gap_initial_dir_wrong",
               "gap_initial_small_profit", "gap_initial_gave_back"]
    sl_rows = [t for t in cl if t["reason"] == "sl"]
    bucket_stats = {}
    for b in buckets:
        rows = [t for t in sl_rows if (t["sl_bucket"] or "").startswith(b)]
        if not rows:
            continue
        bucket_stats[b] = {"n": len(rows),
                           "audit_r": round(_r_sum(rows, "pnl_audit"), 3),
                           "live_r": round(_r_sum(rows, "pnl_live"), 3),
                           "avg_audit": round(_r_sum(rows, "pnl_audit") / len(rows), 3),
                           "mfe_ge_05": sum(1 for t in rows if (t["mfe_r"] or 0) >= 0.5),
                           "tp_hit_8h": sum(1 for t in rows if (t.get("post") or {}).get(32, {}) and t["post"][32]["tp_hit"]) if any((t.get("post") or {}).get(32) for t in rows) else 0,
                           "tp_hit_24h": sum(1 for t in rows if (t.get("post") or {}).get(96, {}) and t["post"][96]["tp_hit"]) if any((t.get("post") or {}).get(96) for t in rows) else 0,
                           "tp_hit_8h_n": sum(1 for t in rows if (t.get("post") or {}).get(32) is not None),
                           "tp_hit_24h_n": sum(1 for t in rows if (t.get("post") or {}).get(96) is not None)}
    # 初始 SL（非 gap）的 MFE 分布 & “被扫”证据
    init_sl = [t for t in sl_rows if t["sl_kind"] == "initial"]
    moved_sl = [t for t in sl_rows if t["sl_kind"] == "moved"]
    gap_sl = [t for t in sl_rows if t["sl_kind"] == "gap"]
    def _post_hit(rows, hh):
        av = [t for t in rows if (t.get("post") or {}).get(hh) is not None]
        hit = sum(1 for t in av if t["post"][hh]["tp_hit"])
        mfe1 = sum(1 for t in av if (t["post"][hh]["mfe_r"] or 0) >= 1.0)
        return {"n": len(av), "tp_hit": hit, "mfe_ge_1": mfe1}
    # 重叠 / live 单仓位近似：跳过「在上一笔 busy 区间内」的新订单
    accepted: List[dict] = []
    skipped: List[dict] = []
    busy_until = 0
    for t in tr:
        if t["ts"] < busy_until:
            skipped.append(t)
        else:
            accepted.append(t)
            busy_until = max(busy_until, t["busy_until"])
    # regime/read.macro/strategy/direction 分组
    def _group(keyfn):
        groups: Dict[str, List[dict]] = {}
        for t in tr:
            groups.setdefault(keyfn(t), []).append(t)
        return {k: _brief(v) for k, v in sorted(groups.items())}
    by_macro = _group(lambda t: str(t["read_macro"] or "?"))
    by_regime = _group(lambda t: t["regime"])
    by_strategy = _group(lambda t: t["strategy"])
    by_dir = _group(lambda t: t["direction"])
    # risk/ATR & MFE stats
    ra = [t["risk_atr"] for t in cl if t["risk_atr"] is not None]
    mfes = [(t["mfe_r"] or 0.0) for t in sl_rows]
    return {
        "symbol": L["symbol"], "n_decisions": L["decisions"], "n_orders": len(tr),
        "sl_buffer": L["sl_buffer"], "fill_window": L["fill_window"],
        "all": _brief(tr), "train": _brief(train), "test": _brief(test),
        "folds": [_brief(f) for f in folds],
        "read_acc": read_acc, "dir_acc": dir_acc, "order_read_ok": order_read_ok,
        "by_macro": by_macro, "by_regime": by_regime, "by_strategy": by_strategy, "by_dir": by_dir,
        "sl_summary": {
            "n_sl": len(sl_rows), "n_init": len(init_sl), "n_moved": len(moved_sl), "n_gap": len(gap_sl),
            "init_mfe_lt_025": sum(1 for t in init_sl if (t["mfe_r"] or 0) < 0.25),
            "init_mfe_05_075": sum(1 for t in init_sl if 0.25 <= (t["mfe_r"] or 0) < 0.75),
            "init_mfe_ge_075": sum(1 for t in init_sl if (t["mfe_r"] or 0) >= 0.75),
            "init_mfe_ge_05": sum(1 for t in init_sl if (t["mfe_r"] or 0) >= 0.5),
            "init_mfe_ge_10": sum(1 for t in init_sl if (t["mfe_r"] or 0) >= 1.0),
            "mfe_median": _median(mfes), "mfe_mean": round(sum(mfes) / len(mfes), 3) if mfes else None,
            "init_post": {str(h): _post_hit(init_sl, h) for h in POST_SL_H},
            "moved_post": {str(h): _post_hit(moved_sl, h) for h in POST_SL_H},
            "all_post": {str(h): _post_hit(sl_rows, h) for h in POST_SL_H},
        },
        "buckets": bucket_stats,
        "risk_atr": {"n": len(ra), "median": _median(ra),
                     "ge_1": sum(1 for x in ra if x >= 1.0), "lt_05": sum(1 for x in ra if x < 0.5),
                     "lt_1": sum(1 for x in ra if x < 1.0)},
        "overlap": {"all": _brief(tr), "accepted": _brief(accepted), "skipped": _brief(skipped),
                    "n_skipped": len(skipped),
                    "skipped_audit_r": round(_r_sum(skipped, "pnl_audit"), 3),
                    "skipped_live_r": round(_r_sum(skipped, "pnl_live"), 3)},
    }


def render_md(results: Dict[str, dict], data_root: str, out_path: Optional[str]) -> str:
    now = _dt.datetime.now(_dt.timezone.utc)
    L: List[str] = []
    L.append("# P0-2 归因分析：读错方向 vs 止损太紧被扫 + 多折/regime/方向 + live 单仓位重叠（只读报告）")
    L.append("")
    L.append(f"> 生成：{now.isoformat(timespec='seconds')} · data_root=`{data_root}` · 脚本：`scripts/validate_attribution.py`（只读、0 LLM；未写数据/config/audit）。")
    L.append("> 口径：`audit`=旧审计（fee 0.0004/边，未计 SL buffer）；`live`=主口径（taker 0.001/边 + SL buffer 重放；同 P0-1）。")
    L.append("> 说明：forward 用与 audit 相同的 micro bars；MFE/MAE 来自 audit outcome（成交后到出场前）；`would-hit-TP after SL` 看 SL 出场后 8h/24h（32/96 根 15m）是否触及原 TP；`risk/ATR`：vp_trend 用 micro ATR、vp_range 用 macro ATR。")
    L.append("")
    for sym, r in results.items():
        a = r["all"]
        L.append(f"## {sym}（decisions={r['n_decisions']} · orders={r['n_orders']} · SL buffer={r['sl_buffer']}）")
        L.append("")
        L.append(f"- 总体：closed **{a['closed']}**（TP {a['tp']} / SL {a['sl']}）· no_fill {a['no_fill']} · 胜率 audit {_pct(round((a['win_rate_audit'] or 0)*a['closed']), a['closed'])} / live {_pct(round((a['win_rate_live'] or 0)*a['closed']), a['closed'])} · audit **{_fmt(a['audit_r'])}R** / live **{_fmt(a['live_r'])}R** · avg {_fmt(a['avg_audit'],3)} / {_fmt(a['avg_live'],3)}")
        L.append("")
        L.append("### 1) 多折 / 70-30（按 decisions 时间序；audit → live）")
        L.append("")
        L.append("| 段 | closed | TP/SL | 胜率(audit) | audit R | live R | avg audit / live |")
        L.append("|---|---:|---:|---:|---:|---:|---|")
        for label, x in [("70% train", r["train"]), ("30% test", r["test"])] + [(f"F{i+1}", r["folds"][i]) for i in range(3)]:
            L.append(f"| {label} | {x['closed']} | {x['tp']}/{x['sl']} | {(x['win_rate_audit'] or 0)*100:.1f}% | {_fmt(x['audit_r'])} | {_fmt(x['live_r'])} | {_fmt(x['avg_audit'],3)} / {_fmt(x['avg_live'],3)} |")
        L.append("")
        L.append("### 2) 亏损归因：SL 分类（audit 口径；括号为 live 口径 R）")
        L.append("")
        L.append("| SL 类型 | n | audit R | live R | avg audit | 平均/中位 MFE? | 说明 |")
        L.append("|---|---:|---:|---:|---:|---|---|")
        desc = {
            "initial_dir_wrong": "初始 SL 被扫，MFE<0.25R → 几乎没给有利机会（方向/入场/时机错为主）",
            "initial_small_profit": "初始 SL 被扫，0.25≤MFE<0.75R → 小幅浮盈后回落",
            "initial_gave_back": "初始 SL 被扫，MFE≥0.75R → 曾明显浮盈后回落（目标/止损/追踪偏紧）",
            "moved_loss_reduced": "SL 已移动（breakeven/trailing）后亏着出 → 保护性止损被扫",
            "moved_profit_locked": "SL 已移动后仍盈利出 → trailing 锁利（算赢）",
            "gap_initial_dir_wrong": "gap 越过初始 SL（MFE<0.25R）",
            "gap_initial_small_profit": "gap 越过初始 SL（0.25≤MFE<0.75R）",
            "gap_initial_gave_back": "gap 越过初始 SL（MFE≥0.75R）",
        }
        for b in ["initial_dir_wrong", "initial_small_profit", "initial_gave_back", "moved_loss_reduced", "moved_profit_locked",
                  "gap_initial_dir_wrong", "gap_initial_small_profit", "gap_initial_gave_back"]:
            x = r["buckets"].get(b)
            if not x:
                continue
            L.append(f"| {b} | {x['n']} | {_fmt(x['audit_r'])} | {_fmt(x['live_r'])} | {_fmt(x['avg_audit'],3)} | — | {desc[b]} |")
        s = r["sl_summary"]
        L.append("")
        L.append(f"- SL 总数 {s['n_sl']}：**初始 SL {s['n_init']}**（MFE<0.25R: {s['init_mfe_lt_025']}；0.25–0.75R: {s['init_mfe_05_075']}；≥0.75R: {s['init_mfe_ge_075']}；≥0.5R: {s['init_mfe_ge_05']}；≥1R: {s['init_mfe_ge_10']}）· moved {s['n_moved']} · gap {s['n_gap']}；MFE 中位/均值 = {_fmt(s['mfe_median'],2)} / {_fmt(s['mfe_mean'],2)} R")
        for h in (32, 96):
            ip = s["init_post"][str(h)]; mp = s["moved_post"][str(h)]; ap_ = s["all_post"][str(h)]
            L.append(f"- SL 后 {h*15//60}h 内触及**原 TP**：初始 SL {ip['tp_hit']}/{ip['n']}（{_pct(ip['tp_hit'], ip['n'])}）· moved {mp['tp_hit']}/{mp['n']}（{_pct(mp['tp_hit'], mp['n'])}）· 全部 {ap_['tp_hit']}/{ap_['n']}（{_pct(ap_['tp_hit'], ap_['n'])}）；SL 后同窗口 MFE≥1R：初始 {ip['mfe_ge_1']}/{ip['n']}、moved {mp['mfe_ge_1']}/{mp['n']}")
        L.append(f"- risk/ATR（vp_trend=micro / vp_range=macro）：n={r['risk_atr']['n']}，中位 = {_fmt(r['risk_atr']['median'],2)} ATR；<1 ATR {r['risk_atr']['lt_1']}（{_pct(r['risk_atr']['lt_1'], r['risk_atr']['n'])}）、<0.5 ATR {r['risk_atr']['lt_05']}、≥1 ATR {r['risk_atr']['ge_1']}")
        L.append("")
        L.append("### 3) 方向 / read 准确率（forward 从决策参考价起算；1h/2h/4h/8h = 4/8/16/32 根 15m）")
        L.append("")
        L.append("| 指标 | 1h | 2h | 4h | 8h |")
        L.append("|---|---:|---:|---:|---:|")
        for label, dct in (("chosen 方向正确率（orders）", r["dir_acc"]),
                           ("read.macro 方向正确率（全部 decisions）", r["read_acc"]),
                           ("read.macro 方向正确率（orders）", r["order_read_ok"])):
            cells = []
            for h in HORIZONS:
                x = dct[h]
                cells.append(f"{x['ok']}/{x['total']}（{_pct(x['ok'], x['total'])}）" if x["total"] else "—")
            L.append(f"| {label} | " + " | ".join(cells) + " |")
        L.append("")
        L.append("### 4) 按 read.macro / feature regime / 策略 / 方向（audit → live）")
        L.append("")
        L.append("| 分组 | orders | closed | TP/SL | 胜率(audit) | audit R | live R |")
        L.append("|---|---:|---:|---:|---:|---:|---:|")
        for name, grp in (("read.macro", r["by_macro"]), ("regime", r["by_regime"]), ("strategy", r["by_strategy"]), ("direction", r["by_dir"])):
            for k, x in grp.items():
                L.append(f"| {name}={k} | {x['orders']} | {x['closed']} | {x['tp']}/{x['sl']} | {(x['win_rate_audit'] or 0)*100:.1f}% | {_fmt(x['audit_r'])} | {_fmt(x['live_r'])} |")
        L.append("")
        o = r["overlap"]
        L.append("### 5) 执行口径：live 单仓位 vs 回测全订单（近似）")
        L.append("")
        L.append("- live `loop.py` 是单仓位状态机（IDLE→PENDING→OPEN→IDLE）：有 pending/open 时**不再处理新决策**；而回测/audit 对每个 ts 的订单独立审计 → 同时段重叠订单在 live 会被忽略。")
        L.append(f"- 若按「上一笔 pending/open 期间忽略新决策」近似：**accepted {o['accepted']['orders']} / 共 {o['all']['orders']}**（跳过 {o['n_skipped']} 单，跳过单 audit R {_fmt(o['skipped_audit_r'])} / live R {_fmt(o['skipped_live_r'])}）")
        for label, x in (("全订单（回测口径）", o["all"]), ("单仓位近似（live 口径）", o["accepted"])):
            L.append(f"  - {label}：closed {x['closed']}（TP {x['tp']} / SL {x['sl']}）· 胜率 {_pct(round((x['win_rate_audit'] or 0)*x['closed']), x['closed'])} · audit **{_fmt(x['audit_r'])}R** / live **{_fmt(x['live_r'])}R** · avg {_fmt(x['avg_audit'],3)} / {_fmt(x['avg_live'],3)}")
        L.append("  - 近似限制：跳过后 accepted 的成交/结局仍用原独立审计结果（未重新按 live 时序重算）；pending 超时按 2h；live 每 tick 价格/滑点差异未计。")
        L.append("")
        # 结论
        n = s["n_sl"] or 0
        L.append("### 6) 该 symbol 的归因结论（自动阈值口径）")
        L.append(f"- 初始 SL 中 **MFE<0.25R 占 {_pct(s['init_mfe_lt_025'], s['n_init'])}（{s['init_mfe_lt_025']}/{s['n_init']}）**、MFE≥0.5R 占 {_pct(s['init_mfe_ge_05'], s['n_init'])}、≥0.75R 占 {_pct(s['init_mfe_ge_075'], s['n_init'])}；moved 止损 {s['n_moved']} 单（占 SL {_pct(s['n_moved'], n)}）。")
        allpost24 = s["all_post"]["96"]
        L.append(f"- 全部 SL 中，SL 后 24h 内触及原 TP 的占 {_pct(allpost24['tp_hit'], allpost24['n'])}（{allpost24['tp_hit']}/{allpost24['n']}）；SL 后 24h MFE≥1R 占 {_pct(allpost24['mfe_ge_1'], allpost24['n'])}。")
        L.append("")
    L.append("## 结论与对进化方案的含义（人工解读；脚本只读）")
    L.append("- 读 `§2/§6`：若初始 SL 中 MFE<0.25R 占主导 → 主要是方向/入场/时机错（读错方向或追单）→ 应改策略/read/过滤器；若 MFE≥0.5R 或 SL 后回 TP 占比高 → 主要是止损/追踪/目标设置太紧（被扫）→ 应调 exit/结构缓冲/目标；若 moved 止损占比高 → breakeven/trailing 触发过早。")
    L.append("- 读 `§1/§4`：3 折/70-30 与 regime 分组看稳定性；若正收益只集中在某一折/某 regime → 过拟合/样本不足。")
    L.append("- 读 `§5`：若重叠订单很多且单仓位近似结果明显不同 → 回测/进化当前高估了可交易机会；进化评估/回测需要模拟 live 的单仓位状态机（或至少过滤重叠订单），这是比继续调参更优先的口径问题。")
    L.append("- 本报告未改任何数据/config/audit；下一步 P0-3（特征/规则基线）与 P0-4 口径定稿/进化方案调整需用户确认。")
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
    ap = argparse.ArgumentParser(description="P0-2 loss attribution & walk-forward (read-only, 0 LLM)")
    ap.add_argument("--symbols", default="BTCUSDT,XAUTUSDT")
    ap.add_argument("--fee", type=float, default=FEE_LIVE)
    ap.add_argument("--out", default=None)
    args = ap.parse_args(argv)
    cfg = load_system_config()
    data_root = os.environ.get("BINARY_STAR_DATA_ROOT") or data_root_rel()
    results: Dict[str, dict] = {}
    for sym in [s.strip().upper() for s in args.symbols.split(",") if s.strip()]:
        r = analyze_symbol(sym, cfg, args.fee)
        results[sym] = r
        s = r["sl_summary"]; a = r["all"]; o = r["overlap"]
        print(f"== {sym}: orders={r['n_orders']} closed={a['closed']} | audit={a['audit_r']:+.2f}R live={a['live_r']:+.2f}R | SL={s['n_sl']} init={s['n_init']} moved={s['n_moved']} gap={s['n_gap']} | init MFE<0.25R={s['init_mfe_lt_025']} >=0.5R={s['init_mfe_ge_05']} >=0.75R={s['init_mfe_ge_075']} | SL后24h回TP={s['all_post']['96']['tp_hit']}/{s['all_post']['96']['n']} | single-pos accepted={o['accepted']['orders']}/{o['all']['orders']} liveR={o['accepted']['live_r']:+.2f} vs all liveR={o['all']['live_r']:+.2f}")
    md = render_md(results, data_root, args.out)
    if not args.out:
        print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
