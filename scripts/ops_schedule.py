#!/usr/bin/env python3
"""Manage macOS launchd scheduled jobs for BinaryStar automated ops.

Jobs installed under ~/Library/LaunchAgents/:
  1) com.binarystar.daily-digest  — Daily at 08:30 local time (Daily Health Digest email)
  2) com.binarystar.weekly-gc     — Every Sunday 04:00 local time (180d safe Data GC + email)
"""
from __future__ import annotations

import argparse
import os
import plistlib
import subprocess
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
AGENTS_DIR = Path.home() / "Library" / "LaunchAgents"
DAILY_LABEL = "com.binarystar.daily-digest"
WEEKLY_LABEL = "com.binarystar.weekly-gc"


def _log_dir() -> Path:
    if str(ROOT_DIR) not in sys.path:
        sys.path.insert(0, str(ROOT_DIR))
    from src.utils.path_utils import data_root
    d = data_root() / "logs"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _build_plist(label: str, script_rel: str, args: list[str], calendar: dict) -> dict:
    log_dir = _log_dir()
    return {
        "Label": label,
        "ProgramArguments": [sys.executable, str(ROOT_DIR / script_rel), *args],
        "WorkingDirectory": str(ROOT_DIR),
        "StartCalendarInterval": calendar,
        "StandardOutPath": str(log_dir / f"{label}.stdout.log"),
        "StandardErrorPath": str(log_dir / f"{label}.stderr.log"),
        "RunAtLoad": False,
        "EnvironmentVariables": {
            "PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"),
            "PYTHONUNBUFFERED": "1",
        },
    }


def _launchctl(*cmd: str) -> subprocess.CompletedProcess:
    return subprocess.run(["launchctl", *cmd], capture_output=True, text=True, check=False)


def install_jobs(*, daily_hour: int = 8, daily_minute: int = 30,
                 gc_weekday: int = 0, gc_hour: int = 4, keep_days: int = 180) -> int:
    AGENTS_DIR.mkdir(parents=True, exist_ok=True)
    uid = os.getuid()
    specs = [
        (
            DAILY_LABEL,
            _build_plist(
                DAILY_LABEL,
                "scripts/ops_daily_digest.py",
                ["--keep-days", str(keep_days), "--send-email"],
                {"Hour": int(daily_hour), "Minute": int(daily_minute)},
            ),
        ),
        (
            WEEKLY_LABEL,
            _build_plist(
                WEEKLY_LABEL,
                "scripts/ops_weekly_gc.py",
                ["--keep-days", str(keep_days), "--send-email"],
                {"Weekday": int(gc_weekday), "Hour": int(gc_hour), "Minute": 0},
            ),
        ),
    ]
    for label, plist_obj in specs:
        plist_path = AGENTS_DIR / f"{label}.plist"
        _launchctl("bootout", f"gui/{uid}", str(plist_path))
        with plist_path.open("wb") as fh:
            plistlib.dump(plist_obj, fh)
        res = _launchctl("bootstrap", f"gui/{uid}", str(plist_path))
        if res.returncode != 0:
            # Fallback for older macOS launchctl load semantics
            res2 = _launchctl("load", "-w", str(plist_path))
            if res2.returncode != 0:
                print(f"ERROR installing {label}: {res.stderr.strip()} | {res2.stderr.strip()}")
                return 1
        print(f"INSTALLED {label} -> {plist_path}")
    return 0


def uninstall_jobs() -> int:
    uid = os.getuid()
    for label in (DAILY_LABEL, WEEKLY_LABEL):
        plist_path = AGENTS_DIR / f"{label}.plist"
        _launchctl("bootout", f"gui/{uid}", str(plist_path))
        _launchctl("unload", "-w", str(plist_path))
        if plist_path.exists():
            plist_path.unlink()
            print(f"REMOVED {label} ({plist_path})")
        else:
            print(f"NOT INSTALLED {label}")
    return 0


def status_jobs() -> int:
    uid = os.getuid()
    for label in (DAILY_LABEL, WEEKLY_LABEL):
        plist_path = AGENTS_DIR / f"{label}.plist"
        exists = plist_path.is_file()
        res = _launchctl("print", f"gui/{uid}/{label}")
        loaded = res.returncode == 0
        cal = ""
        if exists:
            try:
                with plist_path.open("rb") as fh:
                    obj = plistlib.load(fh)
                cal = f" schedule={obj.get('StartCalendarInterval')}"
            except Exception:  # noqa: BLE001
                pass
        print(f"{label}: plist={'yes' if exists else 'no'} loaded={'yes' if loaded else 'no'}{cal}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Manage BinaryStar macOS launchd ops schedules")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p_ins = sub.add_parser("install", help="Install/update daily digest + weekly GC launchd jobs")
    p_ins.add_argument("--daily-hour", type=int, default=8)
    p_ins.add_argument("--daily-minute", type=int, default=30)
    p_ins.add_argument("--gc-weekday", type=int, default=0, help="0=Sunday .. 6=Saturday")
    p_ins.add_argument("--gc-hour", type=int, default=4)
    p_ins.add_argument("--keep-days", type=int, default=180)
    sub.add_parser("uninstall", help="Unload and remove launchd jobs")
    sub.add_parser("status", help="Show current launchd status")
    args = ap.parse_args(argv)
    if args.cmd == "install":
        return install_jobs(
            daily_hour=args.daily_hour, daily_minute=args.daily_minute,
            gc_weekday=args.gc_weekday, gc_hour=args.gc_hour, keep_days=args.keep_days,
        )
    if args.cmd == "uninstall":
        return uninstall_jobs()
    return status_jobs()


if __name__ == "__main__":
    raise SystemExit(main())
