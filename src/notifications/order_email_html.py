"""Obsidian Dark HUD HTML rendering layer for order-intent email alerts.

Extracted from ``src/notifications/order_email.py`` to keep context building /
SMTP transport cleanly separated from Gmail-safe inline-CSS markup.
Also exports ``lifecycle_stepper_html`` shared by ``trade_lifecycle_email.py``.
"""
from __future__ import annotations

import html as _html
import math
from typing import Any

_MONO_FONT = "ui-monospace,SFMono-Regular,Menlo,Monaco,Consolas,'Liberation Mono',monospace"
_SANS_FONT = "-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif"


def _num(x: Any) -> float | None:
    if x is None:
        return None
    try:
        v = float(x)
        return v if math.isfinite(v) else None
    except (TypeError, ValueError):
        return None


def _fmt_num(x: Any, digits: int = 4) -> str:
    v = _num(x)
    if v is None:
        return "—"
    return f"{v:.{digits}f}".rstrip("0").rstrip(".") or "0"


def _fmt_price(x: Any) -> str:
    v = _num(x)
    if v is None:
        return "—"
    digits = 6 if 0 < abs(v) < 1 else 4
    return _fmt_num(v, digits)


def _fmt_signed_pct(x: Any, digits: int = 2) -> str:
    if x is None:
        return "—"
    v = float(x)
    sign = "+" if v > 0 else ""
    return f"{sign}{v:.{digits}f}%"


def _fmt_usd(x: Any, *, signed: bool = False, digits: int = 2) -> str:
    if x is None:
        return "—"
    v = float(x)
    if signed:
        sign = "+" if v > 0 else ("-" if v < 0 else "")
        return f"{sign}${abs(v):.{digits}f}"
    return f"${v:.{digits}f}"


def _fmt_duration(minutes: Any) -> str:
    try:
        m = int(minutes or 0)
    except (TypeError, ValueError):
        return "—"
    if m <= 0:
        return "—"
    if m % 60 == 0 and m >= 60:
        h = m // 60
        return f"{h}h ({m} min)"
    return f"{m} min"


def _pill(text: str, *, bg: str, fg: str, border: str = "") -> str:
    h = _html.escape
    b_css = f"border:1px solid {border};" if border else ""
    return (
        f'<span style="display:inline-block;margin:0 4px 4px 0;padding:3px 9px;'
        f'border-radius:999px;background-color:{bg};color:{fg};{b_css}'
        f'font-size:11px;font-weight:700;line-height:1.3;white-space:nowrap;">{h(text)}</span>'
    )


def _tone_colors(tone: str) -> tuple[str, str, str]:
    """Obsidian Dark HUD pill tones (bg, fg, border)."""
    if tone == "bull":
        return ("#063b2d", "#34d399", "#0d684f")
    if tone == "bear":
        return ("#3c1218", "#f87171", "#7f1d28")
    if tone == "warn":
        return ("#3a2608", "#fbbf24", "#78490c")
    if tone == "info":
        return ("#0a2742", "#38bdf8", "#164e78")
    return ("#152033", "#94a3b8", "#24344d")


def lifecycle_stepper_html(
    active_step: int,
    *,
    accent: str = "#38bdf8",
    step4_label: str = "CLOSED",
) -> str:
    """Gmail-safe 4-stage trade lifecycle stepper (INTENT -> FILLED -> +1R BE -> CLOSED)."""
    h = _html.escape
    stages = [
        (1, "INTENT"),
        (2, "FILLED"),
        (3, "+1R BE"),
        (4, step4_label),
    ]
    cells: list[str] = []
    for idx, name in stages:
        if idx < active_step:
            bar_col = "#0d684f"
            dot = '<span style="color:#34d399;font-weight:800;">&#10003;</span>'
            txt_col = "#94a3b8"
            weight = "700"
        elif idx == active_step:
            bar_col = accent
            dot = f'<span style="color:{accent};font-weight:800;">&#9679;</span>'
            txt_col = "#f1f5f9"
            weight = "800"
        else:
            bar_col = "#172236"
            dot = '<span style="color:#3b4f6b;">&#9675;</span>'
            txt_col = "#526582"
            weight = "600"
        cells.append(
            f'<td width="25%" align="center" style="padding:8px 4px 9px;border-top:2px solid {bar_col};'
            f'font-size:10px;letter-spacing:0.06em;font-weight:{weight};color:{txt_col};'
            f'font-family:{_MONO_FONT};white-space:nowrap;">{dot}&nbsp;{h(name)}</td>'
        )
    return (
        '<tr><td style="background-color:#09101d;border-bottom:1px solid #1b283d;padding:0 14px;">'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="border-collapse:collapse;">'
        '<tr>' + "".join(cells) + '</tr></table></td></tr>'
    )


