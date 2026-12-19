#!/usr/bin/env python3
"""Query structured logs for a flow/run/execution (read-only, no secrets).

Examples:
  python3 scripts/log_query.py --flow req_20261219T... --limit 200
  python3 scripts/log_query.py --run_id paper_... --json
  python3 scripts/log_query.py --execution-ref ex_... 
  python3 scripts/log_query.py --symbol XAUTUSDT --since-minutes 30 --level error
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timedelta, timezone

from src.utils.run_log import read_logs


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="Query data/logs/app.jsonl by flow/run/execution")
    ap.add_argument("--flow", default="", help="flow_id / request_id")
    ap.add_argument("--run", dest="run_id", default="")
    ap.add_argument("--execution-ref", default="")
    ap.add_argument("--symbol", default="")
    ap.add_argument("--component", default="")
    ap.add_argument("--event", default="")
    ap.add_argument("--level", default="")
    ap.add_argument("--q", default="")
    ap.add_argument("--since-minutes", type=int, default=0)
    ap.add_argument("--limit", type=int, default=300)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    logs = read_logs(component=a.component or None, symbol=a.symbol or None,
                     level=a.level or None, limit=5000, q=a.q or None, event=a.event or None,
                     flow_id=a.flow or None, run_id=a.run_id or None)
    if a.execution_ref:
        logs = [r for r in logs if r.get("execution_ref") == a.execution_ref]
    if a.since_minutes:
        cutoff = datetime.now(timezone.utc) - timedelta(minutes=a.since_minutes)
        out = []
        for r in logs:
            try:
                if datetime.fromisoformat(str(r.get("ts")).replace("Z", "+00:00")) >= cutoff:
                    out.append(r)
            except Exception:
                pass
        logs = out
    logs = logs[:a.limit]
    if a.json:
        print(json.dumps(logs, ensure_ascii=False, indent=1))
        return
    for r in logs:
        flow = r.get("flow_id") or r.get("run_id") or r.get("request_id") or "-"
        extra = {k: v for k, v in r.items() if k not in ("ts", "level", "component", "event")}
        print(f"{r.get('ts','')} {r.get('level','info'):5} {r.get('component',''):24} {r.get('event',''):20} {flow} | {json.dumps(extra, ensure_ascii=False)[:500]}")


if __name__ == "__main__":
    main()
