"""Order-intent email alerts.

Trigger: a Paper Live or real Live loop produces a new ENTER decision / order intent.
This is intentionally NOT tied to Binance fill, TP or SL: the user wants the plan by
email while it is actionable for manual review / monitoring.

SMTP settings come from .env (never from artifacts/commits):
  SMTP_HOST, SMTP_PORT (default 587), SMTP_USER, SMTP_PASS,
  SMTP_FROM, SMTP_TO (comma separated), SMTP_SSL=1 for implicit TLS (port 465),
  SMTP_STARTTLS=0 to disable STARTTLS.

If SMTP is not configured, notification is a no-op. Sending is best-effort and
asynchronous; failures are logged (component=email) and never affect a loop.
"""
from __future__ import annotations

import html as _html
import math
import os
import smtplib
import threading
from datetime import datetime, timezone
from decimal import Decimal, ROUND_DOWN
from email.message import EmailMessage
from typing import Any, Optional

from src.utils.run_log import log_event

_SENT: set[tuple[str, str, str]] = set()
_SENT_LOCK = threading.Lock()
_DEFAULT_TO = "jiangyang5157@gmail.com"   # old main recipient (overridable via SMTP_TO/EMAIL_TO)

_MONO_FONT = "ui-monospace,SFMono-Regular,Menlo,Monaco,Consolas,'Liberation Mono',monospace"
_SANS_FONT = "-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif"

_GATE_LABELS: dict[str, str] = {
    "near_prior_day_va": "Prior-Day VA",
    "fresh_macro_breakout": "1h Breakout",
    "fresh_macro_volume_surge": "1h Vol Surge",
    "vol_expansion": "Vol Expansion",
    "positioning_extreme": "Positioning Extreme",
}

_REGIME_FLAG_TAGS: tuple[tuple[str, str, str], ...] = (
    ("micro_breakout_up", "15m Breakout Up", "bull"),
    ("micro_breakout_down", "15m Breakout Down", "bear"),
    ("micro_trend_up", "15m Trend Up", "bull"),
    ("micro_trend_down", "15m Trend Down", "bear"),
    ("micro_trend_range", "15m Range", "neutral"),
    ("micro_volume_surge", "15m Vol Surge", "info"),
    ("micro_divergence_bull", "15m Bull Div", "bull"),
    ("micro_divergence_bear", "15m Bear Div", "bear"),
    ("micro_squeeze", "15m Squeeze", "warn"),
    ("micro_expanding", "15m Expanding", "info"),
    ("macro_trend_up", "1h Trend Up", "bull"),
    ("macro_trend_down", "1h Trend Down", "bear"),
    ("macro_trend_range", "1h Range", "neutral"),
    ("macro_breakout_up", "1h Breakout Up", "bull"),
    ("macro_breakout_down", "1h Breakout Down", "bear"),
    ("macro_squeeze", "1h Squeeze", "warn"),
    ("macro_high_vol", "1h High Vol", "warn"),
)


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


def _num(x: Any) -> Optional[float]:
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


def _fmt_signed_pct(x: Optional[float], digits: int = 2) -> str:
    if x is None:
        return "—"
    sign = "+" if x > 0 else ""
    return f"{sign}{x:.{digits}f}%"


def _fmt_usd(x: Optional[float], *, signed: bool = False, digits: int = 2) -> str:
    if x is None:
        return "—"
    if signed:
        sign = "+" if x > 0 else ("-" if x < 0 else "")
        return f"{sign}${abs(x):.{digits}f}"
    return f"${x:.{digits}f}"


def _fmt_duration(minutes: Any) -> str:
    try:
        m = int(minutes or 0)
    except (TypeError, ValueError):
        return "—"
    if m <= 0:
        return "—"
    if m % 60 == 0 and m >= 60:
        hrs = m // 60
        return f"{hrs}h ({m} min)"
    return f"{m} min"


