#!/usr/bin/env python3
"""P0-3 特征/规则基线（只读、0 LLM、不写数据根/config/audit）。

问题：LLM read 相对「只用 features 的简单规则」是否有增量？features 本身是否有信号？
做法：同一 ts / 同一策略代码与参数 / 同一 exit policy / 同一成本口径，用**规则合成的 read**
（macro：趋势/震荡/挤压来自 regime + EMA；micro：动量对齐或纯 macro）驱动当前策略 →
仲裁 → 模拟；对比现有 LLM-read decisions；并统计规则 read 与 LLM read 的一致率、方向准确率。

用法:
    BINARY_STAR_DATA_ROOT=backtest python3 scripts/validate_rule_baseline.py \\
        --symbols BTCUSDT,XAUTUSDT --out docs/notes/validation-p0-3-rule-baseline.md
"""
from __future__ import annotations

import argparse
import bisect
import datetime as _dt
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
from src.pipeline.arbitrate import arbitrate  # noqa: E402
from src.pipeline.data import RawMarketData, load_system_config  # noqa: E402
from src.pipeline.read import MarketRead  # noqa: E402
from src.pipeline.symbol_config import load_symbol_config  # noqa: E402
from src.stages import common  # noqa: E402
from src.stages.audit import latest_decisions  # noqa: E402
from src.stages.feature import feature_pack_from_artifact  # noqa: E402
from src.store import artifacts, keys  # noqa: E402
from src.store.history import (derived_digest_inputs, load_derived, load_klines,  # noqa: E402
                               to_candles, window_bars)
from src.strategies.base import MarketContext, load_strategies  # noqa: E402
from src.utils.path_utils import data_root_rel  # noqa: E402

from validate_costs import FEE_AUDIT, FEE_LIVE, _run_scenario  # noqa: E402

HORIZONS = (8, 32)   # 2h / 8h
VARIANTS = ("rule_momentum", "rule_macro_only")


def _rule_read(pack, variant: str) -> MarketRead:
    reg = pack.regime or {}
    mi = (pack.macro or {}).get("indicators") or {}
    ml = (pack.macro or {}).get("last") or {}
    ema = mi.get("ema") or {}
    e9, e50 = float(ema.get("9") or 0), float(ema.get("50") or 0)
    if (reg.get("IS_TREND") or reg.get("IS_TREND_STRONG")) and e9 and e50:
        macro = "TREND_UP" if e9 > e50 else "TREND_DOWN"
    elif reg.get("IS_CHAOS"):
        macro = "RANGE"
    elif reg.get("IS_SQUEEZING"):
        macro = "COILING"
    else:
        macro = "RANGE"
    conf = "high" if reg.get("IS_TREND_STRONG") else ("low" if reg.get("IS_CHAOS") else "medium")
    ni = (pack.micro or {}).get("indicators") or {}
    nl = (pack.micro or {}).get("last") or {}
    mema = ni.get("ema") or {}
    me9, me21 = float(mema.get("9") or 0), float(mema.get("21") or 0)
    mclose = float(nl.get("close") or 0)
    rsi = float(ni.get("rsi") or 50.0)
    if macro == "TREND_UP":
        if variant == "rule_macro_only" or (mclose > me9 and me9 >= me21 and rsi >= 50):
            micro = "LONG_LIMIT"
        else:
            micro = "HOLD"
    elif macro == "TREND_DOWN":
        if variant == "rule_macro_only" or (mclose < me9 and me9 <= me21 and rsi <= 50):
            micro = "SHORT_LIMIT"
        else:
            micro = "HOLD"
    else:
        micro = "HOLD"
    return MarketRead(macro=macro, micro=micro, reasoning=f"feature-rule:{variant}", macro_confidence=conf)


def _micro_dir(micro: str) -> str:
    m = str(micro or "").upper()
    if m.startswith("LONG"):
        return "LONG"
    if m.startswith("SHORT"):
        return "SHORT"
    return "HOLD"


def _macro_dir(macro: str) -> int:
    m = str(macro or "").upper()
    return 1 if m == "TREND_UP" else (-1 if m == "TREND_DOWN" else 0)


