"""Order-intent email alerts.

Trigger: a Paper Live or real Live loop produces a new ENTER decision / order intent.
This is intentionally NOT tied to Binance fill, TP or SL: the user wants the plan by
email while it is actionable for manual analysis/order placement.

SMTP settings come from .env (never from artifacts/commits):
  SMTP_HOST, SMTP_PORT (default 587), SMTP_USER, SMTP_PASS,
  SMTP_FROM, SMTP_TO (comma separated), SMTP_SSL=1 for implicit TLS (port 465),
  SMTP_STARTTLS=0 to disable STARTTLS.

If SMTP is not configured, notification is a no-op. Sending is best-effort and
asynchronous; failures are logged (component=email) and never affect a loop.
"""
from __future__ import annotations

import html as _html
import os
import smtplib
import threading
from datetime import datetime, timezone
from email.message import EmailMessage
from typing import Any, Optional

from src.utils.run_log import log_event

_SENT: set[tuple[str, str, str]] = set()
_SENT_LOCK = threading.Lock()
_DEFAULT_TO = "jiangyang5157@gmail.com"   # old main recipient (overridable via SMTP_TO/EMAIL_TO)


def _setting(name: str, default: str = "") -> str:
    return str(os.environ.get(name) or default).strip()


def email_settings() -> dict:
    # New names first; also accept old main-branch names:
    # EMAIL_ADDRESS / EMAIL_APP_PASSWORD / EMAIL_SMTP_SERVER / EMAIL_SMTP_PORT.
    host = _setting("SMTP_HOST") or _setting("EMAIL_SMTP_SERVER") or "smtp.gmail.com"
    to_raw = _setting("SMTP_TO") or _setting("EMAIL_TO") or _DEFAULT_TO
    to = [x.strip() for x in to_raw.split(",") if x.strip()]
    port_raw = _setting("SMTP_PORT") or _setting("EMAIL_SMTP_PORT") or "587"
    try:
        port = int(port_raw)
    except ValueError:
        port = 587
    user = _setting("SMTP_USER") or _setting("EMAIL_ADDRESS")
    password = _setting("SMTP_PASS") or _setting("EMAIL_APP_PASSWORD")
    sender = _setting("SMTP_FROM") or _setting("EMAIL_ADDRESS") or user
    return {
        "host": host,
        "port": port,
        "user": user,
        "password": password,
        "sender": sender,
        "to": to,
        "ssl": _setting("SMTP_SSL", "0") in ("1", "true", "yes", "on") or port == 465,
        "starttls": _setting("SMTP_STARTTLS", "1") not in ("0", "false", "no", "off"),
    }


def email_configured() -> bool:
    s = email_settings()
    return bool(s["host"] and s["to"] and s["sender"] and (s["password"] if s["user"] else True))


def _fmt_num(x: Any, digits: int = 4) -> str:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return "—"
    return f"{v:.{digits}f}".rstrip("0").rstrip(".")


