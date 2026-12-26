#!/usr/bin/env python3
"""Weekly automated Data GC runner for BinaryStar.

Invokes `scripts/data_gc.py` with safe retention defaults (180 days, 24h mtime
guard, hard-protected history/ledgers/LLM runs/audits), logs the summary to
`app.jsonl`, and optionally emails a concise HTML report.
"""
from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT_DIR / ".env")

import scripts.data_gc as data_gc  # noqa: E402
from src.notifications.ops_digest_email import render_weekly_gc_email, send_ops_email  # noqa: E402
from src.pipeline.data import load_system_config  # noqa: E402
from src.store.paths import data_root_for  # noqa: E402
from src.utils.run_log import log_event  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="BinaryStar Weekly Data GC")
    ap.add_argument("--keep-days", type=int, default=180)
    ap.add_argument("--dry-run", action="store_true", help="Report only without deleting files")
    ap.add_argument("--send-email", action="store_true", help="Email summary after GC")
    args = ap.parse_args(argv)

    cfg = load_system_config()
    root = data_root_for(cfg)
    execute = not args.dry_run
    raw = data_gc.run_data_gc(root, keep_days=args.keep_days, execute=execute)
    totals = raw.get("totals") or {}
    cats = raw.get("categories") or {}
    del_files = int(totals.get("deleted_files" if execute else "reclaimable_files") or 0) if isinstance(totals, dict) else 0
    del_bytes = int(totals.get("deleted_bytes" if execute else "reclaimable_bytes") or 0) if isinstance(totals, dict) else 0
    kept_files = int(totals.get("kept_files") or 0) if isinstance(totals, dict) else 0
    kept_bytes = int(totals.get("kept_bytes") or 0) if isinstance(totals, dict) else 0
    errors: list[str] = []
    if isinstance(cats, dict):
        for c in cats.values():
            if isinstance(c, dict):
                errors.extend(c.get("errors") or [])

    report = {
        "generated_local": datetime.now().astimezone().strftime("%Y-%m-%d %H:%M %Z"),
        "keep_days": args.keep_days,
        "execute": execute,
        "deleted_files": del_files,
        "deleted_bytes": del_bytes,
        "kept_files": kept_files,
        "kept_bytes": kept_bytes,
        "errors": errors,
    }
    log_event(
        "job", "ops_weekly_gc",
        level=("warn" if errors else None),
        execute=execute, keep_days=args.keep_days,
        deleted_files=del_files, deleted_bytes=del_bytes,
        kept_files=kept_files, error_count=len(errors),
    )
    subject, text_body, html_body = render_weekly_gc_email(report)
    print(subject)
    print("-" * 60)
    print(text_body)
    if args.send_email:
        ok = send_ops_email(subject, text_body, html_body, event_name="weekly_gc_email_sent")
        print(f"\nEmail sent: {ok}")
        return 0 if (ok and not errors) else 1
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
