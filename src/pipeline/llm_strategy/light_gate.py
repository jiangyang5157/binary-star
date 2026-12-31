"""Deterministic, strategy-agnostic Light Gate for LLM triggering.

Reads only canonical Step2 Observation fields. Purpose: filter out low-signal
quiet 1h bars before spending an LLM call, without encoding a trade direction.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
import math
from typing import Any, Iterable, Optional

from src.store import keys

LIGHT_GATE_VERSION = "light_gate/v1"
FRESH_EVENT_TRIGGERS = frozenset({"fresh_macro_breakout", "fresh_macro_volume_surge"})
MACRO_BREAKOUT_EVENTS = frozenset({"breakout", "bos", "choch", "donchian_break"})


@dataclass(frozen=True)
class LightGateConfig:
    min_micro_atr_pct: float = 30.0
    near_prior_day_va_atr: float = 0.4
    vol_expansion_atr_pct: float = 75.0
    positioning_min_atr_pct: float = 50.0
    # Outcome-aware cooldown in macro bars (scales automatically with active timeframe profile:
    # e.g. 15m/1h -> 4h order / 2h hold; 1h/4h -> 16h order / 8h hold; 5m/15m -> 1h / 30m).
    cooldown_macro_bars: float = 2.0
    hold_cooldown_macro_bars: float = 2.0
    hold_fresh_event_bypass: bool = True
    enable_near_prior_day_va: bool = True
    enable_fresh_macro_breakout: bool = True
    enable_fresh_macro_volume_surge: bool = True
    enable_vol_expansion: bool = True
    # Disabled by default: 0% win rate (-6.23R, 0W/5L) on BTC 80-pt benchmark
    # because extreme funding/crowding baits counter-trend fading.
    enable_positioning_extreme: bool = False
    # Optional legacy wall-clock overrides (None = derive from *_macro_bars * macro_ms).
    cooldown_hours: Optional[float] = None
    hold_cooldown_hours: Optional[float] = None

    def order_cooldown_ms(self, macro_ms: int = 3_600_000) -> int:
        if self.cooldown_hours is not None:
            return int(round(max(0.0, float(self.cooldown_hours)) * 3_600_000))
        return int(round(max(0.0, float(self.cooldown_macro_bars)) * max(1, int(macro_ms))))

    def hold_cooldown_ms(self, macro_ms: int = 3_600_000) -> int:
        if self.hold_cooldown_hours is not None:
            return int(round(max(0.0, float(self.hold_cooldown_hours)) * 3_600_000))
        return int(round(max(0.0, float(self.hold_cooldown_macro_bars)) * max(1, int(macro_ms))))

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        if d.get("cooldown_hours") is None:
            d.pop("cooldown_hours", None)
        if d.get("hold_cooldown_hours") is None:
            d.pop("hold_cooldown_hours", None)
        return d

    def config_hash(self) -> str:
        return keys.canon_hash({"version": LIGHT_GATE_VERSION, **self.to_dict()})


DEFAULT_LIGHT_GATE = LightGateConfig()
_LIGHT_GATE_KEYS = set(LightGateConfig.__dataclass_fields__.keys())


def _parse_bool(val: Any, default: bool, name: str) -> bool:
    if val is None:
        return default
    if isinstance(val, bool):
        return val
    raise ValueError(f"light_gate.{name} must be boolean, got {val!r}")


def _parse_nonneg_float(
    val: Any,
    default: float,
    name: str,
    *,
    strictly_positive: bool = False,
    max_val: Optional[float] = None,
) -> float:
    if val is None:
        return default
    if isinstance(val, bool):
        raise ValueError(f"light_gate.{name} must be a number, got {val!r}")
    try:
        x = float(val)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"light_gate.{name} must be numeric, got {val!r}") from exc
    if not math.isfinite(x) or (x <= 0.0 if strictly_positive else x < 0.0):
        cmp = "> 0" if strictly_positive else ">= 0"
        raise ValueError(f"light_gate.{name} must be finite and {cmp}, got {x}")
    if max_val is not None and x > max_val:
        raise ValueError(f"light_gate.{name} must be <= {max_val}, got {x}")
    return x


def _parse_opt_nonneg_float(val: Any, name: str) -> Optional[float]:
    if val is None:
        return None
    return _parse_nonneg_float(val, 0.0, name)


def load_light_gate_config(
    path: Optional[str] = None,
    *,
    profile_id: Optional[str] = None,
) -> LightGateConfig:
    """Load LightGateConfig from `config/llm_strategy.yaml` (`light_gate:` section).

    Falls back cleanly to `DEFAULT_LIGHT_GATE` defaults when optional keys or
    the `light_gate:` mapping are omitted, while rejecting unknown keys and
    out-of-bounds thresholds.
    """
    from .contract import load_llm_strategy_config

    raw_doc = load_llm_strategy_config(path, profile_id=profile_id)
    sec = raw_doc.get("light_gate")
    if sec is None:
        return DEFAULT_LIGHT_GATE
    if not isinstance(sec, dict):
        raise ValueError("llm_strategy.yaml: light_gate must be a mapping")
    unknown = sorted(set(sec) - _LIGHT_GATE_KEYS)
    if unknown:
        raise ValueError(f"llm_strategy.yaml: unknown light_gate keys: {unknown}")
    d = DEFAULT_LIGHT_GATE
    return LightGateConfig(
        min_micro_atr_pct=_parse_nonneg_float(
            sec.get("min_micro_atr_pct"), d.min_micro_atr_pct, "min_micro_atr_pct", max_val=100.0
        ),
        near_prior_day_va_atr=_parse_nonneg_float(
            sec.get("near_prior_day_va_atr"), d.near_prior_day_va_atr, "near_prior_day_va_atr", strictly_positive=True
        ),
        vol_expansion_atr_pct=_parse_nonneg_float(
            sec.get("vol_expansion_atr_pct"), d.vol_expansion_atr_pct, "vol_expansion_atr_pct", max_val=100.0
        ),
        positioning_min_atr_pct=_parse_nonneg_float(
            sec.get("positioning_min_atr_pct"), d.positioning_min_atr_pct, "positioning_min_atr_pct", max_val=100.0
        ),
        cooldown_macro_bars=_parse_nonneg_float(
            sec.get("cooldown_macro_bars"), d.cooldown_macro_bars, "cooldown_macro_bars"
        ),
        hold_cooldown_macro_bars=_parse_nonneg_float(
            sec.get("hold_cooldown_macro_bars"), d.hold_cooldown_macro_bars, "hold_cooldown_macro_bars"
        ),
        hold_fresh_event_bypass=_parse_bool(
            sec.get("hold_fresh_event_bypass"), d.hold_fresh_event_bypass, "hold_fresh_event_bypass"
        ),
        enable_near_prior_day_va=_parse_bool(
            sec.get("enable_near_prior_day_va"), d.enable_near_prior_day_va, "enable_near_prior_day_va"
        ),
        enable_fresh_macro_breakout=_parse_bool(
            sec.get("enable_fresh_macro_breakout"), d.enable_fresh_macro_breakout, "enable_fresh_macro_breakout"
        ),
        enable_fresh_macro_volume_surge=_parse_bool(
            sec.get("enable_fresh_macro_volume_surge"), d.enable_fresh_macro_volume_surge, "enable_fresh_macro_volume_surge"
        ),
        enable_vol_expansion=_parse_bool(
            sec.get("enable_vol_expansion"), d.enable_vol_expansion, "enable_vol_expansion"
        ),
        enable_positioning_extreme=_parse_bool(
            sec.get("enable_positioning_extreme"), d.enable_positioning_extreme, "enable_positioning_extreme"
        ),
        cooldown_hours=_parse_opt_nonneg_float(sec.get("cooldown_hours"), "cooldown_hours"),
        hold_cooldown_hours=_parse_opt_nonneg_float(sec.get("hold_cooldown_hours"), "hold_cooldown_hours"),
    )


@dataclass(frozen=True)
class LightGateResult:
    triggered: bool
    reasons: tuple[str, ...]
    blocked_reason: Optional[str] = None
    metrics: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "triggered": self.triggered,
            "reasons": list(self.reasons),
            "blocked_reason": self.blocked_reason,
            "metrics": dict(self.metrics or {}),
        }


def _num(v: Any) -> Optional[float]:
    if isinstance(v, bool) or v is None:
        return None
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def evaluate_light_gate(
    observation: dict,
    cfg: LightGateConfig = DEFAULT_LIGHT_GATE,
) -> LightGateResult:
    """Evaluate one Step2 Observation at a 1h information cutoff."""
    if not isinstance(observation, dict):
        return LightGateResult(False, (), "invalid_observation", {})
    quality = observation.get("quality") or {}
    if not bool(quality.get("ok")):
        return LightGateResult(False, (), "quality_not_ok", {})

    ctx = observation.get("context") or {}
    tfs = observation.get("timeframes") or {}
    micro = tfs.get("micro") or {}
    macro = tfs.get("macro") or {}
    matr = ((micro.get("volatility") or {}).get("atr") or {})
    price = _num(ctx.get("last_price")) or _num((micro.get("price") or {}).get("close"))
    m_atr = _num(matr.get("value"))
    m_atr_pct = _num(matr.get("percentile"))
    if price is None or price <= 0 or m_atr is None or m_atr <= 0 or m_atr_pct is None:
        return LightGateResult(False, (), "missing_price_or_atr", {})

    metrics: dict[str, Any] = {
        "price": round(price, 6),
        "micro_atr": round(m_atr, 6),
        "micro_atr_pct": round(m_atr_pct, 2),
    }
    if m_atr_pct < float(cfg.min_micro_atr_pct):
        return LightGateResult(False, (), "low_volatility", metrics)

    reasons: list[str] = []
    flags = (observation.get("regime") or {}).get("flags") or {}

    if cfg.enable_near_prior_day_va:
        pd_lv = (observation.get("levels") or {}).get("prior_day") or {}
        best_dist = None
        best_anchor = None
        for k in ("vah", "val", "poc"):
            v = _num(pd_lv.get(k))
            if v is None or v <= 0:
                continue
            d_atr = abs(price - v) / m_atr
            if best_dist is None or d_atr < best_dist:
                best_dist = d_atr
                best_anchor = k
        if best_dist is not None:
            metrics["prior_day_va_dist_atr"] = round(best_dist, 3)
            metrics["prior_day_va_anchor"] = best_anchor
            if best_dist <= float(cfg.near_prior_day_va_atr):
                reasons.append("near_prior_day_va")

    fresh_macro_types: set[str] = set()
    for e in (macro.get("events") or []):
        if not isinstance(e, dict):
            continue
        ba = _num(e.get("bars_ago"))
        if ba is not None and ba == 0.0:
            ev_type = str(e.get("type") or "").strip().lower()
            if ev_type:
                fresh_macro_types.add(ev_type)
    if fresh_macro_types:
        metrics["fresh_macro_events"] = sorted(fresh_macro_types)
    if cfg.enable_fresh_macro_breakout and (fresh_macro_types & MACRO_BREAKOUT_EVENTS):
        reasons.append("fresh_macro_breakout")
    if cfg.enable_fresh_macro_volume_surge and "volume_surge" in fresh_macro_types:
        reasons.append("fresh_macro_volume_surge")

    if cfg.enable_vol_expansion:
        if m_atr_pct >= float(cfg.vol_expansion_atr_pct) and bool(flags.get("macro_expanding")):
            reasons.append("vol_expansion")

    if cfg.enable_positioning_extreme:
        long_extreme = bool(flags.get("crowded_long")) and bool(flags.get("funding_high"))
        short_extreme = bool(flags.get("crowded_short")) and bool(flags.get("funding_low"))
        if m_atr_pct >= float(cfg.positioning_min_atr_pct) and (long_extreme or short_extreme):
            reasons.append("positioning_extreme")

    return LightGateResult(bool(reasons), tuple(reasons), None if reasons else "no_trigger", metrics)


def filter_gated_cutoffs(
    items: Iterable[tuple[int, dict]],
    cfg: LightGateConfig = DEFAULT_LIGHT_GATE,
    *,
    macro_ms: int = 3_600_000,
    outcome_mode: str = "order",
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Apply LightGate + cooldown across chronological (cutoff_ms, observation) pairs.

    ``outcome_mode="order"`` (default) applies full order cooldown; ``outcome_mode="hold"``
    mirrors live post-HOLD cooldown with optional ``hold_fresh_event_bypass``.
    """
    use_hold = str(outcome_mode or "order").strip().lower() == "hold"
    cooldown_ms = cfg.hold_cooldown_ms(macro_ms) if use_hold else cfg.order_cooldown_ms(macro_ms)
    bypass_fresh = bool(use_hold and cfg.hold_fresh_event_bypass)
    last_ts: Optional[int] = None
    selected: list[dict[str, Any]] = []
    reason_counts: dict[str, int] = {}
    blocked_counts: dict[str, int] = {}
    total = 0
    raw_hits = 0
    cooldown_skipped = 0

    for cutoff_ms, obs in sorted(items, key=lambda x: int(x[0])):
        total += 1
        res = evaluate_light_gate(obs, cfg)
        if not res.triggered:
            b = res.blocked_reason or "no_trigger"
            blocked_counts[b] = blocked_counts.get(b, 0) + 1
            continue
        raw_hits += 1
        if last_ts is not None and cooldown_ms > 0 and (int(cutoff_ms) - last_ts) < cooldown_ms:
            if not (bypass_fresh and (set(res.reasons) & FRESH_EVENT_TRIGGERS)):
                cooldown_skipped += 1
                continue
        last_ts = int(cutoff_ms)
        for r in res.reasons:
            reason_counts[r] = reason_counts.get(r, 0) + 1
        selected.append({
            "cutoff_ms": int(cutoff_ms),
            "observation": obs,
            "gate": res.to_dict(),
        })

    summary = {
        "version": LIGHT_GATE_VERSION,
        "config": cfg.to_dict(),
        "config_hash": cfg.config_hash(),
        "total_cutoffs": total,
        "raw_hits": raw_hits,
        "cooldown_skipped": cooldown_skipped,
        "selected": len(selected),
        "trigger_rate": round(len(selected) / total, 4) if total else 0.0,
        "reason_counts": dict(sorted(reason_counts.items())),
        "blocked_counts": dict(sorted(blocked_counts.items())),
    }
    return selected, summary
