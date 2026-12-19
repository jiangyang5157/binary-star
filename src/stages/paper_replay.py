"""CLI: run a deterministic paper replay of Step4 decisions through the new execution core."""
from __future__ import annotations

import argparse
import json
from typing import Optional

from src.execution.paper_replay import run_paper_replay
from src.pipeline.data import load_system_config
from src.stages import common
from src.utils.env_switch import add_switch_args, apply_switch_args


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="paper_replay — paper execution of Step4 selected decisions (0 LLM, no real orders)")
    ap.add_argument("symbol", help="如 BTC / XAUT")
    ap.add_argument("--ts-from", default=None, help="ms/ISO; default = earliest decision ts")
    ap.add_argument("--ts-to", default=None, help="ms/ISO; default = last bar")
    ap.add_argument("--no-audit", action="store_true")
    ap.add_argument("--keep-existing", action="store_true", help="append to existing paper ledger (not a fresh replay)")
    add_switch_args(ap)
    args = ap.parse_args(argv)
    try:
        apply_switch_args(args)
    except Exception as e:  # noqa: BLE001
        ap.error(f"timeframe/data-root 无效: {e}")
    cfg = load_system_config()
    lo = common.parse_ts(args.ts_from, cfg) if args.ts_from else None
    hi = common.parse_ts(args.ts_to, cfg) if args.ts_to else None
    st = run_paper_replay(args.symbol, cfg, ts_from=lo, ts_to=hi, write_audit=not args.no_audit,
                          fresh=not args.keep_existing)
    print(json.dumps({k: v for k, v in st.items() if k not in ("execution_refs", "runner", "audit")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
