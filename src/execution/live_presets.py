"""Persistent Live Session Presets (`<DATA_ROOT>/live_presets.json`).

Stores per-symbol default `cap_usdt`, `risk_pct`, and `strategy_mode` so users
can save their live configuration once and launch/stop multiple symbols cleanly
without re-entering values after every Dashboard restart.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Iterable, Optional

from src.execution.live_loop import validate_cap_usdt, validate_risk_pct
from src.pipeline.data import load_system_config
from src.pipeline.symbol_config import all_symbols
from src.store.io import read_json, write_json
from src.store.keys import now_iso
from src.store.paths import data_root_for

PRESETS_SCHEMA = "live_presets/v1"
DEFAULT_CAP_USDT = 1000.0
DEFAULT_RISK_PCT = 1.0
DEFAULT_STRATEGY_MODE = "llm"


def presets_path(cfg: Optional[dict] = None) -> Path:
    return data_root_for(cfg or load_system_config()) / "live_presets.json"


def _normalize_entry(
    raw: Optional[dict],
    *,
    default_cap: Optional[float],
    default_risk: float,
    default_strategy: str,
) -> dict[str, Any]:
    item = raw if isinstance(raw, dict) else {}
    cap_raw = item.get("cap_usdt", default_cap)
    cap = None if (cap_raw is None or str(cap_raw).strip() == "") else validate_cap_usdt(float(cap_raw))
    risk_raw = item.get("risk_pct", default_risk)
    risk = default_risk if (risk_raw is None or str(risk_raw).strip() == "") else float(validate_risk_pct(float(risk_raw)))
    strat = str(item.get("strategy_mode") or default_strategy).strip().lower()
    if strat not in ("llm", "python"):
        raise ValueError(f"invalid strategy_mode: {strat!r}")
    return {
        "cap_usdt": cap,
        "risk_pct": risk,
        "strategy_mode": strat,
    }


def load_live_presets(
    cfg: Optional[dict] = None,
    *,
    symbols: Optional[Iterable[str]] = None,
) -> dict[str, Any]:
    """Load persisted live session presets merged with current instrument universe."""
    cfg = cfg or load_system_config()
    syms = sorted({str(s).upper() for s in (symbols if symbols is not None else all_symbols())})
    raw = read_json(presets_path(cfg), default=None)
    doc = raw if isinstance(raw, dict) else {}

    default_cap = doc.get("default_cap_usdt", DEFAULT_CAP_USDT)
    default_cap = None if default_cap is None else float(default_cap)
    default_risk = float(doc.get("default_risk_pct", DEFAULT_RISK_PCT))
    default_strat = str(doc.get("default_strategy_mode") or DEFAULT_STRATEGY_MODE).strip().lower()
    if default_strat not in ("llm", "python"):
        default_strat = DEFAULT_STRATEGY_MODE

    stored_syms = doc.get("symbols") if isinstance(doc.get("symbols"), dict) else {}
    merged: dict[str, dict[str, Any]] = {}
    for s in syms:
        try:
            merged[s] = _normalize_entry(
                stored_syms.get(s),
                default_cap=default_cap,
                default_risk=default_risk,
                default_strategy=default_strat,
            )
        except Exception:  # noqa: BLE001 - corrupt per-symbol field falls back to safe defaults
            merged[s] = {
                "cap_usdt": default_cap,
                "risk_pct": default_risk,
                "strategy_mode": default_strat,
            }
    return {
        "schema": PRESETS_SCHEMA,
        "updated_at": doc.get("updated_at"),
        "default_cap_usdt": default_cap,
        "default_risk_pct": default_risk,
        "default_strategy_mode": default_strat,
        "symbols": merged,
    }


def save_live_presets(
    payload: dict[str, Any],
    cfg: Optional[dict] = None,
    *,
    symbols: Optional[Iterable[str]] = None,
) -> dict[str, Any]:
    """Validate and atomically persist live session presets to `<DATA_ROOT>/live_presets.json`."""
    if not isinstance(payload, dict):
        raise ValueError("presets payload must be a JSON object")
    cfg = cfg or load_system_config()
    syms = sorted({str(s).upper() for s in (symbols if symbols is not None else all_symbols())})
    current = load_live_presets(cfg, symbols=syms)

    def_cap_raw = payload.get("default_cap_usdt", current["default_cap_usdt"])
    default_cap = None if (def_cap_raw is None or str(def_cap_raw).strip() == "") else validate_cap_usdt(float(def_cap_raw))
    def_risk_raw = payload.get("default_risk_pct", current["default_risk_pct"])
    default_risk = DEFAULT_RISK_PCT if (def_risk_raw is None or str(def_risk_raw).strip() == "") else float(validate_risk_pct(float(def_risk_raw)))
    default_strat = str(payload.get("default_strategy_mode", current["default_strategy_mode"]) or DEFAULT_STRATEGY_MODE).strip().lower()
    if default_strat not in ("llm", "python"):
        raise ValueError(f"invalid default_strategy_mode: {default_strat!r}")

    incoming = payload.get("symbols")
    if incoming is not None and not isinstance(incoming, dict):
        raise ValueError("presets.symbols must be a mapping")
    incoming_norm = {str(k).upper(): v for k, v in (incoming or {}).items()}

    out_syms: dict[str, dict[str, Any]] = {}
    for s in syms:
        base = incoming_norm.get(s, current["symbols"].get(s))
        out_syms[s] = _normalize_entry(
            base,
            default_cap=default_cap,
            default_risk=default_risk,
            default_strategy=default_strat,
        )

    saved = {
        "schema": PRESETS_SCHEMA,
        "updated_at": now_iso(),
        "default_cap_usdt": default_cap,
        "default_risk_pct": default_risk,
        "default_strategy_mode": default_strat,
        "symbols": out_syms,
    }
    write_json(presets_path(cfg), saved)
    return saved
