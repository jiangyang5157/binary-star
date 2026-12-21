#!/usr/bin/env python3
"""Step4 策略审计（0 LLM）：漏斗/成交/逐笔账本/分组诊断/完整性-未来函数检查。

用途：调试新策略/参数时，不只看聚合 win/net；看订单是否可入场、逐笔 R 分布、tail、持仓时间、
时段/regime/ADX 分组，以及自动完整性检查（market 次 bar open 成交、limit 触价、SL/TP 方向、
R/fee/gross 复算、无重叠、无未来填充等）。

仅读 data/ + 现有 Step4 代码；不调 LLM；不写生产 artifact。
"""
from __future__ import annotations

import argparse
import csv
import datetime
import json
import math
import os
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.pipeline.data import load_system_config  # noqa: E402
from src.pipeline import profile as _profile  # noqa: E402
from src.pipeline.strategy_decision.config import cost_model, load_decision_config, validate_decision_config  # noqa: E402
from src.pipeline.strategy_decision.builder import decide, strategy_identity  # noqa: E402
from src.store import keys  # noqa: E402
from src.store.history import interval_ms, load_klines  # noqa: E402
from src.store.paths import data_root_for  # noqa: E402
from scripts.eval_strategy_decision import _stats  # noqa: E402
from scripts.step4_research import OLD_CUTOFF, SPLIT_TS, _merge, load_obs_files, load_variants  # noqa: E402

UTC = datetime.timezone.utc


def _fmt(x, f=".2f"):
    if x is None: return "—"
    if isinstance(x, float) and (math.isnan(x) or math.isinf(x)): return "nan"
    return format(x, f)


def _pct(x):
    return "—" if x is None else f"{x:.1%}"


def _bucket(val, edges, labels):
    if val is None: return "unknown"
    for i, e in enumerate(edges):
        if val < e: return labels[i]
    return labels[-1]


def _get(o, path, default=None):
    x = o
    for k in path.split("."):
        if isinstance(x, dict): x = x.get(k)
        elif isinstance(x, list):
            try: x = x[int(k)]
            except Exception: return default
        else: return default
        if x is None: return default
    return x


def _ctx(obs: dict) -> dict:
    fl = _get(obs, "regime.flags", {}) or {}
    reg = "trend_up" if fl.get("macro_trend_up") else "trend_down" if fl.get("macro_trend_down") else "range" if fl.get("macro_trend_range") else "other"
    adx = _get(obs, "timeframes.micro.trend.adx.value")
    return {"macro_regime": reg, "micro_adx": adx,
            "macro_align": _get(obs, "timeframes.macro.trend.alignment"),
            "micro_align": _get(obs, "timeframes.micro.trend.alignment"),
            "vol_state": _get(obs, "timeframes.micro.volatility.state"),
            "squeeze_state": _get(obs, "timeframes.micro.volatility.squeeze.state"),
            "bw_pct": _get(obs, "timeframes.micro.volatility.bollinger.bandwidth_percentile")}