def _render_compact_sizing_footer(ctx: dict[str, Any], sizing: Any) -> str:
    """Compact 1-2 line sizing, fee & limit expiry strip embedded inside the Order Plan card."""
    h = _html.escape
    quote = ctx["quote_asset"]
    base = ctx["base_asset"]
    skip_banner = ""
    if sizing is not None and not bool(getattr(sizing, "ok", False)):
        reason = getattr(sizing, "reason", "") or "not executable"
        skip_banner = (
            '<div style="margin-top:8px;padding:6px 10px;background-color:#3a2608;border:1px solid #78490c;'
            f'border-radius:6px;font-size:11px;color:#fbbf24;font-weight:700;">SIZING SKIP — {h(reason)}</div>'
        )

    parts: list[str] = []
    if sizing is not None:
        qty_s = _fmt_num(getattr(sizing, "qty", None), 6)
        notional_s = _fmt_num(getattr(sizing, "notional_usdt", None), 2)
        cap_s = _fmt_num(getattr(sizing, "notional_cap_usdt", None), 2)
        risk_s = _fmt_num(getattr(sizing, "risk_usdt", None), 2)
        rpct_s = _fmt_num(getattr(sizing, "risk_pct_effective", None), 2)
        rsrc = str(getattr(sizing, "risk_base_source", "") or "cap")
        parts.append(f"Size {qty_s} {base}")
        parts.append(f"Notional {notional_s} / {cap_s} {quote}")
        parts.append(f"1R {risk_s} {quote} ({rpct_s}% {rsrc})")
    elif ctx["qty"] is not None:
        parts.append(f"Size {_fmt_num(ctx['qty'], 6)} {base}")
        if ctx["notional"] is not None:
            parts.append(f"Notional {_fmt_num(ctx['notional'], 2)} {quote}")

    if ctx["est_rt_fee"] is not None:
        rt_rate = ctx.get("rt_fee_rate")
        rt_pct_str = f"{rt_rate * 100.0:.3f}".rstrip("0").rstrip(".") if rt_rate is not None else ""
        maker_tag = " · 0% maker" if (ctx["is_limit"] and ctx.get("maker_fee_rate") == 0.0) else ""
        fee_r_bit = f" · {_fmt_num(ctx['fee_r'], 2)}R" if ctx["fee_r"] is not None else ""
        fee_meta = f" ({rt_pct_str}% RT{maker_tag}{fee_r_bit})" if rt_pct_str else ""
        parts.append(f"Est. fee {_fmt_usd(ctx['est_rt_fee'])}{fee_meta}")

    if ctx.get("execution_symbol") and ctx["execution_symbol"] != ctx["symbol"]:
        parts.append(f"Exec pair {ctx['execution_symbol']}")

    if ctx["is_limit"] and int(ctx["timeout_min"] or 0) > 0:
        parts.append(f"Pending timeout {_fmt_duration(ctx['timeout_min'])}")

    if not parts and not skip_banner:
        return ""

    line_html = (
        f'<div style="margin-top:10px;padding-top:9px;border-top:1px solid #1c2a40;'
        f'font-size:11px;line-height:1.55;color:#8fa6c4;font-family:{_MONO_FONT};">'
        f'{h(" · ".join(parts))}</div>'
        if parts else ""
    )
    return skip_banner + line_html


