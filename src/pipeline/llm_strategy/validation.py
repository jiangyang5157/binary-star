"""Structural validation, neutral facts, and deterministic sizing.

Nothing in this module changes the LLM proposal: it only says whether it is
structurally a valid order and annotates it with measurements.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import math
from typing import Any, Optional

from .contract import MAX_VALID_FOR_HOURS, VALIDATOR_VERSION

TOP_FIELDS = {"reference_price", "action", "order", "rationale"}
# Record-only fields are allowed but intentionally not read/validated.
# The prompt asks for confidence; code only preserves it in decision.confidence.
ALLOWED_TOP_FIELDS = TOP_FIELDS | {"confidence"}
ORDER_FIELDS = {"side", "limit_price", "stop_loss", "take_profit", "valid_for_hours"}
MARKET_ORDER_FIELDS = {"side", "stop_loss", "take_profit"}


def _num(v: Any) -> Optional[float]:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    x = float(v)
    return x if math.isfinite(x) else None


def _round(v: Optional[float], digits: int = 4) -> Optional[float]:
    if v is None:
        return None
    f = float(v)
    return round(f, digits) if math.isfinite(f) else None


def account_cap_risk(account_context: Any) -> Optional[dict]:
    """Normalize the new UI account snapshot and the legacy frozen one.

    New:    {"risk_pct": 1.0, "cap_usdt": 5000.0}
    Legacy: {"risk_budget_usdt": 25.0, "max_notional_usdt": 5000.0}
    """
    acct = account_context if isinstance(account_context, dict) else {}
    risk_pct = _num(acct.get("risk_pct"))
    cap = _num(acct.get("cap_usdt"))
    if risk_pct is not None and cap is not None:
        if risk_pct <= 0 or risk_pct > 100 or cap <= 0:
            return None
        return {"risk_pct": risk_pct, "cap_usdt": cap,
                "risk_budget_usdt": cap * risk_pct / 100.0}
    budget = _num(acct.get("risk_budget_usdt"))
    cap = _num(acct.get("max_notional_usdt"))
    if budget is not None and cap is not None and budget > 0 and cap > 0:
        return {"risk_pct": budget / cap * 100.0, "cap_usdt": cap,
                "risk_budget_usdt": budget}
    return None


def validate_proposal(
    decision: Any,
    reference_price: float,
    *,
    min_valid_for_hours: int = 1,
    max_valid_for_hours: int = MAX_VALID_FOR_HOURS,
) -> dict:
    """Return {valid, errors}. No strategy-quality checks, no mutation."""
    errors: list[str] = []
    if not isinstance(decision, dict):
        return {"valid": False, "errors": ["decision must be a JSON object"],
                "validator_version": VALIDATOR_VERSION}
    missing = sorted(TOP_FIELDS - set(decision))
    if missing:
        errors.append("missing fields: " + ", ".join(missing))
    extra = sorted(set(decision) - ALLOWED_TOP_FIELDS)
    if extra:
        errors.append("unexpected fields: " + ", ".join(extra))

    rp = _num(decision.get("reference_price"))
    if rp is None or not math.isclose(rp, float(reference_price), rel_tol=0.0, abs_tol=1e-6):
        errors.append("reference_price does not match input.reference_price")
    rationale = decision.get("rationale")
    if not isinstance(rationale, str) or not rationale.strip():
        errors.append("rationale must be a non-empty string")
    elif len(rationale) > 2000:
        errors.append("rationale is too long")

    action = decision.get("action")
    if action not in ("HOLD", "LIMIT", "MARKET"):
        errors.append("action must be HOLD, LIMIT, or MARKET")
        action = None

    order = decision.get("order")
    if action == "HOLD":
        if order is not None:
            errors.append("HOLD requires order=null")
    elif action == "LIMIT":
        if not isinstance(order, dict):
            errors.append("LIMIT requires an order object")
        else:
            missing_o = sorted(ORDER_FIELDS - set(order))
            extra_o = sorted(set(order) - ORDER_FIELDS)
            if missing_o:
                errors.append("missing order fields: " + ", ".join(missing_o))
            if extra_o:
                errors.append("unexpected order fields: " + ", ".join(extra_o))
            side = order.get("side")
            if side not in ("long", "short"):
                errors.append("order.side must be long or short")
            vals = {k: _num(order.get(k)) for k in ("limit_price", "stop_loss", "take_profit")}
            for k, v in vals.items():
                if v is None:
                    errors.append(f"order.{k} must be a finite number")
                elif v <= 0:
                    errors.append(f"order.{k} must be positive")
            if all(v is not None and v > 0 for v in vals.values()) and side in ("long", "short"):
                lim, sl, tp = vals["limit_price"], vals["stop_loss"], vals["take_profit"]
                assert lim is not None and sl is not None and tp is not None
                if side == "long":
                    if not (sl < lim < tp):
                        errors.append("long requires stop_loss < limit_price < take_profit")
                    if lim > float(reference_price) + 1e-9:
                        errors.append("long LIMIT must be at or below reference_price")
                else:
                    if not (tp < lim < sl):
                        errors.append("short requires take_profit < limit_price < stop_loss")
                    if lim < float(reference_price) - 1e-9:
                        errors.append("short LIMIT must be at or above reference_price")
            vh = _num(order.get("valid_for_hours"))
            min_vh = max(1, int(min_valid_for_hours))
            if vh is None or not float(vh).is_integer():
                errors.append("order.valid_for_hours must be an integer")
            elif not (min_vh <= int(vh) <= max_valid_for_hours):
                errors.append(f"order.valid_for_hours must be {min_vh}..{max_valid_for_hours}")
    elif action == "MARKET":
        if not isinstance(order, dict):
            errors.append("MARKET requires an order object")
        else:
            missing_o = sorted(MARKET_ORDER_FIELDS - set(order))
            # Allow explicit null for LIMIT-only nullable schema fields (from Gemini responseSchema)
            extra_o = sorted(
                k for k in (set(order) - MARKET_ORDER_FIELDS)
                if not (k in ("limit_price", "valid_for_hours") and order.get(k) is None)
            )
            if missing_o:
                errors.append("missing order fields: " + ", ".join(missing_o))
            if extra_o:
                errors.append("unexpected order fields: " + ", ".join(extra_o))
            side = order.get("side")
            if side not in ("long", "short"):
                errors.append("order.side must be long or short")
            vals = {k: _num(order.get(k)) for k in ("stop_loss", "take_profit")}
            for k, v in vals.items():
                if v is None:
                    errors.append(f"order.{k} must be a finite number")
                elif v <= 0:
                    errors.append(f"order.{k} must be positive")
            if all(v is not None and v > 0 for v in vals.values()) and side in ("long", "short"):
                ref_f = float(reference_price)
                sl, tp = vals["stop_loss"], vals["take_profit"]
                assert sl is not None and tp is not None
                if side == "long":
                    if not (sl < ref_f < tp):
                        errors.append("long MARKET requires stop_loss < reference_price < take_profit")
                else:
                    if not (tp < ref_f < sl):
                        errors.append("short MARKET requires take_profit < reference_price < stop_loss")
    return {"valid": not errors, "errors": errors, "validator_version": VALIDATOR_VERSION}


def _atr(obs: dict, tf: str) -> Optional[float]:
    try:
        x = obs["timeframes"][tf]["volatility"]["atr"]["value"]
        return _num(x)
    except (KeyError, TypeError):
        return None


def _ratio(a: Optional[float], b: Optional[float]) -> Optional[float]:
    if a is None or b is None or b == 0:
        return None
    return _round(a / b, 4)


def _relation(price: float, entry: float, sl: float, tp: float, atr: Optional[float]) -> dict:
    mid = lambda x, y: min(x, y) < price < max(x, y)
    out = {
        "price": round(price, 4),
        "above_entry": price > entry,
        "between_entry_sl": bool(mid(entry, sl)),
        "between_entry_tp": bool(mid(entry, tp)),
        "distance_from_entry_pct": _round((price - entry) / entry * 100.0, 4),
    }
    if atr:
        out["distance_from_entry_atr_micro"] = _round((price - entry) / atr, 3)
        out["distance_from_sl_atr_micro"] = _round(abs(price - sl) / atr, 3)
        out["distance_from_tp_atr_micro"] = _round(abs(price - tp) / atr, 3)
    return out


def _level_anchors(inp: dict, entry: float, sl: float, tp: float, atr: Optional[float]) -> list[dict]:
    obs = inp.get("observation") or {}
    out: list[dict] = []

    def add(name: str, price: Any, source: str, timeframe: str, extra: Optional[dict] = None) -> None:
        p = _num(price)
        if p is None or p <= 0:
            return
        row = {"name": name, "timeframe": timeframe, "source": source,
               **_relation(p, entry, sl, tp, atr)}
        if extra:
            row.update(extra)
        out.append(row)

    levels = obs.get("levels") or {}
    for key in ("nearest_support", "nearest_resistance"):
        lv = levels.get(key)
        if isinstance(lv, dict):
            add(key, lv.get("center"), "levels." + key, "step2 mixed",
                {"sources": lv.get("sources") or [], "types": lv.get("types") or [],
                 "strength": lv.get("strength")})
    raw_tf = inp.get("timeframe")
    tf_meta: dict[str, Any] = raw_tf if isinstance(raw_tf, dict) else {}
    obs_tfs_raw = obs.get("timeframes")
    obs_tfs: dict[str, Any] = obs_tfs_raw if isinstance(obs_tfs_raw, dict) else {}
    micro_blk = obs_tfs.get("micro")
    macro_blk = obs_tfs.get("macro")
    micro_iv = str(
        tf_meta.get("micro")
        or (micro_blk.get("timeframe") if isinstance(micro_blk, dict) else None)
        or ""
    ).strip()
    macro_iv = str(
        tf_meta.get("macro")
        or (raw_tf if isinstance(raw_tf, str) else None)
        or (macro_blk.get("timeframe") if isinstance(macro_blk, dict) else None)
        or ""
    ).strip()
    if not micro_iv or not macro_iv:
        try:
            from src.pipeline import profile as _profile
            prof = _profile.active_profile()
            micro_iv = micro_iv or str(prof.get("micro") or "15m")
            macro_iv = macro_iv or str(prof.get("macro") or "1h")
        except Exception:  # noqa: BLE001
            micro_iv = micro_iv or "15m"
            macro_iv = macro_iv or "1h"
    prior = levels.get("prior_day") or {}
    for key in ("vah", "val", "poc"):
        add("prior_day_" + key, prior.get(key), "levels.prior_day." + key, f"micro {micro_iv} prior UTC day",
            {"date": prior.get("date")})
    for tf in ("micro", "macro"):
        vp = ((obs.get("timeframes") or {}).get(tf) or {}).get("vp") or {}
        for key in ("poc", "vah", "val"):
            add(tf + "_vp_" + key, vp.get(key), f"timeframes.{tf}.vp.{key}",
                f"micro {micro_iv}" if tf == "micro" else f"macro {macro_iv}")
    return out


def _liquidation_facts(inp: dict, entry: float, sl: float, tp: float, atr: Optional[float]) -> dict:
    liq = (inp.get("observation") or {}).get("liquidation_estimates") or {}
    rows = []
    def rel(p: float) -> dict:
        return _relation(p, entry, sl, tp, atr)
    for side, key in (("long", "long_liquidation"), ("short", "short_liquidation")):
        for c in liq.get(key) or []:
            p = _num(c.get("price"))
            if p is None:
                continue
            rows.append({
                "side": side, "estimated": True, "method": liq.get("method"),
                "price": round(p, 4), "intensity": c.get("intensity"),
                "between_entry_sl": rel(p)["between_entry_sl"],
                "between_entry_tp": rel(p)["between_entry_tp"],
                "distance_from_entry_atr_micro": rel(p).get("distance_from_entry_atr_micro"),
            })
    return {"available": bool(liq.get("available")), "estimated": True,
            "method": liq.get("method"), "clusters": rows}


def _forecast_facts(inp: dict, risk_pct: float, reward_pct: float,
                    valid_for_hours: int) -> dict:
    fc = inp.get("forecast") or {}
    out = {}
    for t in fc.get("targets") or []:
        if not t.get("available"):
            continue
        q = t.get("quantiles")
        if not isinstance(q, list) or not q:
            continue
        tid = t["target_id"]
        levels = t.get("quantile_levels") if isinstance(t.get("quantile_levels"), list) else []
        if levels and len(levels) == len(q):
            q50_idx = min(range(len(levels)), key=lambda i: abs(float(levels[i]) - 0.5))
        else:
            q50_idx = len(q) // 2
        e = {"horizon_hours": t.get("horizon_hours"), "unit": t.get("unit"),
             "q10": q[0], "q50": q[q50_idx], "q90": q[-1]}
        if t.get("unit") == "high_low_span_pct":
            q50 = _num(e["q50"])
            e["risk_pct_over_q50_span"] = _ratio(risk_pct, q50)
            e["reward_pct_over_q50_span"] = _ratio(reward_pct, q50)
        out[tid] = e
    horizons = [int(t["horizon_hours"]) for t in fc.get("targets") or []
                if t.get("available") and t.get("horizon_hours") is not None]
    return {"targets": out,
            "valid_for_hours": valid_for_hours,
            "max_available_horizon_hours": max(horizons) if horizons else None,
            "horizons_at_least_valid_for_hours": [t["target_id"] for t in fc.get("targets") or []
                                                  if t.get("available") and t.get("horizon_hours", 0) >= valid_for_hours]}


def _resolve_costs_from_input(inp: dict, symbol: Optional[str] = None) -> tuple[float, float, float]:
    """Return (taker_fee_rate, maker_fee_rate, sl_slippage_buffer) failing closed to canonical config."""
    acct = (inp or {}).get("account_context") or {}
    sym = str(symbol or (inp or {}).get("symbol") or "").upper()
    cm: dict = {}
    if sym:
        try:
            from src.execution.audit_params import cost_model
            cm = cost_model(sym)
        except Exception:  # noqa: BLE001
            cm = {}
    default_taker = _num(cm.get("taker_fee_rate"))
    if default_taker is None:
        try:
            from src.execution.audit_params import taker_fee_rate
            default_taker = float(taker_fee_rate())
        except Exception:  # noqa: BLE001
            default_taker = 0.00075
    taker = _num(acct.get("taker_fee_rate"))
    if taker is None or taker < 0:
        taker = float(default_taker)
    maker = _num(acct.get("maker_fee_rate"))
    if maker is None or maker < 0:
        cm_maker = _num(cm.get("maker_fee_rate"))
        maker = float(cm_maker) if cm_maker is not None else taker
    slip = _num(acct.get("sl_slippage_buffer"))
    if slip is None or slip < 0:
        slip = float(_num(cm.get("sl_slippage_buffer")) or 0.0)
    return taker, maker, slip


def compute_facts(inp: dict, decision: dict) -> dict:
    """Neutral facts of a structurally valid LIMIT or MARKET proposal."""
    action = decision.get("action")
    if action not in ("LIMIT", "MARKET") or not isinstance(decision.get("order"), dict):
        return {"applicable": False}
    order = decision["order"]
    ref = float(inp["reference_price"])
    entry = float(order["limit_price"]) if action == "LIMIT" else ref
    sl, tp = float(order["stop_loss"]), float(order["take_profit"])
    if not (math.isfinite(ref) and math.isfinite(entry) and math.isfinite(sl) and math.isfinite(tp)):
        raise ValueError("non-finite price in compute_facts")
    if ref <= 0 or entry <= 0:
        raise ValueError("non-positive reference or entry price in compute_facts")
    risk = abs(entry - sl)
    reward = abs(tp - entry)
    if not (math.isfinite(risk) and math.isfinite(reward)):
        raise ValueError("non-finite risk or reward in compute_facts")
    obs = inp.get("observation") or {}
    atr_m = _atr(obs, "micro")
    atr_h = _atr(obs, "macro")
    taker, maker, slip = _resolve_costs_from_input(inp)
    fee_rt = (maker + taker) * entry if action == "LIMIT" else (2.0 * taker * entry)
    fee_r = (fee_rt / risk) if risk > 0 else None
    eff_risk_net = risk + slip + fee_rt
    rr_net = ((reward - fee_rt) / eff_risk_net) if eff_risk_net > 0 else None
    right = lambda x: _round(x, 3)
    facts: dict[str, Any] = {
        "schema": "llm_strategy_facts/v1",
        "applicable": True,
        "rr_gross": right(reward / risk) if risk else None,
        "rr_net": right(rr_net),
        "risk_pct": _round(risk / ref * 100.0, 4),
        "reward_pct": _round(reward / ref * 100.0, 4),
        "risk_from_entry_pct": _round(risk / entry * 100.0, 4) if entry > 0 else None,
        "entry_distance_from_reference_pct": _round((entry - ref) / ref * 100.0, 4),
        "fee_r_estimate": _round(fee_r, 4),
        "taker_fee_rate": taker,
        "maker_fee_rate": maker,
        "sl_slippage_buffer": slip,
        "atr": {"micro_15m": atr_m, "macro_1h": atr_h},
    }
    for label, atr in (("micro", atr_m), ("macro", atr_h)):
        if atr:
            facts[label + "_atr_units"] = {
                "entry_distance": right((entry - ref) / atr),
                "risk_distance": right(risk / atr),
                "reward_distance": right(reward / atr),
            }
    facts["level_relations"] = _level_anchors(inp, entry, sl, tp, atr_m)
    facts["liquidation_relations"] = _liquidation_facts(inp, entry, sl, tp, atr_m)
    if action == "LIMIT":
        vh_f = float(order["valid_for_hours"])
        if not math.isfinite(vh_f):
            raise ValueError("non-finite valid_for_hours in compute_facts")
        vh = int(vh_f)
    else:
        vh = 0
    facts["forecast_context"] = _forecast_facts(
        inp, float(facts["risk_pct"]), float(facts["reward_pct"]), vh)
    q = (obs.get("quality") or {})
    facts["data_quality"] = {"warnings": q.get("warnings") or [], "missing": q.get("missing") or []}
    return facts


def size_proposal(symbol: str, inp: dict, decision: dict) -> Optional[dict]:
    """Deterministic qty from input account_context; uses shared ExecutorConfig + MIN_NOTIONAL."""
    action = decision.get("action")
    if action not in ("LIMIT", "MARKET") or not isinstance(decision.get("order"), dict):
        return None
    from src.execution.executor import ExecutorConfig, effective_risk_per_unit, load_executor_config, target_qty

    order = decision["order"]
    acct = inp.get("account_context") or {}
    entry = float(order["limit_price"]) if action == "LIMIT" else float(inp["reference_price"])
    sl = float(order["stop_loss"])
    numbers = account_cap_risk(acct)
    if (
        numbers is None
        or not (math.isfinite(entry) and math.isfinite(sl))
        or entry <= 0
        or sl <= 0
        or sl == entry
    ):
        return {"feasible": False, "reason": "missing account_context or invalid prices",
                "binding_constraint": "none"}
    risk_budget, cap = numbers["risk_budget_usdt"], numbers["cap_usdt"]
    ex_base = load_executor_config(symbol)
    taker, maker, slip = _resolve_costs_from_input(inp, symbol)
    ex = ExecutorConfig(
        symbol=ex_base.symbol,
        precision_qty=ex_base.precision_qty,
        precision_price=ex_base.precision_price,
        min_order_qty=ex_base.min_order_qty,
        sl_slippage_buffer=slip,
        taker_fee_rate=taker,
        maker_fee_rate=maker,
        min_notional_usdt=ex_base.min_notional_usdt,
    )
    otype = action.lower()
    effective = effective_risk_per_unit(entry, sl, ex, fee=taker, maker_fee=maker, order_type=otype)
    if not math.isfinite(effective) or effective <= 0:
        return {"feasible": False, "reason": "effective_delta_nonpositive",
                "binding_constraint": "none"}
    qty_by_risk = risk_budget / effective
    qty_by_cap = cap / entry
    if not (math.isfinite(qty_by_risk) and math.isfinite(qty_by_cap)):
        return {"feasible": False, "reason": "non_finite_sizing",
                "binding_constraint": "none"}
    qty_no_notional = target_qty(entry, sl, cap, risk_budget, ex, fee=taker, maker_fee=maker,
                                 order_type=otype, check_min_notional=False)
    qty = target_qty(entry, sl, cap, risk_budget, ex, fee=taker, maker_fee=maker,
                     order_type=otype, check_min_notional=True)
    feasible = qty > 0
    reason = ""
    if qty_no_notional <= 0:
        binding = "min_qty"
        reason = "below_min_qty"
    elif qty <= 0:
        binding = "min_notional"
        reason = "below_min_notional"
    elif qty_by_risk <= qty_by_cap:
        binding = "risk"
    else:
        binding = "notional"
    out = {
        "qty_by_risk": round(qty_by_risk, 8), "qty_by_cap": round(qty_by_cap, 8),
        "qty": qty, "notional_usdt": round(qty * entry, 4),
        "effective_delta": round(effective, 6),
        "estimated_max_loss_usdt": round(qty * effective, 4),
        "binding_constraint": binding, "feasible": feasible,
        "risk_pct": round(numbers["risk_pct"], 8),
        "risk_budget_usdt": round(risk_budget, 8), "cap_usdt": round(cap, 8),
        "precision_qty": ex.precision_qty, "min_order_qty": ex.min_order_qty,
        "min_notional_usdt": ex.min_notional_usdt,
    }
    if reason:
        out["reason"] = reason
    return out


@dataclass(frozen=True)
class HardGuardConfig:
    max_fee_r: float = 0.25
    min_rr_gross: float = 1.0
    min_rr_net: float = 1.15
    max_stop_distance_pct: float = 25.0
    max_limit_distance_pct: float = 15.0
    max_market_age_seconds: int = 300
    max_limit_valid_macro_bars: float = 24.0

    def max_limit_valid_hours(self, macro_ms: int = 3_600_000) -> float:
        return round(self.max_limit_valid_macro_bars * max(60_000, int(macro_ms)) / 3_600_000.0, 4)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


DEFAULT_HARD_GUARD = HardGuardConfig()
_HARD_GUARD_KEYS = set(HardGuardConfig.__dataclass_fields__.keys())


def _parse_hg_float(sec: dict, key: str, default: float, *, lo: float, hi: Optional[float] = None, strict_lo: bool = False) -> float:
    raw = sec.get(key, default)
    if raw is None or isinstance(raw, bool):
        raise ValueError(f"hard_guard.{key} must be numeric, got {raw!r}")
    val = float(raw)
    if not math.isfinite(val):
        raise ValueError(f"hard_guard.{key} must be finite, got {val}")
    if (val <= lo if strict_lo else val < lo) or (hi is not None and val > hi):
        raise ValueError(f"hard_guard.{key} out of bounds: {val}")
    return val


def parse_hard_guard_config(raw_doc: Optional[dict]) -> HardGuardConfig:
    """Parse HardGuardConfig from a loaded `llm_strategy.yaml` mapping (`hard_guard:` section)."""
    sec = (raw_doc or {}).get("hard_guard") if isinstance(raw_doc, dict) else None
    if sec is None:
        return DEFAULT_HARD_GUARD
    if not isinstance(sec, dict):
        raise ValueError("llm_strategy.yaml: hard_guard must be a mapping")
    unknown = sorted(set(sec) - _HARD_GUARD_KEYS)
    if unknown:
        raise ValueError(f"llm_strategy.yaml: unknown hard_guard keys: {unknown}")
    max_fee_r = _parse_hg_float(sec, "max_fee_r", DEFAULT_HARD_GUARD.max_fee_r, lo=0.0, hi=2.0)
    min_rr_gross = _parse_hg_float(sec, "min_rr_gross", DEFAULT_HARD_GUARD.min_rr_gross, lo=0.0, strict_lo=True)
    min_rr_net = _parse_hg_float(sec, "min_rr_net", DEFAULT_HARD_GUARD.min_rr_net, lo=0.0, strict_lo=True)
    max_stop = _parse_hg_float(sec, "max_stop_distance_pct", DEFAULT_HARD_GUARD.max_stop_distance_pct, lo=0.0, hi=100.0, strict_lo=True)
    max_limit = _parse_hg_float(sec, "max_limit_distance_pct", DEFAULT_HARD_GUARD.max_limit_distance_pct, lo=0.0, hi=100.0, strict_lo=True)
    raw_age = sec.get("max_market_age_seconds", DEFAULT_HARD_GUARD.max_market_age_seconds)
    if raw_age is None or isinstance(raw_age, bool) or int(raw_age) <= 0:
        raise ValueError(f"hard_guard.max_market_age_seconds must be positive int, got {raw_age!r}")
    max_valid_bars = _parse_hg_float(
        sec, "max_limit_valid_macro_bars", DEFAULT_HARD_GUARD.max_limit_valid_macro_bars, lo=1.0, hi=720.0,
    )
    return HardGuardConfig(
        max_fee_r=max_fee_r,
        min_rr_gross=min_rr_gross,
        min_rr_net=min_rr_net,
        max_stop_distance_pct=max_stop,
        max_limit_distance_pct=max_limit,
        max_market_age_seconds=int(raw_age),
        max_limit_valid_macro_bars=max_valid_bars,
    )


def load_hard_guard_config(
    path: Optional[str] = None,
    *,
    profile_id: Optional[str] = None,
) -> HardGuardConfig:
    """Load HardGuardConfig from `config/llm_strategy.yaml` (`hard_guard:` section)."""
    from .contract import load_llm_strategy_config

    return parse_hard_guard_config(load_llm_strategy_config(path, profile_id=profile_id))


def _resolve_hard_guard(
    max_fee_r: Optional[float],
    min_rr_gross: Optional[float],
    min_rr_net: Optional[float] = None,
    *,
    profile_id: Optional[str] = None,
) -> HardGuardConfig:
    try:
        if profile_id is not None:
            try:
                hg = load_hard_guard_config(profile_id=profile_id)
            except TypeError:
                hg = load_hard_guard_config()
        else:
            hg = load_hard_guard_config()
    except Exception as exc:  # noqa: BLE001 - fallback for synthetic unit test roots
        from src.utils.run_log import log_event
        log_event("hard_guard", "config_fallback", level="warn", error=str(exc)[:200])
        hg = DEFAULT_HARD_GUARD
    return HardGuardConfig(
        max_fee_r=float(hg.max_fee_r if max_fee_r is None else max_fee_r),
        min_rr_gross=float(hg.min_rr_gross if min_rr_gross is None else min_rr_gross),
        min_rr_net=float(hg.min_rr_net if min_rr_net is None else min_rr_net),
        max_stop_distance_pct=hg.max_stop_distance_pct,
        max_limit_distance_pct=hg.max_limit_distance_pct,
        max_market_age_seconds=hg.max_market_age_seconds,
        max_limit_valid_macro_bars=hg.max_limit_valid_macro_bars,
    )


def _resolve_macro_ms(macro_ms: Optional[int], inp: Optional[dict] = None) -> int:
    if macro_ms is not None and int(macro_ms) > 0:
        return int(macro_ms)
    tf_raw = (inp or {}).get("timeframe") if isinstance(inp, dict) else None
    if tf_raw:
        try:
            from src.store.history import interval_ms
            iv = int(interval_ms(str(tf_raw)))
            if iv >= 60_000:
                return iv
        except Exception:  # noqa: BLE001
            pass
    try:
        from src.pipeline import profile as _profile
        from src.store.history import interval_ms
        prof = _profile.active_profile()
        return max(60_000, int(interval_ms(str(prof.get("macro") or "1h"))))
    except Exception:  # noqa: BLE001 - safe default for isolated unit tests
        return 3_600_000


def check_live_hard_guard(
    inp: dict,
    decision: Any,
    facts: Optional[dict] = None,
    sizing: Optional[dict] = None,
    *,
    max_fee_r: Optional[float] = None,
    min_rr_gross: Optional[float] = None,
    min_rr_net: Optional[float] = None,
    now_ms: Optional[int] = None,
    decision_as_of_ms: Optional[int] = None,
    macro_ms: Optional[int] = None,
    profile_id: Optional[str] = None,
) -> dict:
    """Hard safety gate for unattended automated Live execution (not used by manual Tools).

    Enforces structural validity (including HOLD), minimum gross & fee-adjusted net RR,
    maximum fee-to-risk drag, stop/limit distance sanity bounds, MARKET staleness TTL,
    LIMIT expiration guard, and feasible sizing (qty >= min_order_qty & notional >= MIN_NOTIONAL).
    """
    hg = _resolve_hard_guard(max_fee_r, min_rr_gross, min_rr_net, profile_id=profile_id)
    blocks: list[str] = []
    if not isinstance(decision, dict):
        return {"allowed": False, "blocks": ["decision_not_object"]}
    action = decision.get("action")
    ref = _num((inp or {}).get("reference_price"))
    if action == "HOLD":
        if ref is not None and ref > 0:
            val_h = validate_proposal(decision, ref)
            if not val_h.get("valid"):
                for err in val_h.get("errors") or []:
                    blocks.append(f"structural:{err}")
        elif decision.get("order") is not None:
            blocks.append("structural:HOLD requires order=null")
        return {"allowed": not blocks, "blocks": blocks}
    if action not in ("LIMIT", "MARKET"):
        return {"allowed": False, "blocks": [f"unsupported_action:{action}"]}

    if ref is None or ref <= 0:
        blocks.append("missing_reference_price")
    else:
        eff_macro_ms = _resolve_macro_ms(macro_ms, inp)
        min_valid_h = max(1, int(round(eff_macro_ms / 3_600_000)))
        max_valid_h = hg.max_limit_valid_hours(eff_macro_ms)
        struct_max_vh = max(MAX_VALID_FOR_HOURS, int(math.ceil(max_valid_h)))
        val = validate_proposal(
            decision, ref, min_valid_for_hours=min_valid_h, max_valid_for_hours=struct_max_vh,
        )
        if not val.get("valid"):
            for err in val.get("errors") or []:
                blocks.append(f"structural:{err}")
        order_dict: dict[str, Any] = decision["order"] if isinstance(decision.get("order"), dict) else {}
        entry = _num(order_dict.get("limit_price")) if action == "LIMIT" else ref
        sl = _num(order_dict.get("stop_loss"))
        if entry is not None and entry > 0 and sl is not None and sl > 0:
            stop_dist_pct = abs(entry - sl) / entry * 100.0
            if stop_dist_pct > hg.max_stop_distance_pct:
                blocks.append(f"stop_distance_too_wide:{stop_dist_pct:.2f}%>{hg.max_stop_distance_pct}%")
        if action == "LIMIT" and entry is not None and entry > 0:
            lim_dist_pct = abs(entry - ref) / ref * 100.0
            if lim_dist_pct > hg.max_limit_distance_pct:
                blocks.append(f"limit_distance_too_far:{lim_dist_pct:.2f}%>{hg.max_limit_distance_pct}%")
        if action == "LIMIT":
            vh = _num(order_dict.get("valid_for_hours"))
            if vh is not None and vh > max_valid_h + 1e-9:
                vh_str = str(int(vh)) if float(vh).is_integer() else f"{vh:g}"
                blocks.append(f"limit_valid_too_long:{vh_str}h>{max_valid_h:g}h")
            if vh is not None and now_ms is not None and decision_as_of_ms is not None:
                expires_at_ms = int(decision_as_of_ms) + int(round(float(vh) * 3_600_000))
                if int(now_ms) >= expires_at_ms:
                    over_sec = int((int(now_ms) - expires_at_ms) / 1000)
                    blocks.append(f"limit_expired:{over_sec}s")

    if action == "MARKET" and now_ms is not None and decision_as_of_ms is not None:
        age_sec = (int(now_ms) - int(decision_as_of_ms)) / 1000.0
        if age_sec > hg.max_market_age_seconds:
            blocks.append(f"market_stale:{int(age_sec)}s>{hg.max_market_age_seconds}s")

    f = facts if isinstance(facts, dict) else None
    if f is None or not f.get("applicable"):
        blocks.append("missing_facts")
    else:
        rr = _num(f.get("rr_gross"))
        if rr is None or rr < hg.min_rr_gross:
            blocks.append(f"rr_gross_below_min:{rr}<{hg.min_rr_gross}")
        fee_r = _num(f.get("fee_r_estimate"))
        if fee_r is None or fee_r > hg.max_fee_r:
            blocks.append(f"fee_r_above_max:{fee_r}>{hg.max_fee_r}")
        rr_net = _num(f.get("rr_net"))
        if rr_net is None and rr is not None and fee_r is not None and (1.0 + fee_r) > 0:
            rr_net = (rr - fee_r) / (1.0 + fee_r)
        if rr_net is not None and rr_net < hg.min_rr_net:
            blocks.append(f"rr_net_below_min:{rr_net:.3f}<{hg.min_rr_net}")

    s = sizing if isinstance(sizing, dict) else None
    if s is None or not s.get("feasible") or (_num(s.get("qty")) or 0.0) <= 0:
        reason = (s or {}).get("reason") or (s or {}).get("binding_constraint") or "infeasible"
        blocks.append(f"sizing:{reason}")

    return {"allowed": not blocks, "blocks": blocks}
