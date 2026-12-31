"""Trade lifecycle email alerts: FILLED, ONE-SHOT +1R, and CLOSED (TP/BE/SL/MANUAL).

Companion to `order_email.py` (which fires on actionable ENTER order intents).
Shares the exact same SMTP settings, Obsidian Dark HUD 600px Gmail-safe
inline-CSS visual language, 4-stage lifecycle stepper, hidden inbox preheader,
strict idempotent deduplication, and best-effort async delivery.
"""
from __future__ import annotations

import html as _html
import threading
from typing import Optional

from src.notifications.order_email import (
    _MONO_FONT,
    _SANS_FONT,
    _fmt_num,
    _fmt_price,
    _fmt_signed_pct,
    _fmt_ts_local_and_utc,
    _fmt_usd,
    _num,
    _send_sync,
    _split_assets,
    _utc,
    email_configured,
)
from src.notifications.order_email_html import lifecycle_stepper_html
from src.utils.run_log import log_event

_LIFECYCLE_SENT: set[tuple[str, str, str, str]] = set()
_LIFECYCLE_LOCK = threading.Lock()


def _fmt_hold_duration(fill_ts: Optional[int], close_ts: Optional[int], bars_held: Optional[int]) -> str:
    if fill_ts and close_ts and int(close_ts) > int(fill_ts):
        mins = max(1, int(round((int(close_ts) - int(fill_ts)) / 60_000)))
        if mins >= 1440:
            d, rem = divmod(mins, 1440)
            h_rem = rem // 60
            return f"{d}d {h_rem}h"
        if mins >= 60:
            h_val, m_rem = divmod(mins, 60)
            return f"{h_val}h {m_rem}m" if m_rem else f"{h_val}h"
        return f"{mins}m"
    if bars_held is not None and int(bars_held) >= 0:
        return f"{int(bars_held)} bars"
    return "—"


def _mode_meta(mode: str) -> tuple[str, str, str, str, str]:
    """Return (mode_norm, label, fg_accent, bg_tint, border_tint) for Dark HUD mode pill."""
    m = "paper" if str(mode).lower() == "paper" else "live"
    if m == "paper":
        return m, "PAPER LIVE", "#38bdf8", "#0a2742", "#164e78"
    return m, "LIVE", "#f87171", "#3c1218", "#7f1d28"


def _wrap_html(
    *,
    subject: str,
    preheader: str,
    header_html: str,
    body_html: str,
    footer_line: str,
    stepper_html: str = "",
) -> str:
    h = _html.escape
    preheader_html = (
        f'<div style="display:none;max-height:0;max-width:0;overflow:hidden;opacity:0;mso-hide:all;'
        f'font-size:1px;line-height:1px;color:#060a12;">{h(preheader)}' + ("&zwnj;&nbsp;" * 24) + '</div>'
    )
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1.0"><meta name="color-scheme" content="dark"><meta name="supported-color-schemes" content="dark"><title>{h(subject)}</title></head>
<body style="margin:0;padding:0;background-color:#060a12;font-family:{_SANS_FONT};color:#cbd5e1;-webkit-text-size-adjust:100%;">
{preheader_html}
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="background-color:#060a12;padding:18px 10px;"><tr><td align="center">
<table role="presentation" width="600" cellpadding="0" cellspacing="0" border="0" style="width:100%;max-width:600px;background-color:#0b1220;border:1px solid #1e2d44;border-radius:16px;overflow:hidden;">
<tr><td style="background-color:#080d16;padding:20px 22px 18px 22px;border-bottom:1px solid #1b283d;">{header_html}</td></tr>
{stepper_html}
<tr><td style="padding:16px 22px 6px 22px;">{body_html}</td></tr>
<tr><td style="padding:16px 22px 20px 22px;">
  <div style="border-top:1px solid #172236;padding-top:12px;color:#5c7393;font-size:10.5px;line-height:1.6;">
    {footer_line}<br>Execution lifecycle alert — not investment advice.
  </div>