def _utc(ts: Any) -> str:
    try:
        return datetime.fromtimestamp(int(ts) / 1000, tz=timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    except Exception:
        return "—"


def _split_assets(symbol: str) -> tuple[str, str]:
    try:
        from src.utils.symbol_utils import split_symbol
        base, quote = split_symbol(symbol)
        return base or symbol, quote or "USDT"
    except Exception:  # noqa: BLE001
        sym = str(symbol or "").upper()
        for q in ("FDUSD", "USDT", "USDC"):
            if sym.endswith(q) and len(sym) > len(q):
                return sym[:-len(q)], q
        return sym, "USDT"


def _load_run_record(symbol: str, decision_ref: str, cfg: Optional[dict]) -> Optional[dict]:
    if cfg is None:
        return None
    ref = str(decision_ref or "").strip()
    if not ref.startswith("llm_strategy_run:"):
        return None
    rid = ref.split(":", 1)[1].strip()
    if not rid:
        return None
    try:
        from src.pipeline.llm_strategy import runner as llm_runner
        return llm_runner.read_run(symbol, rid, cfg)
    except Exception:  # noqa: BLE001
        return None


def _resolve_one_shot_cfg(one_shot_cfg: Any, cfg: Optional[dict]) -> Any:
    if one_shot_cfg is not None:
        return one_shot_cfg
    if cfg is None:
        return None
    try:
        from src.execution.exit_policies import load_one_shot_exit_config
        return load_one_shot_exit_config()
    except Exception:  # noqa: BLE001
        return None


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
            v = _num(lp)
            if v is not None and v > 0:
                return v
    return _num(getattr(intent, "entry_ref", None))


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


def _sanitize_confidence(raw: Any) -> Optional[float]:
    v = _num(raw)
    if v is None:
        return None
    if 1.0 < v <= 100.0:
        v = v / 100.0
    if not (0.0 <= v <= 1.0):
        return None
    return v


def _humanize_gate_reasons(light_gate: Optional[dict]) -> list[str]:
    if not isinstance(light_gate, dict):
        return []
    reasons = light_gate.get("reasons") or []
    metrics = light_gate.get("metrics") or {}
    out: list[str] = []
    for raw in reasons:
        code = str(raw or "").strip()
        if not code:
            continue
        label = _GATE_LABELS.get(code, code.replace("_", " ").title())
        if code == "near_prior_day_va":
            anchor = str(metrics.get("prior_day_va_anchor") or "").upper()
            dist = _num(metrics.get("prior_day_va_dist_atr"))
            bits = []
            if anchor:
                bits.append(anchor)
            if dist is not None:
                bits.append(f"{dist:.2f} ATR")
            if bits:
                label = f"{label} ({' · '.join(bits)})"
        out.append(label)
    return out


def _extract_regime_tags(obs: Optional[dict]) -> list[tuple[str, str]]:
    if not isinstance(obs, dict):
        return []
    flags = (obs.get("regime") or {}).get("flags") or {}
    if not isinstance(flags, dict):
        return []
    tags: list[tuple[str, str]] = []
    for key, label, tone in _REGIME_FLAG_TAGS:
        if flags.get(key) is True:
            tags.append((label, tone))
    return tags[:6]


def _extract_forecast_range(inp: Optional[dict], target_id: str = "range_24h") -> Optional[dict]:
    if not isinstance(inp, dict):
        return None
    fc = inp.get("forecast")
    if not isinstance(fc, dict):
        return None
    for t in (fc.get("targets") or []):
        if not isinstance(t, dict) or t.get("target_id") != target_id or not t.get("available"):
            continue
        levels = t.get("quantile_levels") or []
        vals = t.get("quantiles") or []
        if len(levels) != len(vals) or not vals:
            continue
        qmap: dict[float, float] = {}
        for lv, vl in zip(levels, vals):
            fl = _num(lv)
            fv = _num(vl)
            if fl is not None and fv is not None:
                qmap[round(fl, 2)] = fv
        if 0.5 in qmap:
            return {
                "target_id": target_id,
                "horizon_hours": t.get("horizon_hours"),
                "q10": qmap.get(0.1),
                "q50": qmap.get(0.5),
                "q90": qmap.get(0.9),
            }
    return None


def _extract_nearest_levels(facts: Optional[dict]) -> dict[str, dict]:
    out: dict[str, dict] = {}
    if not isinstance(facts, dict):
        return out
    for rel in (facts.get("level_relations") or []):
        if not isinstance(rel, dict):
            continue
        name = str(rel.get("name") or "")
        if name in ("nearest_support", "nearest_resistance") and name not in out:
            px = _num(rel.get("price"))
            if px is not None:
                out[name] = {
                    "price": px,
                    "dist_pct": _num(rel.get("distance_from_entry_pct")),
                    "types": [str(x) for x in (rel.get("types") or [])[:2]],
                }
    return out


def _compute_one_shot_preview(
    *,
    side: str,
    entry: Optional[float],
    sl: Optional[float],
    tp: Optional[float],
    qty: Optional[float],
    one_shot_cfg: Any,
    precision_qty: Optional[int] = None,
    min_order_qty: Optional[float] = None,
) -> Optional[dict]:
    if one_shot_cfg is None or not getattr(one_shot_cfg, "enabled", False):
        return None
    if entry is None or sl is None or tp is None or entry <= 0 or sl <= 0 or tp <= 0:
        return None
    is_long = side == "LONG"
    if (is_long and not (sl < entry < tp)) or ((not is_long) and not (tp < entry < sl)):
        return None
    risk = abs(entry - sl)
    if risk <= 0:
        return None

    trigger_r = float(getattr(one_shot_cfg, "trigger_r", 1.0))
    partial_frac = float(getattr(one_shot_cfg, "partial_frac", 0.70))
    be_offset_r = float(getattr(one_shot_cfg, "be_offset_r", 0.15))
    min_runner_tp_r = float(getattr(one_shot_cfg, "min_runner_tp_r", 2.0))
    min_notional = float(getattr(one_shot_cfg, "min_notional_usdt", 10.0))

    trigger_px = (entry + trigger_r * risk) if is_long else (entry - trigger_r * risk)
    be_sl_px = (entry + be_offset_r * risk) if is_long else (entry - be_offset_r * risk)
    orig_tp_dist = abs(tp - entry)
    min_tp_dist = min_runner_tp_r * risk if min_runner_tp_r > 0 else 0.0
    target_tp_dist = max(orig_tp_dist, min_tp_dist)
    runner_tp_px = (entry + target_tp_dist) if is_long else max(1e-8, entry - target_tp_dist)
    runner_tp_r = target_tp_dist / risk
    tp_boosted = min_tp_dist > orig_tp_dist + 1e-9

    partial_qty: Optional[float] = None
    rem_qty: Optional[float] = None
    can_split = partial_frac > 0
    partial_gross_usd: Optional[float] = None
    runner_be_usd: Optional[float] = None
    runner_tp_usd: Optional[float] = None

    if qty is not None and qty > 0:
        p = max(0, int(precision_qty)) if precision_qty is not None else 6
        quant = Decimal("1") if p == 0 else Decimal("1e-" + str(p))
        qty_d = Decimal(str(qty))
        frac_d = Decimal(str(partial_frac))
        if partial_frac > 0:
            p_d = (qty_d * frac_d).quantize(quant, rounding=ROUND_DOWN)
            r_d = (qty_d - p_d).quantize(quant, rounding=ROUND_DOWN)
        else:
            p_d = Decimal("0")
            r_d = qty_d.quantize(quant, rounding=ROUND_DOWN)
        p_q = float(p_d)
        r_q = float(r_d)
        moq = float(min_order_qty or 0.0)
        can_split = (
            partial_frac > 0
            and p_q > 0
            and r_q > 0
            and (moq <= 0 or (p_q >= moq and r_q >= moq))
            and (p_q * trigger_px) >= min_notional
            and (r_q * trigger_px) >= min_notional
        )
        if can_split:
            partial_qty, rem_qty = p_q, r_q
            partial_gross_usd = partial_qty * abs(trigger_px - entry)
            runner_be_usd = rem_qty * abs(be_sl_px - entry)
            runner_tp_usd = rem_qty * abs(runner_tp_px - entry)
        else:
            partial_qty, rem_qty = 0.0, qty
            partial_gross_usd = 0.0
            runner_be_usd = qty * abs(be_sl_px - entry)
            runner_tp_usd = qty * abs(runner_tp_px - entry)

    trigger_pct = ((trigger_px - entry) / entry * 100.0)
    be_pct = ((be_sl_px - entry) / entry * 100.0)
    runner_tp_pct = ((runner_tp_px - entry) / entry * 100.0)

    return {
        "trigger_r": trigger_r,
        "trigger_price": trigger_px,
        "trigger_pct": trigger_pct,
        "partial_frac": partial_frac,
        "partial_pct_label": int(round(partial_frac * 100)),
        "runner_pct_label": int(round((1.0 - partial_frac) * 100)),
        "be_offset_r": be_offset_r,
        "be_sl_price": be_sl_px,
        "be_pct": be_pct,
        "runner_tp_price": runner_tp_px,
        "runner_tp_r": runner_tp_r,
        "runner_tp_pct": runner_tp_pct,
        "tp_boosted": tp_boosted,
        "can_split": can_split,
        "partial_qty": partial_qty,
        "remaining_qty": rem_qty,
        "partial_gross_usd": partial_gross_usd,
        "runner_be_usd": runner_be_usd,
        "runner_tp_usd": runner_tp_usd,
        "locked_total_at_be_usd": (
            (partial_gross_usd + runner_be_usd)
            if (partial_gross_usd is not None and runner_be_usd is not None)
            else None
        ),
        "total_at_runner_tp_usd": (
            (partial_gross_usd + runner_tp_usd)
            if (partial_gross_usd is not None and runner_tp_usd is not None)
            else None
        ),
    }


def _build_context(
    *,
    symbol: str,
    mode: str,
    view,
    sizing=None,
    runner_status: Optional[dict] = None,
    current_price: Optional[float] = None,
    run_record: Optional[dict] = None,
    one_shot_cfg: Any = None,
    cfg: Optional[dict] = None,
) -> dict[str, Any]:
    mode_norm = "paper" if str(mode) == "paper" else "live"
    label = "PAPER LIVE" if mode_norm == "paper" else "LIVE"
    intent = getattr(view, "intent", None)
    sym = str(symbol or getattr(view, "symbol", "") or "").upper()
    base_asset, quote_asset = _split_assets(sym)
    side = str(getattr(intent, "side", "") or "").upper()
    release = str(getattr(view, "release", "") or "")
    strategy = str(getattr(intent, "strategy", "") or getattr(view, "strategy", "") or "")
    decision_ref = str(getattr(view, "decision_ref", "") or "")
    otype = _order_type(intent)
    otype_label = otype.upper()
    is_limit = otype == "limit"
    eff_entry = _effective_entry(intent)
    entry_ref_raw = _num(getattr(intent, "entry_ref", None))
    limit_price = _num(getattr(intent, "limit_price", None))
    sl = _num(getattr(intent, "stop_loss", None))
    tp = _num(getattr(intent, "take_profit", None))
    cur = _num(current_price) if current_price is not None else entry_ref_raw
    timeout_min = getattr(intent, "pending_timeout_min", None)
    risk_pct_intent = _num(getattr(intent, "risk_pct", None))
    rr_gross = _reward_risk(intent)

    # Optional enrichment from llm_strategy_run record (fail-open, only disk-reads if cfg passed).
    rec = run_record if isinstance(run_record, dict) else _load_run_record(sym, decision_ref, cfg)
    rec_inp = (rec.get("input") or {}) if isinstance(rec, dict) else {}
    rec_obs = (rec_inp.get("observation") or {}) if isinstance(rec_inp, dict) else {}
    rec_ctx = (rec_obs.get("context") or {}) if isinstance(rec_obs, dict) else {}
    rec_dec = (rec.get("decision") or {}) if isinstance(rec, dict) else {}
    rec_facts = (rec.get("facts") or {}) if isinstance(rec, dict) else {}
    rec_sizing = (rec.get("sizing") or {}) if isinstance(rec, dict) else {}
    rec_gate = (rec.get("light_gate") or {}) if isinstance(rec, dict) else {}
    rec_guard = (rec.get("hard_guard") or {}) if isinstance(rec, dict) else {}
    rec_htf = (rec_inp.get("higher_timeframe") or {}) if isinstance(rec_inp, dict) else {}
    rec_acct = (rec_inp.get("account_context") or {}) if isinstance(rec_inp, dict) else {}

    model_id = str(((rec.get("model") or {}).get("id") if isinstance(rec, dict) else "") or strategy or "")
    confidence = _sanitize_confidence(rec_dec.get("confidence"))
    rationale = str(getattr(view, "rationale", "") or rec_dec.get("rationale") or "").strip()

    # Distances & percentages relative to effective entry
    sl_pct: Optional[float] = None
    tp_pct: Optional[float] = None
    entry_vs_mark_pct: Optional[float] = None
    risk_unit: Optional[float] = None
    reward_unit: Optional[float] = None
    if eff_entry is not None and eff_entry > 0:
        if sl is not None:
            sl_pct = (sl - eff_entry) / eff_entry * 100.0
            risk_unit = abs(eff_entry - sl)
        if tp is not None:
            tp_pct = (tp - eff_entry) / eff_entry * 100.0
            reward_unit = abs(tp - eff_entry)
        if cur is not None and cur > 0:
            entry_vs_mark_pct = (eff_entry - cur) / cur * 100.0

    # Fees & net R:R
    taker_fee_rate = _num(rec_facts.get("taker_fee_rate")) or _num(rec_acct.get("taker_fee_rate"))
    fee_r = _num(rec_facts.get("fee_r_estimate"))
    if fee_r is None and taker_fee_rate is not None and eff_entry and risk_unit and risk_unit > 0:
        fee_r = (2.0 * taker_fee_rate * eff_entry) / risk_unit
    rr_net = _num(rec_facts.get("rr_net"))
    if rr_net is None and rr_gross is not None and fee_r is not None and (1.0 + fee_r) > 0:
        rr_net = (rr_gross - fee_r) / (1.0 + fee_r)

    # ATR units
    micro_atr_units = (rec_facts.get("micro_atr_units") or {}) if isinstance(rec_facts, dict) else {}
    sl_atr_micro = _num(micro_atr_units.get("risk_distance"))
    tp_atr_micro = _num(micro_atr_units.get("reward_distance"))

    # Sizing details (prefer live runner sizing; fall back to run_record sizing where helpful)
    qty = _num(getattr(sizing, "qty", None)) if sizing is not None else _num(rec_sizing.get("qty"))
    notional = _num(getattr(sizing, "notional_usdt", None)) if sizing is not None else _num(rec_sizing.get("notional_usdt"))
    risk_usdt = _num(getattr(sizing, "risk_usdt", None)) if sizing is not None else _num(rec_sizing.get("risk_budget_usdt"))
    est_loss_gross = (qty * risk_unit) if (qty and risk_unit) else None
    est_tp_gross = (qty * reward_unit) if (qty and reward_unit) else None
    est_rt_fee = (2.0 * taker_fee_rate * notional) if (taker_fee_rate is not None and notional) else None
    est_max_loss_incl_fee = (
        (est_loss_gross + est_rt_fee)
        if (est_loss_gross is not None and est_rt_fee is not None)
        else _num(rec_sizing.get("estimated_max_loss_usdt")) or est_loss_gross
    )
    binding_constraint = str(rec_sizing.get("binding_constraint") or "")

    # One-Shot ExitPolicy v2 preview
    os_cfg = _resolve_one_shot_cfg(one_shot_cfg, cfg)
    one_shot = _compute_one_shot_preview(
        side=side,
        entry=eff_entry,
        sl=sl,
        tp=tp,
        qty=qty,
        one_shot_cfg=os_cfg,
        precision_qty=rec_sizing.get("precision_qty"),
        min_order_qty=_num(rec_sizing.get("min_order_qty")),
    )

    # Market context slices
    gate_labels = _humanize_gate_reasons(rec_gate)
    regime_tags = _extract_regime_tags(rec_obs)
    fc_24h = _extract_forecast_range(rec_inp, "range_24h")
    fc_72h = _extract_forecast_range(rec_inp, "range_72h")
    nearest_levels = _extract_nearest_levels(rec_facts)

    session_str = ""
    if rec_ctx:
        sess = str(rec_ctx.get("session") or "").title()
        wk = str(rec_ctx.get("weekday") or "")[:3]
        parts_s = [p for p in (sess, wk, "Weekend" if rec_ctx.get("is_weekend") else "") if p]
        session_str = " · ".join(parts_s)

    htf_summary = None
    if isinstance(rec_htf, dict) and rec_htf.get("trend_alignment"):
        align = str(rec_htf.get("trend_alignment")).lower()
        pos01 = _num(rec_htf.get("window_position_0_to_1"))
        slope3 = _num(rec_htf.get("ema_21_slope_3bar_pct"))
        htf_summary = {
            "alignment": align,
            "alignment_label": align.title(),
            "window_pos_pct": int(round(pos01 * 100)) if pos01 is not None else None,
            "slope_pct": slope3,
        }

    # Runner context notes
    runner_bits: list[str] = []
    if runner_status:
        if runner_status.get("open"):
            runner_bits.append("existing position open — this ENTER may be skipped by the loop")
        if runner_status.get("pending"):
            runner_bits.append("pending order — this ENTER may replace/skip")
        if runner_status.get("blocked"):
            runner_bits.append(f"runner blocked={runner_status.get('blocked')}")

    # Actionable subject line (keeps existing prefix & ORDER ENTER contract)
    entry_str = _fmt_price(eff_entry)
    rr_str = _fmt_num(rr_gross, 2)
    subject_parts = [f"[{label}] ORDER ENTER {sym} {side}"]
    if eff_entry is not None:
        subject_parts.append(f"{otype_label} @ {entry_str}")
    else:
        subject_parts.append(otype_label)
    if rr_gross is not None:
        subject_parts[-1] += f" ({rr_str}R)"
    elif release:
        subject_parts.append(release)
    subject = " · ".join(subject_parts).strip()

    # Inbox preheader snippet (visible in Gmail mobile notification & list preview)
    pre_bits: list[str] = []
    if sl is not None:
        pre_bits.append(f"SL {_fmt_price(sl)}" + (f" ({_fmt_signed_pct(sl_pct)})" if sl_pct is not None else ""))
    if tp is not None:
        pre_bits.append(f"TP {_fmt_price(tp)}" + (f" ({_fmt_signed_pct(tp_pct)})" if tp_pct is not None else ""))
    if rr_net is not None:
        pre_bits.append(f"Net {_fmt_num(rr_net, 2)}R")
    elif rr_gross is not None:
        pre_bits.append(f"{rr_str}R")
    if est_max_loss_incl_fee is not None:
        pre_bits.append(f"Risk {_fmt_usd(est_max_loss_incl_fee)}")
    elif risk_usdt is not None:
        pre_bits.append(f"Risk {_fmt_usd(risk_usdt)}")
    if one_shot is not None:
        pre_bits.append(f"1R Exit @ {_fmt_price(one_shot['trigger_price'])}")
    preheader = " · ".join(pre_bits)

    return {
        "mode": mode_norm,
        "label": label,
        "symbol": sym,
        "base_asset": base_asset,
        "quote_asset": quote_asset,
        "side": side,
        "release": release,
        "strategy": strategy,
        "model_id": model_id,
        "decision_ref": decision_ref,
        "ts_utc": _utc((rec.get("decision_as_of_ms") if isinstance(rec, dict) else None) or getattr(view, "ts", None)),
        "is_llm": _is_llm_order(view, intent),
        "otype": otype,
        "otype_label": otype_label,
        "is_limit": is_limit,
        "eff_entry": eff_entry,
        "entry_ref_raw": entry_ref_raw,
        "limit_price": limit_price,
        "sl": sl,
        "tp": tp,
        "cur": cur,
        "sl_pct": sl_pct,
        "tp_pct": tp_pct,
        "entry_vs_mark_pct": entry_vs_mark_pct,
        "sl_atr_micro": sl_atr_micro,
        "tp_atr_micro": tp_atr_micro,
        "timeout_min": timeout_min,
        "risk_pct_intent": risk_pct_intent,
        "rr_gross": rr_gross,
        "rr_net": rr_net,
        "fee_r": fee_r,
        "taker_fee_rate": taker_fee_rate,
        "sizing": sizing,
        "qty": qty,
        "notional": notional,
        "risk_usdt": risk_usdt,
        "est_loss_gross": est_loss_gross,
        "est_tp_gross": est_tp_gross,
        "est_rt_fee": est_rt_fee,
        "est_max_loss_incl_fee": est_max_loss_incl_fee,
        "binding_constraint": binding_constraint,
        "one_shot": one_shot,
        "confidence": confidence,
        "rationale": rationale,
        "gate_labels": gate_labels,
        "regime_tags": regime_tags,
        "htf_summary": htf_summary,
        "fc_24h": fc_24h,
        "fc_72h": fc_72h,
        "nearest_levels": nearest_levels,
        "hard_guard_allowed": rec_guard.get("allowed") if isinstance(rec_guard, dict) else None,
        "session_str": session_str,
        "runner_bits": runner_bits,
        "reason_codes": list(getattr(view, "reason_codes", ()) or ()),
        "evidence": _evidence_lines(view),
        "subject": subject,
        "preheader": preheader,
        "has_rich_context": bool(
            gate_labels or regime_tags or htf_summary or fc_24h or nearest_levels or rr_net is not None
        ),
    }


def render_order_email(
    *,
    symbol: str,
    mode: str,
    view,
    sizing=None,
    runner_status: Optional[dict] = None,
    current_price: Optional[float] = None,
    run_record: Optional[dict] = None,
    one_shot_cfg: Any = None,
    cfg: Optional[dict] = None,
) -> tuple[str, str]:
    """Pure renderer -> (subject, plain_text_body). Testable without SMTP."""
    ctx = _build_context(
        symbol=symbol, mode=mode, view=view, sizing=sizing,
        runner_status=runner_status, current_price=current_price,
        run_record=run_record, one_shot_cfg=one_shot_cfg, cfg=cfg,
    )
    quote = ctx["quote_asset"]
    base = ctx["base_asset"]
    lines = [
        f"ORDER INTENT — {'PAPER LIVE (simulated)' if ctx['mode'] == 'paper' else 'LIVE (real money)'}",
        "",
        f"Symbol: {ctx['symbol']}",
        f"Mode: {ctx['mode']}",
        f"Side: {ctx['side']}",
        f"Model / Strategy: {ctx['model_id'] or '—'}",
        f"Decision time: {ctx['ts_utc']}" + (f" ({ctx['session_str']})" if ctx["session_str"] else ""),
        f"Decision ref: {ctx['decision_ref'] or '—'}",
        f"Current price: {_fmt_price(ctx['cur'])}",
        "",
        "ORDER PLAN (from the decision; not a fill confirmation)",
        f"Order type: {ctx['otype_label']}",
    ]
    if ctx["is_limit"] and ctx["limit_price"] is not None:
        lp_str = _fmt_price(ctx["limit_price"])
        er_str = _fmt_price(ctx["entry_ref_raw"])
        dist_note = f" ({_fmt_signed_pct(ctx['entry_vs_mark_pct'])} vs mark)" if ctx["entry_vs_mark_pct"] is not None else ""
        lines.append(f"Limit price: {lp_str}{dist_note}")
        if ctx["entry_ref_raw"] is not None and er_str != lp_str:
            lines.append(f"Entry reference: {er_str}")
    else:
        lines.append(f"Entry reference: {_fmt_price(ctx['eff_entry'])}")

    sl_extra = f" ({_fmt_signed_pct(ctx['sl_pct'])})" if ctx["sl_pct"] is not None else ""
    tp_extra = f" ({_fmt_signed_pct(ctx['tp_pct'])})" if ctx["tp_pct"] is not None else ""
    lines += [
        f"Stop loss: {_fmt_price(ctx['sl'])}{sl_extra}",
        f"Take profit: {_fmt_price(ctx['tp'])}{tp_extra}",
        f"Risk override / intent: {_fmt_num(ctx['risk_pct_intent'], 2)}%",
        f"Reward / risk: {_fmt_num(ctx['rr_gross'], 2)}R"
        + (f" (Net: {_fmt_num(ctx['rr_net'], 2)}R, Fee: {_fmt_num(ctx['fee_r'], 2)}R)" if ctx["rr_net"] is not None else ""),
    ]
    if ctx["is_limit"]:
        lines.append(f"Pending timeout: {int(ctx['timeout_min'] or 0)} min")

    os_plan = ctx["one_shot"]
    if os_plan is not None:
        lines += ["", "AUTO EXIT — ONE-SHOT v2"]
        if os_plan["can_split"]:
            p_qty_str = f" ({_fmt_num(os_plan['partial_qty'], 6)} {base}, ~{_fmt_usd(os_plan['partial_gross_usd'], signed=True)} gross)" if os_plan["partial_qty"] else ""
            r_qty_str = f" ({_fmt_num(os_plan['remaining_qty'], 6)} {base})" if os_plan["remaining_qty"] else ""
            lines.append(
                f"1) At +{_fmt_num(os_plan['trigger_r'], 2)}R ({_fmt_price(os_plan['trigger_price'])}, {_fmt_signed_pct(os_plan['trigger_pct'])}): "
                f"close {os_plan['partial_pct_label']}%{p_qty_str}"
            )
            lines.append(
                f"2) Runner {os_plan['runner_pct_label']}%{r_qty_str}: "
                f"SL -> BE +{_fmt_num(os_plan['be_offset_r'], 2)}R ({_fmt_price(os_plan['be_sl_price'])}) | "
                f"TP -> {_fmt_price(os_plan['runner_tp_price'])} ({_fmt_num(os_plan['runner_tp_r'], 2)}R)"
                + (" [2R floor]" if os_plan["tp_boosted"] else "")
            )
        else:
            lines.append(
                f"At +{_fmt_num(os_plan['trigger_r'], 2)}R ({_fmt_price(os_plan['trigger_price'])}): "
                f"pure BE fallback (100% SL -> {_fmt_price(os_plan['be_sl_price'])}, TP -> {_fmt_price(os_plan['runner_tp_price'])})"
            )

    if sizing is not None:
        lines += [
            "",
            "SIZING (at decision time)",
            f"Sizing ok: {bool(getattr(sizing, 'ok', False))}" + ("" if getattr(sizing, "ok", False) else f" ({getattr(sizing, 'reason', '')})"),
            f"Risk base: {_fmt_num(getattr(sizing, 'risk_base_usdt', None), 2)} {quote} ({getattr(sizing, 'risk_base_source', '') or '—'})",
            f"Risk %: {_fmt_num(getattr(sizing, 'risk_pct_effective', None), 2)}%",
            f"Risk at 1R: {_fmt_num(getattr(sizing, 'risk_usdt', None), 2)} {quote}",
            f"Quantity: {_fmt_num(getattr(sizing, 'qty', None), 6)} {base}",
            f"Notional: {_fmt_num(getattr(sizing, 'notional_usdt', None), 2)} {quote}",
            f"Notional cap: {_fmt_num(getattr(sizing, 'notional_cap_usdt', None), 2)} {quote}",
        ]
        if ctx["est_rt_fee"] is not None:
            lines.append(f"Est. round-trip fee: {_fmt_usd(ctx['est_rt_fee'])}")

    if ctx["has_rich_context"]:
        lines += ["", "MARKET CONTEXT"]
        if ctx["confidence"] is not None:
            lines.append(f"Confidence: {int(round(ctx['confidence'] * 100))}%")
        if ctx["gate_labels"]:
            lines.append("Light Gate: " + ", ".join(ctx["gate_labels"]))
        if ctx["htf_summary"]:
            h_s = ctx["htf_summary"]
            pos_str = f" · {h_s['window_pos_pct']}% of 7d range" if h_s["window_pos_pct"] is not None else ""
            lines.append(f"4h HTF: {h_s['alignment_label']}{pos_str}")
        if ctx["regime_tags"]:
            lines.append("Regime: " + ", ".join(lbl for lbl, _ in ctx["regime_tags"]))
        if ctx["fc_24h"]:
            f24 = ctx["fc_24h"]
            lines.append(
                f"TimesFM 24h range: q50 {_fmt_num(f24['q50'], 2)}% "
                f"(p10–p90: {_fmt_num(f24['q10'], 1)}%–{_fmt_num(f24['q90'], 1)}%)"
            )

    if ctx["runner_bits"]:
        lines += ["", "RUNNER CONTEXT: " + "; ".join(ctx["runner_bits"])]
    if ctx["rationale"]:
        lines += ["", "Rationale: " + ctx["rationale"][:1600]]
    if ctx["evidence"]:
        lines += ["", "Evidence (selected):"] + ctx["evidence"]

    lines += [
        "",
        "This alert is emitted when the ENTER decision/order intent is produced. "
        "It does not wait for a Binance fill and is not a TP/SL notice.",
        "Paper Live: simulated fills only; no real order was sent by the system.",
        "Live: real order intent; fill/exit is handled by ExecutionRunner/Binance.",
    ]
    return ctx["subject"], "\n".join(lines)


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


def render_order_email_html(
    *,
    symbol: str,
    mode: str,
    view,
    sizing=None,
    runner_status: Optional[dict] = None,
    current_price: Optional[float] = None,
    run_record: Optional[dict] = None,
    one_shot_cfg: Any = None,
    cfg: Optional[dict] = None,
) -> str:
    """Mobile-first, Gmail-safe, 100% inline-CSS order-intent HTML (zero external assets)."""
    h = _html.escape
    ctx = _build_context(
        symbol=symbol, mode=mode, view=view, sizing=sizing,
        runner_status=runner_status, current_price=current_price,
        run_record=run_record, one_shot_cfg=one_shot_cfg, cfg=cfg,
    )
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

    # Hero badges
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

    # Hero 4-KPI dark strip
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

    # 3-column Price Cards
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

    # Rationale card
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

    # Sizing breakdown table (when sizing provided)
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

    # Legacy evidence list (only if present; empty on Pure-LLM)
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

    # Runner context warning banner (only if open / pending / blocked)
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


def send_order_email(
    *,
    symbol: str,
    mode: str,
    view,
    sizing=None,
    runner_status: Optional[dict] = None,
    current_price: Optional[float] = None,
    run_record: Optional[dict] = None,
    one_shot_cfg: Any = None,
    cfg: Optional[dict] = None,
) -> bool:
    """Synchronous send (for tests / direct use). Returns True on success."""
    if not email_configured():
        return False
    rec = run_record if isinstance(run_record, dict) else _load_run_record(
        symbol, str(getattr(view, "decision_ref", "") or ""), cfg
    )
    os_cfg = _resolve_one_shot_cfg(one_shot_cfg, cfg)
    subject, body = render_order_email(
        symbol=symbol, mode=mode, view=view, sizing=sizing,
        runner_status=runner_status, current_price=current_price,
        run_record=rec, one_shot_cfg=os_cfg,
    )
    html_body = render_order_email_html(
        symbol=symbol, mode=mode, view=view, sizing=sizing,
        runner_status=runner_status, current_price=current_price,
        run_record=rec, one_shot_cfg=os_cfg,
    )
    ok = _send_sync(subject, body, html_body)
    if ok:
        log_event("email", "order_email_sent", symbol=symbol, mode=mode,
                  decision_ref=getattr(view, "decision_ref", None),
                  subject=subject)
    return ok


def notify_order_intent(
    *,
    symbol: str,
    mode: str,
    view,
    sizing=None,
    runner_status: Optional[dict] = None,
    current_price: Optional[float] = None,
    run_record: Optional[dict] = None,
    one_shot_cfg: Any = None,
    cfg: Optional[dict] = None,
) -> bool:
    """Idempotent async order-intent email. Returns True if dispatched."""
    if not email_configured():
        return False
    key = (str(mode), str(symbol), str(getattr(view, "decision_ref", "") or ""))
    with _SENT_LOCK:
        if key in _SENT:
            return False
        _SENT.add(key)
    rec = run_record if isinstance(run_record, dict) else _load_run_record(
        symbol, str(getattr(view, "decision_ref", "") or ""), cfg
    )
    os_cfg = _resolve_one_shot_cfg(one_shot_cfg, cfg)
    subject, body = render_order_email(
        symbol=symbol, mode=mode, view=view, sizing=sizing,
        runner_status=runner_status, current_price=current_price,
        run_record=rec, one_shot_cfg=os_cfg,
    )
    html_body = render_order_email_html(
        symbol=symbol, mode=mode, view=view, sizing=sizing,
        runner_status=runner_status, current_price=current_price,
        run_record=rec, one_shot_cfg=os_cfg,
    )

    def _run() -> None:
        ok = _send_sync(subject, body, html_body)
        if ok:
            log_event("email", "order_email_sent", symbol=symbol, mode=mode,
                      decision_ref=getattr(view, "decision_ref", None), subject=subject)

    threading.Thread(target=_run, name=f"email-{symbol}-{mode}", daemon=True).start()
    return True
