#!/usr/bin/env python3
"""Run a read-only BinaryStar Evolution Cycle: diagnostics + 0-LLM A/B proposals + report.

Persists cycle artifacts under `<DATA_ROOT>/evolution/<cycle_id>/`:
  - `report.md`      : human-readable scorecard, 7-dim attribution, leak, MFE & proposals
  - `snapshot.json`  : structured metrics snapshot (no raw klines)
  - `proposals.json` : machine-executable YAML patch proposals with 0-LLM A/B proofs

Strictly read-only against configs and live trading — to apply any proposal, use:
  python3 scripts/evolution_apply.py <cycle_id> <proposal_id> [--execute]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import List, Optional

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.evolution.analyzer import run_evolution_analysis  # noqa: E402
from src.evolution.proposals import generate_proposals  # noqa: E402
from src.evolution.report import generate_readonly_llm_review, render_markdown_report  # noqa: E402
from src.pipeline.data import load_system_config  # noqa: E402
from src.pipeline.symbol_config import load_instruments  # noqa: E402
from src.stages.llm_outcome_audit import audit_all_symbols as audit_llm_all  # noqa: E402
from src.store.paths import data_root_for  # noqa: E402


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Run BinaryStar Evolution Layer diagnostics & 0-LLM A/B proposals.")
    ap.add_argument("--symbol", action="append", default=None, help="Filter symbol (repeatable; defaults to all configured)")
    ap.add_argument("--days", type=float, default=None, help="Lookback window in days (default: all history)")
    ap.add_argument("--min-sample-n", type=int, default=15, help="Sample-size guardrail threshold (default: 15)")
    ap.add_argument("--min-delta-r", type=float, default=0.5, help="Min 0-LLM A/B Net R lift to emit proposal (default: 0.5)")
    ap.add_argument("--no-paper", action="store_true", help="Exclude Paper Live trades from actuals")
    ap.add_argument("--no-refresh-audits", action="store_true", help="Skip auto-refreshing counterfactual llm_outcome_audit before analysis")
    ap.add_argument("--with-llm-review", action="store_true", help="Append optional read-only LLM quant reviewer notes")
    ap.add_argument("--no-save", action="store_true", help="Do not save artifacts under <DATA_ROOT>/evolution/")
    ap.add_argument("--print-report", action="store_true", help="Print full Markdown report to stdout")
    ap.add_argument("--json", action="store_true", help="Print JSON output to stdout")
    args = ap.parse_args(argv)

    cfg = load_system_config()
    sym_list = [str(s).upper() for s in (args.symbol or sorted(load_instruments().keys()))]
    if not args.no_refresh_audits:
        audit_llm_all(sym_list, cfg, write=True, log=False)
    snapshot = run_evolution_analysis(
        cfg,
        symbols=sym_list,
        days=args.days,
        min_sample_n=args.min_sample_n,
        include_paper=not args.no_paper,
    )
    proposals = generate_proposals(snapshot, cfg, min_delta_r=args.min_delta_r)

    llm_review = None
    if args.with_llm_review:
        llm_review = generate_readonly_llm_review(snapshot, proposals)

    report_md = render_markdown_report(snapshot, proposals, llm_review=llm_review)

    # Strip internal runtime caches before persisting / serializing
    public_snapshot = {k: v for k, v in snapshot.items() if k != "_internal"}
    cycle_dir: Optional[Path] = None
    if not args.no_save:
        cycle_dir = data_root_for(cfg) / "evolution" / snapshot["cycle_id"]
        cycle_dir.mkdir(parents=True, exist_ok=True)
        (cycle_dir / "snapshot.json").write_text(
            json.dumps(public_snapshot, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        (cycle_dir / "proposals.json").write_text(
            json.dumps({"cycle_id": snapshot["cycle_id"], "proposals": proposals}, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        (cycle_dir / "report.md").write_text(report_md, encoding="utf-8")

    if args.json:
        print(json.dumps({
            "cycle_id": snapshot["cycle_id"],
            "saved_dir": str(cycle_dir) if cycle_dir else None,
            "snapshot": public_snapshot,
            "proposals": proposals,
            "llm_review": llm_review,
        }, indent=2, ensure_ascii=False))
        return 0

    if args.print_report:
        print(report_md)
        return 0

    s = public_snapshot["summary"]
    al, cf = s["actual_live"], s["llm_counterfactual"]
    leak = public_snapshot["execution_leak"]
    ready_n = sum(1 for p in proposals if p["status"] == "ready")
    print(f"=== Evolution Cycle {snapshot['cycle_id']} (gen={public_snapshot['active_fingerprint']['gen_id']}) ===")
    print(
        f"Runs: {s['llm_runs_ok']} ok (HOLD={s['hold_n']}, LIMIT={s['limit_n']}, MARKET={s['market_n']}, "
        f"GuardBlocked={s['hard_guard_blocked_n']})"
    )
    print(
        f"Actual Live : n={al['n']} [{al['status']}] Net={al['net_r']:+.3f}R "
        f"Win={(al['win_rate']*100 if al['win_rate'] is not None else 0):.1f}% MaxDD={al['max_dd_r']:.2f}R"
    )
    print(
        f"LLM Audit   : n={cf['n']} [{cf['status']}] Net={cf['net_r']:+.3f}R "
        f"Win={(cf['win_rate']*100 if cf['win_rate'] is not None else 0):.1f}% MaxDD={cf['max_dd_r']:.2f}R"
    )
    print(
        f"Exec Leak   : paired={leak['paired_count']} leak={leak['total_leak_r']:+.3f}R "
        f"manual_n={leak['manual_interventions']['count']} "
        f"(manual_delta={leak['manual_interventions']['net_delta_vs_hold_to_end_r']:+.3f}R)"
    )
    print(f"Proposals   : {len(proposals)} total ({ready_n} READY, {len(proposals) - ready_n} ADVISORY_LOW_SAMPLE)")
    for p in proposals:
        ab = p.get("ab_proof") or {}
        print(
            f"  - [{p['status'].upper()}] {p['id']} ({p['layer']}): {p['title']} "
            f"| delta={ab.get('delta_net_r'):+.3f}R (n={p['sample_n']})"
        )
    if cycle_dir:
        print(f"Saved report: {cycle_dir / 'report.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
