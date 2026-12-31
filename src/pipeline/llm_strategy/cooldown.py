"""Outcome-aware cooldown evaluation for the 1h Light Gate -> LLM cycle.

Pure, stateless helpers separated from `LLMLiveCycle` so cooldown semantics
(`same_cutoff`, execution-anchored `order` cooldown, `hold` cooldown, and
`hold_fresh_event_bypass`) are independently testable and statically typed.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Optional

from src.execution.timestamps import normalize_ts_ms
from .light_gate import FRESH_EVENT_TRIGGERS, LightGateConfig


@dataclass(frozen=True)
class CooldownEvaluation:
    """Result of pre-gate outcome-aware cooldown evaluation."""

    blocked: bool
    cooldown_kind: Optional[str] = None     # "same_cutoff" | "order" | "hold" | None
    in_hold_cooldown: bool = False          # True iff hold cooldown active with fresh-event bypass enabled
    cooldown_ms: int = 0


def evaluate_pre_gate_cooldown(
    *,
    cutoff_ms: int,
    last_trigger_cutoff_ms: Optional[int],
    last_trigger_was_order: bool,
    gate_cfg: LightGateConfig,
    macro_ms: int,
    last_execution_ts_ms: Optional[int] = None,
) -> CooldownEvaluation:
    """Evaluate outcome-aware cooldown before building Step2 Observation or running Light Gate.

    - Never re-run on the same or older macro cutoff even with fresh events.
    - After an active ORDER: ``order_cooldown_ms`` anchored to
      ``max(last_trigger_cutoff_ms, last_execution_ts_ms)`` so post-SL whipsaws cool off.
    - After HOLD / blocked order: ``hold_cooldown_ms``; if ``hold_fresh_event_bypass`` is
      enabled, defers blocking until Light Gate determines whether a fresh event fired.
    """
    if last_trigger_cutoff_ms is None:
        return CooldownEvaluation(blocked=False)

    cutoff_norm = normalize_ts_ms(cutoff_ms)
    last_cut_norm = normalize_ts_ms(last_trigger_cutoff_ms)
    elapsed_ms = cutoff_norm - last_cut_norm
    if elapsed_ms <= 0:
        return CooldownEvaluation(blocked=True, cooldown_kind="same_cutoff", cooldown_ms=0)

    order_cd_ms = gate_cfg.order_cooldown_ms(macro_ms)
    hold_cd_ms = gate_cfg.hold_cooldown_ms(macro_ms)
    hold_bypass = bool(getattr(gate_cfg, "hold_fresh_event_bypass", False))

    if last_trigger_was_order:
        anchor_ms = last_cut_norm
        if last_execution_ts_ms is not None:
            exec_norm = normalize_ts_ms(last_execution_ts_ms)
            if exec_norm > anchor_ms:
                anchor_ms = exec_norm
        order_elapsed_ms = cutoff_norm - anchor_ms
        if order_cd_ms > 0 and order_elapsed_ms < order_cd_ms:
            return CooldownEvaluation(blocked=True, cooldown_kind="order", cooldown_ms=order_cd_ms)
        return CooldownEvaluation(blocked=False)

    if hold_cd_ms > 0 and elapsed_ms < hold_cd_ms:
        if not hold_bypass:
            return CooldownEvaluation(blocked=True, cooldown_kind="hold", cooldown_ms=hold_cd_ms)
        return CooldownEvaluation(blocked=False, in_hold_cooldown=True, cooldown_ms=hold_cd_ms)

    return CooldownEvaluation(blocked=False)


def hold_cooldown_allows_trigger(
    gate_reasons: Iterable[str],
    *,
    in_hold_cooldown: bool,
) -> bool:
    """Return True if the triggered Light Gate reasons may proceed despite an active HOLD cooldown."""
    if not in_hold_cooldown:
        return True
    return bool(set(gate_reasons) & FRESH_EVENT_TRIGGERS)
