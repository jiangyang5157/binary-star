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
    return None if v is None else round(float(v), digits)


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


def validate_proposal(decision: Any, reference_price: float) -> dict:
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
            if vh is None or not float(vh).is_integer():
                errors.append("order.valid_for_hours must be an integer")
            elif not (1 <= int(vh) <= MAX_VALID_FOR_HOURS):
                errors.append(f"order.valid_for_hours must be 1..{MAX_VALID_FOR_HOURS}")
    elif action == "MARKET":
        if not isinstance(order, dict):
            errors.append("MARKET requires an order object")
        else:
            missing_o = sorted(MARKET_ORDER_FIELDS - set(order))
            extra_o = sorted(set(order) - MARKET_ORDER_FIELDS)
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
    if a is None or b in (None, 0):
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
    prior = levels.get("prior_day") or {}
    for key in ("vah", "val", "poc"):
        add("prior_day_" + key, prior.get(key), "levels.prior_day." + key, "micro 15m prior UTC day",
            {"date": prior.get("date")})
    for tf in ("micro", "macro"):
        vp = ((obs.get("timeframes") or {}).get(tf) or {}).get("vp") or {}
        for key in ("poc", "vah", "val"):
            add(tf + "_vp_" + key, vp.get(key), f"timeframes.{tf}.vp.{key}",
                "micro 15m" if tf == "micro" else "macro 1h")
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
        if not t.get("available") or not t.get("quantiles"):
            continue
        tid = t["target_id"]
        q = t["quantiles"]
        e = {"horizon_hours": t.get("horizon_hours"), "unit": t.get("unit"),
             "q10": q[0], "q50": q[4], "q90": q[-1]}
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


