#!/usr/bin/env python3
"""Daily Health Digest for BinaryStar Live operations.

Collects live loop status (via local Dashboard API), 24h & 7D live trade
performance, 24h Light Gate / LLM / fallback counts, recent error logs, and
disk / GC reclaimable space, then prints or sends a mobile-friendly HTML email.
"""
from __future__ import annotations

import argparse
import html as _html
import json
import os
import re
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT_DIR / ".env")

from src.audit.store import dedup_actual_audits, is_filled_audit, load_actual_audits  # noqa: E402
from src.evolution.telemetry import read_gate_events  # noqa: E402
from src.execution.live_presets import load_live_presets  # noqa: E402
from src.notifications.ops_digest_email import render_daily_digest_email, send_ops_email  # noqa: E402
from src.pipeline.data import load_system_config  # noqa: E402
from src.pipeline.llm_strategy.runner import list_runs  # noqa: E402
from src.pipeline.symbol_config import load_instruments  # noqa: E402
from src.store.paths import data_root_for  # noqa: E402
from src.utils.run_log import log_event, read_logs  # noqa: E402


def _clean_error_text(raw: Any, *, max_len: int = 160) -> str:
    """Collapse raw HTTP HTML error pages (e.g. Binance 500 CDN HTML) into clean single-line text."""
    s = str(raw or "").strip()
    if not s:
        return ""
    if "<html" in s.lower() or "<title" in s.lower() or "</" in s:
        code_m = re.match(r"^\(\s*(\d{3})\s*,", s)
        title_m = re.search(r"<title[^>]*>(.*?)</title>", s, flags=re.IGNORECASE | re.DOTALL)
        if title_m:
            title_txt = re.sub(r"\s+", " ", _html.unescape(title_m.group(1))).strip()
            s = f"HTTP {code_m.group(1)}: {title_txt}" if code_m else title_txt
        else:
            stripped = re.sub(r"<[^>]+>", " ", s)
            s = re.sub(r"\s+", " ", _html.unescape(stripped)).strip()
            if code_m:
                s = f"HTTP {code_m.group(1)}: {s}"
    else:
        s = re.sub(r"\s+", " ", s).strip()
    return s[:max_len]


def _dir_bytes(path: Path) -> int:
    total = 0
    if not path.exists():
        return 0
    for root, _dirs, files in os.walk(path):
        for fn in files:
            try:
                total += os.path.getsize(os.path.join(root, fn))
            except OSError:
                pass
    return total


def _summarize_actual_audits(audits: list[dict], *, since_ms: int) -> dict[str, Any]:
    rows = []
    for a in dedup_actual_audits(audits):
        if not is_filled_audit(a):
            continue
        o = a.get("outcome") or {}
        if str(o.get("mode") or "live").lower() != "live":
            continue
        ts = int(o.get("exit_ts") or a.get("ts") or 0)
        if ts >= since_ms:
            rows.append(o)
    n = len(rows)
    net_r = sum(float(o.get("pnl_r") or 0.0) for o in rows)
    net_usd = 0.0
    wins = 0
    tp_n = be_n = sl_n = manual_n = os_n = 0
    for o in rows:
        try:
            qty = float(o.get("qty") or 0.0)
            net = float(o.get("net") or 0.0)
            pnl_u = qty * net
        except (TypeError, ValueError):
            pnl_u = 0.0
        net_usd += pnl_u
        if float(o.get("pnl_r") or 0.0) > 0:
            wins += 1
        r = str(o.get("exit_reason") or "").lower()
        if r == "tp":
            tp_n += 1
        elif r == "be":
            be_n += 1
        elif r == "sl":
            sl_n += 1
        elif r == "manual":
            manual_n += 1
        if o.get("partial_done") or o.get("partial_exit") is not None or r == "be":
            os_n += 1
    return {
        "n": n,
        "net_r": round(net_r, 3),
        "net_usd": round(net_usd, 2),
        "win_pct": round(wins / n * 100.0, 1) if n else None,
        "one_shot_pct": round(os_n / n * 100.0, 1) if n else None,
        "tp_n": tp_n, "be_n": be_n, "sl_n": sl_n, "manual_n": manual_n,
    }