def _render_order_plan_hud_html(ctx: dict[str, Any], *, sizing: Any = None) -> str:
    """Unified Obsidian Dark HUD Order Plan: proportional R-multiple rail + price metrics + compact sizing footer."""
    h = _html.escape
    rr = ctx["rr_gross"]
    entry = ctx["eff_entry"]
    sl = ctx["sl"]
    tp = ctx["tp"]
    os_plan = ctx["one_shot"]
    entry_label = "Limit price" if ctx["is_limit"] else "Entry ref"

    sl_sub_bits = []
    if ctx["sl_pct"] is not None:
        sl_sub_bits.append(_fmt_signed_pct(ctx["sl_pct"]))
    if ctx["sl_atr_micro"] is not None:
        sl_sub_bits.append(f"{ctx['sl_atr_micro']:.2f}× ATR")
    sl_sub = " · ".join(sl_sub_bits)

    entry_sub = (
        f"{_fmt_signed_pct(ctx['entry_vs_mark_pct'])} vs mark"
        if (ctx["is_limit"] and ctx["entry_vs_mark_pct"] is not None)
        else ("Limit order" if ctx["is_limit"] else "Market")
    )

    tp_sub_bits = []
    if ctx["tp_pct"] is not None:
        tp_sub_bits.append(_fmt_signed_pct(ctx["tp_pct"]))
    if ctx["tp_atr_micro"] is not None:
        tp_sub_bits.append(f"{ctx['tp_atr_micro']:.2f}× ATR")
    tp_sub = " · ".join(tp_sub_bits)

    bar_html = ""
    has_mid_1r = False
    trigger_r = float(os_plan["trigger_r"]) if os_plan is not None else 0.0
    if rr is not None and rr > 0 and entry is not None and sl is not None and tp is not None:
        has_mid_1r = (os_plan is not None) and (0.15 < trigger_r < rr - 0.08)
        total_span = 1.0 + rr
        risk_w = max(14, min(42, int(round(100.0 * (1.0 / total_span)))))
        rem_w = 100 - risk_w
        if has_mid_1r:
            r1_w = max(16, min(rem_w - 14, int(round(rem_w * (trigger_r / rr)))))
            runner_w = max(14, rem_w - r1_w)
            bar_cells = (
                f'<td width="{risk_w}%" style="height:8px;background-color:#f87171;'
                f'border-radius:4px 0 0 4px;font-size:1px;line-height:1px;">&nbsp;</td>'
                f'<td width="2" style="height:8px;background-color:#f1f5f9;font-size:1px;line-height:1px;">&nbsp;</td>'
                f'<td width="{r1_w}%" style="height:8px;background-color:#38bdf8;font-size:1px;line-height:1px;">&nbsp;</td>'
                f'<td width="2" style="height:8px;background-color:#2dd4bf;font-size:1px;line-height:1px;">&nbsp;</td>'
                f'<td width="{runner_w}%" style="height:8px;background-color:#34d399;'
                f'border-radius:0 4px 4px 0;font-size:1px;line-height:1px;">&nbsp;</td>'
            )
        else:
            bar_cells = (
                f'<td width="{risk_w}%" style="height:8px;background-color:#f87171;'
                f'border-radius:4px 0 0 4px;font-size:1px;line-height:1px;">&nbsp;</td>'
                f'<td width="2" style="height:8px;background-color:#f1f5f9;font-size:1px;line-height:1px;">&nbsp;</td>'
                f'<td width="{rem_w}%" style="height:8px;background-color:#34d399;'
                f'border-radius:0 4px 4px 0;font-size:1px;line-height:1px;">&nbsp;</td>'
            )
        bar_html = (
            '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" '
            'style="border-collapse:collapse;margin-bottom:10px;">'
            f'<tr>{bar_cells}</tr></table>'
        )

    def leg_cell(
        width_pct: str,
        align: str,
        lbl: str,
        price_str: str,
        sub: str,
        *,
        lbl_col: str,
        val_col: str,
    ) -> str:
        sub_html = (
            f'<div style="margin-top:2px;font-size:10px;color:#7e96b5;font-family:{_MONO_FONT};">{h(sub)}</div>'
            if sub else ""
        )
        return (
            f'<td width="{width_pct}" valign="top" align="{align}" style="padding:2px 3px;">'
            f'<div style="font-size:9.5px;font-weight:700;letter-spacing:0.05em;text-transform:uppercase;color:{lbl_col};">{h(lbl)}</div>'
            f'<div style="margin-top:2px;font-family:{_MONO_FONT};font-size:13.5px;font-weight:800;color:{val_col};">{h(price_str)}</div>'
            f'{sub_html}</td>'
        )

    if has_mid_1r and os_plan is not None:
        trig_sub = _fmt_signed_pct(os_plan["trigger_pct"])
        legend_cells = (
            leg_cell("25%", "left", "Stop loss", _fmt_price(sl), sl_sub, lbl_col="#f87171", val_col="#fca5a5")
            + leg_cell("25%", "center", entry_label, _fmt_price(entry), entry_sub, lbl_col="#94a3b8", val_col="#f1f5f9")
            + leg_cell("25%", "center", f"+{_fmt_num(trigger_r, 1)}R", _fmt_price(os_plan["trigger_price"]), trig_sub, lbl_col="#38bdf8", val_col="#7dd3fc")
            + leg_cell("25%", "right", "Take profit", _fmt_price(tp), tp_sub, lbl_col="#34d399", val_col="#6ee7b7")
        )
    else:
        legend_cells = (
            leg_cell("33%", "left", "Stop loss", _fmt_price(sl), sl_sub, lbl_col="#f87171", val_col="#fca5a5")
            + leg_cell("34%", "center", entry_label, _fmt_price(entry), entry_sub, lbl_col="#94a3b8", val_col="#f1f5f9")
            + leg_cell("33%", "right", "Take profit", _fmt_price(tp), tp_sub, lbl_col="#34d399", val_col="#6ee7b7")
        )

    arrow = "▲ LONG RISK → REWARD" if ctx["side"] == "LONG" else "▼ SHORT RISK → REWARD"
    rr_tag = f"{_fmt_num(rr, 2)}R GROSS" if rr is not None else ""
    if ctx["rr_net"] is not None:
        rr_tag = f"{_fmt_num(rr, 2)}R · NET {_fmt_num(ctx['rr_net'], 2)}R" if rr is not None else f"NET {_fmt_num(ctx['rr_net'], 2)}R"

    sizing_footer = _render_compact_sizing_footer(ctx, sizing)
    return (
        '<div style="margin-top:14px;padding:13px 14px;background-color:#101a2c;border:1px solid #1e2d44;border-radius:10px;">'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="margin-bottom:8px;"><tr>'
        f'<td style="font-size:10px;font-weight:800;letter-spacing:0.08em;text-transform:uppercase;color:#7e96b5;">{h(arrow)}</td>'
        f'<td align="right" style="font-size:10px;font-weight:700;color:#38bdf8;font-family:{_MONO_FONT};">{h(rr_tag)}</td>'
        '</tr></table>'
        f'{bar_html}'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="border-collapse:collapse;">'
        f'<tr>{legend_cells}</tr></table>'
        f'{sizing_footer}'
        '</div>'
    )