</td></tr>
</table>
</td></tr></table>
</body></html>"""


def _kv_table(rows: list[tuple[str, str, str]]) -> str:
    h = _html.escape
    trs = "".join(
        f'<tr><td style="padding:7px 0;border-bottom:1px solid #172236;font-size:12px;color:#7e96b5;">{h(k)}</td>'
        f'<td align="right" style="padding:7px 0;border-bottom:1px solid #172236;font-size:12px;color:{c};'
        f'font-family:{_MONO_FONT};font-weight:600;">{h(v)}</td></tr>'
        for k, v, c in rows
    )
    return f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="border-collapse:collapse;">{trs}</table>'


def _hero_kpi_strip(items: list[tuple[str, str, str, str]]) -> str:
    h = _html.escape
    w = f"{100 // max(1, len(items))}%"
    cells = []
    for idx, (lbl, val, sub, color) in enumerate(items):
        bl = "" if idx == 0 else "border-left:1px solid #1e2d44;"
        cells.append(
            f'<td width="{w}" valign="top" style="padding:10px 8px;{bl}">'
            f'<div style="font-size:9.5px;font-weight:700;letter-spacing:0.06em;text-transform:uppercase;color:#7e96b5;margin-bottom:3px;">{h(lbl)}</div>'
            f'<div style="font-family:{_MONO_FONT};font-size:14.5px;font-weight:800;color:{color};line-height:1.2;">{h(val)}</div>'
            f'<div style="margin-top:2px;font-size:10px;color:#94a3b8;line-height:1.25;">{h(sub)}</div>'
            '</td>'
        )
    return (
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" '
        'style="margin-top:14px;background-color:#101a2c;border:1px solid #1e2d44;border-radius:10px;border-collapse:separate;">'
        '<tr>' + "".join(cells) + '</tr></table>'
    )


def _dispatch_once(mode: str, symbol: str, kind: str, execution_ref: str,
                   subject: str, body: str, html_body: str) -> bool:
    if not email_configured():
        return False
    ref_s = str(execution_ref or "")
    key = (str(mode), str(symbol).upper(), str(kind), ref_s)
    if ref_s:
        with _LIFECYCLE_LOCK:
            if key in _LIFECYCLE_SENT:
                return False
            _LIFECYCLE_SENT.add(key)

    def _run() -> None:
        ok = _send_sync(subject, body, html_body)
        if ok:
            log_event("email", f"lifecycle_{kind}_email_sent", symbol=symbol, mode=mode,
                      execution_ref=execution_ref, subject=subject)
        elif ref_s:
            with _LIFECYCLE_LOCK:
                _LIFECYCLE_SENT.discard(key)

    threading.Thread(target=_run, name=f"email-{kind}-{symbol}-{mode}", daemon=True).start()
    return True


# ── 1. ORDER FILLED ──────────────────────────────────────────────────────────

def render_order_filled_email(
    *,
    symbol: str,
    mode: str,
    execution_ref: str,
    side: str,
    fill_price: float,
    qty: float,
    fill_ts: Optional[int] = None,
    intended_entry: Optional[float] = None,
    stop_loss: Optional[float] = None,
    take_profit: Optional[float] = None,
    order_type: str = "",
    protected_ok: bool = True,
) -> tuple[str, str, str]:
    """Pure renderer for FILLED event -> (subject, text_body, html_body)."""
    h = _html.escape
    _mode_norm, label, accent, soft, border_t = _mode_meta(mode)
    sym = str(symbol).upper()
    base, quote = _split_assets(sym)
    side_u = str(side or "").upper()
    is_long = side_u == "LONG"
    notional = abs(float(fill_price) * float(qty))
    risk_unit = abs(float(fill_price) - float(stop_loss)) if stop_loss else None
    risk_usd = (risk_unit * float(qty)) if risk_unit else None
    slip_bps: Optional[float] = None
    if intended_entry and float(intended_entry) > 0:
        raw_bps = (float(fill_price) - float(intended_entry)) / float(intended_entry) * 10_000.0
        slip_bps = raw_bps if is_long else -raw_bps

    oco_tag = "OCO ACTIVE" if protected_ok else "OCO RETRYING"
    subject = f"[{label}] FILLED {sym} {side_u} @ {_fmt_price(fill_price)} · {oco_tag}"
    preheader = (
        f"Qty {_fmt_num(qty, 6)} {base} ({_fmt_usd(notional)}) · "
        f"SL {_fmt_price(stop_loss)} · TP {_fmt_price(take_profit)} · {oco_tag}"
    )

    text_lines = [
        f"ORDER FILLED — {label}",
        "",
        f"Symbol: {sym}",
        f"Side: {side_u}",
        f"Fill price: {_fmt_price(fill_price)}",
        f"Quantity: {_fmt_num(qty, 6)} {base}",
        f"Notional: {_fmt_num(notional, 2)} {quote}",
        f"Stop loss: {_fmt_price(stop_loss)}",
        f"Take profit: {_fmt_price(take_profit)}",
        f"Protection: {'OCO active' if protected_ok else 'Protection pending retry'}",
        f"Time: {_utc(fill_ts)}",
        f"Execution ref: {execution_ref}",
    ]
    if slip_bps is not None:
        text_lines.insert(6, f"Slippage vs plan: {slip_bps:+.1f} bps")

    side_bg = "#063b2d" if is_long else "#3c1218"
    side_fg = "#34d399" if is_long else "#f87171"
    side_bd = "#0d684f" if is_long else "#7f1d28"
    side_arrow = "▲" if is_long else "▼"
    oco_bg = "#063b2d" if protected_ok else "#3a2608"
    oco_fg = "#34d399" if protected_ok else "#fbbf24"
    oco_bd = "#0d684f" if protected_ok else "#78490c"
    slip_str = f"{slip_bps:+.1f} bps" if slip_bps is not None else (order_type.upper() or "Filled")

    header_html = (
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"><tr>'
        '<td style="color:#7e96b5;font-size:10.5px;letter-spacing:0.12em;font-weight:700;text-transform:uppercase;">BinaryStar · Fill confirmed</td>'
        f'<td align="right"><span style="display:inline-block;padding:3px 10px;border-radius:999px;background-color:{soft};border:1px solid {border_t};color:{accent};font-size:10.5px;font-weight:800;">● {h(label)}</span></td>'
        '</tr></table>'
        '<div style="margin-top:12px;line-height:1.3;">'
        f'<span style="font-size:26px;font-weight:800;color:#f1f5f9;vertical-align:middle;">{h(sym)}</span> '
        f'<span style="display:inline-block;padding:3px 10px;border-radius:8px;background-color:{side_bg};border:1px solid {side_bd};color:{side_fg};font-size:12px;font-weight:800;vertical-align:middle;">{side_arrow} {h(side_u)}</span> '
        f'<span style="display:inline-block;padding:3px 9px;border-radius:8px;background-color:{oco_bg};border:1px solid {oco_bd};color:{oco_fg};font-size:11px;font-weight:800;vertical-align:middle;">{h(oco_tag)}</span>'
        '</div>'
        f'<div style="margin-top:7px;font-size:11.5px;color:#7e96b5;font-family:{_MONO_FONT};">{h(_fmt_ts_local_and_utc(fill_ts))} · {h(order_type.upper() or "ORDER")}</div>'
        + _hero_kpi_strip([
            ("Fill Price", _fmt_price(fill_price), slip_str, "#f1f5f9"),
            (f"Qty ({base})", _fmt_num(qty, 4 if qty >= 1 else 6), _fmt_usd(notional), "#e2e8f0"),
            ("Stop Loss", _fmt_price(stop_loss), _fmt_usd(-risk_usd, signed=True) if risk_usd else "Initial SL", "#f87171"),
            ("Take Profit", _fmt_price(take_profit), "Initial TP", "#34d399"),
        ])
    )

    banner_bg = "#063b2d" if protected_ok else "#3a2608"
    banner_bd = "#34d399" if protected_ok else "#fbbf24"
    banner_bdr = "#0d684f" if protected_ok else "#78490c"
    banner_fg = "#a7f3d0" if protected_ok else "#fde68a"
    banner_msg = (
        "Position is live and protected with active SL/TP OCO bracket."
        if protected_ok
        else "Fill detected — OCO protection is retrying automatically on the next 15s heartbeat."
    )
    rows = [
        ("Fill price", f"{_fmt_price(fill_price)} {quote}", "#f1f5f9"),
        ("Quantity", f"{_fmt_num(qty, 6)} {base}", "#e2e8f0"),
        ("Notional", f"{_fmt_num(notional, 2)} {quote}", "#e2e8f0"),
        ("Stop loss / Take profit", f"{_fmt_price(stop_loss)} / {_fmt_price(take_profit)}", "#e2e8f0"),
    ]
    if intended_entry:
        rows.insert(1, ("Planned entry / Slippage", f"{_fmt_price(intended_entry)} ({slip_bps:+.1f} bps)" if slip_bps is not None else _fmt_price(intended_entry), "#94a3b8"))

    body_html = (
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"><tr>'
        f'<td style="padding:10px 13px;background-color:{banner_bg};border:1px solid {banner_bdr};border-left:3px solid {banner_bd};border-radius:0 8px 8px 0;font-size:12px;color:{banner_fg};line-height:1.5;">'
        f'<b style="color:{banner_bd};">{h("FILLED & PROTECTED" if protected_ok else "FILLED — PROTECTING")}</b> · {h(banner_msg)}</td></tr></table>'
        '<div style="margin:16px 0 6px;font-size:10px;font-weight:800;letter-spacing:0.09em;text-transform:uppercase;color:#7e96b5;">Execution details</div>'
        + _kv_table(rows)
    )
    stepper_html = lifecycle_stepper_html(2, accent="#34d399" if protected_ok else "#fbbf24")
    footer = f'BinaryStar · Fill alert · {h(label)} · {h(sym)} · <span style="font-family:{_MONO_FONT};">{h(execution_ref)}</span>'
    return subject, "\n".join(text_lines), _wrap_html(
        subject=subject, preheader=preheader, header_html=header_html,
        body_html=body_html, footer_line=footer, stepper_html=stepper_html,
    )


def notify_order_filled(**kwargs) -> bool:
    subject, body, html_body = render_order_filled_email(**kwargs)
    return _dispatch_once(kwargs.get("mode", "live"), kwargs.get("symbol", ""), "filled",
                          str(kwargs.get("execution_ref") or ""), subject, body, html_body)


# ── 2. ONE-SHOT +1R PARTIAL TP + BE ──────────────────────────────────────────

def render_one_shot_email(
    *,
    symbol: str,
    mode: str,
    execution_ref: str,
    side: str,
    entry_price: float,
    exec_price: float,
    partial_qty: float,
    remaining_qty: float,
    new_sl: float,
    new_tp: float,
    split_executed: bool,
    oco_ok: bool = True,
    ts: Optional[int] = None,
) -> tuple[str, str, str]:
    """Pure renderer for One-Shot +1R partial TP + BE event -> (subject, text, html)."""
    h = _html.escape
    _mode_norm, label, accent, soft, border_t = _mode_meta(mode)
    sym = str(symbol).upper()
    base, quote = _split_assets(sym)
    side_u = str(side or "").upper()
    is_long = side_u == "LONG"
    sign = 1.0 if is_long else -1.0
    locked_gross = sign * (float(exec_price) - float(entry_price)) * float(partial_qty) if split_executed else 0.0
    runner_be_floor = sign * (float(new_sl) - float(entry_price)) * float(remaining_qty)
    total_floor = locked_gross + runner_be_floor
    total_qty = float(partial_qty) + float(remaining_qty)
    closed_pct = int(round((float(partial_qty) / total_qty) * 100)) if (split_executed and total_qty > 0) else 0

    if split_executed:
        subject = f"[{label}] ONE-SHOT +1R {sym} · {closed_pct}% LOCKED {_fmt_usd(locked_gross, signed=True)}"
    else:
        subject = f"[{label}] ONE-SHOT BE {sym} · SL MOVED @ {_fmt_price(new_sl)}"
    if not oco_ok:
        subject += " · OCO FAILED"

    preheader = (
        f"Exec {_fmt_price(exec_price)} · Runner {_fmt_num(remaining_qty, 6)} {base} · "
        f"BE SL {_fmt_price(new_sl)} · Runner TP {_fmt_price(new_tp)} · Floor {_fmt_usd(total_floor, signed=True)}"
    )

    text_lines = [
        f"ONE-SHOT +1R TRIGGERED — {label}",
        "",
        f"Symbol: {sym} ({side_u})",
        f"Entry: {_fmt_price(entry_price)} -> Trigger exec: {_fmt_price(exec_price)}",
        f"Action: {'Market-closed ' + str(closed_pct) + '% (' + _fmt_num(partial_qty, 6) + ' ' + base + '), locked ' + _fmt_usd(locked_gross, signed=True) + ' gross' if split_executed else 'Pure BE fallback (100% kept)'}",
        f"Runner remaining: {_fmt_num(remaining_qty, 6)} {base}",
        f"New SL (BE): {_fmt_price(new_sl)}",
        f"New TP (Runner): {_fmt_price(new_tp)}",
        f"Worst-case gross floor: {_fmt_usd(total_floor, signed=True)}",
        f"Runner OCO: {'Active' if oco_ok else 'Protection warning'}",
        f"Time: {_utc(ts)}",
        f"Execution ref: {execution_ref}",
    ]

    badge_txt = "70% LOCKED" if closed_pct == 70 else (f"{closed_pct}% LOCKED" if split_executed else "BE PROTECTED")
    sl_sublabel = "Fee-covered BE" if runner_be_floor >= 0 else "Original SL (fallback)"
    header_html = (
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"><tr>'
        '<td style="color:#2dd4bf;font-size:10.5px;letter-spacing:0.12em;font-weight:700;text-transform:uppercase;">BinaryStar · One-Shot v2 triggered</td>'
        f'<td align="right"><span style="display:inline-block;padding:3px 10px;border-radius:999px;background-color:{soft};border:1px solid {border_t};color:{accent};font-size:10.5px;font-weight:800;">● {h(label)}</span></td>'
        '</tr></table>'
        '<div style="margin-top:12px;line-height:1.3;">'
        f'<span style="font-size:26px;font-weight:800;color:#f1f5f9;vertical-align:middle;">{h(sym)}</span> '
        f'<span style="display:inline-block;padding:3px 10px;border-radius:8px;background-color:#08333a;border:1px solid #0f5f66;color:#2dd4bf;font-size:12px;font-weight:800;vertical-align:middle;">{h(badge_txt)}</span>'
        '</div>'
        f'<div style="margin-top:7px;font-size:11.5px;color:#7e96b5;font-family:{_MONO_FONT};">{h(_fmt_ts_local_and_utc(ts))} · {h(side_u)} · Entry {h(_fmt_price(entry_price))} → {h(_fmt_price(exec_price))}</div>'
        + _hero_kpi_strip([
            ("Locked Gross", _fmt_usd(locked_gross, signed=True) if split_executed else "$0.00", f"{closed_pct}% closed" if split_executed else "Pure BE", "#34d399"),
            ("Min Floor", _fmt_usd(total_floor, signed=True), "If runner hits SL", "#2dd4bf"),
            ("New SL", _fmt_price(new_sl), sl_sublabel, "#f1f5f9" if oco_ok else "#f87171"),
            ("Runner TP", _fmt_price(new_tp), f"{_fmt_num(remaining_qty, 4 if remaining_qty >= 1 else 6)} {base}", "#34d399"),
        ])
    )

    rows = [
        ("Entry → Trigger price", f"{_fmt_price(entry_price)} → {_fmt_price(exec_price)} {quote}", "#f1f5f9"),
        ("Partial closed", f"{_fmt_num(partial_qty, 6)} {base} ({closed_pct}%)" if split_executed else "0 (pure BE fallback)", "#34d399" if split_executed else "#94a3b8"),
        ("Remaining runner", f"{_fmt_num(remaining_qty, 6)} {base}", "#e2e8f0"),
        ("New SL / Runner TP", f"{_fmt_price(new_sl)} / {_fmt_price(new_tp)}", "#e2e8f0"),
        ("Runner OCO protection", "Active" if oco_ok else "OCO FAILED — check exchange immediately", "#34d399" if oco_ok else "#f87171"),
    ]
    banner_html = (
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"><tr>'
        '<td style="padding:10px 13px;background-color:#08333a;border:1px solid #0f5f66;border-left:3px solid #2dd4bf;border-radius:0 8px 8px 0;font-size:12px;color:#ccfbf1;line-height:1.5;">'
        '<b style="color:#2dd4bf;">RISK OFF THE TABLE</b> · Profit locked at +1R and remaining runner stop-loss has been moved to breakeven.</td></tr></table>'
        if oco_ok else
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"><tr>'
        '<td style="padding:10px 13px;background-color:#3a1414;border:1px solid #7f1d1d;border-left:3px solid #f87171;border-radius:0 8px 8px 0;font-size:12px;color:#fee2e2;line-height:1.5;">'
        '<b style="color:#f87171;">RUNNER OCO FAILED</b> · Partial exit ran, but runner OCO protection failed to arm — check exchange position immediately.</td></tr></table>'
    )
    body_html = (
        banner_html
        + '<div style="margin:16px 0 6px;font-size:10px;font-weight:800;letter-spacing:0.09em;text-transform:uppercase;color:#7e96b5;">One-Shot summary</div>'
        + _kv_table(rows)
    )
    stepper_html = lifecycle_stepper_html(3, accent=("#2dd4bf" if oco_ok else "#f87171"))
    footer = f'BinaryStar · One-Shot alert · {h(label)} · {h(sym)} · <span style="font-family:{_MONO_FONT};">{h(execution_ref)}</span>'
    return subject, "\n".join(text_lines), _wrap_html(
        subject=subject, preheader=preheader, header_html=header_html,
        body_html=body_html, footer_line=footer, stepper_html=stepper_html,
    )


def notify_one_shot_triggered(**kwargs) -> bool:
    subject, body, html_body = render_one_shot_email(**kwargs)
    return _dispatch_once(kwargs.get("mode", "live"), kwargs.get("symbol", ""), "one_shot",
                          str(kwargs.get("execution_ref") or ""), subject, body, html_body)


# ── 3. TRADE CLOSED (TP / BE / SL / MANUAL) ──────────────────────────────────

def _render_two_leg_visual_bar(
    *,
    pe_qty: float,
    leg2_qty: float,
    leg1_gross: float,
    leg2_gross: float,
    reason_u: str,
) -> str:
    """Proportional 2-segment inline-CSS bar showing Leg 1 (+1R) vs Leg 2 (Runner) contribution."""
    h = _html.escape
    a1, a2 = abs(leg1_gross), abs(leg2_gross)
    if a1 + a2 > 1e-9:
        w1 = max(18, min(82, int(round(100.0 * a1 / (a1 + a2)))))
    else:
        tq = max(pe_qty + leg2_qty, 1e-9)
        w1 = max(18, min(82, int(round(100.0 * pe_qty / tq))))
    w2 = 100 - w1
    c1 = "#34d399" if leg1_gross >= 0 else "#f87171"
    c2 = "#2dd4bf" if leg2_gross > 0.01 else ("#f87171" if leg2_gross < -0.01 else "#64748b")
    pct1 = int(round(100.0 * pe_qty / max(pe_qty + leg2_qty, 1e-9)))
    pct2 = 100 - pct1
    return (
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" '
        'style="border-collapse:collapse;margin:6px 0 8px;">'
        '<tr>'
        f'<td width="{w1}%" style="height:8px;background-color:{c1};border-radius:4px 0 0 4px;font-size:1px;line-height:1px;">&nbsp;</td>'
        '<td width="2" style="height:8px;background-color:#0d1d2e;font-size:1px;line-height:1px;">&nbsp;</td>'
        f'<td width="{w2}%" style="height:8px;background-color:{c2};border-radius:0 4px 4px 0;font-size:1px;line-height:1px;">&nbsp;</td>'
        '</tr></table>'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="margin-bottom:8px;"><tr>'
        f'<td style="font-size:10px;color:{c1};font-family:{_MONO_FONT};font-weight:700;">Leg 1 ({pct1}%) · {h(_fmt_usd(leg1_gross, signed=True))}</td>'
        f'<td align="right" style="font-size:10px;color:{c2};font-family:{_MONO_FONT};font-weight:700;">Runner {h(reason_u)} ({pct2}%) · {h(_fmt_usd(leg2_gross, signed=True))}</td>'
        '</tr></table>'
    )


def render_trade_closed_email(
    *,
    symbol: str,
    mode: str,
    execution_ref: str,
    side: str,
    entry_price: float,
    exit_price: float,
    exit_qty: float,
    exit_reason: str,
    fee_usd: float = 0.0,
    stop_loss: Optional[float] = None,
    fill_ts: Optional[int] = None,
    close_ts: Optional[int] = None,
    bars_held: Optional[int] = None,
    partial_exit: Optional[dict] = None,
) -> tuple[str, str, str]:
    """Pure renderer for CLOSED trade settlement -> (subject, text, html)."""
    h = _html.escape
    _mode_norm, label, accent, soft, border_t = _mode_meta(mode)
    sym = str(symbol).upper()
    base, quote = _split_assets(sym)
    side_u = str(side or "").upper()
    is_long = side_u == "LONG"
    sign = 1.0 if is_long else -1.0
    reason_u = str(exit_reason or "CLOSED").upper()

    # exit_qty and exit_price from BinanceMarginBroker and PaperBroker are ALREADY the
    # combined 100% total qty and blended weighted-average exit price across both legs.
    total_qty = float(exit_qty)
    total_gross = sign * (float(exit_price) - float(entry_price)) * total_qty
    fee = max(0.0, float(_num(fee_usd) or 0.0))
    net_usd = total_gross - fee

    # Back-derive Leg 2 for the One-Shot 2-leg card when partial_exit split executed
    pe = partial_exit if isinstance(partial_exit, dict) else None
    pe_qty = float(_num(pe.get("partial_qty")) or 0.0) if (pe is not None and pe.get("split_executed")) else 0.0
    pe_px = float(_num(pe.get("price")) or 0.0) if (pe is not None and pe_qty > 0) else 0.0
    has_two_legs = False
    leg1_gross = 0.0
    leg2_qty = 0.0
    leg2_px = 0.0
    leg2_gross = 0.0
    if pe_qty > 0 and pe_px > 0 and total_qty > pe_qty + 1e-12:
        leg2_qty = total_qty - pe_qty
        derived_leg2_px = (float(exit_price) * total_qty - pe_px * pe_qty) / leg2_qty
        if derived_leg2_px > 0:
            has_two_legs = True
            leg1_gross = sign * (pe_px - float(entry_price)) * pe_qty
            leg2_px = derived_leg2_px
            leg2_gross = total_gross - leg1_gross

    risk_unit = abs(float(entry_price) - float(stop_loss)) if (stop_loss and float(stop_loss) > 0) else None
    init_risk_usd = (risk_unit * total_qty) if (risk_unit and total_qty > 0) else None
    net_r = (net_usd / init_risk_usd) if (init_risk_usd and init_risk_usd > 0) else None
    pct_move = sign * (float(exit_price) - float(entry_price)) / float(entry_price) * 100.0 if entry_price > 0 else None
    hold_str = _fmt_hold_duration(fill_ts, close_ts, bars_held)

    r_tag = f" ({'+' if (net_r or 0) > 0 else ''}{net_r:.2f}R)" if net_r is not None else ""
    subject = f"[{label}] CLOSED {sym} {_fmt_usd(net_usd, signed=True)}{r_tag} · {reason_u}"
    preheader = (
        f"{side_u} {_fmt_price(entry_price)} → {_fmt_price(exit_price)} · "
        f"Gross {_fmt_usd(total_gross, signed=True)} · Fee {_fmt_usd(fee)} · Held {hold_str}"
    )

    text_lines = [
        f"TRADE CLOSED ({reason_u}) — {label}",
        "",
        f"Symbol: {sym} ({side_u})",
        f"Entry -> Exit: {_fmt_price(entry_price)} -> {_fmt_price(exit_price)}" + (f" ({_fmt_signed_pct(pct_move)})" if pct_move is not None else ""),
        f"Net PnL: {_fmt_usd(net_usd, signed=True)}{r_tag}",
        f"Gross PnL: {_fmt_usd(total_gross, signed=True)} | Fees: {_fmt_usd(fee)}",
        f"Hold time: {hold_str}",
        f"Closed at: {_utc(close_ts)}",
        f"Execution ref: {execution_ref}",
    ]
    if has_two_legs:
        text_lines.insert(6, f"One-Shot 2-leg: Leg1 {_fmt_num(pe_qty, 6)} {base} @ {_fmt_price(pe_px)} ({_fmt_usd(leg1_gross, signed=True)}) + Runner {_fmt_num(leg2_qty, 6)} {base} @ {_fmt_price(leg2_px)} ({_fmt_usd(leg2_gross, signed=True)})")

    is_win = net_usd > 0.01
    is_loss = net_usd < -0.01
    pnl_color = "#34d399" if is_win else ("#f87171" if is_loss else "#e2e8f0")
    reason_bg = "#063b2d" if reason_u in ("TP", "BE") or is_win else ("#3c1218" if reason_u == "SL" or is_loss else "#152033")
    reason_fg = "#34d399" if reason_u in ("TP", "BE") or is_win else ("#f87171" if reason_u == "SL" or is_loss else "#cbd5e1")
    reason_bd = "#0d684f" if reason_u in ("TP", "BE") or is_win else ("#7f1d28" if reason_u == "SL" or is_loss else "#24344d")

    header_html = (
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"><tr>'
        '<td style="color:#7e96b5;font-size:10.5px;letter-spacing:0.12em;font-weight:700;text-transform:uppercase;">BinaryStar · Trade closed</td>'
        f'<td align="right"><span style="display:inline-block;padding:3px 10px;border-radius:999px;background-color:{soft};border:1px solid {border_t};color:{accent};font-size:10.5px;font-weight:800;">● {h(label)}</span></td>'
        '</tr></table>'
        '<div style="margin-top:12px;line-height:1.3;">'
        f'<span style="font-size:26px;font-weight:800;color:#f1f5f9;vertical-align:middle;">{h(sym)}</span> '
        f'<span style="display:inline-block;padding:3px 10px;border-radius:8px;background-color:{reason_bg};border:1px solid {reason_bd};color:{reason_fg};font-size:12px;font-weight:800;vertical-align:middle;">{h(reason_u)}</span> '
        f'<span style="display:inline-block;padding:3px 9px;border-radius:8px;background-color:#152033;border:1px solid #24344d;color:#cbd5e1;font-size:11.5px;font-weight:700;vertical-align:middle;">{h(side_u)}</span>'
        '</div>'
        f'<div style="margin-top:7px;font-size:11.5px;color:#7e96b5;font-family:{_MONO_FONT};">{h(_fmt_ts_local_and_utc(close_ts))} · Held {h(hold_str)}</div>'
        + _hero_kpi_strip([
            ("Net PnL", _fmt_usd(net_usd, signed=True), f"{net_r:+.2f}R" if net_r is not None else "After fees", pnl_color),
            ("Gross PnL", _fmt_usd(total_gross, signed=True), f"Fee {_fmt_usd(fee)}", "#f1f5f9"),
            ("Entry", _fmt_price(entry_price), f"{_fmt_num(total_qty, 4 if total_qty >= 1 else 6)} {base}", "#e2e8f0"),
            ("Final Exit", _fmt_price(exit_price), _fmt_signed_pct(pct_move) if pct_move is not None else reason_u, pnl_color),
        ])
    )

    rows = [
        ("Side / Exit reason", f"{side_u} · {reason_u}", "#f1f5f9"),
        ("Entry → Final exit", f"{_fmt_price(entry_price)} → {_fmt_price(exit_price)} {quote}", "#e2e8f0"),
        ("Total size", f"{_fmt_num(total_qty, 6)} {base}", "#e2e8f0"),
        ("Gross PnL / Fees", f"{_fmt_usd(total_gross, signed=True)} / -{_fmt_usd(fee)}", "#e2e8f0"),
        ("Net PnL", f"{_fmt_usd(net_usd, signed=True)}{r_tag}", pnl_color),
        ("Hold duration", hold_str, "#94a3b8"),
    ]
    two_leg_html = ""
    if has_two_legs:
        bar_html = _render_two_leg_visual_bar(
            pe_qty=pe_qty, leg2_qty=leg2_qty, leg1_gross=leg1_gross, leg2_gross=leg2_gross, reason_u=reason_u,
        )
        two_leg_html = (
            '<div style="margin-top:14px;padding:12px 14px;background-color:#0d1d2e;border:1px solid #164e63;border-radius:10px;font-size:12px;color:#cbd5e1;line-height:1.6;">'
            '<div style="font-size:10px;font-weight:800;letter-spacing:0.08em;text-transform:uppercase;color:#2dd4bf;margin-bottom:4px;">One-Shot 2-Leg Breakdown</div>'
            + bar_html
            + f'<b style="color:#f1f5f9;">Leg 1 (+1R partial):</b> {_fmt_num(pe_qty, 6)} {h(base)} @ <span style="font-family:{_MONO_FONT};font-weight:700;color:#f1f5f9;">{h(_fmt_price(pe_px))}</span> → <b style="color:#34d399;">{h(_fmt_usd(leg1_gross, signed=True))}</b><br>'
            + f'<b style="color:#f1f5f9;">Leg 2 (Runner {h(reason_u)}):</b> {_fmt_num(leg2_qty, 6)} {h(base)} @ <span style="font-family:{_MONO_FONT};font-weight:700;color:#f1f5f9;">{h(_fmt_price(leg2_px))}</span> → <b style="color:{"#2dd4bf" if leg2_gross >= 0 else "#f87171"};">{h(_fmt_usd(leg2_gross, signed=True))}</b>'
            + '</div>'
        )

    body_html = (
        '<div style="margin:2px 0 6px;font-size:10px;font-weight:800;letter-spacing:0.09em;text-transform:uppercase;color:#7e96b5;">Settlement breakdown</div>'
        + _kv_table(rows)
        + two_leg_html
    )
    stepper_html = lifecycle_stepper_html(4, accent=pnl_color, step4_label=reason_u)
    footer = f'BinaryStar · Close alert · {h(label)} · {h(sym)} · <span style="font-family:{_MONO_FONT};">{h(execution_ref)}</span>'
    return subject, "\n".join(text_lines), _wrap_html(
        subject=subject, preheader=preheader, header_html=header_html,
        body_html=body_html, footer_line=footer, stepper_html=stepper_html,
    )


def notify_trade_closed(**kwargs) -> bool:
    subject, body, html_body = render_trade_closed_email(**kwargs)
    return _dispatch_once(kwargs.get("mode", "live"), kwargs.get("symbol", ""), "closed",
                          str(kwargs.get("execution_ref") or ""), subject, body, html_body)


def render_order_rejected_email(
    *,
    symbol: str,
    mode: str,
    execution_ref: str,
    side: str,
    order_type: str,
    qty: float,
    price: float,
    stop_loss: Optional[float] = None,
    take_profit: Optional[float] = None,
    exec_symbol: Optional[str] = None,
    error_detail: str = "",
    ts_ms: Optional[int] = None,
) -> tuple[str, str, str]:
    h = _html.escape
    sym = str(symbol or "").upper()
    ex_sym = str(exec_symbol or sym).upper()
    base, quote = _split_assets(sym)
    _, label, accent, soft, border_t = _mode_meta(mode)
    side_u = str(side or "").upper() or "LONG"
    otype_u = str(order_type or "LIMIT").upper()
    err_txt = str(error_detail or "broker_rejected").strip()
    notional = float(qty or 0.0) * float(price or 0.0)

    subject = f"[{label}] ORDER REJECTED {sym} {side_u} {otype_u} · {err_txt[:48]}"
    preheader = f"{sym} ({ex_sym}) {side_u} {otype_u} rejected by exchange: {err_txt[:100]}"
    text_lines = [
        f"BinaryStar · ORDER REJECTED [{label}]",
        f"Symbol: {sym} (exec: {ex_sym})",
        f"Order: {side_u} {otype_u} qty={_fmt_num(qty, 6)} {base} @ {_fmt_price(price)} (~{_fmt_usd(notional)})",
        f"SL / TP: {_fmt_price(stop_loss)} / {_fmt_price(take_profit)}",
        f"Reason: {err_txt}",
        f"Time: {_fmt_ts_local_and_utc(ts_ms)}",
        f"Ref: {execution_ref}",
    ]
    header_html = (
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"><tr>'
        '<td style="color:#f87171;font-size:10.5px;letter-spacing:0.12em;font-weight:800;text-transform:uppercase;">BinaryStar · Exchange Reject Alert</td>'
        f'<td align="right"><span style="display:inline-block;padding:3px 10px;border-radius:999px;background-color:{soft};border:1px solid {border_t};color:{accent};font-size:10.5px;font-weight:800;">● {h(label)}</span></td>'
        '</tr></table>'
        '<div style="margin-top:12px;line-height:1.3;">'
        f'<span style="font-size:26px;font-weight:800;color:#f1f5f9;vertical-align:middle;">{h(sym)}</span> '
        '<span style="display:inline-block;padding:3px 10px;border-radius:8px;background-color:#3c1218;border:1px solid #7f1d28;color:#fca5a5;font-size:12px;font-weight:800;vertical-align:middle;">REJECTED</span> '
        f'<span style="display:inline-block;padding:3px 9px;border-radius:8px;background-color:#152033;border:1px solid #24344d;color:#cbd5e1;font-size:11.5px;font-weight:700;vertical-align:middle;">{h(side_u)} {h(otype_u)}</span>'
        '</div>'
        f'<div style="margin-top:7px;font-size:11.5px;color:#7e96b5;font-family:{_MONO_FONT};">{h(_fmt_ts_local_and_utc(ts_ms))} · exec {h(ex_sym)}</div>'
    )
    alert_box = (
        '<div style="margin:2px 0 14px;padding:12px 14px;background-color:#2b0d14;border:1px solid #7f1d28;border-radius:10px;font-size:12.5px;color:#fecaca;line-height:1.55;">'
        '<div style="font-size:10px;font-weight:800;letter-spacing:0.08em;text-transform:uppercase;color:#f87171;margin-bottom:4px;">Exchange Error</div>'
        f'<span style="font-family:{_MONO_FONT};font-weight:700;color:#fef2f2;">{h(err_txt)}</span>'
        '</div>'
    )
    rows = [
        ("Execution symbol", ex_sym, "#f1f5f9"),
        ("Side / Type", f"{side_u} · {otype_u}", "#e2e8f0"),
        ("Size / Notional", f"{_fmt_num(qty, 6)} {base} (~{_fmt_usd(notional)})", "#e2e8f0"),
        ("Target entry", f"{_fmt_price(price)} {quote}", "#e2e8f0"),
        ("Stop Loss / Take Profit", f"{_fmt_price(stop_loss)} / {_fmt_price(take_profit)}", "#94a3b8"),
    ]
    body_html = alert_box + _kv_table(rows)
    footer = f'BinaryStar · Reject alert · {h(label)} · {h(sym)} · <span style="font-family:{_MONO_FONT};">{h(execution_ref)}</span>'
    return subject, "\n".join(text_lines), _wrap_html(
        subject=subject, preheader=preheader, header_html=header_html,
        body_html=body_html, footer_line=footer,
    )


def notify_order_rejected(**kwargs) -> bool:
    subject, body, html_body = render_order_rejected_email(**kwargs)
    return _dispatch_once(kwargs.get("mode", "live"), kwargs.get("symbol", ""), "rejected",
                          str(kwargs.get("execution_ref") or ""), subject, body, html_body)
