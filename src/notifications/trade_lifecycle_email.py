"""Trade lifecycle email alerts: FILLED, ONE-SHOT +1R, and CLOSED (TP/BE/SL/MANUAL).

Companion to `order_email.py` (which fires on actionable ENTER order intents).
Shares the exact same SMTP settings, mobile-first 600px Gmail-safe inline-CSS
visual language, hidden inbox preheader, strict idempotent deduplication, and
best-effort async delivery (never blocks or disrupts trading).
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
    _fmt_usd,
    _num,
    _send_sync,
    _split_assets,
    _utc,
    email_configured,
)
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


def _mode_meta(mode: str) -> tuple[str, str, str, str]:
    m = "paper" if str(mode).lower() == "paper" else "live"
    if m == "paper":
        return m, "PAPER LIVE", "#2563eb", "#eff6ff"
    return m, "LIVE", "#dc2626", "#fef2f2"


def _wrap_html(*, subject: str, preheader: str, header_html: str, body_html: str, footer_line: str) -> str:
    h = _html.escape
    preheader_html = (
        f'<div style="display:none;max-height:0;max-width:0;overflow:hidden;opacity:0;mso-hide:all;'
        f'font-size:1px;line-height:1px;color:#f1f5f9;">{h(preheader)}' + ("&zwnj;&nbsp;" * 24) + '</div>'
    )
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1.0"><title>{h(subject)}</title></head>
<body style="margin:0;padding:0;background-color:#f1f5f9;font-family:{_SANS_FONT};color:#1e293b;-webkit-text-size-adjust:100%;">
{preheader_html}
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="background-color:#f1f5f9;padding:18px 10px;"><tr><td align="center">
<table role="presentation" width="600" cellpadding="0" cellspacing="0" border="0" style="width:100%;max-width:600px;background-color:#ffffff;border:1px solid #e2e8f0;border-radius:16px;overflow:hidden;">
<tr><td style="background-color:#0f172a;padding:22px 22px 20px 22px;">{header_html}</td></tr>
<tr><td style="padding:18px 22px 6px 22px;">{body_html}</td></tr>
<tr><td style="padding:16px 22px 20px 22px;">
  <div style="border-top:1px solid #e2e8f0;padding-top:12px;color:#94a3b8;font-size:10.5px;line-height:1.6;">
    {footer_line}<br>Execution lifecycle alert — not investment advice.
  </div>
</td></tr>
</table>
</td></tr></table>
</body></html>"""


def _kv_table(rows: list[tuple[str, str, str]]) -> str:
    h = _html.escape
    trs = "".join(
        f'<tr><td style="padding:7px 0;border-bottom:1px solid #f1f5f9;font-size:12px;color:#64748b;">{h(k)}</td>'
        f'<td align="right" style="padding:7px 0;border-bottom:1px solid #f1f5f9;font-size:12px;color:{c};'
        f'font-family:{_MONO_FONT};font-weight:600;">{h(v)}</td></tr>'
        for k, v, c in rows
    )
    return f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="border-collapse:collapse;">{trs}</table>'


def _hero_kpi_strip(items: list[tuple[str, str, str, str]]) -> str:
    h = _html.escape
    w = f"{100 // max(1, len(items))}%"
    cells = []
    for idx, (lbl, val, sub, color) in enumerate(items):
        bl = "" if idx == 0 else "border-left:1px solid #334155;"
        cells.append(
            f'<td width="{w}" valign="top" style="padding:10px 8px;{bl}">'
            f'<div style="font-size:9.5px;font-weight:700;letter-spacing:0.06em;text-transform:uppercase;color:#94a3b8;margin-bottom:3px;">{h(lbl)}</div>'
            f'<div style="font-family:{_MONO_FONT};font-size:14.5px;font-weight:800;color:{color};line-height:1.2;">{h(val)}</div>'
            f'<div style="margin-top:2px;font-size:10px;color:#cbd5e1;line-height:1.25;">{h(sub)}</div>'
            '</td>'
        )
    return (
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" '
        'style="margin-top:16px;background-color:#1e293b;border:1px solid #334155;border-radius:10px;border-collapse:separate;">'
        '<tr>' + "".join(cells) + '</tr></table>'
    )