class CachedWindows:
    """缓存完整 raw 序列，复刻 history.window_at 的切片（同口径；避免反复读文件）。"""

    def __init__(self, sym: str, cfg: dict):
        self.sym = sym
        self.cfg = cfg
        tf = (cfg.get("data") or {}).get("timeframes") or {}
        self.micro_iv = str((tf.get("micro") or {}).get("interval", "15m"))
        self.macro_iv = str((tf.get("macro") or {}).get("interval", "1h"))
        self.micro_ms = common.micro_ms_of(cfg)
        self.macro_ms = common.macro_ms_of(cfg)
        self.w_micro, self.w_macro = window_bars()
        self.micro = load_klines(sym, self.micro_iv, cfg)
        self.macro = load_klines(sym, self.macro_iv, cfg)
        self.micro_ts = [int(b["open_time"]) for b in self.micro]
        self.macro_ts = [int(b["open_time"]) for b in self.macro]
        self.oi_all = load_derived(sym, "open_interest", cfg)
        self.ls_all = load_derived(sym, "long_short_ratio", cfg)
        self.fr_all = load_derived(sym, "funding_rate", cfg)
        self.liq_all = load_derived(sym, "liquidations", cfg)

    @staticmethod
    def _slice_ts(rows: List[dict], ts_list: List[int], end_ms: int, last_n: Optional[int] = None) -> List[dict]:
        i = bisect.bisect_right(ts_list, end_ms)
        rows = rows[:i]
        if last_n is not None:
            rows = rows[-last_n:]
        return rows

    def at(self, ts: int) -> Optional[dict]:
        micro = self._slice_ts(self.micro, self.micro_ts, ts, self.w_micro)
        macro_cut = ts + self.micro_ms - self.macro_ms
        macro = self._slice_ts(self.macro, self.macro_ts, macro_cut, self.w_macro)
        if len(micro) < self.w_micro or len(macro) < self.w_macro:
            return None
        # 与 window_at 同：open_interest [-2:], long_short_ratio [-1:], funding_rate [-1:], liquidations（全部≤ts）
        oi = self._slice_ts(self.oi_all, [int(r["ts"]) for r in self.oi_all], ts, 2)
        ls = self._slice_ts(self.ls_all, [int(r["ts"]) for r in self.ls_all], ts, 1)
        fr = self._slice_ts(self.fr_all, [int(r["ts"]) for r in self.fr_all], ts, 1)
        liq = self._slice_ts(self.liq_all, [int(r["ts"]) for r in self.liq_all], ts, None)
        for kind, rows, full in (("open_interest", oi, self.oi_all), ("long_short_ratio", ls, self.ls_all), ("funding_rate", fr, self.fr_all)):
            if not rows and full:
                return None
        return {"micro": micro, "macro": macro,
                "derived": {"open_interest": oi, "long_short_ratio": ls, "funding_rate": fr, "liquidations": liq},
                "meta": {"micro_bars": self.w_micro, "macro_bars": self.w_macro,
                         "start_ms": int(micro[0]["open_time"]), "end_ms": int(ts)}}

    def fwd_bars(self, ts: int) -> List[dict]:
        i = bisect.bisect_left(self.micro_ts, ts + self.micro_ms)
        return self.micro[i:]


def _exit_busy(ts: int, micro_ms: int, fill_window: int, res: dict) -> int:
    reason = res.get("exit_reason")
    if reason == "no_fill":
        return ts + fill_window * micro_ms
    if reason in ("tp", "sl") and res.get("bars_to_fill") is not None and res.get("bars_held") is not None:
        return ts + micro_ms * (1 + int(res["bars_to_fill"]) + int(res["bars_held"])) - micro_ms + micro_ms
    return ts + micro_ms


