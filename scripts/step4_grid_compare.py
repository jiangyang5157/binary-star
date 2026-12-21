#!/usr/bin/env python3
"""Compare two Step4 decision grids (e.g. 30m baseline vs 15m pilot) from artifact roots.

Reads portfolio_outcome_audit (selected counterfactual) + strategy_decision enters; computes
per-symbol/per-grid metrics; writes JSON/Markdown. Read-only; 0 LLM.

Usage:
  python3 scripts/step4_grid_compare.py --a data --b data/live_fut_15m \
    --a-label 30m --b-label 15m --symbols BTCUSDT,XAUTUSDT \
    --from 2026-11-19T00:00:00Z --to 2026-12-19T00:00:00Z \
    --out-json research/step4/grid15m/pilot_30d_comparison.json \
    --out-md research/step4/grid15m/pilot_30d_comparison.md
"""
from __future__ import annotations

import argparse
import glob
import json
from pathlib import Path

from src.stages.common import parse_ts
from src.pipeline.data import load_system_config


def _audits(root: Path, sym: str, lo: int, hi: int):
    out = []
    for p in glob.glob(str(root / sym / "portfolio_outcome_audit" / "*.json")):
        a = json.loads(Path(p).read_text(encoding="utf-8"))
        ts = int(a.get("ts") or 0)
        if lo <= ts <= hi:
            out.append(a)
    return sorted(out, key=lambda a: int(a.get("ts") or 0))


def _decisions(root: Path, sym: str, lo: int, hi: int):
    out = []
    for p in glob.glob(str(root / sym / "strategy_decision" / "*.json")):
        d = json.loads(Path(p).read_text(encoding="utf-8"))
        ts = int(d.get("ts") or 0)
        if lo <= ts <= hi:
            out.append(d)
    return out


def metrics(rows, entries, total_decisions):
    rs = [float((a.get("outcome") or {}).get("pnl_r") or 0.0) for a in rows]
    n = len(rs); wins = [x for x in rs if x > 0]; losses = [x for x in rs if x <= 0]
    cum = 0.0; peak = 0.0; mdd = 0.0
    for x in rs:
        cum += x; peak = max(peak, cum); mdd = min(mdd, cum - peak)
    def _sum(k):
        return round(sum(float((a.get("outcome") or {}).get(k) or 0) for a in rows), 4)
    return {
        "total_decisions": total_decisions, "enter": entries, "resolved_n": n,
        "unresolved_enter": entries - n,
        "net_r": round(sum(rs), 4), "avg_r": round(sum(rs) / n, 4) if n else None,
        "win_rate": round(len(wins) / n, 4) if n else None,
        "pf": round(sum(wins) / abs(sum(losses)), 4) if losses and sum(losses) < 0 else None,
        "worst_r": round(min(rs), 4) if rs else None, "max_dd_r": round(mdd, 4),
        "gross_r": _sum("gross_r"), "fee_r": _sum("fee_r"),
        "tp": sum(1 for a in rows if (a.get("outcome") or {}).get("exit_reason") == "tp"),
        "sl": sum(1 for a in rows if (a.get("outcome") or {}).get("exit_reason") == "sl"),
        "timeout": sum(1 for a in rows if (a.get("outcome") or {}).get("exit_reason") == "timeout"),
        "fee_share_of_gross_pct": (round(100 * _sum("fee_r") / _sum("gross_r"), 1) if _sum("gross_r") > 0 else None),
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description="Compare Step4 grids from two artifact roots")
    ap.add_argument("--a", default="data"); ap.add_argument("--b", default="data/live_fut_15m")
    ap.add_argument("--a-label", default="30m"); ap.add_argument("--b-label", default="15m")
    ap.add_argument("--symbols", default="BTCUSDT,XAUTUSDT")
    ap.add_argument("--from", dest="ts_from", required=True); ap.add_argument("--to", dest="ts_to", required=True)
    ap.add_argument("--out-json", default=""); ap.add_argument("--out-md", default="")
    a = ap.parse_args(argv)
    cfg = load_system_config()
    lo = parse_ts(a.ts_from, cfg); hi = parse_ts(a.ts_to, cfg)
    out = {"window": {"from": lo, "to": hi, "from_iso": a.ts_from, "to_iso": a.ts_to},
           "a": {"root": a.a, "label": a.a_label}, "b": {"root": a.b, "label": a.b_label},
           "symbols": {}}
    for sym in [x.strip() for x in a.symbols.split(",") if x.strip()]:
        sym = sym.upper(); out["symbols"][sym] = {}
        for label, root, root_label in ((a.a_label, Path(a.a), a.a), (a.b_label, Path(a.b), a.b)):
            rows = _audits(root, sym, lo, hi); decs = _decisions(root, sym, lo, hi)
            entries = sum(1 for d in decs if (d.get("decision") or {}).get("action") == "enter")
            out["symbols"][sym][label] = {"root": root_label, **metrics(rows, entries, len(decs)),
                                          "audit_refs": [a_.get("key") for a_ in rows]}
    if a.out_json:
        p = Path(a.out_json); p.parent.mkdir(parents=True, exist_ok=True); p.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    if a.out_md:
        p = Path(a.out_md); p.parent.mkdir(parents=True, exist_ok=True)
        lines = ["# Grid comparison", "", f"window `{a.ts_from}` → `{a.ts_to}`", ""]
        for sym, per in out["symbols"].items():
            lines += [f"## {sym}", "", "| metric | " + " | ".join(per.keys()) + " |", "|---|" + "---|" * len(per)]
            keys = ["total_decisions", "enter", "resolved_n", "unresolved_enter", "net_r", "avg_r", "win_rate", "pf", "worst_r", "max_dd_r", "gross_r", "fee_r", "fee_share_of_gross_pct", "tp", "sl", "timeout"]
            for k in keys:
                lines.append("| " + k + " | " + " | ".join(str((per[label] or {}).get(k)) for label in per) + " |")
            lines.append("")
        p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
