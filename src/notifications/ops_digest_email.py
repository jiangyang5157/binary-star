"""Obsidian Dark HUD HTML & plain-text renderers for Daily Health Digest and Weekly GC emails."""
from __future__ import annotations

import html as _html
from typing import Any

from src.notifications.order_email import (
    _MONO_FONT,
    _fmt_num,
    _fmt_usd,
    _send_sync,
    email_configured,
)
from src.notifications.trade_lifecycle_email import _hero_kpi_strip, _kv_table, _wrap_html
from src.utils.run_log import log_event


def _fmt_mb(num_bytes: int | float) -> str:
    b = max(0.0, float(num_bytes or 0.0))
    if b >= 1024 ** 3:
        return f"{b / (1024 ** 3):.2f} GB"
    return f"{b / (1024 ** 2):.1f} MB"


def render_daily_digest_email(snapshot: dict[str, Any]) -> tuple[str, str, str]:
    """Pure renderer for Daily Health Digest -> (subject, text_body, html_body)."""
    h = _html.escape
    alerts: list[str] = list(snapshot.get("alerts") or [])
    healthy = len(alerts) == 0
    tag = "OK" if healthy else "ALERT"
    gen_local = str(snapshot.get("generated_local") or "")
    dash_ok = bool(snapshot.get("dashboard_reachable"))
    symbols: list[dict[str, Any]] = list(snapshot.get("symbols") or [])
    active_syms = [s for s in symbols if s.get("enabled", True)]
    disabled_syms = [s for s in symbols if not s.get("enabled", True)]
    running_n = sum(1 for s in active_syms if s.get("running"))
    total_n = len(active_syms)
    eq = snapshot.get("equity_usdt")
    eq_str = _fmt_usd(float(eq)) if eq is not None else "—"

    p24 = snapshot.get("perf_24h") or {}
    p7 = snapshot.get("perf_7d") or {}
    g24 = snapshot.get("gate_24h") or {}
    disk = snapshot.get("disk") or {}
    errs = snapshot.get("errors_24h") or {}

    if healthy:
        subject = f"[OK] BinaryStar Daily Digest · {running_n}/{total_n} Live · {eq_str}"
    else:
        subject = f"[ALERT] BinaryStar Daily Digest · {len(alerts)} issue(s) · {running_n}/{total_n} Live"

    pnl24_usd = float(p24.get("net_usd") or 0.0)
    pnl24_r = float(p24.get("net_r") or 0.0)
    preheader = (
        f"Equity {eq_str} · 24h {_fmt_usd(pnl24_usd, signed=True)} ({pnl24_r:+.2f}R, {int(p24.get('n') or 0)} trades) · "
        f"Gate {int(g24.get('hits') or 0)} hits / {int(g24.get('llm_calls') or 0)} LLM · "
        f"Disk {_fmt_mb(disk.get('total_bytes') or 0)}"
    )

    # Plain-text version
    tlines = [
        f"BINARYSTAR DAILY HEALTH DIGEST — [{tag}]",
        f"Generated: {gen_local}",
        f"Dashboard: {'ONLINE' if dash_ok else 'OFFLINE'} | Live Loops: {running_n}/{total_n} | Equity: {eq_str}",
        "",
    ]
    if alerts:
        tlines.append("ALERTS:")
        for a in alerts:
            tlines.append(f"  ! {a}")
        tlines.append("")
    _normal_busy = {"open", "pending"}
    tlines.append("LIVE LOOPS:")
    for s in active_syms:
        blk = str(s.get("blocked") or "")
        is_fault_blk = bool(blk) and blk.lower() not in _normal_busy
        st = "LIVE" if s.get("running") else "STOPPED"
        if is_fault_blk:
            st = f"BLOCKED({blk})"
        elif s.get("last_error"):
            st = "ERROR"
        pos = "OPEN" if s.get("has_position") else ("PENDING" if s.get("has_pending") else "flat")
        tlines.append(
            f"  {s['symbol']:<8} {st:<10} pos={pos:<7} gate_hit={s.get('gate_hits_24h', 0)} llm={s.get('llm_calls_24h', 0)}"
            + (f" err={s['last_error']}" if s.get("last_error") else "")
        )
    if disabled_syms:
        tlines.append("  Disabled (UI toggle): " + ", ".join(str(s["symbol"]) for s in disabled_syms))
    tlines += [
        "",
        f"24H LIVE PERFORMANCE: n={p24.get('n', 0)} net={_fmt_usd(pnl24_usd, signed=True)} ({pnl24_r:+.2f}R) "
        f"TP/BE/SL={p24.get('tp_n', 0)}/{p24.get('be_n', 0)}/{p24.get('sl_n', 0)}",
        f"7D  LIVE PERFORMANCE: n={p7.get('n', 0)} net={_fmt_usd(float(p7.get('net_usd') or 0.0), signed=True)} "
        f"({float(p7.get('net_r') or 0.0):+.2f}R) win={_fmt_num(p7.get('win_pct'), 1)}%",
        "",
        f"24H PIPELINE: Gate hits={g24.get('hits', 0)} miss={g24.get('misses', 0)} cd={g24.get('cooldowns', 0)} | "
        f"LLM calls={g24.get('llm_calls', 0)} fallback={g24.get('fallback_calls', 0)} | "
        f"Errors={errs.get('error_count', 0)} Warns={errs.get('warn_count', 0)}",
        f"DISK: {_fmt_mb(disk.get('total_bytes') or 0)} total | "
        f"GC reclaimable (>{disk.get('gc_keep_days', 180)}d): {disk.get('gc_reclaim_files', 0)} files ({_fmt_mb(disk.get('gc_reclaim_bytes') or 0)})",
    ]
    if errs.get("top_errors"):
        tlines.append("")
        tlines.append("RECENT ERRORS (24H):")
        for e in errs["top_errors"]:
            tlines.append(f"  - {e}")

    # Obsidian Dark HUD HTML version
    badge_bg = "#063b2d" if healthy else "#3c1218"
    badge_fg = "#34d399" if healthy else "#f87171"
    badge_bd = "#0d684f" if healthy else "#7f1d28"
    pnl7_usd = float(p7.get("net_usd") or 0.0)
    pnl7_r = float(p7.get("net_r") or 0.0)
    loops_sub = (
        f"{len(disabled_syms)} disabled" if disabled_syms else "Active symbols"
    )

    header_html = (
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"><tr>'
        '<td style="color:#7e96b5;font-size:10.5px;letter-spacing:0.12em;font-weight:700;text-transform:uppercase;">BinaryStar · Daily Health Digest</td>'
        f'<td align="right"><span style="display:inline-block;padding:3px 10px;border-radius:999px;background-color:{badge_bg};border:1px solid {badge_bd};color:{badge_fg};font-size:10.5px;font-weight:800;">● {h(tag)}</span></td>'
        '</tr></table>'
        '<div style="margin-top:12px;line-height:1.25;">'
        f'<span style="font-size:23px;font-weight:800;color:#f1f5f9;">{"All Systems Healthy" if healthy else f"{len(alerts)} Issue(s) Need Attention"}</span>'
        '</div>'
        f'<div style="margin-top:6px;font-size:11.5px;color:#7e96b5;font-family:{_MONO_FONT};">{h(gen_local)} · Dashboard {"Online" if dash_ok else "OFFLINE"}</div>'
        + _hero_kpi_strip([
            ("Live Loops", f"{running_n}/{total_n}", loops_sub, "#34d399" if (dash_ok and running_n == total_n) else "#f87171"),
            ("Equity", eq_str, "Cross margin", "#f1f5f9"),
            ("24h PnL", _fmt_usd(pnl24_usd, signed=True), f"{pnl24_r:+.2f}R · {int(p24.get('n') or 0)} tr", "#34d399" if pnl24_usd > 0 else ("#f87171" if pnl24_usd < 0 else "#e2e8f0")),
            ("7D PnL", _fmt_usd(pnl7_usd, signed=True), f"{pnl7_r:+.2f}R · {int(p7.get('n') or 0)} tr", "#34d399" if pnl7_usd > 0 else ("#f87171" if pnl7_usd < 0 else "#e2e8f0")),
        ])
    )

    alert_html = ""
    if alerts:
        items = "".join(f'<li style="margin:3px 0;">{h(a)}</li>' for a in alerts)
        alert_html = (
            '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="margin-bottom:16px;"><tr>'
            '<td style="padding:11px 14px;background-color:#3c1218;border:1px solid #7f1d28;border-left:3px solid #f87171;'
            'border-radius:0 8px 8px 0;color:#fecaca;font-size:12px;line-height:1.55;">'
            '<b style="color:#f87171;">Active Alerts</b><ul style="margin:5px 0 0;padding-left:18px;">' + items + '</ul></td></tr></table>'
        )

    sym_rows = []
    for s in active_syms:
        blk = str(s.get("blocked") or "")
        is_fault_blk = bool(blk) and blk.lower() not in _normal_busy
        if is_fault_blk:
            st_lbl, st_bg, st_fg, st_bd = f"BLK:{blk[:10]}", "#3c1218", "#f87171", "#7f1d28"
        elif s.get("last_error"):
            st_lbl, st_bg, st_fg, st_bd = "ERROR", "#3c1218", "#f87171", "#7f1d28"
        elif s.get("running"):
            st_lbl, st_bg, st_fg, st_bd = "LIVE", "#063b2d", "#34d399", "#0d684f"
        else:
            st_lbl, st_bg, st_fg, st_bd = "STOPPED", "#152033", "#94a3b8", "#24344d"

        pos_lbl = "OPEN" if s.get("has_position") else ("PENDING" if s.get("has_pending") else "Flat")
        pos_color = "#38bdf8" if s.get("has_position") else ("#fbbf24" if s.get("has_pending") else "#7e96b5")
        sym_rows.append(
            '<tr>'
            f'<td style="padding:8px 0;border-bottom:1px solid #172236;font-size:12.5px;font-weight:700;color:#f1f5f9;font-family:{_MONO_FONT};">{h(s["symbol"])}</td>'
            f'<td style="padding:8px 4px;border-bottom:1px solid #172236;"><span style="display:inline-block;padding:2px 8px;border-radius:999px;background-color:{st_bg};border:1px solid {st_bd};color:{st_fg};font-size:10px;font-weight:800;">{h(st_lbl)}</span></td>'
            f'<td align="center" style="padding:8px 4px;border-bottom:1px solid #172236;font-size:11.5px;font-weight:700;color:{pos_color};">{h(pos_lbl)}</td>'
            f'<td align="right" style="padding:8px 0;border-bottom:1px solid #172236;font-size:11.5px;color:#cbd5e1;font-family:{_MONO_FONT};">{int(s.get("gate_hits_24h") or 0)} / {int(s.get("llm_calls_24h") or 0)}</td>'
            '</tr>'
        )

    disabled_note = ""
    if disabled_syms:
        dis_names = ", ".join(str(s["symbol"]) for s in disabled_syms)
        disabled_note = (
            f'<div style="margin-top:8px;font-size:11px;color:#5c7393;font-family:{_MONO_FONT};">'
            f'Disabled (UI toggle): {h(dis_names)}</div>'
        )

    loops_html = (
        '<div style="font-size:10px;font-weight:800;letter-spacing:0.09em;text-transform:uppercase;color:#7e96b5;margin-bottom:6px;">Live loops (24h Gate / LLM)</div>'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="border-collapse:collapse;">'
        '<tr>'
        '<th align="left" style="padding:4px 0 6px;border-bottom:1px solid #1e2d44;font-size:10px;color:#5c7393;text-transform:uppercase;">Symbol</th>'
        '<th align="left" style="padding:4px 4px 6px;border-bottom:1px solid #1e2d44;font-size:10px;color:#5c7393;text-transform:uppercase;">State</th>'
        '<th align="center" style="padding:4px 4px 6px;border-bottom:1px solid #1e2d44;font-size:10px;color:#5c7393;text-transform:uppercase;">Book</th>'
        '<th align="right" style="padding:4px 0 6px;border-bottom:1px solid #1e2d44;font-size:10px;color:#5c7393;text-transform:uppercase;">Hit / LLM</th>'
        '</tr>'
        + "".join(sym_rows)
        + '</table>'
        + disabled_note
    )

    health_rows = [
        ("24h Gate hits / misses / cd", f"{int(g24.get('hits') or 0)} / {int(g24.get('misses') or 0)} / {int(g24.get('cooldowns') or 0)}", "#e2e8f0"),
        ("24h LLM calls (fallback)", f"{int(g24.get('llm_calls') or 0)} ({int(g24.get('fallback_calls') or 0)} fallback)", "#fbbf24" if int(g24.get("fallback_calls") or 0) > 0 else "#e2e8f0"),
        ("24h TP / BE / SL / Manual", f"{int(p24.get('tp_n') or 0)} / {int(p24.get('be_n') or 0)} / {int(p24.get('sl_n') or 0)} / {int(p24.get('manual_n') or 0)}", "#e2e8f0"),
        ("7D Win rate / One-Shot rate", f"{_fmt_num(p7.get('win_pct'), 1)}% / {_fmt_num(p7.get('one_shot_pct'), 1)}%", "#e2e8f0"),
        ("24h Log errors / warns", f"{int(errs.get('error_count') or 0)} / {int(errs.get('warn_count') or 0)}", "#f87171" if int(errs.get("error_count") or 0) > 0 else "#34d399"),
        ("Data root disk usage", _fmt_mb(disk.get("total_bytes") or 0), "#e2e8f0"),
        (f"GC reclaimable (>{int(disk.get('gc_keep_days') or 180)}d)", f"{int(disk.get('gc_reclaim_files') or 0)} files ({_fmt_mb(disk.get('gc_reclaim_bytes') or 0)})", "#94a3b8"),
    ]

    err_list_html = ""
    top_errs = list(errs.get("top_errors") or [])
    if top_errs:
        err_items = "".join(f'<li style="margin:3px 0;font-family:{_MONO_FONT};font-size:11px;">{h(str(e)[:180])}</li>' for e in top_errs[:5])
        err_list_html = (
            '<div style="margin-top:16px;padding:10px 13px;background-color:#3a2608;border:1px solid #78490c;border-left:3px solid #fbbf24;border-radius:0 8px 8px 0;color:#fde68a;">'
            '<div style="font-size:10px;font-weight:800;text-transform:uppercase;letter-spacing:0.06em;color:#fbbf24;margin-bottom:4px;">Recent errors (24h)</div>'
            '<ul style="margin:0;padding-left:16px;">' + err_items + '</ul></div>'
        )

    body_html = (
        alert_html
        + loops_html
        + '<div style="margin:18px 0 4px;font-size:10px;font-weight:800;letter-spacing:0.09em;text-transform:uppercase;color:#7e96b5;">Pipeline &amp; storage health</div>'
        + _kv_table(health_rows)
        + err_list_html
    )
    footer = f'BinaryStar · Daily Health Digest · {h(tag)} · {h(gen_local)}'
    return subject, "\n".join(tlines), _wrap_html(
        subject=subject, preheader=preheader, header_html=header_html, body_html=body_html, footer_line=footer
    )