def _single_position(orders: List[dict]) -> dict:
    """orders: [{ts, busy_until, audit_r, live_r, ...}] 按 ts 排序。"""
    acc: List[dict] = []
    skipped: List[dict] = []
    busy = 0
    for o in orders:
        if o["ts"] < busy:
            skipped.append(o)
        else:
            acc.append(o)
            busy = max(busy, o["busy_until"])

    def sm(rows):
        cl = [r for r in rows if r["exit_reason"] in ("tp", "sl") and r.get("audit_r") is not None]
        return {"orders": len(rows), "closed": len(cl),
                "audit_r": round(sum(r["audit_r"] for r in cl), 3) if cl else 0.0,
                "live_r": round(sum(r["live_r"] for r in cl if r.get("live_r") is not None), 3) if cl else 0.0,
                "wins": sum(1 for r in cl if r["audit_r"] > 0)}
    return {"all": sm(orders), "accepted": sm(acc), "skipped": sm(skipped), "n_skipped": len(skipped)}


def _by_dir(orders: List[dict]) -> dict:
    out = {}
    for d in ("LONG", "SHORT"):
        rows = [o for o in orders if o.get("direction") == d]
        cl = [o for o in rows if o.get("exit_reason") in ("tp", "sl")]
        out[d] = {"orders": len(rows), "closed": len(cl),
                  "audit_r": round(sum(float(o["audit_r"]) for o in cl if o.get("audit_r") is not None), 3),
                  "live_r": round(sum(o["live_r"] for o in cl if o.get("live_r") is not None), 3)}
    return out


