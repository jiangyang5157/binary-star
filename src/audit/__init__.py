"""Unified Audit Repository (`src.audit`).

Single source of truth for reading, deduplicating, and normalizing Actual (Live/Paper)
and Counterfactual (`llm_outcome_audit`) audit records across Dashboard and Evolution.
"""
from __future__ import annotations

from src.audit.store import (
    active_llm_audit_params_hash,
    dedup_actual_audits,
    dedup_llm_audits,
    is_filled_audit,
    load_actual_audits,
    load_llm_audits,
    split_filled_and_unfilled,
)

__all__ = [
    "active_llm_audit_params_hash",
    "dedup_actual_audits",
    "dedup_llm_audits",
    "is_filled_audit",
    "load_actual_audits",
    "load_llm_audits",
    "split_filled_and_unfilled",
]
