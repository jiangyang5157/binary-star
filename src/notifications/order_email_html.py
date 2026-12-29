"""HTML rendering layer for order-intent email alerts.

Extracted from ``src/notifications/order_email.py`` to keep context building /
SMTP transport cleanly separated from Gmail-safe inline-CSS markup.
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
    if tone == "bull":
        return ("#ecfdf5", "#047857", "#a7f3d0")
    if tone == "bear":
        return ("#fef2f2", "#b91c1c", "#fecaca")
    if tone == "warn":
        return ("#fffbeb", "#b45309", "#fde68a")
    if tone == "info":
        return ("#eff6ff", "#1d4ed8", "#bfdbfe")
    return ("#f1f5f9", "#475569", "#e2e8f0")


def _render_price_ladder_html(ctx: dict[str, Any]) -> str:
    """Pure inline-CSS proportional horizontal R-multiple visual rail (Gmail-safe)."""
    h = _html.escape
    rr = ctx["rr_gross"]
    entry = ctx["eff_entry"]
    sl = ctx["sl"]
    tp = ctx["tp"]
    if rr is None or rr <= 0 or entry is None or sl is None or tp is None:
        return ""
    os_plan = ctx["one_shot"]
    trigger_r = float(os_plan["trigger_r"]) if os_plan is not None else 0.0
    has_mid_1r = (os_plan is not None) and (0.15 < trigger_r < rr - 0.08)

    total_span = 1.0 + rr
    risk_w = max(14, min(42, int(round(100.0 * (1.0 / total_span)))))
    rem_w = 100 - risk_w

    if has_mid_1r:
        r1_w = max(16, min(rem_w - 14, int(round(rem_w * (trigger_r / rr)))))
        runner_w = max(14, rem_w - r1_w)
        bar_cells = (
            f'<td width="{risk_w}%" style="height:10px;background-color:#ef4444;'
            f'border-radius:5px 0 0 5px;font-size:1px;line-height:1px;">&nbsp;</td>'
            f'<td width="2" style="height:10px;background-color:#0f172a;font-size:1px;line-height:1px;">&nbsp;</td>'
            f'<td width="{r1_w}%" style="height:10px;background-color:#0ea5e9;font-size:1px;line-height:1px;">&nbsp;</td>'
            f'<td width="2" style="height:10px;background-color:#0369a1;font-size:1px;line-height:1px;">&nbsp;</td>'
            f'<td width="{runner_w}%" style="height:10px;background-color:#10b981;'
            f'border-radius:0 5px 5px 0;font-size:1px;line-height:1px;">&nbsp;</td>'
        )
        legend_cells = (
            f'<td width="25%" valign="top" style="padding-top:6px;font-size:10px;color:#b91c1c;font-family:{_MONO_FONT};">'
            f'<b>SL</b> {h(_fmt_price(sl))}</td>'
            f'<td width="25%" valign="top" align="center" style="padding-top:6px;font-size:10px;color:#0f172a;font-family:{_MONO_FONT};">'
            f'<b>Entry</b> {h(_fmt_price(entry))}</td>'
            f'<td width="25%" valign="top" align="center" style="padding-top:6px;font-size:10px;color:#0369a1;font-family:{_MONO_FONT};">'
            f'<b>+{h(_fmt_num(trigger_r, 1))}R</b> {h(_fmt_price(os_plan["trigger_price"]))}</td>'
            f'<td width="25%" valign="top" align="right" style="padding-top:6px;font-size:10px;color:#15803d;font-family:{_MONO_FONT};">'
            f'<b>TP</b> {h(_fmt_price(tp))}</td>'
        )
    else:
        bar_cells = (
            f'<td width="{risk_w}%" style="height:10px;background-color:#ef4444;'
            f'border-radius:5px 0 0 5px;font-size:1px;line-height:1px;">&nbsp;</td>'
            f'<td width="2" style="height:10px;background-color:#0f172a;font-size:1px;line-height:1px;">&nbsp;</td>'
            f'<td width="{rem_w}%" style="height:10px;background-color:#10b981;'
            f'border-radius:0 5px 5px 0;font-size:1px;line-height:1px;">&nbsp;</td>'
        )
        legend_cells = (
            f'<td width="33%" valign="top" style="padding-top:6px;font-size:10px;color:#b91c1c;font-family:{_MONO_FONT};">'
            f'<b>SL -1R</b> · {h(_fmt_price(sl))}</td>'
            f'<td width="34%" valign="top" align="center" style="padding-top:6px;font-size:10px;color:#0f172a;font-family:{_MONO_FONT};">'
            f'<b>Entry 0R</b> · {h(_fmt_price(entry))}</td>'
            f'<td width="33%" valign="top" align="right" style="padding-top:6px;font-size:10px;color:#15803d;font-family:{_MONO_FONT};">'
            f'<b>TP +{h(_fmt_num(rr, 2))}R</b> · {h(_fmt_price(tp))}</td>'
        )

    arrow = "▲ LONG risk → reward" if ctx["side"] == "LONG" else "▼ SHORT risk → reward"
    return (
        '<div style="margin-top:14px;padding:12px 14px;background-color:#f8fafc;border:1px solid #e2e8f0;border-radius:10px;">'
        f'<div style="font-size:10px;font-weight:700;letter-spacing:0.06em;text-transform:uppercase;color:#64748b;margin-bottom:8px;">{h(arrow)}</div>'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="border-collapse:collapse;">'
        f'<tr>{bar_cells}</tr></table>'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="border-collapse:collapse;">'
        f'<tr>{legend_cells}</tr></table>'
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
            f" · <b>{h(_fmt_num(os_plan['partial_qty'], 6))} {h(base)}</b>"
            if os_plan["partial_qty"] is not None else ""
        )
        p_usd_bit = (
            f" → locks <b style=\"color:#047857;\">{h(_fmt_usd(os_plan['partial_gross_usd'], signed=True))}</b> gross"
            if os_plan["partial_gross_usd"] is not None else ""
        )
        r_qty_bit = (
            f" ({h(_fmt_num(os_plan['remaining_qty'], 6))} {h(base)})"
            if os_plan["remaining_qty"] is not None else ""
        )
        be_total_bit = (
            f" · floor <b style=\"color:#047857;\">{h(_fmt_usd(os_plan['locked_total_at_be_usd'], signed=True))}</b>"
            if os_plan["locked_total_at_be_usd"] is not None else ""
        )
        boost_badge = (
            ' <span style="display:inline-block;padding:1px 6px;border-radius:4px;background-color:#dbeafe;color:#1d4ed8;font-size:10px;font-weight:700;">2R FLOOR</span>'
            if os_plan["tp_boosted"] else ""
        )
        body_rows = (
            '<tr>'
            '<td width="26" valign="top" style="padding:10px 0 8px 14px;">'
            '<div style="width:20px;height:20px;border-radius:999px;background-color:#0284c7;color:#ffffff;font-size:11px;font-weight:800;text-align:center;line-height:20px;">1</div>'
            '</td>'
            '<td valign="top" style="padding:10px 14px 8px 8px;font-size:12.5px;line-height:1.55;color:#1e293b;">'
            f'<b>At +{h(_fmt_num(os_plan["trigger_r"], 2))}R</b> '
            f'<span style="font-family:{_MONO_FONT};font-weight:700;color:#0369a1;">{h(_fmt_price(os_plan["trigger_price"]))}</span> '
            f'<span style="color:#64748b;font-size:11.5px;">({h(_fmt_signed_pct(os_plan["trigger_pct"]))})</span><br>'
            f'Market-close <b>{os_plan["partial_pct_label"]}%</b>{p_qty_bit}{p_usd_bit}'
            '</td></tr>'
            '<tr>'
            '<td width="26" valign="top" style="padding:6px 0 12px 14px;border-top:1px solid #e0f2fe;">'
            '<div style="width:20px;height:20px;border-radius:999px;background-color:#0f766e;color:#ffffff;font-size:11px;font-weight:800;text-align:center;line-height:20px;">2</div>'
            '</td>'
            '<td valign="top" style="padding:6px 14px 12px 8px;border-top:1px solid #e0f2fe;font-size:12.5px;line-height:1.55;color:#1e293b;">'
            f'<b>Runner {os_plan["runner_pct_label"]}%</b><span style="color:#64748b;font-size:11.5px;">{r_qty_bit}</span><br>'
            f'SL → BE <b>+{h(_fmt_num(os_plan["be_offset_r"], 2))}R</b> '
            f'<span style="font-family:{_MONO_FONT};font-weight:700;color:#0f172a;">{h(_fmt_price(os_plan["be_sl_price"]))}</span>{be_total_bit}<br>'
            f'TP → <span style="font-family:{_MONO_FONT};font-weight:700;color:#15803d;">{h(_fmt_price(os_plan["runner_tp_price"]))}</span> '
            f'<span style="color:#64748b;font-size:11.5px;">({h(_fmt_num(os_plan["runner_tp_r"], 2))}R · {h(_fmt_signed_pct(os_plan["runner_tp_pct"]))})</span>{boost_badge}'
            '</td></tr>'
        )
    else:
        body_rows = (
            '<tr><td colspan="2" style="padding:10px 14px 12px;font-size:12.5px;line-height:1.55;color:#1e293b;">'
            f'<b>Pure Breakeven Fallback</b> (split below min notional): at <b>+{h(_fmt_num(os_plan["trigger_r"], 2))}R</b> '
            f'(<span style="font-family:{_MONO_FONT};font-weight:700;">{h(_fmt_price(os_plan["trigger_price"]))}</span>), '
            f'move 100% SL → <span style="font-family:{_MONO_FONT};font-weight:700;">{h(_fmt_price(os_plan["be_sl_price"]))}</span> '
            f'(+{h(_fmt_num(os_plan["be_offset_r"], 2))}R) and keep TP at '
            f'<span style="font-family:{_MONO_FONT};font-weight:700;color:#15803d;">{h(_fmt_price(os_plan["runner_tp_price"]))}</span>.'
            '</td></tr>'
        )

    return (
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" '
        'style="margin-top:16px;border:1px solid #bae6fd;border-radius:10px;background-color:#f0f9ff;border-collapse:separate;">'
        '<tr><td colspan="2" style="padding:9px 14px;background-color:#e0f2fe;border-radius:9px 9px 0 0;">'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"><tr>'
        '<td style="font-size:10.5px;font-weight:800;letter-spacing:0.07em;text-transform:uppercase;color:#0369a1;">Auto Exit · One-Shot v2</td>'
        f'<td align="right" style="font-size:10.5px;font-weight:700;color:#0284c7;">{h(cadence)}</td>'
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
            f'<td width="34%" valign="top" style="padding:8px 8px 8px 0;border-bottom:1px solid #f1f5f9;font-size:11.5px;font-weight:600;color:#64748b;">{h(label)}</td>'
            f'<td width="66%" valign="top" align="right" style="padding:8px 0;border-bottom:1px solid #f1f5f9;font-size:12px;color:#0f172a;">{value_html}</td>'
            '</tr>'
        )

    if ctx["gate_labels"]:
        pills = "".join(_pill(lbl, bg="#eef2ff", fg="#3730a3", border="#c7d2fe") for lbl in ctx["gate_labels"])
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
            parts.append(f'<div style="margin-top:2px;font-size:11px;color:#64748b;font-family:{_MONO_FONT};">{h(" · ".join(meta_bits))}</div>')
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
            f'<span style="font-family:{_MONO_FONT};font-weight:700;color:#0f172a;">q50 {h(_fmt_num(q50, 2))}%</span>'
            f'<div style="margin-top:2px;font-size:11px;color:#64748b;font-family:{_MONO_FONT};">'
            f'p10–p90: {h(_fmt_num(f24["q10"], 1))}%–{h(_fmt_num(f24["q90"], 1))}%{h(span_note)}</div>'
        )
        add_row("TimesFM 24h Range", val)

    if ctx["rr_net"] is not None or ctx["hard_guard_allowed"] is not None:
        bits = []
        if ctx["hard_guard_allowed"] is True:
            bits.append(_pill("PASS", bg="#ecfdf5", fg="#047857", border="#a7f3d0"))
        elif ctx["hard_guard_allowed"] is False:
            bits.append(_pill("BLOCKED", bg="#fef2f2", fg="#b91c1c", border="#fecaca"))
        nums = []
        if ctx["rr_gross"] is not None:
            nums.append(f"Gross {_fmt_num(ctx['rr_gross'], 2)}R")
        if ctx["rr_net"] is not None:
            nums.append(f"Net {_fmt_num(ctx['rr_net'], 2)}R")
        if ctx["fee_r"] is not None:
            nums.append(f"Fee {_fmt_num(ctx['fee_r'], 2)}R")
        if nums:
            bits.append(f'<div style="margin-top:2px;font-size:11.5px;color:#334155;font-family:{_MONO_FONT};font-weight:600;">{h(" · ".join(nums))}</div>')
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
                f'<span style="font-family:{_MONO_FONT};font-size:11.5px;color:#334155;">{h(" · ".join(lv_bits))}</span>',
            )

    if not rows:
        return ""

    return (
        '<div style="margin-top:20px;">'
        '<div style="font-size:10.5px;font-weight:800;letter-spacing:0.08em;text-transform:uppercase;color:#64748b;margin-bottom:6px;">Market context &amp; filters</div>'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="border-collapse:collapse;">'
        + "".join(rows)
        + '</table></div>'
    )


def render_context_html(ctx: dict[str, Any], *, sizing: Any = None) -> str:
    """Render a pre-built order-email context dict into Gmail-safe inline-CSS HTML."""
    h = _html.escape
    is_paper = ctx["mode"] == "paper"
    accent = "#2563eb" if is_paper else "#dc2626"
    soft = "#eff6ff" if is_paper else "#fef2f2"
    soft_border = "#bfdbfe" if is_paper else "#fecaca"
    is_long = ctx["side"] == "LONG"
    side_bg = "#065f46" if is_long else "#991b1b"
    side_fg = "#6ee7b7" if is_long else "#fca5a5"
    side_arrow = "▲" if is_long else "▼"
    quote = ctx["quote_asset"]
    base = ctx["base_asset"]

    otype_badge_text = ctx["otype_label"]
    if ctx["is_limit"] and int(ctx["timeout_min"] or 0) > 0:
        mins = int(ctx["timeout_min"] or 0)
        otype_badge_text = f"LIMIT · {mins // 60}H" if (mins % 60 == 0 and mins >= 60) else f"LIMIT · {mins}M"

    conf_pill = ""
    if ctx["confidence"] is not None:
        cp = int(round(ctx["confidence"] * 100))
        c_bg, c_fg = ("#064e3b", "#6ee7b7") if cp >= 70 else (("#1e3a8a", "#93c5fd") if cp >= 55 else ("#78350f", "#fcd34d"))
        conf_pill = (
            f'&nbsp;<span style="display:inline-block;padding:3px 9px;border-radius:999px;'
            f'background-color:{c_bg};color:{c_fg};font-size:11px;font-weight:700;vertical-align:middle;">'
            f'Conf {cp}%</span>'
        )

    sub_meta_bits = [ctx["ts_utc"]]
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

    def hero_kpi(k_label: str, k_val: str, k_sub: str, *, val_color: str = "#ffffff", first: bool = False) -> str:
        border_l = "" if first else "border-left:1px solid #334155;"
        return (
            f'<td width="25%" valign="top" style="padding:10px 8px;{border_l}">'
            f'<div style="font-size:9.5px;font-weight:700;letter-spacing:0.06em;text-transform:uppercase;color:#94a3b8;margin-bottom:3px;">{h(k_label)}</div>'
            f'<div style="font-family:{_MONO_FONT};font-size:14.5px;font-weight:800;color:{val_color};line-height:1.2;">{h(k_val)}</div>'
            f'<div style="margin-top:2px;font-size:10px;color:#cbd5e1;line-height:1.25;">{h(k_sub)}</div>'
            '</td>'
        )

    hero_kpi_strip = (
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" '
        'style="margin-top:16px;background-color:#1e293b;border:1px solid #334155;border-radius:10px;border-collapse:separate;"><tr>'
        + hero_kpi("Current price", _fmt_price(ctx["cur"]), kpi_cur_sub, first=True)
        + hero_kpi("Reward / risk", kpi_rr_val, kpi_rr_sub, val_color="#34d399" if (ctx["rr_gross"] or 0) >= 2.0 else "#f8fafc")
        + hero_kpi(kpi_risk_label, kpi_risk_val, kpi_risk_sub, val_color="#fca5a5")
        + hero_kpi(kpi_size_label, kpi_size_val, kpi_size_sub)
        + '</tr></table>'
    )

    entry_label = "Limit price" if ctx["is_limit"] else "Entry ref"
    sl_sub_bits = []
    if ctx["sl_pct"] is not None:
        sl_sub_bits.append(_fmt_signed_pct(ctx["sl_pct"]))
    if ctx["sl_atr_micro"] is not None:
        sl_sub_bits.append(f"{ctx['sl_atr_micro']:.2f}× ATR")
    sl_usd_line = f"Est. {_fmt_usd(-ctx['est_loss_gross'], signed=True)} gross" if ctx["est_loss_gross"] is not None else ""

    entry_sub_bits = []
    if ctx["is_limit"] and ctx["entry_vs_mark_pct"] is not None:
        entry_sub_bits.append(f"{_fmt_signed_pct(ctx['entry_vs_mark_pct'])} vs mark")
    elif not ctx["is_limit"]:
        entry_sub_bits.append("Market execution")
    entry_extra_line = (
        f"Pending timeout: {int(ctx['timeout_min'] or 0)} min"
        if ctx["is_limit"]
        else f"Risk intent { _fmt_num(ctx['risk_pct_intent'], 2) }%"
    )

    tp_sub_bits = []
    if ctx["tp_pct"] is not None:
        tp_sub_bits.append(_fmt_signed_pct(ctx["tp_pct"]))
    if ctx["tp_atr_micro"] is not None:
        tp_sub_bits.append(f"{ctx['tp_atr_micro']:.2f}× ATR")
    tp_usd_line = f"Est. {_fmt_usd(ctx['est_tp_gross'], signed=True)} gross" if ctx["est_tp_gross"] is not None else ""

    def price_card(p_label: str, p_val: str, sub1: str, sub2: str, *, top_color: str, val_color: str) -> str:
        sub1_html = f'<div style="margin-top:4px;font-family:{_MONO_FONT};font-size:11px;font-weight:600;color:#475569;">{h(sub1)}</div>' if sub1 else ""
        sub2_html = f'<div style="margin-top:2px;font-size:10.5px;color:#64748b;">{h(sub2)}</div>' if sub2 else ""
        return (
            f'<td width="32%" valign="top" style="padding:11px 10px;background-color:#f8fafc;'
            f'border:1px solid #e2e8f0;border-top:3px solid {top_color};border-radius:8px;">'
            f'<div style="font-size:10px;font-weight:700;letter-spacing:0.06em;text-transform:uppercase;color:#64748b;margin-bottom:4px;">{h(p_label)}</div>'
            f'<div style="font-family:{_MONO_FONT};font-size:16px;font-weight:800;color:{val_color};line-height:1.2;">{h(p_val)}</div>'
            f'{sub1_html}{sub2_html}</td>'
        )

    card_gap = '<td width="2%" style="font-size:1px;line-height:1px;">&nbsp;</td>'
    price_cards_html = (
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" '
        'style="border-collapse:separate;border-spacing:0;"><tr>'
        + price_card("Stop loss", _fmt_price(ctx["sl"]), " · ".join(sl_sub_bits), sl_usd_line, top_color="#dc2626", val_color="#b91c1c")
        + card_gap
        + price_card(entry_label, _fmt_price(ctx["eff_entry"]), " · ".join(entry_sub_bits), entry_extra_line, top_color="#0f172a", val_color="#0f172a")
        + card_gap
        + price_card("Take profit", _fmt_price(ctx["tp"]), " · ".join(tp_sub_bits), tp_usd_line, top_color="#16a34a", val_color="#15803d")
        + '</tr></table>'
    )

    ladder_html = _render_price_ladder_html(ctx)
    one_shot_html = _render_one_shot_html(ctx)

    rationale_html = ""
    if ctx["rationale"]:
        r_accent = "#10b981" if is_long else "#ef4444"
        model_tag = (
            f'<span style="font-family:{_MONO_FONT};font-size:10.5px;color:#64748b;">{h(ctx["model_id"])}</span>'
            if ctx["model_id"] else ""
        )
        rationale_html = (
            '<div style="margin-top:20px;">'
            '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="margin-bottom:6px;"><tr>'
            '<td style="font-size:10.5px;font-weight:800;letter-spacing:0.08em;text-transform:uppercase;color:#64748b;">Rationale</td>'
            f'<td align="right">{model_tag}</td>'
            '</tr></table>'
            '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"><tr>'
            f'<td style="padding:13px 15px;background-color:#f8fafc;border:1px solid #e2e8f0;border-left:4px solid {r_accent};'
            f'border-radius:0 8px 8px 0;font-size:13.5px;line-height:1.68;color:#1e293b;">'
            f'{h(ctx["rationale"][:1600])}</td></tr></table>'
            '</div>'
        )

    context_html = _render_market_context_html(ctx)

    sizing_html = ""
    if sizing is not None:
        s_rows: list[tuple[str, str, str]] = []
        ok = bool(getattr(sizing, "ok", False))
        if not ok:
            s_rows.append(("Sizing status", f"SKIP — {getattr(sizing, 'reason', '') or 'not executable'}", "#b45309"))
        s_rows += [
            ("Risk base", f"{_fmt_num(getattr(sizing, 'risk_base_usdt', None), 2)} {quote} ({getattr(sizing, 'risk_base_source', '') or '—'})", "#0f172a"),
            ("Risk % / 1R budget", f"{_fmt_num(getattr(sizing, 'risk_pct_effective', None), 2)}% · {_fmt_num(getattr(sizing, 'risk_usdt', None), 2)} {quote}", "#0f172a"),
            ("Quantity", f"{_fmt_num(getattr(sizing, 'qty', None), 6)} {base}", "#0f172a"),
            ("Notional / Cap", f"{_fmt_num(getattr(sizing, 'notional_usdt', None), 2)} / {_fmt_num(getattr(sizing, 'notional_cap_usdt', None), 2)} {quote}", "#0f172a"),
        ]
        if ctx["est_rt_fee"] is not None:
            rt_pct = (ctx["taker_fee_rate"] or 0.0) * 200.0
            fee_r_bit = f" · {_fmt_num(ctx['fee_r'], 2)}R" if ctx["fee_r"] is not None else ""
            s_rows.append(("Est. round-trip fee", f"{_fmt_usd(ctx['est_rt_fee'])} ({rt_pct:.2f}% RT{fee_r_bit})", "#475569"))
        if ctx["is_limit"] and int(ctx["timeout_min"] or 0) > 0:
            s_rows.append(("Limit expiry", _fmt_duration(ctx["timeout_min"]), "#475569"))

        s_tr = "".join(
            f'<tr><td style="padding:7px 0;border-bottom:1px solid #f1f5f9;font-size:12px;color:#64748b;">{h(k)}</td>'
            f'<td align="right" style="padding:7px 0;border-bottom:1px solid #f1f5f9;font-size:12px;color:{c};font-family:{_MONO_FONT};font-weight:600;">{h(v)}</td></tr>'
            for k, v, c in s_rows
        )
        sizing_html = (
            '<div style="margin-top:20px;">'
            '<div style="font-size:10.5px;font-weight:800;letter-spacing:0.08em;text-transform:uppercase;color:#64748b;margin-bottom:4px;">Position sizing</div>'
            f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="border-collapse:collapse;">{s_tr}</table>'
            '</div>'
        )

    ev = [x[2:] if x.startswith("- ") else x for x in ctx["evidence"]]
    ev_html = ""
    if ev:
        ev_html = (
            '<div style="margin-top:18px;">'
            '<div style="font-size:10.5px;font-weight:800;letter-spacing:0.08em;text-transform:uppercase;color:#64748b;margin-bottom:6px;">What the strategy saw</div>'
            '<ul style="margin:0;padding-left:18px;color:#334155;font-size:12.5px;line-height:1.6;">'
            + "".join(f'<li style="margin:3px 0;">{h(x)}</li>' for x in ev)
            + '</ul></div>'
        )

    runner_html = ""
    if ctx["runner_bits"]:
        runner_html = (
            '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="margin-top:16px;"><tr>'
            '<td style="padding:10px 14px;background-color:#fffbeb;border:1px solid #fde68a;border-left:4px solid #d97706;'
            'border-radius:0 8px 8px 0;color:#92400e;font-size:12px;line-height:1.55;">'
            '<b>Runner context:</b> ' + h("; ".join(ctx["runner_bits"])) + '</td></tr></table>'
        )

    mode_note = (
        "Paper Live — simulated fills only; no real Binance order was sent."
        if is_paper
        else "Live — real-money order intent; OMS & exit management run separately."
    )
    alert_kind = "LLM order-intent alert" if ctx["is_llm"] else "order-intent alert"
    preheader_html = (
        f'<div style="display:none;max-height:0;max-width:0;overflow:hidden;opacity:0;mso-hide:all;font-size:1px;line-height:1px;color:#f1f5f9;">'
        f'{h(ctx["preheader"])}' + ("&zwnj;&nbsp;" * 24) + '</div>'
    )

    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1.0"><title>{h(ctx["subject"])}</title></head>
<body style="margin:0;padding:0;background-color:#f1f5f9;font-family:{_SANS_FONT};color:#1e293b;-webkit-text-size-adjust:100%;">
{preheader_html}
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="background-color:#f1f5f9;padding:18px 10px;"><tr><td align="center">
<table role="presentation" width="600" cellpadding="0" cellspacing="0" border="0" style="width:100%;max-width:600px;background-color:#ffffff;border:1px solid #e2e8f0;border-radius:16px;overflow:hidden;">

<tr><td style="background-color:#0f172a;padding:22px 22px 20px 22px;">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"><tr>
    <td style="color:#94a3b8;font-size:10.5px;letter-spacing:0.12em;font-weight:700;text-transform:uppercase;">BinaryStar · Order intent</td>
    <td align="right"><span style="display:inline-block;padding:4px 10px;border-radius:999px;background-color:{soft};color:{accent};font-size:10.5px;font-weight:800;letter-spacing:0.06em;">● {h(ctx["label"])}</span></td>
  </tr></table>
  <div style="margin-top:14px;line-height:1.2;">
    <span style="font-size:27px;font-weight:800;color:#f8fafc;letter-spacing:-0.02em;vertical-align:middle;">{h(ctx["symbol"])}</span>
    &nbsp;<span style="display:inline-block;padding:4px 10px;border-radius:8px;background-color:{side_bg};color:{side_fg};font-size:12.5px;font-weight:800;letter-spacing:0.04em;vertical-align:middle;">{side_arrow} {h(ctx["side"])}</span>
    &nbsp;<span style="display:inline-block;padding:4px 9px;border-radius:8px;background-color:#1e293b;border:1px solid #334155;color:#e2e8f0;font-size:11.5px;font-weight:700;vertical-align:middle;">{h(otype_badge_text)}</span>{conf_pill}
  </div>
  <div style="margin-top:8px;font-size:11.5px;color:#94a3b8;line-height:1.45;">{h(" · ".join(sub_meta_bits))}</div>
  {hero_kpi_strip}
</td></tr>

<tr><td style="padding:18px 22px 4px 22px;">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"><tr>
    <td style="padding:10px 13px;background-color:{soft};border:1px solid {soft_border};border-left:4px solid {accent};border-radius:0 8px 8px 0;font-size:12px;line-height:1.55;color:#334155;">
      <b style="color:{accent};">ORDER INTENT — not a fill confirmation.</b> {h(mode_note)}
    </td>
  </tr></table>
  {runner_html}

  <div style="margin:20px 0 8px;font-size:10.5px;font-weight:800;letter-spacing:0.08em;text-transform:uppercase;color:#64748b;">Order plan</div>
  {price_cards_html}
  {ladder_html}
  {one_shot_html}
  {rationale_html}
  {context_html}
  {sizing_html}
  {ev_html}
</td></tr>

<tr><td style="padding:18px 22px 22px 22px;">
  <div style="border-top:1px solid #e2e8f0;padding-top:14px;color:#94a3b8;font-size:10.5px;line-height:1.65;">
    BinaryStar · {h(alert_kind)} · {h(ctx["label"])} · {h(ctx["symbol"])} · <span style="font-family:{_MONO_FONT};">{h(ctx["decision_ref"] or "—")}</span><br>
    Execution notification only — not investment advice.
  </div>
</td></tr>

</table>
</td></tr></table>
</body></html>"""