def analyze(sym: str, cfg: dict, fee_live: float) -> dict:
    sym = common.resolve(sym, cfg)
    cw = CachedWindows(sym, cfg)
    micro_ms = cw.micro_ms
    policy = load_exit_policy(symbol=sym)
    fill_window = pending_fill_window(cfg)
    sl_buffer = float(load_symbol_config(sym).get("sl_slippage_buffer", 0.0) or 0.0)
    names = common.default_strategies(sym)
    strategies = load_strategies(names, sym)
    ep_hash = keys.exit_policy_hash(sym)
    decs = latest_decisions(artifacts.list_artifacts("decision", sym, cfg))
    dec_ts = [int(d["ts"]) for d in decs]
    # forward returns helper（从决策 bar 收盘 / reference_price 起算）
    def fwd_rets(ts: int, ref: float) -> Dict[int, Optional[float]]:
        fwd = cw.fwd_bars(ts)
        out = {}
        for h in HORIZONS:
            out[h] = (float(fwd[h - 1]["close"]) / ref - 1.0) if (ref > 0 and len(fwd) >= h) else None
        return out
    # ── 规则基线 ──
    rule_results: Dict[str, dict] = {}
    rule_reads: Dict[int, dict] = {}
    for variant in VARIANTS:
        orders: List[dict] = []
        dir_ok = {h: [0, 0] for h in HORIZONS}       # ok, total
        macro_ok = {h: [0, 0] for h in HORIZONS}
        for d in decs:
            ts = int(d["ts"])
            w = cw.at(ts)
            if w is None:
                continue
            feat = artifacts.load_artifact("feature", sym, ts, d.get("feature_key") or "", cfg)
            if feat is None:
                continue
            pack = feature_pack_from_artifact(feat)
            rd = _rule_read(pack, variant)
            if variant == "rule_momentum":
                rule_reads[ts] = {"macro": rd.macro, "micro": rd.micro}
            raw = RawMarketData(symbol=sym, collected_at=keys.now_iso(),
                                macro=to_candles(w["macro"]), micro=to_candles(w["micro"]),
                                **derived_digest_inputs(w))
            ctx = MarketContext(symbol=sym, raw=raw, features=pack, read=rd)
            actions = []
            for st in strategies:
                a = st.evaluate(ctx)
                a.strategy_version = getattr(st, "version", "")
                actions.append(a)
            chosen = arbitrate(actions)
            if chosen is None or chosen.order is None:
                continue
            order = chosen.order
            fwd = cw.fwd_bars(ts)
            candles = to_candles(fwd)
            ra = _run_scenario(order, candles, FEE_AUDIT, 0.0, fill_window, policy)
            rl = _run_scenario(order, candles, fee_live, sl_buffer, fill_window, policy)
            reason = ra.get("exit_reason")
            ref = float(chosen.reference_price or order.entry)
            rets = fwd_rets(ts, ref)
            for h in HORIZONS:
                if rets[h] is not None and rets[h] != 0:
                    dir_ok[h][1] += 1
                    if (order.direction == "LONG" and rets[h] > 0) or (order.direction == "SHORT" and rets[h] < 0):
                        dir_ok[h][0] += 1
            md = _macro_dir(rd.macro)
            if md != 0:
                for h in HORIZONS:
                    if rets[h] is not None and rets[h] != 0:
                        macro_ok[h][1] += 1
                        if (md > 0 and rets[h] > 0) or (md < 0 and rets[h] < 0):
                            macro_ok[h][0] += 1
            orders.append({"ts": ts, "busy_until": _exit_busy(ts, micro_ms, fill_window, ra),
                           "exit_reason": reason, "strategy": chosen.strategy_id, "direction": order.direction,
                           "audit_r": ra.get("pnl_r"), "live_r": rl.get("pnl_r")})
        orders.sort(key=lambda o: o["ts"])
        cl = [o for o in orders if o["exit_reason"] in ("tp", "sl")]
        wins = sum(1 for o in cl if (o["audit_r"] or 0) > 0)
        wins_l = sum(1 for o in cl if (o["live_r"] or 0) > 0)
        rule_results[variant] = {
            "orders": len(orders), "closed": len(cl),
            "no_fill": sum(1 for o in orders if o["exit_reason"] == "no_fill"),
            "tp": sum(1 for o in cl if o["exit_reason"] == "tp"), "sl": sum(1 for o in cl if o["exit_reason"] == "sl"),
            "win_rate_audit": (wins / len(cl)) if cl else None, "win_rate_live": (wins_l / len(cl)) if cl else None,
            "audit_r": round(sum(o["audit_r"] for o in cl if o.get("audit_r") is not None), 3),
            "live_r": round(sum(o["live_r"] for o in cl if o.get("live_r") is not None), 3),
            "avg_audit": round(sum(o["audit_r"] for o in cl if o.get("audit_r") is not None) / len(cl), 3) if cl else None,
            "avg_live": round(sum(o["live_r"] for o in cl if o.get("live_r") is not None) / len(cl), 3) if cl else None,
            "dir_ok": {h: {"ok": v[0], "total": v[1], "rate": (v[0] / v[1]) if v[1] else None} for h, v in dir_ok.items()},
            "macro_ok": {h: {"ok": v[0], "total": v[1], "rate": (v[0] / v[1]) if v[1] else None} for h, v in macro_ok.items()},
            "overlap": _single_position(orders),
            "by_dir": _by_dir(orders),
        }
    # ── LLM-read 基线（现有 decisions/audits；同 ts 集）──
    llm_orders: List[dict] = []
    llm_dir_ok = {h: [0, 0] for h in HORIZONS}
    llm_macro_ok = {h: [0, 0] for h in HORIZONS}
    agree_macro = {"ok": 0, "total": 0}
    agree_trend = {"ok": 0, "total": 0}
    agree_micro_exact = {"ok": 0, "total": 0}
    agree_micro_dir = {"ok": 0, "total": 0}
    for d in decs:
        ts = int(d["ts"])
        akey = keys.audit_key(d.get("key") or "", ep_hash, keys.AUDIT_VERSION)
        au = artifacts.load_artifact("audit", sym, ts, akey, cfg)
        chosen = d.get("chosen") or {}
        order = chosen.get("order") or {}
        # read 一致性（全部 ts，不论有无订单）
        read_art = artifacts.load_artifact("read", sym, ts, d.get("read_key") or "", cfg) or {}
        llm_rd = read_art.get("read") or {}
        rr = rule_reads.get(ts)
        if rr and llm_rd:
            agree_macro["total"] += 1
            agree_macro["ok"] += 1 if rr["macro"] == llm_rd.get("macro") else 0
            ld, rd_d = _macro_dir(llm_rd.get("macro")), _macro_dir(rr["macro"])
            if ld != 0 and rd_d != 0:
                agree_trend["total"] += 1
                agree_trend["ok"] += 1 if ld == rd_d else 0
            agree_micro_exact["total"] += 1
            agree_micro_exact["ok"] += 1 if rr["micro"] == llm_rd.get("micro") else 0
            lmm, rmm = _micro_dir(llm_rd.get("micro")), _micro_dir(rr["micro"])
            agree_micro_dir["total"] += 1
            agree_micro_dir["ok"] += 1 if lmm == rmm else 0
        if not order or au is None:
            continue
        stored = au.get("outcome") or {}
        if stored.get("exit_reason") not in ("tp", "sl", "no_fill"):
            continue
        from src.strategies.base import OrderPlan
        op = OrderPlan(direction=order["direction"], kind=order["kind"],
                       entry=float(order["entry"]), tp=float(order["tp"]), sl=float(order["sl"]))
        fwd = cw.fwd_bars(ts)
        rl = _run_scenario(op, to_candles(fwd), fee_live, sl_buffer, fill_window, policy)
        ref = float(chosen.get("reference_price") or order["entry"])
        rets = fwd_rets(ts, ref)
        reason = stored.get("exit_reason")
        for h in HORIZONS:
            if rets[h] is not None and rets[h] != 0:
                llm_dir_ok[h][1] += 1
                if (order["direction"] == "LONG" and rets[h] > 0) or (order["direction"] == "SHORT" and rets[h] < 0):
                    llm_dir_ok[h][0] += 1
        md = _macro_dir(llm_rd.get("macro"))
        if md != 0:
            for h in HORIZONS:
                if rets[h] is not None and rets[h] != 0:
                    llm_macro_ok[h][1] += 1
                    if (md > 0 and rets[h] > 0) or (md < 0 and rets[h] < 0):
                        llm_macro_ok[h][0] += 1
        # busy（与 audit outcome 同）
        fill_idx, bars_held = stored.get("bars_to_fill"), stored.get("bars_held")
        if reason == "no_fill":
            busy = ts + fill_window * micro_ms
        elif reason in ("tp", "sl") and fill_idx is not None and bars_held is not None:
            busy = ts + micro_ms * (1 + int(fill_idx) + int(bars_held))
        else:
            busy = ts + micro_ms
        llm_orders.append({"ts": ts, "busy_until": busy, "exit_reason": reason,
                           "strategy": chosen.get("strategy_id") or "", "direction": order["direction"],
                           "audit_r": stored.get("pnl_r"), "live_r": rl.get("pnl_r"),
                           "read_macro": llm_rd.get("macro"), "read_micro": llm_rd.get("micro")})
    llm_orders.sort(key=lambda o: o["ts"])
    cl = [o for o in llm_orders if o["exit_reason"] in ("tp", "sl")]
    wins = sum(1 for o in cl if (o["audit_r"] or 0) > 0)
    wins_l = sum(1 for o in cl if (o["live_r"] or 0) > 0)
    llm = {
        "orders": len(llm_orders), "closed": len(cl),
        "no_fill": sum(1 for o in llm_orders if o["exit_reason"] == "no_fill"),
        "tp": sum(1 for o in cl if o["exit_reason"] == "tp"), "sl": sum(1 for o in cl if o["exit_reason"] == "sl"),
        "win_rate_audit": (wins / len(cl)) if cl else None, "win_rate_live": (wins_l / len(cl)) if cl else None,
        "audit_r": round(sum(float(o["audit_r"]) for o in cl if o.get("audit_r") is not None), 3),
        "live_r": round(sum(o["live_r"] for o in cl if o.get("live_r") is not None), 3),
        "avg_audit": round(sum(float(o["audit_r"]) for o in cl if o.get("audit_r") is not None) / len(cl), 3) if cl else None,
        "avg_live": round(sum(o["live_r"] for o in cl if o.get("live_r") is not None) / len(cl), 3) if cl else None,
        "dir_ok": {h: {"ok": v[0], "total": v[1], "rate": (v[0] / v[1]) if v[1] else None} for h, v in llm_dir_ok.items()},
        "macro_ok": {h: {"ok": v[0], "total": v[1], "rate": (v[0] / v[1]) if v[1] else None} for h, v in llm_macro_ok.items()},
        "overlap": _single_position(llm_orders),
        "by_dir": _by_dir(llm_orders),
    }
    return {
        "symbol": sym, "n_ts": len(decs), "rule": rule_results, "llm": llm,
        "agree": {"macro": agree_macro, "trend": agree_trend, "micro_exact": agree_micro_exact, "micro_dir": agree_micro_dir},
    }