def _render_one_shot_html(ctx: dict[str, Any]) -> str:
    h = _html.escape
    os_plan = ctx["one_shot"]
    if os_plan is None:
        return ""
    base = ctx["base_asset"]
    cadence = "15s Heartbeat" if ctx["mode"] == "live" else "Intrabar Sim"

    if os_plan["can_split"]:
        p_qty_bit = (
            f" · <b style=\"color:#f1f5f9;\">{h(_fmt_num(os_plan['partial_qty'], 6))} {h(base)}</b>"
            if os_plan["partial_qty"] is not None else ""
        )
        p_usd_bit = (
            f" → locks <b style=\"color:#34d399;\">{h(_fmt_usd(os_plan['partial_gross_usd'], signed=True))}</b> gross"
            if os_plan["partial_gross_usd"] is not None else ""
        )
        r_qty_bit = (
            f" ({h(_fmt_num(os_plan['remaining_qty'], 6))} {h(base)})"
            if os_plan["remaining_qty"] is not None else ""
        )
        be_total_bit = (
            f" · floor <b style=\"color:#34d399;\">{h(_fmt_usd(os_plan['locked_total_at_be_usd'], signed=True))}</b>"
            if os_plan["locked_total_at_be_usd"] is not None else ""
        )
        boost_badge = (
            ' <span style="display:inline-block;padding:1px 6px;border-radius:4px;background-color:#0a2742;border:1px solid #164e78;color:#38bdf8;font-size:10px;font-weight:700;">2R FLOOR</span>'
            if os_plan["tp_boosted"] else ""
        )
        body_rows = (
            '<tr>'
            '<td width="26" valign="top" style="padding:10px 0 8px 14px;">'
            '<div style="width:20px;height:20px;border-radius:999px;background-color:#0a2742;border:1px solid #38bdf8;color:#38bdf8;font-size:11px;font-weight:800;text-align:center;line-height:18px;">1</div>'
            '</td>'
            '<td valign="top" style="padding:10px 14px 8px 8px;font-size:12.5px;line-height:1.55;color:#cbd5e1;">'
            f'<b style="color:#f1f5f9;">At +{h(_fmt_num(os_plan["trigger_r"], 2))}R</b> '
            f'<span style="font-family:{_MONO_FONT};font-weight:700;color:#38bdf8;">{h(_fmt_price(os_plan["trigger_price"]))}</span> '
            f'<span style="color:#7e96b5;font-size:11.5px;">({h(_fmt_signed_pct(os_plan["trigger_pct"]))})</span><br>'
            f'Market-close <b>{os_plan["partial_pct_label"]}%</b>{p_qty_bit}{p_usd_bit}'
            '</td></tr>'
            '<tr>'
            '<td width="26" valign="top" style="padding:8px 0 12px 14px;border-top:1px solid #163042;">'
            '<div style="width:20px;height:20px;border-radius:999px;background-color:#08333a;border:1px solid #2dd4bf;color:#2dd4bf;font-size:11px;font-weight:800;text-align:center;line-height:18px;">2</div>'
            '</td>'
            '<td valign="top" style="padding:8px 14px 12px 8px;border-top:1px solid #163042;font-size:12.5px;line-height:1.55;color:#cbd5e1;">'
            f'<b style="color:#f1f5f9;">Runner {os_plan["runner_pct_label"]}%</b><span style="color:#7e96b5;font-size:11.5px;">{r_qty_bit}</span><br>'
            f'SL → BE <b style="color:#f1f5f9;">+{h(_fmt_num(os_plan["be_offset_r"], 2))}R</b> '
            f'<span style="font-family:{_MONO_FONT};font-weight:700;color:#f1f5f9;">{h(_fmt_price(os_plan["be_sl_price"]))}</span>{be_total_bit}<br>'
            f'TP → <span style="font-family:{_MONO_FONT};font-weight:700;color:#34d399;">{h(_fmt_price(os_plan["runner_tp_price"]))}</span> '
            f'<span style="color:#7e96b5;font-size:11.5px;">({h(_fmt_num(os_plan["runner_tp_r"], 2))}R · {h(_fmt_signed_pct(os_plan["runner_tp_pct"]))})</span>{boost_badge}'
            '</td></tr>'
        )
    else:
        body_rows = (
            '<tr><td colspan="2" style="padding:10px 14px 12px;font-size:12.5px;line-height:1.55;color:#cbd5e1;">'
            f'<b style="color:#f1f5f9;">Pure Breakeven Fallback</b> (split below min notional): at <b style="color:#f1f5f9;">+{h(_fmt_num(os_plan["trigger_r"], 2))}R</b> '
            f'(<span style="font-family:{_MONO_FONT};font-weight:700;color:#38bdf8;">{h(_fmt_price(os_plan["trigger_price"]))}</span>), '
            f'move 100% SL → <span style="font-family:{_MONO_FONT};font-weight:700;color:#f1f5f9;">{h(_fmt_price(os_plan["be_sl_price"]))}</span> '
            f'(+{h(_fmt_num(os_plan["be_offset_r"], 2))}R) and keep TP at '
            f'<span style="font-family:{_MONO_FONT};font-weight:700;color:#34d399;">{h(_fmt_price(os_plan["runner_tp_price"]))}</span>.'
            '</td></tr>'
        )

    return (
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" '
        'style="margin-top:14px;border:1px solid #164e63;border-radius:10px;background-color:#0d1d2e;border-collapse:separate;">'
        '<tr><td colspan="2" style="padding:9px 14px;background-color:#0a2538;border-bottom:1px solid #164e63;border-radius:9px 9px 0 0;">'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"><tr>'
        '<td style="font-size:10.5px;font-weight:800;letter-spacing:0.08em;text-transform:uppercase;color:#2dd4bf;">Auto Exit · One-Shot v2</td>'
        f'<td align="right" style="font-size:10.5px;font-weight:700;color:#38bdf8;font-family:{_MONO_FONT};">{h(cadence)}</td>'
        '</tr></table>'
        '</td></tr>'
        f'{body_rows}'
        '</table>'
    )


