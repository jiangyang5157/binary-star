"""Content-addressed keys for the current 0-LLM pipeline only.

Retired legacy feature/read/decision/audit keys were removed 2026-12-19.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any, Optional

# Explicit stage versions (bump only on behavior changes).
OBSERVATION_VERSION = "1"
STRATEGY_DECISION_VERSION = "1"
PORTFOLIO_DECISION_VERSION = "1"
PORTFOLIO_OUTCOME_AUDIT_VERSION = "1"
EXECUTION_OUTCOME_AUDIT_VERSION = "1"
LLM_OUTCOME_AUDIT_VERSION = "1"
SCHEMA_VERSION = 1


def H(*parts: Any) -> str:
    """canonical hash (12 hex): stable JSON → sha256."""
    payload = json.dumps(parts, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:12]


def canon_hash(obj: Any) -> str:
    payload = json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:12]


def ts_name(ts_ms: int) -> str:
    return datetime.fromtimestamp(int(ts_ms) / 1000, tz=timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def iso_of(ts_ms: int) -> str:
    return datetime.fromtimestamp(int(ts_ms) / 1000, tz=timezone.utc).isoformat()


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def observation_version(cfg: Optional[dict] = None) -> str:
    from src.pipeline.observation.config import observation_version as _v
    return _v(cfg)


def observation_key(symbol: str, ts: int, klines_hash: str, derived_hash: str,
                    extra_derived_hash: str = "", observation_version_str: Optional[str] = None) -> str:
    return H("observation", str(symbol).upper(), int(ts), klines_hash, derived_hash,
             extra_derived_hash or "", observation_version_str or observation_version())


def strategy_decision_key(observation_key_str: str, strategy_id: str, strategy_hash: str,
                          read_mode: str = "none", observation_read_key: str = "",
                          risk_hash: str = "", cost_model_hash: str = "",
                          decision_version: str = STRATEGY_DECISION_VERSION) -> str:
    return H("strategy_decision", observation_key_str, strategy_id, strategy_hash,
             read_mode, observation_read_key or "", decision_version, risk_hash, cost_model_hash)


def portfolio_decision_key(observation_key_str: str, binding_hash: str,
                           observation_read_key: str = "",
                           decision_version: str = PORTFOLIO_DECISION_VERSION) -> str:
    return H("portfolio_decision", observation_key_str, binding_hash, observation_read_key or "",
             decision_version)


def portfolio_outcome_audit_key(source_key: str, symbol: str, audit_params_hash_str: str,
                                basis: str = "selected_decision",
                                audit_version: str = PORTFOLIO_OUTCOME_AUDIT_VERSION) -> str:
    return H("portfolio_outcome_audit", source_key, str(symbol).upper(), audit_params_hash_str,
             basis, audit_version)


def execution_outcome_audit_key(execution_ref: str, symbol: str, audit_params_hash_str: str,
                                audit_version: str = EXECUTION_OUTCOME_AUDIT_VERSION) -> str:
    return H("execution_outcome_audit", execution_ref, str(symbol).upper(), audit_params_hash_str,
             "executed_order", audit_version)


def llm_outcome_audit_key(run_id: str, symbol: str, audit_params_hash_str: str,
                          audit_version: str = LLM_OUTCOME_AUDIT_VERSION) -> str:
    return H("llm_outcome_audit", run_id, str(symbol).upper(), audit_params_hash_str,
             "llm_counterfactual", audit_version)


def audit_params_hash(symbol: Optional[str] = None, strategy: Optional[str] = None) -> str:
    from src.execution.audit_params import audit_params
    return H("audit_params", audit_params(symbol, strategy=strategy))