def _pct(ok: int, total: int) -> str:
    return f"{100.0 * ok / total:.1f}%" if total else "—"


def render_md(results: Dict[str, dict], data_root: str, out_path: Optional[str]) -> str:
    now = _dt.datetime.now(_dt.timezone.utc)
    L: List[str] = []
    L.append("# P0-3 特征/规则基线：LLM read 是否有增量？（只读报告）")
    L.append("")
    L.append(f"> 生成：{now.isoformat(timespec='seconds')} · data_root=`{data_root}` · 脚本：`scripts/validate_rule_baseline.py`（只读、0 LLM；未写数据/config/audit）。")
    L.append("> 同一 ts 集（全部最新 decisions）/ 同一策略代码与当前参数 / 同一 exit policy / 同一成本口径（audit=0.0004/边；live=0.001/边+SL buffer）；规则 read 由 features 合成（macro：`regime` 趋势/震荡/挤压 + 宏观 EMA9 vs EMA50；micro：`rule_momentum`=micro EMA9/21+RIS 动量对齐，`rule_macro_only`=只跟 macro 方向）。")
    L.append("> 规则是**未调参的简单启发式**（只用 features，不用图表/LLM）；若 LLM read ≈/不如规则，则 LLM read 在该策略上无增量；若 LLM 明显更好，则 read 有独立价值。")
    L.append("")
    for sym, r in results.items():
        L.append(f"## {sym}（ts={r['n_ts']}）")
        L.append("")
        L.append("| 读盘来源 | orders | no_fill | closed | TP/SL | 胜率 audit/live | audit R | live R | avg audit/live |")
        L.append("|---|---:|---:|---:|---:|---|---:|---:|---|")
        rows = [(v, r["rule"][v]) for v in VARIANTS] + [("LLM read（现状）", r["llm"])]
        for label, x in rows:
            L.append(f"| {label} | {x['orders']} | {x['no_fill']} | {x['closed']} | {x['tp']}/{x['sl']} | {(x['win_rate_audit'] or 0)*100:.1f}% / {(x['win_rate_live'] or 0)*100:.1f}% | {x['audit_r']:+.2f} | {x['live_r']:+.2f} | {x['avg_audit']:+.3f} / {x['avg_live']:+.3f} |")
        L.append("")
        L.append("**方向/read 准确率（2h / 8h）**")
        L.append("")
        L.append("| 来源 | chosen 方向正确率 2h/8h | read.macro 方向正确率 2h/8h |")
        L.append("|---|---|---|")
        for label, x in rows:
            d8, d32 = x["dir_ok"][8], x["dir_ok"][32]
            m8, m32 = x["macro_ok"][8], x["macro_ok"][32]
            L.append(f"| {label} | {d8['ok']}/{d8['total']}（{_pct(d8['ok'], d8['total'])}）/ {d32['ok']}/{d32['total']}（{_pct(d32['ok'], d32['total'])}） | {m8['ok']}/{m8['total']}（{_pct(m8['ok'], m8['total'])}）/ {m32['ok']}/{m32['total']}（{_pct(m32['ok'], m32['total'])}） |")
        L.append("")
        L.append("**按方向（audit / live R）**")
        L.append("")
        L.append("| 来源 | LONG orders/closed · audit/live | SHORT orders/closed · audit/live |")
        L.append("|---|---|---|")
        for label, x in rows:
            bd = x["by_dir"]
            def _cell(x):
                return f"{x['orders']}/{x['closed']} · {x['audit_r']:+.2f} / {x['live_r']:+.2f}"
            L.append(f"| {label} | {_cell(bd['LONG'])} | {_cell(bd['SHORT'])} |")
        L.append("")
        a = r["agree"]
        L.append("**规则 read vs LLM read 一致率（全部 ts；rule_momentum）**")
        L.append("")
        L.append(f"- macro 完全一致：**{a['macro']['ok']}/{a['macro']['total']}（{_pct(a['macro']['ok'], a['macro']['total'])}）**；趋势方向一致（两者都 TREND_UP/DOWN）：{a['trend']['ok']}/{a['trend']['total']}（{_pct(a['trend']['ok'], a['trend']['total'])}）")
        L.append(f"- micro 完全一致：{a['micro_exact']['ok']}/{a['micro_exact']['total']}（{_pct(a['micro_exact']['ok'], a['micro_exact']['total'])}）；micro 方向一致（LONG/SHORT/HOLD 三分类）：{a['micro_dir']['ok']}/{a['micro_dir']['total']}（{_pct(a['micro_dir']['ok'], a['micro_dir']['total'])}）")
        L.append("")
        L.append("**live 单仓位近似（上一笔 pending/open 时忽略新决策）**")
        L.append("")
        L.append("| 来源 | 全订单 live R | accepted / 总 | 跳过 live R | accepted live R |")
        L.append("|---|---:|---:|---:|---:|")
        for label, x in rows:
            o = x["overlap"]
            L.append(f"| {label} | {o['all']['live_r']:+.2f} | {o['accepted']['orders']}/{o['all']['orders']} | {o['skipped']['live_r']:+.2f}（{o['n_skipped']} 单） | {o['accepted']['live_r']:+.2f} |")
        L.append("")
    L.append("## 结论（自动数字 + 解读要点）")
    L.append("- 对比 `rule_momentum`/`rule_macro_only` 与 `LLM read（现状）`：若规则基线在成本后/毛 R/方向准确率上与 LLM 差距不大或更好 → LLM read 在该策略上无显著增量，不值得投入 read/prompt/model 优化；若 LLM 明显更好 → read 有独立信息，可考虑后续 read A/B。")
    L.append("- 若两个规则基线成本后都为负/毛 edge 很薄 → features 本身在当前策略结构下也没有足够信号；先改策略/成本/周期/数据，而不是在 read 或参数上打转。")
    L.append("- 注意规则只用 features（不含图表/叙事），是**下界基线**而非「最优规则」；LLM 读图/多模态若有价值应体现在对比里。")
    L.append("- 本报告只读；未改数据/config/audit；无 LLM 调用。")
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
    ap = argparse.ArgumentParser(description="P0-3 feature/rule baseline vs LLM read (read-only, 0 LLM)")
    ap.add_argument("--symbols", default="BTCUSDT,XAUTUSDT")
    ap.add_argument("--fee", type=float, default=FEE_LIVE)
    ap.add_argument("--out", default=None)
    args = ap.parse_args(argv)
    cfg = load_system_config()
    data_root = os.environ.get("BINARY_STAR_DATA_ROOT") or data_root_rel()
    results: Dict[str, dict] = {}
    for sym in [s.strip().upper() for s in args.symbols.split(",") if s.strip()]:
        r = analyze(sym, cfg, args.fee)
        results[sym] = r
        for label, x in [(v, r["rule"][v]) for v in VARIANTS] + [("LLM", r["llm"])]:
            print(f"== {sym} {label}: orders={x['orders']} closed={x['closed']} audit={x['audit_r']:+.2f}R live={x['live_r']:+.2f}R | dir2h={x['dir_ok'][8]['ok']}/{x['dir_ok'][8]['total']} macro2h={x['macro_ok'][8]['ok']}/{x['macro_ok'][8]['total']}")
        a = r["agree"]
        print(f"   agree macro {a['macro']['ok']}/{a['macro']['total']} trend {a['trend']['ok']}/{a['trend']['total']} micro_exact {a['micro_exact']['ok']}/{a['micro_exact']['total']} micro_dir {a['micro_dir']['ok']}/{a['micro_dir']['total']}")
    md = render_md(results, data_root, args.out)
    if not args.out:
        print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