def _render_market_context_html(ctx: dict[str, Any]) -> str:
    h = _html.escape
    if not ctx["has_rich_context"]:
        return ""

    rows: list[str] = []

    def add_row(label: str, value_html: str) -> None:
        rows.append(
            '<tr>'
            f'<td width="34%" valign="top" style="padding:8px 8px 8px 0;border-bottom:1px solid #172236;font-size:11.5px;font-weight:600;color:#7e96b5;">{h(label)}</td>'
            f'<td width="66%" valign="top" align="right" style="padding:8px 0;border-bottom:1px solid #172236;font-size:12px;color:#e2e8f0;">{value_html}</td>'
            '</tr>'
        )

    if ctx["gate_labels"]:
        pills = "".join(_pill(lbl, bg="#192146", fg="#a5b4fc", border="#312e81") for lbl in ctx["gate_labels"])
        add_row("Light Gate", pills)

    if ctx["htf_summary"]:
        hs = ctx["htf_summary"]
        tone = "bull" if hs["alignment"] == "bullish" else ("bear" if hs["alignment"] == "bearish" else "neutral")
        bg, fg, bd = _tone_colors(tone)
        parts = [_pill(hs["alignment_label"], bg=bg, fg=fg, border=bd)]
        meta_bits = []
        if hs["window_pos_pct"] is not None:
            meta_bits.append(f"{hs['window_pos_pct']}% of 7d range")
        if hs["slope_pct"] is not None:
            meta_bits.append(f"EMA21 {_fmt_signed_pct(hs['slope_pct'])}")
        if meta_bits:
            parts.append(f'<div style="margin-top:2px;font-size:11px;color:#7e96b5;font-family:{_MONO_FONT};">{h(" · ".join(meta_bits))}</div>')
        add_row("4h HTF Trend", "".join(parts))

    if ctx["regime_tags"]:
        pills = "".join(
            _pill(lbl, bg=_tone_colors(tone)[0], fg=_tone_colors(tone)[1], border=_tone_colors(tone)[2])
            for lbl, tone in ctx["regime_tags"]
        )
        add_row("Regime (15m / 1h)", pills)

    if ctx["fc_24h"]:
        f24 = ctx["fc_24h"]
        q50 = f24["q50"]
        span_note = ""
        if ctx["tp_pct"] is not None and q50 and q50 > 0:
            pct_of_range = abs(ctx["tp_pct"]) / q50 * 100.0
            span_note = f' · TP = {int(round(pct_of_range))}% of 24h range'
        val = (
            f'<span style="font-family:{_MONO_FONT};font-weight:700;color:#f1f5f9;">q50 {h(_fmt_num(q50, 2))}%</span>'
            f'<div style="margin-top:2px;font-size:11px;color:#7e96b5;font-family:{_MONO_FONT};">'
            f'p10–p90: {h(_fmt_num(f24["q10"], 1))}%–{h(_fmt_num(f24["q90"], 1))}%{h(span_note)}</div>'
        )
        add_row("TimesFM 24h Range", val)

    if ctx["rr_net"] is not None or ctx["hard_guard_allowed"] is not None:
        bits = []
        if ctx["hard_guard_allowed"] is True:
            bits.append(_pill("PASS", bg="#063b2d", fg="#34d399", border="#0d684f"))
        elif ctx["hard_guard_allowed"] is False:
            bits.append(_pill("BLOCKED", bg="#3c1218", fg="#f87171", border="#7f1d28"))
        nums = []
        if ctx["rr_gross"] is not None:
            nums.append(f"Gross {_fmt_num(ctx['rr_gross'], 2)}R")
        if ctx["rr_net"] is not None:
            nums.append(f"Net {_fmt_num(ctx['rr_net'], 2)}R")
        if ctx["fee_r"] is not None:
            nums.append(f"Fee {_fmt_num(ctx['fee_r'], 2)}R")
        if nums:
            bits.append(f'<div style="margin-top:2px;font-size:11.5px;color:#cbd5e1;font-family:{_MONO_FONT};font-weight:600;">{h(" · ".join(nums))}</div>')
        add_row("Hard Guard & Cost", "".join(bits))

    if ctx["nearest_levels"]:
        lv_bits = []
        sup = ctx["nearest_levels"].get("nearest_support")
        res = ctx["nearest_levels"].get("nearest_resistance")
        if sup:
            lv_bits.append(f"Sup {_fmt_price(sup['price'])} ({_fmt_signed_pct(sup['dist_pct'])})")
        if res:
            lv_bits.append(f"Res {_fmt_price(res['price'])} ({_fmt_signed_pct(res['dist_pct'])})")
        if lv_bits:
            add_row(
                "Nearest S / R",
                f'<span style="font-family:{_MONO_FONT};font-size:11.5px;color:#cbd5e1;">{h(" · ".join(lv_bits))}</span>',
            )

    if not rows:
        return ""

    return (
        '<div style="margin-top:16px;">'
        '<div style="font-size:10px;font-weight:800;letter-spacing:0.09em;text-transform:uppercase;color:#7e96b5;margin-bottom:6px;">Market context &amp; filters</div>'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="border-collapse:collapse;">'
        + "".join(rows)
        + '</table></div>'
    )