def collect_daily_snapshot(
    *,
    dashboard_url: str = "http://127.0.0.1:8123",
    keep_days: int = 180,
) -> dict[str, Any]:
    cfg = load_system_config()
    root = data_root_for(cfg)
    now_ms = int(time.time() * 1000)
    since_24h = now_ms - 86_400_000
    since_7d = now_ms - 7 * 86_400_000
    expected_syms = list(load_instruments().keys())
    try:
        presets_syms = (load_live_presets(cfg, symbols=expected_syms).get("symbols") or {})
    except Exception:  # noqa: BLE001
        presets_syms = {}

    # 1) Query live Dashboard status
    dash_ok = False
    sessions: dict[str, dict] = {}
    alerts: list[str] = []
    try:
        with urllib.request.urlopen(f"{dashboard_url.rstrip('/')}/api/live", timeout=6) as r:
            payload = json.loads(r.read().decode("utf-8"))
        dash_ok = True
        sessions = payload.get("sessions") or {}
    except Exception as exc:  # noqa: BLE001
        alerts.append(f"Dashboard unreachable ({dashboard_url}): {type(exc).__name__}: {str(exc)[:120]}")

    # 2) Per-symbol status, 24h gate & LLM counts, and deduplicated live actual audits
    all_actual: list[dict] = load_actual_audits(
        expected_syms, cfg, include_live=True, include_paper=False, include_unfilled=False, with_bars=False
    )
    sym_rows: list[dict[str, Any]] = []
    hits_24h = misses_24h = cd_24h = llm_24h = fb_24h = 0
    equities: list[float] = []

    _NORMAL_BUSY_BLOCKS = {"open", "pending"}
    for sym in expected_syms:
        s = sessions.get(sym) or {}
        is_enabled = bool((presets_syms.get(sym) or {}).get("enabled", True))
        running = bool(s.get("running"))
        blocked = str(s.get("blocked") or "")
        is_fault_block = bool(blocked) and blocked.lower() not in _NORMAL_BUSY_BLOCKS
        last_err = _clean_error_text(s.get("last_error") or "", max_len=120)
        eq_val = s.get("equity_usdt")
        if eq_val is not None and float(eq_val) > 0:
            equities.append(float(eq_val))
        if dash_ok:
            if is_enabled and not running:
                alerts.append(f"{sym}: live loop NOT running")
            if is_fault_block:
                alerts.append(f"{sym}: runner blocked={blocked}")
            if last_err:
                alerts.append(f"{sym}: last_error={last_err[:120]}")

        ge = [e for e in read_gate_events(sym, cfg=cfg) if int(e.get("cutoff_ms") or e.get("ts_ms") or 0) >= since_24h]
        s_hits = sum(1 for e in ge if e.get("outcome") == "hit")
        s_miss = sum(1 for e in ge if e.get("outcome") == "miss")
        s_cd = sum(1 for e in ge if e.get("outcome") == "cooldown")
        hits_24h += s_hits
        misses_24h += s_miss
        cd_24h += s_cd

        runs_24 = [r for r in list_runs(sym, cfg) if int(r.get("decision_as_of_ms") or 0) >= since_24h]
        s_llm = len(runs_24)
        s_fb = sum(1 for r in runs_24 if bool((r.get("model") or {}).get("fallback_used")))
        llm_24h += s_llm
        fb_24h += s_fb

        sym_rows.append({
            "symbol": sym,
            "enabled": is_enabled,
            "running": running,
            "blocked": blocked,
            "last_error": last_err,
            "has_position": bool(s.get("position")),
            "has_pending": bool(s.get("pending")),
            "gate_hits_24h": s_hits,
            "llm_calls_24h": s_llm,
        })

    # 3) Recent 24h logs summary
    logs_raw = read_logs(limit=5000)
    logs_24 = []
    for r in logs_raw:
        raw_ts = r.get("ts")
        if isinstance(raw_ts, str) and raw_ts:
            try:
                if int(datetime.fromisoformat(raw_ts).timestamp() * 1000) < since_24h:
                    continue
            except ValueError:
                pass
        logs_24.append(r)
    err_rows = [r for r in logs_24 if str(r.get("level") or "").lower() == "error"]
    warn_rows = [r for r in logs_24 if str(r.get("level") or "").lower() == "warn"]
    top_errors: list[str] = []
    seen_e: set[str] = set()
    for r in err_rows:
        err_txt = _clean_error_text(r.get("error") or r.get("reason") or "")
        sym_txt = str(r.get("symbol") or "").strip()
        parts_e = [f"[{r.get('component')}/{r.get('event')}]"]
        if sym_txt:
            parts_e.append(sym_txt)
        if err_txt:
            parts_e.append(err_txt)
        msg = " ".join(parts_e)
        if msg not in seen_e:
            seen_e.add(msg)
            top_errors.append(msg)
        if len(top_errors) >= 5:
            break
    if len(err_rows) >= 10:
        alerts.append(f"High 24h error count in app.jsonl: {len(err_rows)} errors")

    # 4) Disk & GC dry-run preview
    gc_reclaim_files = 0
    gc_reclaim_bytes = 0
    try:
        import scripts.data_gc as data_gc
        rep = data_gc.run_data_gc(root, keep_days=keep_days, execute=False)
        totals = rep.get("totals") or {}
        if isinstance(totals, dict):
            gc_reclaim_files = int(totals.get("reclaimable_files") or 0)
            gc_reclaim_bytes = int(totals.get("reclaimable_bytes") or 0)
    except Exception:  # noqa: BLE001
        pass

    return {
        "generated_local": datetime.now().astimezone().strftime("%Y-%m-%d %H:%M %Z"),
        "dashboard_reachable": dash_ok,
        "alerts": alerts,
        "equity_usdt": round(sum(equities) / len(equities), 2) if equities else None,
        "symbols": sym_rows,
        "perf_24h": _summarize_actual_audits(all_actual, since_ms=since_24h),
        "perf_7d": _summarize_actual_audits(all_actual, since_ms=since_7d),
        "gate_24h": {
            "hits": hits_24h, "misses": misses_24h, "cooldowns": cd_24h,
            "llm_calls": llm_24h, "fallback_calls": fb_24h,
        },
        "errors_24h": {
            "error_count": len(err_rows),
            "warn_count": len(warn_rows),
            "top_errors": top_errors,
        },
        "disk": {
            "total_bytes": _dir_bytes(root),
            "gc_keep_days": keep_days,
            "gc_reclaim_files": gc_reclaim_files,
            "gc_reclaim_bytes": gc_reclaim_bytes,
        },
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="BinaryStar Daily Health Digest")
    ap.add_argument("--dashboard-url", default="http://127.0.0.1:8123")
    ap.add_argument("--keep-days", type=int, default=180)
    ap.add_argument("--send-email", action="store_true", help="Send digest via configured SMTP")
    ap.add_argument("--preview", action="store_true", help="Prefix subject with [PREVIEW]")
    ap.add_argument("--out-html", default="", help="Optional path to save rendered HTML preview")
    args = ap.parse_args(argv)

    snap = collect_daily_snapshot(dashboard_url=args.dashboard_url, keep_days=args.keep_days)
    subject, text_body, html_body = render_daily_digest_email(snap)
    if args.preview:
        subject = "[PREVIEW] " + subject
    if args.out_html:
        Path(args.out_html).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out_html).write_text(html_body, encoding="utf-8")
    print(subject)
    print("-" * 60)
    print(text_body)
    if args.send_email:
        ok = send_ops_email(subject, text_body, html_body, event_name="daily_digest_sent")
        log_event("job", "ops_daily_digest", sent=ok, alerts=len(snap["alerts"]),
                  dashboard_reachable=snap["dashboard_reachable"])
        print(f"\nEmail sent: {ok}")
        return 0 if ok else 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
