#!/usr/bin/env python3
"""Deterministic diagnostic digest for a research_audit JSON report.

Read-only; no LLM; no order placement; no live/config changes.
Inputs (all optional except the report):
  - research_audit JSON (splits.full.trades + stats)
  - flattened features.pkl (join by decision_ts == ts)
  - Binance exchangeInfo JSON snapshot (PERCENT_PRICE_BY_SIDE sanity)

The digest is intentionally compact and deterministic: LLM (if ever used) should read
this instead of raw trade JSON / logs.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any, Optional

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.infrastructure.binance.price_filters import check_percent_price_by_side, percent_price_by_side


def _pf(pnls: pd.Series) -> Optional[float]:
    gross = float(pnls[pnls > 0].sum())
    loss = float(-pnls[pnls < 0].sum())
    if loss <= 0:
        return None if gross <= 0 else float("inf")
    return gross / loss


def summarize(df: pd.DataFrame) -> dict:
    if df is None or len(df) == 0:
        return {"n": 0}
    p = pd.to_numeric(df["pnl_r"], errors="coerce")
    fees = pd.to_numeric(df.get("fee_r", pd.Series(dtype=float)), errors="coerce")
    reasons = df.get("exit_reason", pd.Series(dtype=str)).astype(str)
    exit_avg = {}
    for reason in ("tp", "sl", "timeout"):
        m = p[reasons == reason]
        if len(m):
            exit_avg[reason] = round(float(m.mean()), 3)
    return {
        "n": int(len(df)),
        "net_r": round(float(p.sum()), 3),
        "avg_r": round(float(p.mean()), 3),
        "win_rate": round(float((p > 0).mean()), 4),
        "pf": _pf(p),
        "fee_r": round(float(fees.sum()), 3) if len(fees) else None,
        "timeout_n": int((reasons == "timeout").sum()),
        "tp_n": int((reasons == "tp").sum()),
        "sl_n": int((reasons == "sl").sum()),
        "exit_avg_r": exit_avg,
    }


def _load_report(path: str) -> tuple[dict, pd.DataFrame]:
    r = json.loads(Path(path).read_text(encoding="utf-8"))
    try:
        raw = r["splits"]["full"]["trades"]
    except Exception as e:  # noqa: BLE001
        raise SystemExit(f"report has no splits.full.trades: {path}: {e}")
    df = pd.DataFrame(raw)
    if len(df) == 0:
        raise SystemExit("report has zero full trades")
    for c in ("pnl_r", "fee_r", "entry", "exit", "sl", "tp", "decision_ts", "bars_held"):
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce")
    df = df.dropna(subset=["pnl_r"]).reset_index(drop=True)
    return r, df


def _load_filters(path: Optional[str], symbol: str) -> tuple[Optional[list[dict]], str]:
    if not path:
        return None, "no --exchange-info given"
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception as e:  # noqa: BLE001
        return None, f"cannot read exchange info: {e}"
    if isinstance(data, list):
        return data, "filters list"
    if not isinstance(data, dict):
        return None, "unsupported exchange-info shape"
    if "filters" in data and isinstance(data["filters"], list):
        return data["filters"], "filters object"
    for s in data.get("symbols") or []:
        if str(s.get("symbol") or "").upper() == symbol.upper():
            return list(s.get("filters") or []), f"symbols[{symbol.upper()}]"
    return None, f"symbol {symbol} not found in exchange info"


def _tp_sl_diagnostics(df: pd.DataFrame, filters: Optional[list[dict]]) -> dict:
    rows = []
    has_filter = filters is not None and percent_price_by_side(filters) is not None
    for _, t in df.iterrows():
        side = str(t.get("side") or "").lower()
        entry = float(t["entry"]) if pd.notna(t.get("entry")) else float("nan")
        tp = float(t["tp"]) if pd.notna(t.get("tp")) else float("nan")
        sl = float(t["sl"]) if pd.notna(t.get("sl")) else float("nan")
        if not all(math.isfinite(x) and x > 0 for x in (entry, tp, sl)):
            continue
        exit_side = "SELL" if side == "long" else "BUY"
        tp_ok, tp_why = (True, "no_filters")
        sl_ok, sl_why = (True, "no_filters")
        if has_filter:
            # entry is a deterministic proxy for the filter's avgPrice; the live preflight
            # uses the actual /avgPrice endpoint. Document this approximation.
            tp_ok, tp_why = check_percent_price_by_side(filters, exit_side, tp, entry)
            sl_ok, sl_why = check_percent_price_by_side(filters, exit_side, sl, entry)
        rows.append({
            "decision_ts": t.get("decision_ts"),
            "side": side,
            "tp_pct": abs(tp - entry) / entry * 100.0,
            "sl_pct": abs(entry - sl) / entry * 100.0,
            "rr": abs(tp - entry) / abs(entry - sl) if abs(entry - sl) > 0 else None,
            "exit_side": exit_side,
            "tp_ok": bool(tp_ok), "tp_why": str(tp_why),
            "sl_ok": bool(sl_ok), "sl_why": str(sl_why),
        })
    out: dict[str, Any] = {"has_filter": has_filter, "rows": rows}
    if rows:
        tps = pd.Series([r["tp_pct"] for r in rows])
        sls = pd.Series([r["sl_pct"] for r in rows])
        out["tp_pct"] = {q: round(float(tps.quantile(q)), 3) for q in (0.5, 0.95, 1.0)}
        out["sl_pct"] = {q: round(float(sls.quantile(q)), 3) for q in (0.5, 0.95, 1.0)}
        if has_filter:
            out["tp_fail"] = sum(1 for r in rows if not r["tp_ok"])
            out["sl_fail"] = sum(1 for r in rows if not r["sl_ok"])
    return out


def _bucket(df: pd.DataFrame, col: str, labels: Optional[list[str]] = None,
            bins: Optional[list[float]] = None, rename: Optional[str] = None) -> list[dict]:
    if col not in df.columns:
        return []
    x = df.copy()
    if bins is not None:
        x["_bucket"] = pd.cut(pd.to_numeric(x[col], errors="coerce"), bins=bins, labels=labels)
    else:
        x["_bucket"] = x[col].astype(str)
    rows = []
    for val, g in x.dropna(subset=["_bucket"]).groupby("_bucket", observed=True):
        s = summarize(g)
        s["bucket"] = str(rename or col) + "=" + str(val)
        rows.append(s)
    return rows


def _feature_diagnostics(df: pd.DataFrame, features_path: Optional[str]) -> dict:
    if not features_path:
        return {"loaded": False, "reason": "no --features"}
    p = Path(features_path)
    if not p.is_file():
        return {"loaded": False, "reason": f"not found: {features_path}"}
    try:
        feat = pd.read_pickle(p)
    except Exception as e:  # noqa: BLE001
        return {"loaded": False, "reason": f"cannot load: {e}"}
    if "ts" not in feat.columns:
        return {"loaded": False, "reason": "features has no ts column"}
    keep = [c for c in (
        "ts", "m_atr_percentile", "m_atr", "m_vol_state", "m_adx_state",
        "h_align", "h_adx_state", "h_rsi14", "f_macro_trending",
        "f_macro_trend_up", "f_macro_trend_down", "f_macro_trend_range",
        "f_macro_trend_strong", "hour",
    ) if c in feat.columns]
    feat = feat[keep].drop_duplicates("ts")
    x = df.merge(feat, left_on="decision_ts", right_on="ts", how="left")
    sections = {}
    if "m_atr_percentile" in x.columns:
        sections["atr_percentile"] = _bucket(x, "m_atr_percentile",
                                             bins=[-1, 25, 50, 75, 100],
                                             labels=["0-25", "25-50", "50-75", "75-100"])
    for c in ("h_align", "f_macro_trending", "m_vol_state", "h_adx_state"):
        if c in x.columns:
            sections[c] = _bucket(x, c)
    if "hour" in x.columns:
        sections["hour_utc"] = _bucket(x, "hour", bins=[-1, 5, 11, 17, 23],
                                       labels=["00-06", "06-12", "12-18", "18-24"])
    return {"loaded": True, "path": str(p), "sections": sections, "joined": int(x["ts"].notna().sum())}


def _time_diagnostics(df: pd.DataFrame) -> dict:
    x = df.copy()
    x["_dt"] = pd.to_datetime(x["decision_ts"], unit="ms", utc=True)
    x["_q"] = x["_dt"].dt.tz_convert(None).dt.to_period("Q").astype(str)
    quarters = []
    for q, g in x.groupby("_q", observed=True):
        s = summarize(g)
        s["quarter"] = str(q)
        quarters.append(s)
    p = x.sort_values("decision_ts")["pnl_r"].to_numpy()
    streak = best = 0
    for v in p:
        streak = streak + 1 if v < 0 else 0
        best = max(best, streak)
    worst = []
    for _, t in x.sort_values("pnl_r").head(5).iterrows():
        worst.append({
            "decision_ts": int(t["decision_ts"]),
            "utc": t["_dt"].isoformat(),
            "side": t.get("side"),
            "exit_reason": t.get("exit_reason"),
            "pnl_r": round(float(t["pnl_r"]), 3),
            "fee_r": round(float(t["fee_r"]), 3) if pd.notna(t.get("fee_r")) else None,
            "bars_held": int(t["bars_held"]) if pd.notna(t.get("bars_held")) else None,
        })
    return {"quarters": quarters, "max_losing_streak": int(best), "worst": worst}


def build_digest(report_path: str, *, features: Optional[str] = None,
                 exchange_info: Optional[str] = None, label: Optional[str] = None) -> tuple[str, dict]:
    report, df = _load_report(report_path)
    symbol = str(report.get("symbol") or "UNKNOWN")
    label = label or Path(report_path).stem
    filters, filter_src = _load_filters(exchange_info, symbol)
    summary = summarize(df)
    fees = _tp_sl_diagnostics(df, filters)
    feat = _feature_diagnostics(df, features)
    time = _time_diagnostics(df)
    flags = []
    if summary.get("n", 0) and summary.get("timeout_n", 0) / summary["n"] > 0.20:
        flags.append(f"timeout share {summary['timeout_n']}/{summary['n']} > 20%")
    if fees.get("has_filter") and fees.get("tp_fail", 0) > 0:
        flags.append(f"TP outside price band: {fees['tp_fail']}/{len(fees['rows'])}")
    if fees.get("has_filter") and fees.get("sl_fail", 0) > 0:
        flags.append(f"SL outside price band: {fees['sl_fail']}/{len(fees['rows'])}")
    if summary.get("n", 0) < 30:
        flags.append(f"small sample n={summary['n']} (<30)")
    if any(q.get("net_r", 0) < 0 for q in time["quarters"]):
        flags.append("negative quarter(s)")
    digest = {"label": label, "report": str(report_path), "symbol": symbol,
              "timeout_hours": report.get("timeout_hours"),
              "summary": summary, "filters_source": filter_src,
              "fees": fees, "features": feat, "time": time, "flags": flags}
    md = _render_md(digest)
    return md, digest


def _render_md(d: dict) -> str:
    s = d["summary"]
    L = [f"# Diagnostic Digest — {d['label']}", "",
         f"- report: `{d['report']}`",
         f"- symbol: **{d['symbol']}** · timeout: **{d['timeout_hours']}h**",
         f"- n={s['n']} · netR={s.get('net_r')} · avgR={s.get('avg_r')} · win={s.get('win_rate')} · PF={s.get('pf')} · feeR={s.get('fee_r')}", ""]
    L += ["## 1. Exit structure", "",
          "| exit | n | share | avg R |", "|---|---:|---:|---:|"]
    tr = d["_trades_exit"] if "_trades_exit" in d else None
    # exit table is in digest time data; recompute from summary counts
    for name in ("tp", "sl", "timeout"):
        n = int(s.get(f"{name}_n") or 0)
        avg_exit = (s.get("exit_avg_r") or {}).get(name)
        L.append(f"| {name} | {n} | {(n / s['n'] * 100 if s['n'] else 0):.1f}% | {avg_exit if avg_exit is not None else '—'} |")
    L += ["", "## 2. TP/SL distance & exchange price band", ""]
    f = d["fees"]
    if f.get("rows"):
        L += ["| metric | P50 | P95 | Max |", "|---|---:|---:|---:|"]
        for key, name in (("tp_pct", "TP distance %"), ("sl_pct", "SL distance %")):
            q = f.get(key, {})
            L.append(f"| {name} | {q.get(0.5,'—')} | {q.get(0.95,'—')} | {q.get(1.0,'—')} |")
        L += ["", f"- filters: {d['filters_source']}; TP exceedance: **{f.get('tp_fail','n/a')}/{len(f['rows'])}**; SL: **{f.get('sl_fail','n/a')}/{len(f['rows'])}**"]
        L += ["- approximation: filter check uses trade entry as avgPrice proxy; live preflight uses `/api/v3/avgPrice`.", ""]
    else:
        L += ["- no TP/SL rows", ""]
    L += ["## 3. Feature slices", ""]
    if d["features"].get("loaded"):
        L += [f"- features: `{d['features']['path']}`; joined {d['features']['joined']}/{s['n']} trades by decision_ts", ""]
        for name, rows in d["features"]["sections"].items():
            L += [f"### {name}", "", "| bucket | n | net R | avg R | win | PF | timeout | feeR |", "|---|---:|---:|---:|---:|---:|---:|---:|"]
            for r in rows:
                pf = r.get("pf")
                pft = "—" if pf is None else ("∞" if isinstance(pf, float) and math.isinf(pf) else f"{pf:.2f}")
                L.append(f"| {r['bucket']} | {r['n']} | {r['net_r']} | {r['avg_r']} | {(r['win_rate'] or 0)*100:.1f}% | {pft} | {r['timeout_n']} | {r.get('fee_r','—')} |")
            L.append("")
    else:
        L += [f"- features not loaded: {d['features'].get('reason')}", ""]
    L += ["## 4. Time stability", "", "| quarter | n | net R | win | PF | timeout |", "|---|---:|---:|---:|---:|---:|"]
    for r in d["time"]["quarters"]:
        pf = r.get("pf")
        pft = "—" if pf is None else ("∞" if isinstance(pf, float) and math.isinf(pf) else f"{pf:.2f}")
        L.append(f"| {r['quarter']} | {r.get('n',0)} | {r.get('net_r','—')} | {(r.get('win_rate') or 0)*100:.1f}% | {pft} | {r.get('timeout_n',0)} |")
    L += ["", f"- max losing streak: **{d['time']['max_losing_streak']}**", "", "### Worst 5 trades", "", "| utc | side | exit | pnl R | fee R | bars |", "|---|---|---|---:|---:|---:|"]
    for w in d["time"]["worst"]:
        L.append(f"| {w['utc']} | {w['side']} | {w['exit_reason']} | {w['pnl_r']} | {w['fee_r']} | {w['bars_held']} |")
    L += ["", "## Flags", ""]
    L += [f"- {x}" for x in d["flags"]] if d["flags"] else ["- none"]
    L += ["", "_Deterministic diagnostic digest; no LLM; no live execution; read-only._", ""]
    return "\n".join(L)


def main() -> None:
    ap = argparse.ArgumentParser(description="Deterministic diagnostic digest for research_audit JSON")
    ap.add_argument("--report", required=True)
    ap.add_argument("--features", default=None, help="features.pkl (optional; auto-guess step5/step6 cache)")
    ap.add_argument("--exchange-info", default=None, help="Binance exchangeInfo JSON snapshot (optional)")
    ap.add_argument("--label", default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--json-out", default=None)
    a = ap.parse_args()
    features = a.features
    if features is None:
        for p in (Path("research/step6/data/xaut_features.pkl"), Path("research/step5/data/btc_720d_features.pkl")):
            if p.is_file() and (str(p).split("/")[1] in str(a.report)):
                features = str(p); break
    md, digest = build_digest(a.report, features=features, exchange_info=a.exchange_info, label=a.label)
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True); Path(a.out).write_text(md, encoding="utf-8")
        print(f"written {a.out} ({len(md)} chars)")
    else:
        print(md)
    if a.json_out:
        Path(a.json_out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.json_out).write_text(json.dumps(digest, ensure_ascii=False, default=str, indent=1), encoding="utf-8")
        print(f"written {a.json_out}")


if __name__ == "__main__":
    main()