def compute_facts(inp: dict, decision: dict) -> dict:
    """Neutral facts of a structurally valid LIMIT or MARKET proposal."""
    action = decision.get("action")
    if action not in ("LIMIT", "MARKET") or not isinstance(decision.get("order"), dict):
        return {"applicable": False}
    order = decision["order"]
    ref = float(inp["reference_price"])
    entry = float(order["limit_price"]) if action == "LIMIT" else ref
    sl, tp = float(order["stop_loss"]), float(order["take_profit"])
    risk = abs(entry - sl)
    reward = abs(tp - entry)
    obs = inp.get("observation") or {}
    atr_m = _atr(obs, "micro")
    atr_h = _atr(obs, "macro")
    fee = _num((inp.get("account_context") or {}).get("taker_fee_rate")) or 0.0
    right = lambda x: _round(x, 3)
    facts = {
        "schema": "llm_strategy_facts/v1",
        "applicable": True,
        "rr_gross": right(reward / risk) if risk else None,
        "risk_pct": _round(risk / ref * 100.0, 4),
        "reward_pct": _round(reward / ref * 100.0, 4),
        "entry_distance_from_reference_pct": _round((entry - ref) / ref * 100.0, 4),
        "fee_r_estimate": _round((2.0 * fee * entry) / risk, 4) if risk else None,
        "taker_fee_rate": fee,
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
    vh = int(order["valid_for_hours"]) if action == "LIMIT" else 0
    facts["forecast_context"] = _forecast_facts(
        inp, facts["risk_pct"], facts["reward_pct"], vh)
    q = (obs.get("quality") or {})
    facts["data_quality"] = {"warnings": q.get("warnings") or [], "missing": q.get("missing") or []}
    return facts


def size_proposal(symbol: str, inp: dict, decision: dict) -> Optional[dict]:
    """Deterministic qty from input account_context; separate from validation."""
    action = decision.get("action")
    if action not in ("LIMIT", "MARKET") or not isinstance(decision.get("order"), dict):
        return None
    from src.execution.executor import load_executor_config, target_qty

    order = decision["order"]
    acct = inp.get("account_context") or {}
    entry = float(order["limit_price"]) if action == "LIMIT" else float(inp["reference_price"])
    sl = float(order["stop_loss"])
    numbers = account_cap_risk(acct)
    fee = _num(acct.get("taker_fee_rate")) or 0.0
    if numbers is None or entry <= 0 or sl == entry:
        return {"feasible": False, "reason": "missing account_context or invalid prices",
                "binding_constraint": "none"}
    risk_budget, cap = numbers["risk_budget_usdt"], numbers["cap_usdt"]
    ex = load_executor_config(symbol)
    effective = abs(entry - sl) + 2.0 * fee * entry
    if effective <= 0:
        return {"feasible": False, "reason": "effective_delta_nonpositive",
                "binding_constraint": "none"}
    qty_by_risk = risk_budget / effective
    qty_by_cap = cap / entry
    qty = target_qty(entry, sl, cap, risk_budget, ex, fee=fee)
    feasible = qty > 0
    if qty <= 0:
        binding = "min_qty"
    elif qty_by_risk <= qty_by_cap:
        binding = "risk"
    else:
        binding = "notional"
    return {
        "qty_by_risk": round(qty_by_risk, 8), "qty_by_cap": round(qty_by_cap, 8),
        "qty": qty, "notional_usdt": round(qty * entry, 4),
        "effective_delta": round(effective, 6),
        "estimated_max_loss_usdt": round(qty * effective, 4),
        "binding_constraint": binding, "feasible": feasible,
        "risk_pct": round(numbers["risk_pct"], 8),
        "risk_budget_usdt": round(risk_budget, 8), "cap_usdt": round(cap, 8),
        "precision_qty": ex.precision_qty, "min_order_qty": ex.min_order_qty,
    }


@dataclass(frozen=True)
class HardGuardConfig:
    max_fee_r: float = 0.25
    min_rr_gross: float = 1.0

    def to_dict(self) -> dict[str, float]:
        return asdict(self)


DEFAULT_HARD_GUARD = HardGuardConfig()


def load_hard_guard_config(path: str = "config/llm_strategy.yaml") -> HardGuardConfig:
    """Load HardGuardConfig from `config/llm_strategy.yaml` (`hard_guard:` section)."""
    from .contract import load_llm_strategy_config

    raw_doc = load_llm_strategy_config(path)
    sec = raw_doc.get("hard_guard")
    if sec is None:
        return DEFAULT_HARD_GUARD
    if not isinstance(sec, dict):
        raise ValueError("llm_strategy.yaml: hard_guard must be a mapping")
    raw_fee = sec.get("max_fee_r", DEFAULT_HARD_GUARD.max_fee_r)
    raw_rr = sec.get("min_rr_gross", DEFAULT_HARD_GUARD.min_rr_gross)
    if isinstance(raw_fee, bool) or isinstance(raw_rr, bool):
        raise ValueError("hard_guard thresholds must be numeric")
    max_fee_r = float(raw_fee)
    min_rr_gross = float(raw_rr)
    if not math.isfinite(max_fee_r) or max_fee_r < 0.0 or max_fee_r > 2.0:
        raise ValueError(f"hard_guard.max_fee_r must be in [0, 2.0], got {max_fee_r}")
    if not math.isfinite(min_rr_gross) or min_rr_gross <= 0.0:
        raise ValueError(f"hard_guard.min_rr_gross must be > 0, got {min_rr_gross}")
    return HardGuardConfig(max_fee_r=max_fee_r, min_rr_gross=min_rr_gross)


def _resolve_hard_guard(max_fee_r: Optional[float], min_rr_gross: Optional[float]) -> tuple[float, float]:
    if max_fee_r is not None and min_rr_gross is not None:
        return float(max_fee_r), float(min_rr_gross)
    try:
        hg = load_hard_guard_config()
    except Exception:  # noqa: BLE001 - fallback for synthetic unit test roots
        hg = DEFAULT_HARD_GUARD
    return (
        float(hg.max_fee_r if max_fee_r is None else max_fee_r),
        float(hg.min_rr_gross if min_rr_gross is None else min_rr_gross),
    )


def check_live_hard_guard(
    inp: dict,
    decision: Any,
    facts: Optional[dict] = None,
    sizing: Optional[dict] = None,
    *,
    max_fee_r: Optional[float] = None,
    min_rr_gross: Optional[float] = None,
) -> dict:
    """Hard safety gate for unattended automated Live execution (not used by manual Tools).

    HOLD is always allowed. LIMIT must pass structural validity (including non-crossing
    limit_price vs reference_price), minimum gross RR, maximum fee-to-risk drag, and
    feasible sizing.
    """
    eff_max_fee_r, eff_min_rr = _resolve_hard_guard(max_fee_r, min_rr_gross)
    blocks: list[str] = []
    if not isinstance(decision, dict):
        return {"allowed": False, "blocks": ["decision_not_object"]}
    action = decision.get("action")
    if action == "HOLD":
        return {"allowed": True, "blocks": []}
    if action not in ("LIMIT", "MARKET"):
        return {"allowed": False, "blocks": [f"unsupported_action:{action}"]}

    ref = _num((inp or {}).get("reference_price"))
    if ref is None or ref <= 0:
        blocks.append("missing_reference_price")
    else:
        val = validate_proposal(decision, ref)
        if not val.get("valid"):
            for err in val.get("errors") or []:
                blocks.append(f"structural:{err}")

    f = facts if isinstance(facts, dict) else None
    if f is None or not f.get("applicable"):
        blocks.append("missing_facts")
    else:
        rr = _num(f.get("rr_gross"))
        if rr is None or rr < eff_min_rr:
            blocks.append(f"rr_gross_below_min:{rr}<{eff_min_rr}")
        fee_r = _num(f.get("fee_r_estimate"))
        if fee_r is None or fee_r > eff_max_fee_r:
            blocks.append(f"fee_r_above_max:{fee_r}>{eff_max_fee_r}")

    s = sizing if isinstance(sizing, dict) else None
    if s is None or not s.get("feasible") or (_num(s.get("qty")) or 0.0) <= 0:
        reason = (s or {}).get("reason") or (s or {}).get("binding_constraint") or "infeasible"
        blocks.append(f"sizing:{reason}")

    return {"allowed": not blocks, "blocks": blocks}