def _audit_checks(trades: List[dict], sym: str, cfg: dict, sim: dict, cost: dict, exit_overlay: dict | None = None) -> List[dict]:
    """返回 list of {check, ok, detail}；checks: funnel, trades, entry/exit, recompute, overlap, future."""
    out: List[dict] = []
    micro_iv = str(cfg["data"]["timeframes"]["micro"]["interval"]); m_ms = interval_ms(micro_iv)
    bars = load_klines(sym, micro_iv, cfg); by_ts = {int(b["open_time"]): i for i, b in enumerate(bars)}
    slip = float(cost["sl_slippage_buffer"]); fee_rate = float(cost["taker_fee_rate"])
    enter = int(sim["enter_signals"]); busy = int(sim["skipped_busy"]); timeout = int(sim["pending_timeout"])
    filled = len(trades) + int(sim["open_end"]); active = enter - busy
    out.append({"check": "funnel: enter == busy + active", "ok": enter == busy + active, "detail": f"{enter} == {busy}+{active}"})
    out.append({"check": "funnel: active == timeout + filled", "ok": active == timeout + filled, "detail": f"{active} == {timeout}+{filled}"})
    out.append({"check": "funnel: filled == closed + open_end", "ok": filled == len(trades) + int(sim["open_end"]), "detail": f"{filled} == {len(trades)}+{sim['open_end']}"})
    errs: Counter = Counter(); examples: Dict[str, List[str]] = defaultdict(list)
    def bad(kind, msg):
        errs[kind] += 1
        if len(examples[kind]) < 5: examples[kind].append(msg)
    prev = None
    seen = set()
    for t in trades:
        ts = int(t["ts"]); entry = float(t["entry"]); sl = float(t["sl"]); tp = float(t["tp"]); side = t["side"]; r = float(t["r"])
        fill_ts = int(t["fill_ts"]); exit_ts = int(t["exit_ts"]); otype = t.get("order_type", "limit"); ex = t["exit_reason"]
        if ts in seen: bad("duplicate_ts", f"ts={ts}")
        seen.add(ts)
        if not (math.isfinite(entry) and math.isfinite(sl) and math.isfinite(tp) and math.isfinite(r)): bad("nonfinite", f"ts={ts}")
        # market entry can gap through the initial stop on the next open; allow that specific case
        # (stop is already breached at entry; simulator exits on the fill bar at open∓slip)
        _gap_entry = (otype == "market" and ((side == "long" and entry <= sl < tp) or (side == "short" and tp < sl <= entry)))
        if side == "long" and not (sl < entry < tp) and not _gap_entry: bad("sl_tp_side", f"long ts={ts} sl={sl} entry={entry} tp={tp}")
        if side == "short" and not (tp < entry < sl) and not _gap_entry: bad("sl_tp_side", f"short ts={ts} sl={sl} entry={entry} tp={tp}")
        if fill_ts <= ts: bad("fill_after_signal", f"ts={ts} fill_ts={fill_ts}")
        if exit_ts < fill_ts: bad("exit_before_fill", f"ts={ts} fill_ts={fill_ts} exit_ts={exit_ts}")
        if int(fill_ts - ts) < int(t.get("fill_wait_bars", 0) * m_ms) - 1: bad("fill_wait_consistency", f"ts={ts}")
        if otype == "market":
            i = by_ts.get(fill_ts)
            if i is None: bad("market_fill_ts_missing", f"ts={ts}")
            elif abs(entry - float(bars[i]["open"])) > 1e-9: bad("market_fill_not_next_open", f"ts={ts} entry={entry} open={bars[i]['open']}")
        else:
            i = by_ts.get(fill_ts)
            if i is None: bad("limit_fill_ts_missing", f"ts={ts}")
            else:
                b = bars[i]
                touched = (side == "long" and float(b["low"]) <= entry) or (side == "short" and float(b["high"]) >= entry)
                if not touched: bad("limit_fill_not_touched", f"ts={ts} entry={entry} low={b['low']} high={b['high']}")
        # exit bar open (gap-through stop fill: open beyond stop → open∓slip, not stop∓slip)
        _ei = by_ts.get(exit_ts)
        _eopen = float(bars[_ei]["open"]) if _ei is not None else None
        def _stop_fill_ok(stop_px):
            normal = (stop_px - slip) if side == "long" else (stop_px + slip)
            if abs(float(t["exit"]) - normal) <= 1e-6:
                return True
            if _eopen is not None:
                gapped = (_eopen <= stop_px) if side == "long" else (_eopen >= stop_px)
                gap_px = (_eopen - slip) if side == "long" else (_eopen + slip)
                if gapped and abs(float(t["exit"]) - gap_px) <= 1e-6:
                    return True
            return False
        # exit reason price consistency
        if ex == "tp":
            if abs(float(t["exit"]) - tp) > 1e-6: bad("tp_exit_mismatch", f"ts={ts}")
        elif ex == "sl":
            if not _stop_fill_ok(sl): bad("sl_exit_mismatch", f"ts={ts} exit={t['exit']} stop={sl}")
        elif ex == "trail":
            es = t.get("exit_stop")
            if es is None: bad("trail_exit_stop_missing", f"ts={ts}")
            else:
                if not _stop_fill_ok(float(es)): bad("trail_exit_mismatch", f"ts={ts} exit={t['exit']} stop={es}")
                if side == "long" and float(es) <= sl: bad("trail_not_tighter", f"ts={ts} exit_stop={es} sl={sl}")
                if side == "short" and float(es) >= sl: bad("trail_not_tighter", f"ts={ts} exit_stop={es} sl={sl}")
        else: bad("exit_reason", f"ts={ts} {ex}")
        # recompute R/fee/gross
        risk_unit = abs(entry - sl) + slip; fee = 2.0 * fee_rate * entry
        gross = (float(t["exit"]) - entry) if side == "long" else (entry - float(t["exit"]))
        if abs(risk_unit - float(t["risk_unit"])) > 1e-7: bad("risk_unit_mismatch", f"ts={ts}")
        if abs(fee - float(t["fee"])) > 1e-7 or abs(gross - float(t["gross"])) > 1e-7: bad("fee_gross_mismatch", f"ts={ts}")
        if abs(((gross - fee) / risk_unit) - r) > 1e-6: bad("r_mismatch", f"ts={ts}")
        # no overlap: next trade fill must be after prior exit bar
        if prev is not None:
            if fill_ts <= int(prev["exit_ts"]): bad("overlap", f"prev exit_ts={prev['exit_ts']} ts={ts} fill_ts={fill_ts}")
            if ts <= int(prev["exit_ts"]): bad("signal_during_position", f"prev exit_ts={prev['exit_ts']} ts={ts}")
        prev = t
    for k, v in errs.items():
        out.append({"check": f"trades: {k}", "ok": False, "detail": f"count={v}; examples={examples[k]}"})
    out.append({"check": "all trade integrity checks", "ok": not errs, "detail": "no errors" if not errs else f"{dict(errs)}"})
    return out