def render_weekly_gc_email(report: dict[str, Any]) -> tuple[str, str, str]:
    """Pure renderer for Weekly Data GC report -> (subject, text_body, html_body)."""
    h = _html.escape
    del_files = int(report.get("deleted_files") or 0)
    del_bytes = int(report.get("deleted_bytes") or 0)
    kept_files = int(report.get("kept_files") or 0)
    kept_bytes = int(report.get("kept_bytes") or 0)
    keep_days = int(report.get("keep_days") or 180)
    errors = list(report.get("errors") or [])
    tag = "OK" if not errors else "ALERT"
    gen_local = str(report.get("generated_local") or "")

    subject = f"[{tag}] BinaryStar Weekly Data GC · Freed {_fmt_mb(del_bytes)} ({del_files} files)"
    preheader = f"Keep {keep_days}d · Deleted {del_files} files ({_fmt_mb(del_bytes)}) · Kept {kept_files} files ({_fmt_mb(kept_bytes)})"

    text_lines = [
        f"BINARYSTAR WEEKLY DATA GC — [{tag}]",
        f"Generated: {gen_local}",
        f"Retention: keep {keep_days} days (history / ledgers / LLM runs / audits hard-protected)",
        f"Deleted: {del_files} files ({_fmt_mb(del_bytes)})",
        f"Remaining cache: {kept_files} files ({_fmt_mb(kept_bytes)})",
        f"Errors: {len(errors)}",
    ]

    badge_bg = "#063b2d" if not errors else "#3c1218"
    badge_fg = "#34d399" if not errors else "#f87171"
    badge_bd = "#0d684f" if not errors else "#7f1d28"
    header_html = (
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"><tr>'
        '<td style="color:#7e96b5;font-size:10.5px;letter-spacing:0.12em;font-weight:700;text-transform:uppercase;">BinaryStar · Weekly Data GC</td>'
        f'<td align="right"><span style="display:inline-block;padding:3px 10px;border-radius:999px;background-color:{badge_bg};border:1px solid {badge_bd};color:{badge_fg};font-size:10.5px;font-weight:800;">● {h(tag)}</span></td>'
        '</tr></table>'
        f'<div style="margin-top:12px;font-size:23px;font-weight:800;color:#f1f5f9;">Freed {h(_fmt_mb(del_bytes))}</div>'
        f'<div style="margin-top:6px;font-size:11.5px;color:#7e96b5;font-family:{_MONO_FONT};">{h(gen_local)} · Retention {keep_days} days</div>'
        + _hero_kpi_strip([
            ("Deleted Files", str(del_files), "Expired/orphan", "#34d399"),
            ("Space Freed", _fmt_mb(del_bytes), "Reclaimed", "#34d399"),
            ("Cache Kept", _fmt_mb(kept_bytes), f"{kept_files} files", "#f1f5f9"),
            ("Errors", str(len(errors)), "Protected dirs untouched", "#f87171" if errors else "#34d399"),
        ])
    )
    rows = [
        ("Retention policy", f"Keep {keep_days} days (min 24h mtime guard)", "#e2e8f0"),
        ("Deleted", f"{del_files} files ({_fmt_mb(del_bytes)})", "#34d399"),
        ("Remaining cache", f"{kept_files} files ({_fmt_mb(kept_bytes)})", "#e2e8f0"),
        ("Hard-protected", "history, execution, llm_strategy_run, audits", "#94a3b8"),
    ]
    body_html = _kv_table(rows)
    footer = f'BinaryStar · Weekly Data GC · {h(tag)} · {h(gen_local)}'
    return subject, "\n".join(text_lines), _wrap_html(
        subject=subject, preheader=preheader, header_html=header_html, body_html=body_html, footer_line=footer
    )


def send_ops_email(subject: str, text_body: str, html_body: str, *, event_name: str = "ops_email_sent") -> bool:
    if not email_configured():
        return False
    ok = _send_sync(subject, text_body, html_body)
    if ok:
        log_event("email", event_name, subject=subject)
    return ok
