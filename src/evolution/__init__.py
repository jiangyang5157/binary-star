"""BinaryStar Evolution Layer (v2 — audit-driven, 0-LLM A/B verified, human-gated).

Clean separation of concerns:
  - `telemetry`: config generation fingerprints, attribution tags, Light Gate JSONL telemetry
  - `path_metrics`: deterministic MFE/MAE excursion & post-HOLD/gate-skip forward volatility
  - `analyzer`: read-only multi-source join + 7-dim attribution + execution leak + sample guard
  - `proposals`: 0-LLM deterministic L1/L3 YAML patch generator + historical replay A/B proof
  - `applier`: allowlisted YAML patch applier, config validation gate, snapshots & rollback
  - `report`: crisp Markdown report & optional read-only LLM narrative review
"""
from __future__ import annotations

from src.evolution.analyzer import run_evolution_analysis
from src.evolution.applier import (
    ALLOWED_TARGET_FILES,
    apply_proposal,
    list_generations,
    rollback_generation,
)
from src.evolution.path_metrics import compute_forward_excursion, compute_path_metrics
from src.evolution.proposals import generate_proposals
from src.evolution.report import render_markdown_report
from src.evolution.telemetry import (
    append_gate_event,
    config_fingerprint,
    extract_attribution_tags,
    read_gate_events,
)

__all__ = [
    "ALLOWED_TARGET_FILES",
    "append_gate_event",
    "apply_proposal",
    "compute_forward_excursion",
    "compute_path_metrics",
    "config_fingerprint",
    "extract_attribution_tags",
    "generate_proposals",
    "list_generations",
    "read_gate_events",
    "render_markdown_report",
    "rollback_generation",
    "run_evolution_analysis",
]