def render_context_html(ctx: dict[str, Any], *, sizing: Any = None) -> str:
    """Render a pre-built order-email context dict into Obsidian Dark HUD inline-CSS HTML."""
    h = _html.escape
    is_paper = ctx["mode"] == "paper"
    accent = "#38bdf8" if is_paper else "#f87171"
    mode_bg = "#0a2742" if is_paper else "#3c1218"
    mode_border = "#164e78" if is_paper else "#7f1d28"
    is_long = ctx["side"] == "LONG"
    side_bg = "#063b2d" if is_long else "#3c1218"
    side_fg = "#34d399" if is_long else "#f87171"
    side_bd = "#0d684f" if is_long else "#7f1d28"
    side_arrow = "▲" if is_long else "▼"
    quote = ctx["quote_asset"]
    base = ctx["base_asset"]

    otype_badge_text = ctx["otype_label"]
    if ctx["is_limit"] and int(ctx["timeout_min"] or 0) > 0:
        mins = int(ctx["timeout_min"] or 0)
        otype_badge_text = f"LIMIT · {mins // 60}H" if (mins % 60 == 0 and mins >= 60) else f"LIMIT · {mins}M"

    exec_pill = ""
    exec_sym = str(ctx.get("execution_symbol") or ctx["symbol"]).upper()
    if exec_sym != ctx["symbol"]:
        zero_maker = " · 0% MAKER" if (ctx["is_limit"] and ctx.get("maker_fee_rate") == 0.0) else ""
        exec_pill = (
            f'&nbsp;<span style="display:inline-block;padding:3px 9px;border-radius:999px;'
            f'background-color:#08333a;border:1px solid #0f5f66;color:#2dd4bf;'
            f'font-size:10.5px;font-weight:700;vertical-align:middle;font-family:{_MONO_FONT};">'
            f'EXEC: {h(exec_sym)}{zero_maker}</span>'
        )

    conf_pill = ""
    if ctx["confidence"] is not None:
        cp = int(round(ctx["confidence"] * 100))
        c_bg, c_fg, c_bd = (
            ("#063b2d", "#34d399", "#0d684f")
            if cp >= 70
            else (("#0a2742", "#38bdf8", "#164e78") if cp >= 55 else ("#3a2608", "#fbbf24", "#78490c"))
        )
        conf_pill = (
            f'&nbsp;<span style="display:inline-block;padding:3px 9px;border-radius:999px;'
            f'background-color:{c_bg};border:1px solid {c_bd};color:{c_fg};'
            f'font-size:11px;font-weight:700;vertical-align:middle;">Conf {cp}%</span>'
        )

    sub_meta_bits = [ctx.get("ts_display") or ctx["ts_utc"]]
    if ctx["session_str"]:
        sub_meta_bits.append(ctx["session_str"])
    if ctx["model_id"]:
        sub_meta_bits.append(ctx["model_id"])

    kpi_cur_sub = (
        f"{_fmt_signed_pct(ctx['entry_vs_mark_pct'])} to limit"
        if (ctx["is_limit"] and ctx["entry_vs_mark_pct"] is not None)
        else "Mark / Ref"
    )
    kpi_rr_val = f"{_fmt_num(ctx['rr_gross'], 2)}R" if ctx["rr_gross"] is not None else "—"
    kpi_rr_sub = (
        f"Net {_fmt_num(ctx['rr_net'], 2)}R"
        if ctx["rr_net"] is not None
        else (f"Risk {_fmt_num(ctx['risk_pct_intent'], 2)}%" if ctx["risk_pct_intent"] is not None else "Gross R:R")
    )
    if ctx["est_max_loss_incl_fee"] is not None:
        kpi_risk_label = "Max Loss"
        kpi_risk_val = _fmt_usd(ctx["est_max_loss_incl_fee"])
        kpi_risk_sub = (
            "Capped notional"
            if ctx["binding_constraint"] == "notional"
            else (f"1R {_fmt_usd(ctx['risk_usdt'])}" if ctx["risk_usdt"] is not None else "Incl. est. fee")
        )
    elif ctx["risk_usdt"] is not None:
        kpi_risk_label = "1R Risk"
        kpi_risk_val = _fmt_usd(ctx["risk_usdt"])
        kpi_risk_sub = f"{_fmt_num(ctx['risk_pct_intent'], 2)}% risk" if ctx["risk_pct_intent"] is not None else "Budget"
    else:
        kpi_risk_label = "Risk Intent"
        kpi_risk_val = f"{_fmt_num(ctx['risk_pct_intent'], 2)}%"
        kpi_risk_sub = "Per trade"

    if ctx["qty"] is not None:
        kpi_size_label = f"Size ({base})"
        kpi_size_val = _fmt_num(ctx["qty"], 4 if ctx["qty"] >= 1 else 6)
        kpi_size_sub = _fmt_usd(ctx["notional"]) if ctx["notional"] is not None else quote
    else:
        kpi_size_label = "Order Type"
        kpi_size_val = ctx["otype_label"]
        kpi_size_sub = _fmt_duration(ctx["timeout_min"]) if ctx["is_limit"] else "Immediate"

    def hero_kpi(k_label: str, k_val: str, k_sub: str, *, val_color: str = "#f1f5f9", first: bool = False) -> str:
        border_l = "" if first else "border-left:1px solid #1e2d44;"
        return (
            f'<td width="25%" valign="top" style="padding:10px 8px;{border_l}">'
            f'<div style="font-size:9.5px;font-weight:700;letter-spacing:0.06em;text-transform:uppercase;color:#7e96b5;margin-bottom:3px;">{h(k_label)}</div>'
            f'<div style="font-family:{_MONO_FONT};font-size:14.5px;font-weight:800;color:{val_color};line-height:1.2;">{h(k_val)}</div>'
            f'<div style="margin-top:2px;font-size:10px;color:#94a3b8;line-height:1.25;">{h(k_sub)}</div>'
            '</td>'
        )

    hero_kpi_strip = (
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" '
        'style="margin-top:14px;background-color:#101a2c;border:1px solid #1e2d44;border-radius:10px;border-collapse:separate;"><tr>'
        + hero_kpi("Current price", _fmt_price(ctx["cur"]), kpi_cur_sub, first=True)
        + hero_kpi("Reward / risk", kpi_rr_val, kpi_rr_sub, val_color="#34d399" if (ctx["rr_gross"] or 0) >= 2.0 else "#f1f5f9")
        + hero_kpi(kpi_risk_label, kpi_risk_val, kpi_risk_sub, val_color="#f87171")
        + hero_kpi(kpi_size_label, kpi_size_val, kpi_size_sub)
        + '</tr></table>'
    )

    stepper_html = lifecycle_stepper_html(1, accent=accent)
    order_plan_html = _render_order_plan_hud_html(ctx, sizing=sizing)
    one_shot_html = _render_one_shot_html(ctx)

    rationale_html = ""
    if ctx["rationale"]:
        r_accent = "#34d399" if is_long else "#f87171"
        model_tag = (
            f'<span style="font-family:{_MONO_FONT};font-size:10.5px;color:#7e96b5;">{h(ctx["model_id"])}</span>'
            if ctx["model_id"] else ""
        )
        rationale_html = (
            '<div style="margin-top:16px;">'
            '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="margin-bottom:6px;"><tr>'
            '<td style="font-size:10px;font-weight:800;letter-spacing:0.09em;text-transform:uppercase;color:#7e96b5;">Rationale</td>'
            f'<td align="right">{model_tag}</td>'
            '</tr></table>'
            '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"><tr>'
            f'<td style="padding:12px 14px;background-color:#101a2c;border:1px solid #1e2d44;border-left:3px solid {r_accent};'
            f'border-radius:0 8px 8px 0;font-size:13px;line-height:1.65;color:#cbd5e1;">'
            f'{h(ctx["rationale"][:1600])}</td></tr></table>'
            '</div>'
        )

    context_html = _render_market_context_html(ctx)

    runner_html = ""
    if ctx["runner_bits"]:
        runner_html = (
            '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="margin-top:12px;"><tr>'
            '<td style="padding:9px 13px;background-color:#3a2608;border:1px solid #78490c;border-left:3px solid #fbbf24;'
            'border-radius:0 8px 8px 0;color:#fde68a;font-size:12px;line-height:1.5;">'
            '<b>Runner context:</b> ' + h("; ".join(ctx["runner_bits"])) + '</td></tr></table>'
        )

    mode_note = (
        "Paper Live — simulated fills only; no real Binance order was sent."
        if is_paper
        else "Live — real-money order intent; OMS & exit management run separately."
    )
    alert_kind = "LLM order-intent alert" if ctx["is_llm"] else "order-intent alert"
    preheader_html = (
        f'<div style="display:none;max-height:0;max-width:0;overflow:hidden;opacity:0;mso-hide:all;font-size:1px;line-height:1px;color:#060a12;">'
        f'{h(ctx["preheader"])}' + ("&zwnj;&nbsp;" * 24) + '</div>'
    )

    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1.0"><meta name="color-scheme" content="dark"><meta name="supported-color-schemes" content="dark"><title>{h(ctx["subject"])}</title></head>
