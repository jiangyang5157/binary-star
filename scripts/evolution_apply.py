#!/usr/bin/env python3
"""Human-gated YAML Patch Applier & Rollback CLI for BinaryStar Evolution Proposals.

Defaults strictly to `--dry-run` (prints exact unified diff + runs config validation).
Pass `--execute` to apply, snapshot, and log a new Generation to `evolution/generations.jsonl`.

Usage:
  python3 scripts/evolution_apply.py --list [cycle_id]
  python3 scripts/evolution_apply.py --history
  python3 scripts/evolution_apply.py <cycle_id> <proposal_id> [--force-low-sample] [--execute]
  python3 scripts/evolution_apply.py --rollback <apply_id> [--execute]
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

from src.evolution.applier import apply_proposal, list_generations, rollback_generation  # noqa: E402
from src.pipeline.data import load_system_config  # noqa: E402
from src.store.paths import data_root_for  # noqa: E402


def _evolution_root() -> Path:
    return data_root_for(load_system_config()) / "evolution"


def _latest_cycle_id(evo_root: Path) -> Optional[str]:
    if not evo_root.is_dir():
        return None
    dirs = sorted(d.name for d in evo_root.iterdir() if d.is_dir() and d.name.startswith("evo_"))
    return dirs[-1] if dirs else None


def _load_cycle_proposals(evo_root: Path, cycle_id: str) -> List[dict]:
    p = evo_root / cycle_id / "proposals.json"
    if not p.is_file():
        raise FileNotFoundError(f"proposals.json not found for cycle {cycle_id!r}: {p}")
    data = json.loads(p.read_text(encoding="utf-8"))
    return list(data.get("proposals") or [])


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Preview, apply, or rollback BinaryStar Evolution YAML proposals.")
    ap.add_argument("cycle_id", nargs="?", default=None, help="Evolution cycle ID (e.g. evo_20261227T010000Z or 'latest')")
    ap.add_argument("proposal_id", nargs="?", default=None, help="Proposal ID from proposals.json")
    ap.add_argument("--list", action="store_true", help="List proposals in the latest or specified cycle")
    ap.add_argument("--history", action="store_true", help="Show applied/rolled-back generation ledger")
    ap.add_argument("--rollback", default=None, help="Rollback a previously applied generation by apply_id")
    ap.add_argument("--force-low-sample", action="store_true", help="Allow applying advisory_low_sample proposals")
    ap.add_argument("--execute", action="store_true", help="Actually write config YAML (default: dry-run)")
    args = ap.parse_args(argv)

    evo_root = _evolution_root()

    if args.history:
        gens = list_generations()
        if not gens:
            print("No applied evolution generations yet.")
            return 0
        for g in gens:
            ev = str(g.get("event") or "apply").upper()
            aid = g.get("apply_id") or g.get("rollback_of")
            bf = (g.get("before_fingerprint") or {}).get("gen_id")
            af = (g.get("after_fingerprint") or {}).get("gen_id")
            print(f"{g.get('applied_at','')} | {ev:8s} | {aid} | {g.get('target_file')} | {bf} -> {af} | {g.get('proposal_id','')}")
        return 0

    if args.rollback:
        res = rollback_generation(args.rollback, execute=args.execute)
        print(f"=== Rollback [{res['mode'].upper()}] of {res['rollback_of']} ({res['target_file']}) ===")
        if res.get("diff"):
            print(res["diff"])
        if res["mode"] == "execute":
            print(f"Restored! {res['before_fingerprint']['gen_id']} -> {res['after_fingerprint']['gen_id']}")
        return 0

    if args.list:
        cid = args.cycle_id if (args.cycle_id and args.cycle_id != "latest") else _latest_cycle_id(evo_root)
        if not cid:
            print("No evolution cycles found yet. Run `python3 scripts/evolution_run.py` first.")
            return 0
        props = _load_cycle_proposals(evo_root, cid)
        print(f"=== Proposals in {cid} ({len(props)}) ===")
        for p in props:
            ab = p.get("ab_proof") or {}
            print(
                f"  [{p['status'].upper():19s}] {p['id']:28s} | {p['layer']:9s} | "
                f"delta={ab.get('delta_net_r'):+.3f}R | n={p['sample_n']} | {p['title']}"
            )
        return 0

    if not args.cycle_id or not args.proposal_id:
        ap.print_help()
        return 2

    cid = _latest_cycle_id(evo_root) if args.cycle_id == "latest" else args.cycle_id
    if not cid:
        print("ERROR: No evolution cycles found.", file=sys.stderr)
        return 1

    props = _load_cycle_proposals(evo_root, cid)
    prop = next((p for p in props if p.get("id") == args.proposal_id), None)
    if prop is None:
        print(f"ERROR: Proposal {args.proposal_id!r} not found in cycle {cid!r}.", file=sys.stderr)
        return 1

    res = apply_proposal(
        prop,
        cycle_id=cid,
        execute=args.execute,
        force_low_sample=args.force_low_sample,
    )
    print(f"=== Evolution Apply [{res['mode'].upper()}] {res['proposal_id']} -> {res['target_file']} ===")
    print(res.get("diff") or "(no diff)")
    if res["mode"] == "execute":
        print(
            f"Applied as {res['apply_id']} | generation {res['before_fingerprint']['gen_id']} -> "
            f"{res['after_fingerprint']['gen_id']} | snapshot: {res['snapshot_file']}"
        )
        print(f"Rollback command: python3 scripts/evolution_apply.py --rollback {res['apply_id']} --execute")
    else:
        print("Validation passed (DRY-RUN — no files changed). Pass --execute to apply.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
