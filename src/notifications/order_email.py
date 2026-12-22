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

import os
import smtplib
import threading
from datetime import datetime, timezone
from email.message import EmailMessage
from typing import Any, Optional

from src.utils.run_log import log_event

_SENT: set[tuple[str, str, str]] = set()
_SENT_LOCK = threading.Lock()


def _setting(name: str, default: str = "") -> str:
    return str(os.environ.get(name) or default).strip()


def email_settings() -> dict:
    host = _setting("SMTP_HOST")
    to = [x.strip() for x in _setting("SMTP_TO").split(",") if x.strip()]
    port_raw = _setting("SMTP_PORT", "587")
    try:
        port = int(port_raw)
    except ValueError:
        port = 587
    user = _setting("SMTP_USER")
    return {
        "host": host,
        "port": port,
        "user": user,
        "password": _setting("SMTP_PASS"),
        "sender": _setting("SMTP_FROM") or user,
        "to": to,
        "ssl": _setting("SMTP_SSL", "0") in ("1", "true", "yes", "on") or port == 465,
        "starttls": _setting("SMTP_STARTTLS", "1") not in ("0", "false", "no", "off"),
    }


def email_configured() -> bool:
    s = email_settings()
    return bool(s["host"] and s["to"] and s["sender"])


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


def render_order_email(*, symbol: str, mode: str, view, sizing=None,
                       runner_status: Optional[dict] = None) -> tuple[str, str]:
    """Pure renderer -> (subject, body). Testable without SMTP."""
    mode = "paper" if str(mode) == "paper" else "live"
    intent = getattr(view, "intent", None)
    side = str(getattr(intent, "side", "") or "").upper()
    release = str(getattr(view, "release", "") or "")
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
        "",
        "ORDER PLAN (from the decision; not a fill confirmation)",
        f"Entry reference: {_fmt_num(getattr(intent, 'entry_ref', None), 4)}",
        f"Stop loss: {_fmt_num(getattr(intent, 'stop_loss', None), 4)}",
        f"Take profit: {_fmt_num(getattr(intent, 'take_profit', None), 4)}",
        f"Order type: {getattr(intent, 'order_type', '') or 'market'}",
        f"Risk override / intent: {_fmt_num(getattr(intent, 'risk_pct', None), 2)}%",
        f"Reward / risk: {_fmt_num(getattr(intent, 'reward_risk', None), 2)}R",
        f"Pending timeout: {getattr(intent, 'pending_timeout_min', 0) or 0} min",
    ]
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


def _send_sync(subject: str, body: str) -> bool:
    s = email_settings()
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = s["sender"]
    msg["To"] = ", ".join(s["to"])
    msg.set_content(body)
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
                     runner_status: Optional[dict] = None) -> bool:
    """Synchronous send (for tests / direct use). Returns True on success."""
    if not email_configured():
        return False
    subject, body = render_order_email(symbol=symbol, mode=mode, view=view, sizing=sizing,
                                       runner_status=runner_status)
    ok = _send_sync(subject, body)
    if ok:
        log_event("email", "order_email_sent", symbol=symbol, mode=mode,
                  decision_ref=getattr(view, "decision_ref", None),
                  subject=subject)
    return ok


def notify_order_intent(*, symbol: str, mode: str, view, sizing=None,
                        runner_status: Optional[dict] = None) -> bool:
    """Idempotent async order-intent email. Returns True if dispatched."""
    if not email_configured():
        return False
    key = (str(mode), str(symbol), str(getattr(view, "decision_ref", "") or ""))
    with _SENT_LOCK:
        if key in _SENT:
            return False
        _SENT.add(key)
    subject, body = render_order_email(symbol=symbol, mode=mode, view=view, sizing=sizing,
                                       runner_status=runner_status)

    def _run() -> None:
        ok = _send_sync(subject, body)
        if ok:
            log_event("email", "order_email_sent", symbol=symbol, mode=mode,
                      decision_ref=getattr(view, "decision_ref", None), subject=subject)

    threading.Thread(target=_run, name=f"email-{symbol}-{mode}", daemon=True).start()
    return True