<body style="margin:0;padding:0;background-color:#060a12;font-family:{_SANS_FONT};color:#cbd5e1;-webkit-text-size-adjust:100%;">
{preheader_html}
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="background-color:#060a12;padding:18px 10px;"><tr><td align="center">
<table role="presentation" width="600" cellpadding="0" cellspacing="0" border="0" style="width:100%;max-width:600px;background-color:#0b1220;border:1px solid #1e2d44;border-radius:16px;overflow:hidden;">

<tr><td style="background-color:#080d16;padding:20px 22px 18px 22px;border-bottom:1px solid #1b283d;">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"><tr>
    <td style="color:#7e96b5;font-size:10.5px;letter-spacing:0.12em;font-weight:700;text-transform:uppercase;">BinaryStar · Order intent</td>
    <td align="right"><span style="display:inline-block;padding:3px 10px;border-radius:999px;background-color:{mode_bg};border:1px solid {mode_border};color:{accent};font-size:10.5px;font-weight:800;letter-spacing:0.06em;">● {h(ctx["label"])}</span></td>
  </tr></table>
  <div style="margin-top:12px;line-height:1.3;">
    <span style="font-size:26px;font-weight:800;color:#f1f5f9;letter-spacing:-0.02em;vertical-align:middle;">{h(ctx["symbol"])}</span>
    &nbsp;<span style="display:inline-block;padding:3px 10px;border-radius:8px;background-color:{side_bg};border:1px solid {side_bd};color:{side_fg};font-size:12px;font-weight:800;letter-spacing:0.04em;vertical-align:middle;">{side_arrow} {h(ctx["side"])}</span>
    &nbsp;<span style="display:inline-block;padding:3px 9px;border-radius:8px;background-color:#152033;border:1px solid #24344d;color:#e2e8f0;font-size:11px;font-weight:700;vertical-align:middle;">{h(otype_badge_text)}</span>{exec_pill}{conf_pill}
  </div>
  <div style="margin-top:7px;font-size:11.5px;color:#7e96b5;line-height:1.45;font-family:{_MONO_FONT};">{h(" · ".join(sub_meta_bits))}</div>
  {hero_kpi_strip}
</td></tr>
{stepper_html}
<tr><td style="padding:16px 22px 6px 22px;">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"><tr>
    <td style="padding:9px 12px;background-color:{mode_bg};border:1px solid {mode_border};border-left:3px solid {accent};border-radius:0 8px 8px 0;font-size:11.5px;line-height:1.5;color:#cbd5e1;">
      <b style="color:{accent};">ORDER INTENT — not a fill confirmation.</b> {h(mode_note)}
    </td>
  </tr></table>
  {runner_html}
  {order_plan_html}
  {one_shot_html}
  {rationale_html}
  {context_html}
</td></tr>

<tr><td style="padding:16px 22px 20px 22px;">
  <div style="border-top:1px solid #172236;padding-top:12px;color:#5c7393;font-size:10.5px;line-height:1.6;">
    BinaryStar · {h(alert_kind)} · {h(ctx["label"])} · {h(ctx["symbol"])} · <span style="font-family:{_MONO_FONT};">{h(ctx["decision_ref"] or "—")}</span><br>
    Execution notification only — not investment advice.
  </div>
</td></tr>

</table>
</td></tr></table>
</body></html>"""
