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

import math
import os
import smtplib
import threading
from datetime import datetime, timezone
from decimal import Decimal, ROUND_DOWN
from email.message import EmailMessage
from typing import Any, Optional

from src.notifications import order_email_html as _oeh
from src.utils.run_log import log_event

_MONO_FONT = _oeh._MONO_FONT
_SANS_FONT = _oeh._SANS_FONT
_SENT: set[tuple[str, str, str]] = set()
_SENT_LOCK = threading.Lock()
_DEFAULT_TO = "jiangyang5157@gmail.com"   # old main recipient (overridable via SMTP_TO/EMAIL_TO)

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


def _fmt_ts_local_and_utc(ts: Any) -> str:
    """Format epoch ms as local timezone + compact UTC suffix (e.g. 2026-12-30 12:24 NZDT (23:24 UTC))."""
    try:
        dt_utc = datetime.fromtimestamp(int(ts) / 1000, tz=timezone.utc)
        dt_loc = dt_utc.astimezone()
        if dt_loc.utcoffset() == timezone.utc.utcoffset(dt_utc):
            return dt_utc.strftime("%Y-%m-%d %H:%M UTC")
        return f"{dt_loc.strftime('%Y-%m-%d %H:%M %Z')} ({dt_utc.strftime('%H:%M UTC')})"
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
    cur_raw = _num(current_price) if current_price is not None else None
    cur: Optional[float]
    if cur_raw is not None and cur_raw > 0:
        cur = cur_raw
    else:
        cur = _num(rec_dec.get("reference_price")) or _num(rec_inp.get("reference_price")) or entry_ref_raw

    timeout_min = getattr(intent, "pending_timeout_min", None)
    risk_pct_intent = _num(getattr(intent, "risk_pct", None))
    rr_gross = _reward_risk(intent)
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

    # Execution pair & fees (fail-open from symbol_config; preserve explicit 0.0 maker fee)
    sym_cfg: dict[str, Any] = {}
    try:
        from src.pipeline.symbol_config import load_symbol_config
        sym_cfg = load_symbol_config(sym) or {}
    except Exception:  # noqa: BLE001
        pass
    execution_symbol = str(sym_cfg.get("execution_symbol") or sym).upper()
    maker_fee_rate = next((n for v in (rec_facts.get("maker_fee_rate"), rec_acct.get("maker_fee_rate"), sym_cfg.get("maker_fee_rate")) if (n := _num(v)) is not None), None)
    taker_fee_rate = next((n for v in (rec_facts.get("taker_fee_rate"), rec_acct.get("taker_fee_rate"), sym_cfg.get("taker_fee_rate")) if (n := _num(v)) is not None), None)
    rt_fee_rate: Optional[float] = (
        (maker_fee_rate + taker_fee_rate)
        if (is_limit and maker_fee_rate is not None and taker_fee_rate is not None)
        else (2.0 * taker_fee_rate if taker_fee_rate is not None else None)
    )

    fee_r = _num(rec_facts.get("fee_r_estimate"))
    if fee_r is None and rt_fee_rate is not None and eff_entry and risk_unit and risk_unit > 0:
        fee_r = (rt_fee_rate * eff_entry) / risk_unit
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
    est_rt_fee = (rt_fee_rate * notional) if (rt_fee_rate is not None and notional) else None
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

    ts_raw = (rec.get("decision_as_of_ms") if isinstance(rec, dict) else None) or getattr(view, "ts", None)
    return {
        "mode": mode_norm,
        "label": label,
        "symbol": sym,
        "execution_symbol": execution_symbol,
        "base_asset": base_asset,
        "quote_asset": quote_asset,
        "side": side,
        "release": release,
        "strategy": strategy,
        "model_id": model_id,
        "decision_ref": decision_ref,
        "ts_utc": _utc(ts_raw),
        "ts_display": _fmt_ts_local_and_utc(ts_raw),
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
        "maker_fee_rate": maker_fee_rate,
        "taker_fee_rate": taker_fee_rate,
        "rt_fee_rate": rt_fee_rate,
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
        f"Symbol: {ctx['symbol']}"
        + (f" (exec: {ctx['execution_symbol']})" if ctx["execution_symbol"] != ctx["symbol"] else ""),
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
    ctx = _build_context(
        symbol=symbol, mode=mode, view=view, sizing=sizing,
        runner_status=runner_status, current_price=current_price,
        run_record=run_record, one_shot_cfg=one_shot_cfg, cfg=cfg,
    )
    return _oeh.render_context_html(ctx, sizing=sizing)


def _send_sync(subject: str, body: str, html_body: Optional[str] = None) -> bool:
    s = email_settings()
    clean_subj = str(subject or "").replace("\r", " ").replace("\n", " ").strip()
    try:
        msg = EmailMessage()
        msg["Subject"] = clean_subj
        msg["From"] = str(s["sender"] or "").replace("\r", "").replace("\n", "").strip()
        msg["To"] = ", ".join(str(x).replace("\r", "").replace("\n", "").strip() for x in s["to"])
        msg.set_content(body)
        if html_body:
            msg.add_alternative(html_body, subtype="html")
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
                  subject=clean_subj, mode=_mode_of(clean_subj))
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
    ref_str = str(getattr(view, "decision_ref", "") or "")
    key = (str(mode), str(symbol), ref_str)
    if ref_str:
        with _SENT_LOCK:
            if key in _SENT:
                return False
            _SENT.add(key)
    try:
        rec = run_record if isinstance(run_record, dict) else _load_run_record(
            symbol, ref_str, cfg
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
    except Exception:
        if ref_str:
            with _SENT_LOCK:
                _SENT.discard(key)
        raise

    def _run() -> None:
        ok = _send_sync(subject, body, html_body)
        if ok:
            log_event("email", "order_email_sent", symbol=symbol, mode=mode,
                      decision_ref=getattr(view, "decision_ref", None), subject=subject)
        elif ref_str:
            with _SENT_LOCK:
                _SENT.discard(key)

    threading.Thread(target=_run, name=f"email-{symbol}-{mode}", daemon=True).start()
    return True