def _dispatch_once(mode: str, symbol: str, kind: str, execution_ref: str,
                   subject: str, body: str, html_body: str) -> bool:
    if not email_configured():
        return False
    key = (str(mode), str(symbol).upper(), str(kind), str(execution_ref or ""))
    with _LIFECYCLE_LOCK:
        if key in _LIFECYCLE_SENT:
            return False
        _LIFECYCLE_SENT.add(key)

    def _run() -> None:
        ok = _send_sync(subject, body, html_body)
        if ok:
            log_event("email", f"lifecycle_{kind}_email_sent", symbol=symbol, mode=mode,
                      execution_ref=execution_ref, subject=subject)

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
    mode_norm, label, accent, soft = _mode_meta(mode)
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

    side_bg = "#065f46" if is_long else "#991b1b"
    side_fg = "#6ee7b7" if is_long else "#fca5a5"
    side_arrow = "▲" if is_long else "▼"
    oco_bg = "#064e3b" if protected_ok else "#78350f"
    oco_fg = "#6ee7b7" if protected_ok else "#fcd34d"
    slip_str = f"{slip_bps:+.1f} bps" if slip_bps is not None else (order_type.upper() or "Filled")

    header_html = (
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"><tr>'
        '<td style="color:#94a3b8;font-size:10.5px;letter-spacing:0.12em;font-weight:700;text-transform:uppercase;">BinaryStar · Fill confirmed</td>'
        f'<td align="right"><span style="display:inline-block;padding:4px 10px;border-radius:999px;background-color:{soft};color:{accent};font-size:10.5px;font-weight:800;">● {h(label)}</span></td>'
        '</tr></table>'
        '<div style="margin-top:14px;line-height:1.25;">'
        f'<span style="font-size:26px;font-weight:800;color:#f8fafc;vertical-align:middle;">{h(sym)}</span> '
        f'<span style="display:inline-block;padding:4px 10px;border-radius:8px;background-color:{side_bg};color:{side_fg};font-size:12px;font-weight:800;vertical-align:middle;">{side_arrow} {h(side_u)}</span> '
        f'<span style="display:inline-block;padding:4px 9px;border-radius:8px;background-color:{oco_bg};color:{oco_fg};font-size:11px;font-weight:800;vertical-align:middle;">{h(oco_tag)}</span>'
        '</div>'
        f'<div style="margin-top:7px;font-size:11.5px;color:#94a3b8;">{h(_utc(fill_ts))} · {h(order_type.upper() or "ORDER")}</div>'
        + _hero_kpi_strip([
            ("Fill Price", _fmt_price(fill_price), slip_str, "#ffffff"),
            (f"Qty ({base})", _fmt_num(qty, 4 if qty >= 1 else 6), _fmt_usd(notional), "#f8fafc"),
            ("Stop Loss", _fmt_price(stop_loss), _fmt_usd(-risk_usd, signed=True) if risk_usd else "Initial SL", "#fca5a5"),
            ("Take Profit", _fmt_price(take_profit), "Initial TP", "#6ee7b7"),
        ])
    )

    banner_bg = "#ecfdf5" if protected_ok else "#fffbeb"
    banner_bd = "#059669" if protected_ok else "#d97706"
    banner_fg = "#065f46" if protected_ok else "#92400e"
    banner_msg = (
        "Position is live and protected with active SL/TP OCO bracket."
        if protected_ok
        else "Fill detected — OCO protection is retrying automatically on the next 15s heartbeat."
    )
    rows = [
        ("Fill price", f"{_fmt_price(fill_price)} {quote}", "#0f172a"),
        ("Quantity", f"{_fmt_num(qty, 6)} {base}", "#0f172a"),
        ("Notional", f"{_fmt_num(notional, 2)} {quote}", "#0f172a"),
        ("Stop loss / Take profit", f"{_fmt_price(stop_loss)} / {_fmt_price(take_profit)}", "#0f172a"),
    ]
    if intended_entry:
        rows.insert(1, ("Planned entry / Slippage", f"{_fmt_price(intended_entry)} ({slip_bps:+.1f} bps)" if slip_bps is not None else _fmt_price(intended_entry), "#475569"))

    body_html = (
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"><tr>'
        f'<td style="padding:10px 13px;background-color:{banner_bg};border-left:4px solid {banner_bd};border-radius:0 8px 8px 0;font-size:12px;color:{banner_fg};line-height:1.5;">'
        f'<b>{h("FILLED & PROTECTED" if protected_ok else "FILLED — PROTECTING")}</b> · {h(banner_msg)}</td></tr></table>'
        '<div style="margin:18px 0 6px;font-size:10.5px;font-weight:800;letter-spacing:0.08em;text-transform:uppercase;color:#64748b;">Execution details</div>'
        + _kv_table(rows)
    )
    footer = f'BinaryStar · Fill alert · {h(label)} · {h(sym)} · <span style="font-family:{_MONO_FONT};">{h(execution_ref)}</span>'
    return subject, "\n".join(text_lines), _wrap_html(
        subject=subject, preheader=preheader, header_html=header_html, body_html=body_html, footer_line=footer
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
    mode_norm, label, accent, soft = _mode_meta(mode)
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

    header_html = (
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"><tr>'
        '<td style="color:#7dd3fc;font-size:10.5px;letter-spacing:0.12em;font-weight:700;text-transform:uppercase;">BinaryStar · One-Shot v2 triggered</td>'
        f'<td align="right"><span style="display:inline-block;padding:4px 10px;border-radius:999px;background-color:{soft};color:{accent};font-size:10.5px;font-weight:800;">● {h(label)}</span></td>'
        '</tr></table>'
        '<div style="margin-top:14px;line-height:1.25;">'
        f'<span style="font-size:26px;font-weight:800;color:#f8fafc;vertical-align:middle;">{h(sym)}</span> '
        f'<span style="display:inline-block;padding:4px 10px;border-radius:8px;background-color:#0369a1;color:#e0f2fe;font-size:12px;font-weight:800;vertical-align:middle;">{"70% LOCKED" if closed_pct == 70 else (f"{closed_pct}% LOCKED" if split_executed else "BE PROTECTED")}</span>'
        '</div>'
        f'<div style="margin-top:7px;font-size:11.5px;color:#94a3b8;">{h(_utc(ts))} · {h(side_u)} · Entry {h(_fmt_price(entry_price))} → {h(_fmt_price(exec_price))}</div>'
        + _hero_kpi_strip([
            ("Locked Gross", _fmt_usd(locked_gross, signed=True) if split_executed else "$0.00", f"{closed_pct}% closed" if split_executed else "Pure BE", "#34d399"),
            ("Min Floor", _fmt_usd(total_floor, signed=True), "If runner hits BE", "#6ee7b7"),
            ("New BE SL", _fmt_price(new_sl), "Fee-covered BE", "#f8fafc"),
            ("Runner TP", _fmt_price(new_tp), f"{_fmt_num(remaining_qty, 4 if remaining_qty >= 1 else 6)} {base}", "#34d399"),
        ])
    )

    rows = [
        ("Entry → Trigger price", f"{_fmt_price(entry_price)} → {_fmt_price(exec_price)} {quote}", "#0f172a"),
        ("Partial closed", f"{_fmt_num(partial_qty, 6)} {base} ({closed_pct}%)" if split_executed else "0 (pure BE fallback)", "#047857" if split_executed else "#475569"),
        ("Remaining runner", f"{_fmt_num(remaining_qty, 6)} {base}", "#0f172a"),
        ("New SL (BE) / Runner TP", f"{_fmt_price(new_sl)} / {_fmt_price(new_tp)}", "#0f172a"),
        ("Runner OCO protection", "Active" if oco_ok else "Check exchange immediately", "#047857" if oco_ok else "#dc2626"),
    ]
    body_html = (
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"><tr>'
        '<td style="padding:10px 13px;background-color:#f0f9ff;border-left:4px solid #0284c7;border-radius:0 8px 8px 0;font-size:12px;color:#0c4a6e;line-height:1.5;">'
        '<b>RISK OFF THE TABLE</b> · Profit locked at +1R and remaining runner stop-loss has been moved to breakeven.</td></tr></table>'
        '<div style="margin:18px 0 6px;font-size:10.5px;font-weight:800;letter-spacing:0.08em;text-transform:uppercase;color:#64748b;">One-Shot summary</div>'
        + _kv_table(rows)
    )
    footer = f'BinaryStar · One-Shot alert · {h(label)} · {h(sym)} · <span style="font-family:{_MONO_FONT};">{h(execution_ref)}</span>'
    return subject, "\n".join(text_lines), _wrap_html(
        subject=subject, preheader=preheader, header_html=header_html, body_html=body_html, footer_line=footer
    )


def notify_one_shot_triggered(**kwargs) -> bool:
    subject, body, html_body = render_one_shot_email(**kwargs)
    return _dispatch_once(kwargs.get("mode", "live"), kwargs.get("symbol", ""), "one_shot",
                          str(kwargs.get("execution_ref") or ""), subject, body, html_body)


# ── 3. TRADE CLOSED (TP / BE / SL / MANUAL) ──────────────────────────────────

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
    mode_norm, label, accent, soft = _mode_meta(mode)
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
    pnl_color = "#34d399" if is_win else ("#fca5a5" if is_loss else "#e2e8f0")
    reason_bg = "#065f46" if reason_u in ("TP", "BE") or is_win else ("#991b1b" if reason_u == "SL" or is_loss else "#334155")
    reason_fg = "#6ee7b7" if reason_u in ("TP", "BE") or is_win else ("#fca5a5" if reason_u == "SL" or is_loss else "#e2e8f0")

    header_html = (
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"><tr>'
        '<td style="color:#94a3b8;font-size:10.5px;letter-spacing:0.12em;font-weight:700;text-transform:uppercase;">BinaryStar · Trade closed</td>'
        f'<td align="right"><span style="display:inline-block;padding:4px 10px;border-radius:999px;background-color:{soft};color:{accent};font-size:10.5px;font-weight:800;">● {h(label)}</span></td>'
        '</tr></table>'
        '<div style="margin-top:14px;line-height:1.25;">'
        f'<span style="font-size:26px;font-weight:800;color:#f8fafc;vertical-align:middle;">{h(sym)}</span> '
        f'<span style="display:inline-block;padding:4px 10px;border-radius:8px;background-color:{reason_bg};color:{reason_fg};font-size:12px;font-weight:800;vertical-align:middle;">{h(reason_u)}</span> '
        f'<span style="display:inline-block;padding:4px 9px;border-radius:8px;background-color:#1e293b;border:1px solid #334155;color:#cbd5e1;font-size:11.5px;font-weight:700;vertical-align:middle;">{h(side_u)}</span>'
        '</div>'
        f'<div style="margin-top:7px;font-size:11.5px;color:#94a3b8;">{h(_utc(close_ts))} · Held {h(hold_str)}</div>'
        + _hero_kpi_strip([
            ("Net PnL", _fmt_usd(net_usd, signed=True), f"{net_r:+.2f}R" if net_r is not None else "After fees", pnl_color),
            ("Gross PnL", _fmt_usd(total_gross, signed=True), f"Fee {_fmt_usd(fee)}", "#f8fafc"),
            ("Entry", _fmt_price(entry_price), f"{_fmt_num(total_qty, 4 if total_qty >= 1 else 6)} {base}", "#e2e8f0"),
            ("Final Exit", _fmt_price(exit_price), _fmt_signed_pct(pct_move) if pct_move is not None else reason_u, pnl_color),
        ])
    )

    rows = [
        ("Side / Exit reason", f"{side_u} · {reason_u}", "#0f172a"),
        ("Entry → Final exit", f"{_fmt_price(entry_price)} → {_fmt_price(exit_price)} {quote}", "#0f172a"),
        ("Total size", f"{_fmt_num(total_qty, 6)} {base}", "#0f172a"),
        ("Gross PnL / Fees", f"{_fmt_usd(total_gross, signed=True)} / -{_fmt_usd(fee)}", "#0f172a"),
        ("Net PnL", f"{_fmt_usd(net_usd, signed=True)}{r_tag}", "#047857" if is_win else ("#b91c1c" if is_loss else "#334155")),
        ("Hold duration", hold_str, "#475569"),
    ]
    two_leg_html = ""
    if has_two_legs:
        two_leg_html = (
            '<div style="margin-top:14px;padding:11px 14px;background-color:#f0f9ff;border:1px solid #bae6fd;border-radius:10px;font-size:12px;color:#0c4a6e;line-height:1.6;">'
            '<div style="font-size:10px;font-weight:800;letter-spacing:0.07em;text-transform:uppercase;color:#0369a1;margin-bottom:4px;">One-Shot 2-Leg Breakdown</div>'
            f'<b>Leg 1 (+1R partial):</b> {_fmt_num(pe_qty, 6)} {h(base)} @ <span style="font-family:{_MONO_FONT};font-weight:700;">{h(_fmt_price(pe_px))}</span> → <b>{h(_fmt_usd(leg1_gross, signed=True))}</b><br>'
            f'<b>Leg 2 (Runner {h(reason_u)}):</b> {_fmt_num(leg2_qty, 6)} {h(base)} @ <span style="font-family:{_MONO_FONT};font-weight:700;">{h(_fmt_price(leg2_px))}</span> → <b>{h(_fmt_usd(leg2_gross, signed=True))}</b>'
            '</div>'
        )

    body_html = (
        '<div style="margin:4px 0 6px;font-size:10.5px;font-weight:800;letter-spacing:0.08em;text-transform:uppercase;color:#64748b;">Settlement breakdown</div>'
        + _kv_table(rows)
        + two_leg_html
    )
    footer = f'BinaryStar · Close alert · {h(label)} · {h(sym)} · <span style="font-family:{_MONO_FONT};">{h(execution_ref)}</span>'
    return subject, "\n".join(text_lines), _wrap_html(
        subject=subject, preheader=preheader, header_html=header_html, body_html=body_html, footer_line=footer
    )


def notify_trade_closed(**kwargs) -> bool:
    subject, body, html_body = render_trade_closed_email(**kwargs)
    return _dispatch_once(kwargs.get("mode", "live"), kwargs.get("symbol", ""), "closed",
                          str(kwargs.get("execution_ref") or ""), subject, body, html_body)