def _utc(ts: Any) -> str:
    try:
        return datetime.fromtimestamp(int(ts) / 1000, tz=timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    except Exception:
        return "—"


def _evidence_lines(view) -> list[str]:
    lines = []
    for c in (getattr(view, "checks", None) or ()):
        d = (c or {}).get("decision") or {}
        for e in (d.get("evidence") or []):
            note = e.get("note") or ""
            if note:
                lines.append(f"- {note}")
    return lines[:12]



def _order_type(intent) -> str:
    raw = str(getattr(intent, "order_type", "") or "market").strip().lower()
    return raw or "market"


def _effective_entry(intent) -> Optional[float]:
    """Effective entry price: limit_price for limit orders (when set), else entry_ref."""
    if intent is None:
        return None
    if _order_type(intent) == "limit":
        lp = getattr(intent, "limit_price", None)
        if lp is not None:
            try:
                v = float(lp)
                if v > 0:
                    return v
            except (TypeError, ValueError):
                pass
    try:
        return float(getattr(intent, "entry_ref"))
    except (TypeError, ValueError):
        return None


def _is_llm_order(view, intent) -> bool:
    src = str(getattr(view, "source_stage", "") or getattr(intent, "source_stage", "") or "")
    return src == "llm_strategy_run"


def _reward_risk(intent):
    """OrderIntent has no reward_risk field; derive from effective entry/SL/TP when possible."""
    try:
        entry = _effective_entry(intent)
        if entry is None:
            return None
        sl = float(getattr(intent, "stop_loss"))
        tp = float(getattr(intent, "take_profit"))
        risk = abs(entry - sl)
        return abs(tp - entry) / risk if risk > 0 else None
    except (TypeError, ValueError):
        return None


def render_order_email(*, symbol: str, mode: str, view, sizing=None,
                       runner_status: Optional[dict] = None,
                       current_price: Optional[float] = None) -> tuple[str, str]:
    """Pure renderer -> (subject, body). Testable without SMTP."""
    mode = "paper" if str(mode) == "paper" else "live"
    intent = getattr(view, "intent", None)
    side = str(getattr(intent, "side", "") or "").upper()
    release = str(getattr(view, "release", "") or "")
    otype = _order_type(intent)
    otype_label = otype.upper()
    is_limit = otype == "limit"
    eff_entry = _effective_entry(intent)
    limit_price = getattr(intent, "limit_price", None)
    timeout_min = getattr(intent, "pending_timeout_min", None)
    label = "PAPER LIVE" if mode == "paper" else "LIVE"
    subject = f"[{label}] ORDER ENTER {symbol} {side} — {release}".strip()
    lines = [
        f"ORDER INTENT — {'PAPER LIVE (simulated)' if mode == 'paper' else 'LIVE (real money)'}",
        "",
        f"Symbol: {symbol}",
        f"Mode: {mode}",
        f"Side: {side}",
        f"Release: {release}",
        f"Strategy: {getattr(intent, 'strategy', '') or getattr(view, 'strategy', '') or '—'}",
        f"Priority: {getattr(view, 'priority', None) if getattr(view, 'priority', None) is not None else '—'}",
        f"Decision time: {_utc(getattr(view, 'ts', None))}",
        f"Decision ref: {getattr(view, 'decision_ref', '') or '—'}",
        f"Current price: {_fmt_num(current_price if current_price is not None else getattr(intent, 'entry_ref', None), 4)}",
        "",
        "ORDER PLAN (from the decision; not a fill confirmation)",
        f"Order type: {otype_label}",
    ]
    if is_limit and limit_price is not None:
        lp_str = _fmt_num(limit_price, 4)
        er_raw = getattr(intent, "entry_ref", None)
        er_str = _fmt_num(er_raw, 4)
        lines.append(f"Limit price: {lp_str}")
        if er_raw is not None and er_str != lp_str:
            lines.append(f"Entry reference: {er_str}")
    else:
        lines.append(f"Entry reference: {_fmt_num(eff_entry, 4)}")
    lines += [
        f"Stop loss: {_fmt_num(getattr(intent, 'stop_loss', None), 4)}",
        f"Take profit: {_fmt_num(getattr(intent, 'take_profit', None), 4)}",
        f"Risk override / intent: {_fmt_num(getattr(intent, 'risk_pct', None), 2)}%",
        f"Reward / risk: {_fmt_num(_reward_risk(intent), 2)}R",
    ]
    if is_limit:
        lines.append(f"Pending timeout: {int(timeout_min or 0)} min")
    if sizing is not None:
        lines += [
            "",
            "SIZING (at decision time)",
            f"Sizing ok: {bool(getattr(sizing, 'ok', False))}" + ("" if getattr(sizing, 'ok', False) else f" ({getattr(sizing, 'reason', '')})"),
            f"Risk base: {_fmt_num(getattr(sizing, 'risk_base_usdt', None), 2)} USDT ({getattr(sizing, 'risk_base_source', '') or '—'})",
            f"Risk %: {_fmt_num(getattr(sizing, 'risk_pct_effective', None), 2)}%",
            f"Risk at 1R: {_fmt_num(getattr(sizing, 'risk_usdt', None), 2)} USDT",
            f"Quantity: {_fmt_num(getattr(sizing, 'qty', None), 6)}",
            f"Notional: {_fmt_num(getattr(sizing, 'notional_usdt', None), 2)} USDT",
            f"Notional cap: {_fmt_num(getattr(sizing, 'notional_cap_usdt', None), 2)} USDT",
        ]
    if runner_status:
        bits = []
        if runner_status.get("open"):
            bits.append("existing position open — this ENTER may be skipped by the loop")
        if runner_status.get("pending"):
            bits.append("pending order — this ENTER may replace/skip")
        if runner_status.get("blocked"):
            bits.append(f"runner blocked={runner_status.get('blocked')}")
        if bits:
            lines += ["", "RUNNER CONTEXT: " + "; ".join(bits)]
    rationale = str(getattr(view, "rationale", "") or "").strip()
    if rationale:
        lines += ["", "Rationale: " + rationale[:600]]
    reason_codes = list(getattr(view, "reason_codes", ()) or ())
    if reason_codes:
        lines += ["", "Reason codes: " + ", ".join(str(x) for x in reason_codes)]
    ev = _evidence_lines(view)
    if ev:
        lines += ["", "Evidence (selected):"] + ev
    lines += [
        "",
        "This alert is emitted when the ENTER decision/order intent is produced. "
        "It does not wait for a Binance fill and is not a TP/SL notice.",
        "Paper Live: simulated fills only; no real order was sent by the system.",
        "Live: real order intent; fill/exit is handled by ExecutionRunner/Binance.",
    ]
    return subject, "\n".join(lines)


def render_order_email_html(*, symbol: str, mode: str, view, sizing=None,
                            runner_status: Optional[dict] = None,
                            current_price: Optional[float] = None) -> str:
    """Beautiful Gmail-friendly, inline-CSS order-intent HTML (no external assets)."""
    h = _html.escape
    mode = "paper" if str(mode) == "paper" else "live"
    intent = getattr(view, "intent", None)
    side = str(getattr(intent, "side", "") or "").upper()
    release = str(getattr(view, "release", "") or "")
    otype = _order_type(intent)
    otype_label = otype.upper()
    is_limit = otype == "limit"
    eff_entry = _effective_entry(intent)
    timeout_min = getattr(intent, "pending_timeout_min", None)
    label = "PAPER LIVE" if mode == "paper" else "LIVE"
    accent = "#2563eb" if mode == "paper" else "#dc2626"
    soft = "#eff6ff" if mode == "paper" else "#fef2f2"
    side_color = "#16a34a" if side == "LONG" else "#dc2626"
    entry_label = "Limit price" if is_limit else "Entry ref"
    entry = _fmt_num(eff_entry, 4)
    sl = _fmt_num(getattr(intent, "stop_loss", None), 4)
    tp = _fmt_num(getattr(intent, "take_profit", None), 4)
    cur = _fmt_num(current_price if current_price is not None else getattr(intent, "entry_ref", None), 4)
    rr = _fmt_num(_reward_risk(intent), 2)
    risk_pct = _fmt_num(getattr(intent, "risk_pct", None), 2)
    subject = f"[{label}] ORDER ENTER {symbol} {side} — {release}".strip()
    decision_line = f"{_utc(getattr(view, 'ts', None))} · <span style=\"font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace\">{h(str(getattr(view, 'decision_ref', '') or '—'))}</span>"
    def stat(label_, value, color="#0f172a"):
        return (f'<td valign="top" style="padding:10px 12px;background-color:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;">'
                f'<div style="font-size:10px;font-weight:700;letter-spacing:0.07em;text-transform:uppercase;color:#64748b;margin-bottom:4px;">{h(label_)}</div>'
                f'<div style="font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:16px;font-weight:700;color:{color};">{h(str(value))}</div></td>')
    stats1 = ('<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="border-collapse:separate;border-spacing:8px 0;"><tr>'
              + stat("Stop loss", sl, "#b91c1c") + stat(entry_label, entry) + stat("Take profit", tp, "#15803d")
              + '</tr></table>')
    meta_cells = [
        ("Order type", otype_label),
        ("Reward / risk", f"{rr}R"),
        ("Risk override / intent", f"{risk_pct}%"),
    ]
    if is_limit:
        meta_cells.append(("Pending timeout", f"{int(timeout_min or 0)} min"))
    cell_width = f"{100 // len(meta_cells)}%"
    plan_meta_html = (
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="margin-top:14px;"><tr>'
        + "".join(
            f'<td width="{cell_width}" valign="top" style="padding-right:10px;">'
            f'<div style="font-size:12px;color:#64748b;">{h(k)}</div>'
            f'<div style="font-size:18px;font-weight:800;color:#0f172a;">{h(str(v))}</div></td>'
            for k, v in meta_cells
        )
        + '</tr></table>'
    )
    rows = []
    if sizing is not None:
        ok = bool(getattr(sizing, "ok", False))
        if not ok:
            rows.append(("Sizing", f"SKIP — {getattr(sizing, 'reason', '') or 'not executable'}", "#b45309"))
        rows += [
            ("Risk base", f"{_fmt_num(getattr(sizing, 'risk_base_usdt', None), 2)} USDT ({getattr(sizing, 'risk_base_source', '') or '—'})", "#0f172a"),
            ("Risk %", f"{_fmt_num(getattr(sizing, 'risk_pct_effective', None), 2)}%", "#0f172a"),
            ("1R risk", f"{_fmt_num(getattr(sizing, 'risk_usdt', None), 2)} USDT", "#0f172a"),
            ("Quantity", _fmt_num(getattr(sizing, 'qty', None), 6), "#0f172a"),
            ("Notional", f"{_fmt_num(getattr(sizing, 'notional_usdt', None), 2)} USDT", "#0f172a"),
            ("Notional cap", f"{_fmt_num(getattr(sizing, 'notional_cap_usdt', None), 2)} USDT", "#0f172a"),
        ]
    stats_rows = "".join(
        f'<tr><td style="padding:7px 0;border-bottom:1px solid #f1f5f9;font-size:12px;color:#64748b;">{h(k)}</td>'
        f'<td align="right" style="padding:7px 0;border-bottom:1px solid #f1f5f9;font-size:12px;color:{c};font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-weight:600;">{h(str(v))}</td></tr>'
        for k, v, c in rows)
    rationale = str(getattr(view, "rationale", "") or "").strip()
    rationale_html = ""
    if rationale:
        rationale_html = (
            '<div style="margin-top:16px;"><div style="font-size:10px;font-weight:700;letter-spacing:0.08em;text-transform:uppercase;color:#64748b;margin-bottom:6px;">Rationale</div>'
            f'<div style="font-size:12px;line-height:1.65;color:#334155;">{h(rationale[:600])}</div></div>'
        )
    ev = [x[2:] if x.startswith("- ") else x for x in _evidence_lines(view)]
    ev_html = ""
    if ev:
        ev_html = ('<div style="margin-top:20px;"><div style="font-size:10px;font-weight:700;letter-spacing:0.08em;text-transform:uppercase;color:#64748b;margin-bottom:6px;">What the strategy saw</div>'
                   '<ul style="margin:0;padding-left:18px;color:#334155;font-size:12px;line-height:1.65;">' + "".join(f'<li style="margin:3px 0;">{h(x)}</li>' for x in ev) + "</ul></div>")
    codes = list(getattr(view, "reason_codes", ()) or ())
    codes_html = ""
    if codes:
        chips = "".join(f'<span style="display:inline-block;margin:2px 4px 2px 0;padding:3px 8px;border-radius:999px;background-color:#f1f5f9;color:#475569;font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:10px;">{h(str(c))}</span>' for c in codes)
        codes_html = f'<div style="margin-top:14px;font-size:11px;color:#64748b;">Reason codes: {chips}</div>'
    runner_html = ""
    if runner_status:
        bits = []
        if runner_status.get("open"):
            bits.append("existing position open — this ENTER may be skipped by the loop")
        if runner_status.get("pending"):
            bits.append("pending order — this ENTER may replace/skip")
        if runner_status.get("blocked"):
            bits.append(f"runner blocked={runner_status.get('blocked')}")
        if bits:
            runner_html = ('<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="margin-top:18px;"><tr><td style="padding:11px 14px;background-color:#fffbeb;border-left:4px solid #d97706;color:#92400e;font-size:12px;line-height:1.6;">'
                           '<b>Runner context:</b> ' + h("; ".join(bits)) + '</td></tr></table>')
    mode_note = ("Paper Live — simulated fills only. No real Binance order was sent." if mode == "paper"
                 else "Live — real-money order intent. Fill and OMS handling are separate.")
    alert_kind = "LLM order-intent alert" if _is_llm_order(view, intent) else "order-intent alert"
    return f"""<!doctype html>
<html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1.0"><title>{h(subject)}</title></head>
<body style="margin:0;padding:0;background-color:#f1f5f9;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;color:#334155;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="background-color:#f1f5f9;padding:24px 12px;"><tr><td align="center">
<table role="presentation" width="640" cellpadding="0" cellspacing="0" border="0" style="width:100%;max-width:640px;background-color:#ffffff;border:1px solid #e2e8f0;border-radius:16px;overflow:hidden;">
<tr><td style="background-color:#0f172a;padding:24px 28px;">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"><tr>
    <td style="color:#94a3b8;font-size:10px;letter-spacing:0.12em;font-weight:700;text-transform:uppercase;">BinaryStar · Order intent</td>
    <td align="right"><span style="display:inline-block;padding:4px 10px;border-radius:999px;background-color:{soft};color:{accent};font-size:10px;font-weight:800;letter-spacing:0.06em;">{h(label)}</span></td>
  </tr></table>
  <div style="margin-top:16px;font-size:30px;line-height:1.15;font-weight:800;color:#f8fafc;letter-spacing:-0.02em;">{h(symbol)} <span style="color:{side_color};">{h(side)}</span></div>
  <div style="margin-top:8px;font-size:13px;color:#cbd5e1;">ENTER · {h(otype_label)} · {h(release)}</div>
  <div style="margin-top:5px;font-size:11px;color:#94a3b8;">{decision_line}</div>
  <div style="margin-top:12px;display:inline-block;padding:6px 10px;border-radius:8px;background-color:#1e293b;color:#e2e8f0;font-size:11px;">Current price&nbsp; <span style="font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:15px;font-weight:700;color:#ffffff;">{h(cur)}</span></div>
</td></tr>
<tr><td style="padding:20px 28px 0 28px;">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"><tr><td style="padding:12px 14px;background-color:{soft};border-left:4px solid {accent};font-size:12px;line-height:1.65;color:#334155;"><b style="color:{accent};">ORDER INTENT — not a fill confirmation.</b> {h(mode_note)}</td></tr></table>
  <div style="margin:22px 0 8px;font-size:10px;font-weight:700;letter-spacing:0.08em;text-transform:uppercase;color:#64748b;">Order plan</div>
  {stats1}
  {plan_meta_html}
  <div style="margin:20px 0 4px;font-size:10px;font-weight:700;letter-spacing:0.08em;text-transform:uppercase;color:#64748b;">Sizing at decision time</div>
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="border-collapse:collapse;">{stats_rows}</table>
  {codes_html}{rationale_html}{ev_html}{runner_html}
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="margin-top:22px;"><tr><td style="padding:12px 14px;background-color:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;font-size:11px;line-height:1.65;color:#64748b;">
    Review this plan and decide whether to act manually. This alert was sent when the ENTER decision/order intent was produced, before any Binance fill; it is not a TP/SL notice. {h(mode_note)}
  </td></tr></table>
</td></tr>
<tr><td style="padding:18px 28px 24px 28px;color:#94a3b8;font-size:10px;line-height:1.7;">
  BinaryStar · {h(alert_kind)} · {h(label)} · {h(symbol)} · {h(str(getattr(view, 'decision_ref', '') or ''))}<br>
  This is an execution alert, not investment advice. Manual intervention is your decision.
</td></tr>
</table>
</td></tr></table>
</body></html>"""


def _send_sync(subject: str, body: str, html_body: Optional[str] = None) -> bool:
    s = email_settings()
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = s["sender"]
    msg["To"] = ", ".join(s["to"])
    msg.set_content(body)
    if html_body:
        msg.add_alternative(html_body, subtype="html")
    try:
        if s["ssl"]:
            with smtplib.SMTP_SSL(s["host"], s["port"], timeout=20) as smtp:
                if s["user"]:
                    smtp.login(s["user"], s["password"])
                smtp.send_message(msg)
        else:
            with smtplib.SMTP(s["host"], s["port"], timeout=20) as smtp:
                if s["starttls"]:
                    smtp.starttls()
                if s["user"]:
                    smtp.login(s["user"], s["password"])
                smtp.send_message(msg)
        return True
    except Exception as exc:  # noqa: BLE001
        log_event("email", "send_error", level="warn", error=str(exc)[:300],
                  subject=subject, mode=_mode_of(subject))
        return False


def _mode_of(subject: str) -> str:
    return "paper" if subject.startswith("[PAPER LIVE]") else "live"


def send_order_email(*, symbol: str, mode: str, view, sizing=None,
                     runner_status: Optional[dict] = None,
                     current_price: Optional[float] = None) -> bool:
    """Synchronous send (for tests / direct use). Returns True on success."""
    if not email_configured():
        return False
    subject, body = render_order_email(symbol=symbol, mode=mode, view=view, sizing=sizing,
                                       runner_status=runner_status, current_price=current_price)
    html_body = render_order_email_html(symbol=symbol, mode=mode, view=view, sizing=sizing,
                                        runner_status=runner_status, current_price=current_price)
    ok = _send_sync(subject, body, html_body)
    if ok:
        log_event("email", "order_email_sent", symbol=symbol, mode=mode,
                  decision_ref=getattr(view, "decision_ref", None),
                  subject=subject)
    return ok


def notify_order_intent(*, symbol: str, mode: str, view, sizing=None,
                        runner_status: Optional[dict] = None,
                        current_price: Optional[float] = None) -> bool:
    """Idempotent async order-intent email. Returns True if dispatched."""
    if not email_configured():
        return False
    key = (str(mode), str(symbol), str(getattr(view, "decision_ref", "") or ""))
    with _SENT_LOCK:
        if key in _SENT:
            return False
        _SENT.add(key)
    subject, body = render_order_email(symbol=symbol, mode=mode, view=view, sizing=sizing,
                                       runner_status=runner_status, current_price=current_price)
    html_body = render_order_email_html(symbol=symbol, mode=mode, view=view, sizing=sizing,
                                        runner_status=runner_status, current_price=current_price)

    def _run() -> None:
        ok = _send_sync(subject, body, html_body)
        if ok:
            log_event("email", "order_email_sent", symbol=symbol, mode=mode,
                      decision_ref=getattr(view, "decision_ref", None), subject=subject)

    threading.Thread(target=_run, name=f"email-{symbol}-{mode}", daemon=True).start()
    return True