def _group_rows(trades: List[dict], keyfn: Callable[[dict], str]) -> List[dict]:
    groups: Dict[str, List[dict]] = defaultdict(list)
    for t in trades: groups[keyfn(t)].append(t)
    rows = []
    for k in sorted(groups, key=str):
        st = _stats(groups[k])
        rows.append({"group": k, **st})
    return rows


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Step4 strategy audit（0 LLM）")
    ap.add_argument("--root", default="data/live_fut_15m")
    ap.add_argument("--base", default="research/step4/base/strategy_decision.vp_regime.yaml")
    ap.add_argument("--variants", default="research/step4/configs/ema_trend_round3.yaml")
    ap.add_argument("--variant-id", default="")
    ap.add_argument("--symbols", default="BTCUSDT,XAUTUSDT")
    ap.add_argument("--split", choices=["full", "dev", "val", "old", "new"], default="full")
    ap.add_argument("--out", default="research/step4/reports/step4-audit.md")
    ap.add_argument("--csv-out", default="")
    ap.add_argument("--json-out", default="")
    ap.add_argument("--max-trades", type=int, default=200)
    args = ap.parse_args(argv)
    os.environ.setdefault("DATA_ROOT", str(Path(args.root).resolve()))
    cfg = load_system_config(); root = Path(data_root_for(cfg)); root = root if root.is_absolute() else ROOT / root
    base = validate_decision_config(load_decision_config(path=args.base)); symbols = [s.strip().upper() for s in args.symbols.split(",") if s.strip()]
    pending = int(_profile.active_profile(cfg).get("pending_timeout_minutes", 120))
    variants = []
    for v in load_variants(args.variants):
        rid = str(v.get("id") or "variant")
        if args.variant_id and rid != args.variant_id: continue
        dec = validate_decision_config(_merge(base, v.get("overrides") or {}))
        if str(dec.get("read_mode") or "none") != "none": raise SystemExit("audit 仅 read_mode=none")
        variants.append({"id": rid, "description": v.get("description", ""), "dec": dec, "strategy_id": str(dec.get("strategy") or "vp_regime"), "exit_overlay": v.get("exit_overlay")})
    if not variants: raise SystemExit(f"no variant matched {args.variant_id!r}")
    # preload contexts only for decisions (store minimal ctx on every enter decision)
    all_rows = []
    L = ["# Step4 strategy audit（0 LLM；逐笔/漏斗/完整性）", "",
         f"> variants=`{args.variants}`; split={args.split}; symbols={symbols}; read_mode=none; fixed SL/TP; source data root={root}", ""]
    for v in variants:
        decs: Dict[str, List[dict]] = {s: [] for s in symbols}
        ctx_by: Dict[str, Dict[int, dict]] = {s: {} for s in symbols}
        for sym in symbols:
            cost = cost_model(sym)
            for f in load_obs_files(sym, root):
                obs = json.loads(Path(f).read_text(encoding="utf-8"))
                res = decide(obs, v["dec"], cost, pending, read_mode="none")
                key = (sym, int(obs["ts"]))
                ctx_by[sym][int(obs["ts"])] = _ctx(obs)
                decs[sym].append({"ts": int(obs["ts"]), "branch": res["branch"], "decision": res["decision"], "risk": res["risk"]})
        for sym in symbols:
            ds = sorted(decs[sym], key=lambda d: d["ts"])
            if args.split == "dev": ds = [d for d in ds if d["ts"] < SPLIT_TS]
            elif args.split == "val": ds = [d for d in ds if d["ts"] >= SPLIT_TS]
            elif args.split == "old": ds = [d for d in ds if d["ts"] < OLD_CUTOFF]
            elif args.split == "new": ds = [d for d in ds if d["ts"] >= OLD_CUTOFF]
            from scripts.eval_strategy_decision import _simulate_symbol
            sim = _simulate_symbol(sym, ds, cfg, v["dec"], exit_overlay=v.get("exit_overlay"))
            st = _stats(sim["trades"])
            _enter = int(sim["enter_signals"]); _busy = int(sim["skipped_busy"]); _timeout = int(sim["pending_timeout"])
            _filled = len(sim["trades"]) + int(sim["open_end"]); _active = max(0, _enter - _busy)
            _waits = [t.get("fill_wait_bars") for t in sim["trades"] if t.get("fill_wait_bars") is not None]
            st.update({"enter_signals": _enter, "busy": _busy, "pending_timeout": _timeout,
                       "open_end": int(sim["open_end"]), "filled": _filled, "orders_active": _active,
                       "fill_rate": (_filled / _active if _active else None),
                       "timeout_rate": (_timeout / _active if _active else None),
                       "signal_fill_rate": (_filled / _enter if _enter else None),
                       "avg_fill_wait_bars": (sum(_waits) / len(_waits) if _waits else None)})
            trades = []
            for tr in sim["trades"]:
                t = dict(tr); t["symbol"] = sym; t.update(ctx_by[sym].get(int(tr["ts"]), {}))
                t["hour_bucket"] = _bucket(datetime.datetime.fromtimestamp(int(t["ts"]) / 1000, UTC).hour, [8, 16], ["0-7", "8-15", "16-23"])
                t["adx_bucket"] = _bucket(t.get("micro_adx"), [20, 25, 30], ["<20", "20-25", "25-30", "30+"])
                t["fill_wait_bucket"] = _bucket(t.get("fill_wait_bars"), [2, 4], ["1", "2-3", "4+"])
                t["hold_bucket"] = _bucket(t.get("bars_held"), [2, 5, 10, 20], ["1", "2-4", "5-9", "10-19", "20+"])
                trades.append(t)
            checks = _audit_checks(sim["trades"], sym, cfg, sim, cost_model(sym), exit_overlay=v.get("exit_overlay"))
            all_rows.append({"variant": v["id"], "strategy_id": v["strategy_id"], "symbol": sym, "split": args.split,
                             "stats": st, "funnel": {k: st.get(k) for k in ("enter_signals", "busy", "orders_active", "filled", "pending_timeout", "signal_fill_rate", "fill_rate", "timeout_rate", "avg_fill_wait_bars", "open_end")},
                             "checks": checks, "trades": trades, "sim": {k: sim[k] for k in ("enter_signals", "skipped_busy", "pending_timeout", "open_end")}})
            L += [f"## {v['id']} / {sym} / {args.split}", "", f"- strategy={v['strategy_id']}; hash=`{strategy_identity(v['dec'])['strategy_hash']}`; {v['description']}", "",
                  f"- **P&L**：n={st.get('n',0)}; win={_pct(st.get('win_rate'))}; **netR={_fmt(st.get('net_r'),'.3f')}**; grossR={_fmt(st.get('gross_r'),'.3f')}; feeR={_fmt(st.get('fee'),'.3f')}; avgR={_fmt(st.get('avg_r'),'.3f')}; avgWin={_fmt(st.get('avg_win_r'))}; avgLoss={_fmt(st.get('avg_loss_r'))}; payoff={_fmt(st.get('payoff_ratio'))}; **PF={_fmt(st.get('profit_factor'))}**; worst={_fmt(st.get('worst_trade_r'))}; maxConsecLoss={st.get('max_consec_losses',0)}; maxDD={_fmt(st.get('max_dd_r'))}; TP/SL/trail={st.get('tp_n',0)}/{st.get('sl_n',0)}/{st.get('trail_n',0)}",
                  f"- **Funnel**：enter={sim['enter_signals']}; busy={sim['skipped_busy']}; active={sim['enter_signals']-sim['skipped_busy']}; filled={len(sim['trades'])+sim['open_end']}; timeout={sim['pending_timeout']}; fill_rate={_pct(st.get('fill_rate'))}; signal_fill={_pct(st.get('signal_fill_rate'))}; avgWait={_fmt(st.get('avg_fill_wait_bars'))}",
                  "", "### Integrity checks", ""]
            for c in checks:
                L.append(f"- {'✅' if c['ok'] else '❌'} {c['check']} — {c['detail']}")
            # breakdowns
            for title, fn in [("side", lambda t: str(t.get("side"))), ("exit_reason", lambda t: str(t.get("exit_reason"))),
                              ("macro_regime", lambda t: str(t.get("macro_regime"))), ("adx_bucket", lambda t: str(t.get("adx_bucket"))),
                              ("vol_state", lambda t: str(t.get("vol_state"))), ("squeeze_state", lambda t: str(t.get("squeeze_state"))),
                              ("fill_wait_bucket", lambda t: str(t.get("fill_wait_bucket"))), ("hold_bucket", lambda t: str(t.get("hold_bucket"))),
                              ("hour_bucket", lambda t: str(t.get("hour_bucket")))]:
                rows = _group_rows(trades, fn)
                L += ["", f"### by {title}（{sym}）", "", "| group | n | net R | gross R | fee R | win | avg R | avgWin | avgLoss | payoff | PF | worst |", "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
                for r in rows:
                    L.append(f"| {r['group']} | {r.get('n',0)} | {_fmt(r.get('net_r'),'.3f')} | {_fmt(r.get('gross_r'),'.3f')} | {_fmt(r.get('fee'),'.3f')} | {_pct(r.get('win_rate'))} | {_fmt(r.get('avg_r'),'.3f')} | {_fmt(r.get('avg_win_r'))} | {_fmt(r.get('avg_loss_r'))} | {_fmt(r.get('payoff_ratio'))} | {_fmt(r.get('profit_factor'))} | {_fmt(r.get('worst_trade_r'))} |")
            L += ["", f"### Trade ledger（{sym}；前 {args.max_trades} 笔）", "",
                  "| ts(UTC) | side | branch | entry | exit | reason | R | grossR | feeR | wait | hold | ADX | regime | vol | squeeze |", "|---|---|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---|---|---|"]
            for t in sorted(trades, key=lambda x: x["ts"])[:args.max_trades]:
                dt = datetime.datetime.fromtimestamp(t["ts"] / 1000, UTC).strftime("%m-%d %H:%M")
                L.append(f"| {dt} | {t['side']} | {t['branch']} | {t['entry']:.2f} | {t['exit']:.2f} | {t['exit_reason']} | {t['r']:+.2f} | {t['gross']/t['risk_unit']:+.2f} | {t['fee']/t['risk_unit']:.2f} | {t.get('fill_wait_bars')} | {t.get('bars_held')} | {_fmt(t.get('micro_adx'))} | {t.get('macro_regime')} | {t.get('vol_state')} | {t.get('squeeze_state')} |")
            L.append("")
    md = "\n".join(L) + "\n"
    Path(args.out).write_text(md, encoding="utf-8")
    if args.csv_out:
        fields = ["symbol", "ts", "side", "branch", "order_type", "entry", "exit", "sl", "tp", "exit_stop", "trail_active", "exit_overlay", "exit_reason", "r", "gross", "fee", "risk_unit", "fill_wait_bars", "bars_held", "fill_ts", "exit_ts", "macro_regime", "micro_adx", "macro_align", "micro_align", "vol_state", "squeeze_state", "bw_pct", "adx_bucket", "fill_wait_bucket", "hold_bucket", "hour_bucket"]
        with open(args.csv_out, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore"); w.writeheader()
            for row in all_rows:
                for t in row["trades"]: w.writerow(t)
    if args.json_out:
        slim = []
        for row in all_rows:
            r = dict(row); r["trades"] = row["trades"]; slim.append(r)
        Path(args.json_out).write_text(json.dumps(slim, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(f"written {args.out}" + (f", {args.csv_out}" if args.csv_out else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
