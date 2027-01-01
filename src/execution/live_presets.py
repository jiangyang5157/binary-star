"""Persistent Named Live Session Presets (`<DATA_ROOT>/live_presets.json`).

Supports multiple named presets (e.g. ``default``, ``conservative_600``, ``aggressive_1000``)
with an ``active_preset`` pointer, while keeping top-level ``symbols`` synchronized
with the active preset for full backwards compatibility with `live_presets/v1`.
"""
from __future__ import annotations

import re
import threading
from pathlib import Path
from typing import Any, Iterable, Optional

from src.execution.live_loop import validate_cap_usdt, validate_risk_pct
from src.pipeline.data import load_system_config
from src.pipeline.symbol_config import all_symbols
from src.store.io import read_json, write_json
from src.store.keys import now_iso
from src.store.paths import data_root_for

PRESETS_SCHEMA = "live_presets/v2"
DEFAULT_PRESET_NAME = "default"
_PRESETS_LOCK = threading.Lock()
DEFAULT_CAP_USDT = 1000.0
DEFAULT_RISK_PCT = 1.0
DEFAULT_STRATEGY_MODE = "llm"
_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 _.-]{0,39}$")


def presets_path(cfg: Optional[dict] = None) -> Path:
    return data_root_for(cfg or load_system_config()) / "live_presets.json"


def normalize_preset_name(name: Optional[str]) -> str:
    s = str(name or DEFAULT_PRESET_NAME).strip()
    if not s:
        return DEFAULT_PRESET_NAME
    if not _NAME_RE.match(s):
        raise ValueError("preset name must be 1–40 chars (letters, digits, spaces, _, -, .)")
    return s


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
    risk_raw = item.get("risk_pct")
    if risk_raw is None or str(risk_raw).strip() == "":
        risk = float(default_risk)
    else:
        risk = float(validate_risk_pct(float(risk_raw)) or default_risk)
    strat = str(item.get("strategy_mode") or default_strategy).strip().lower()
    if strat != "llm":
        raise ValueError(f"unsupported strategy_mode: {strat!r} (only 'llm' is active)")
    enabled_raw = item.get("enabled", True)
    enabled = True if enabled_raw is None else bool(enabled_raw)
    return {
        "cap_usdt": cap,
        "risk_pct": risk,
        "strategy_mode": strat,
        "enabled": enabled,
    }


def _merge_symbols(
    stored_syms: Optional[dict],
    syms: list[str],
    *,
    default_cap: Optional[float],
    default_risk: float,
    default_strat: str,
    strict: bool = False,
) -> dict[str, dict[str, Any]]:
    raw_map = {str(k).upper(): v for k, v in (stored_syms or {}).items()} if isinstance(stored_syms, dict) else {}
    out: dict[str, dict[str, Any]] = {}
    for s in syms:
        if strict:
            out[s] = _normalize_entry(
                raw_map.get(s),
                default_cap=default_cap,
                default_risk=default_risk,
                default_strategy=default_strat,
            )
        else:
            try:
                out[s] = _normalize_entry(
                    raw_map.get(s),
                    default_cap=default_cap,
                    default_risk=default_risk,
                    default_strategy=default_strat,
                )
            except Exception:  # noqa: BLE001
                out[s] = {
                    "cap_usdt": default_cap,
                    "risk_pct": default_risk,
                    "strategy_mode": default_strat,
                    "enabled": True,
                }
    return out


def _ordered_names(presets_map: dict[str, Any]) -> list[str]:
    names = sorted(k for k in presets_map.keys() if k != DEFAULT_PRESET_NAME)
    return ([DEFAULT_PRESET_NAME] if DEFAULT_PRESET_NAME in presets_map else []) + names


def load_live_presets(
    cfg: Optional[dict] = None,
    *,
    symbols: Optional[Iterable[str]] = None,
) -> dict[str, Any]:
    """Load persisted live session presets (migrating v1 files cleanly to v2 structure)."""
    cfg = cfg or load_system_config()
    syms = sorted({str(s).upper() for s in (symbols if symbols is not None else all_symbols())})
    raw = read_json(presets_path(cfg), default=None)
    doc = raw if isinstance(raw, dict) else {}

    default_cap = doc.get("default_cap_usdt", DEFAULT_CAP_USDT)
    default_cap = None if default_cap is None else float(default_cap)
    default_risk = float(doc.get("default_risk_pct", DEFAULT_RISK_PCT))
    default_strat = str(doc.get("default_strategy_mode") or DEFAULT_STRATEGY_MODE).strip().lower()
    if default_strat != "llm":
        default_strat = DEFAULT_STRATEGY_MODE

    raw_presets = doc.get("presets")
    raw_presets_dict: dict[str, Any] = raw_presets if isinstance(raw_presets, dict) else {}
    presets_map: dict[str, dict[str, Any]] = {}
    for raw_name, raw_body in raw_presets_dict.items():
        if not isinstance(raw_body, dict):
            continue
        try:
            pname = normalize_preset_name(raw_name)
        except ValueError:
            continue
        presets_map[pname] = {
            "updated_at": raw_body.get("updated_at"),
            "symbols": _merge_symbols(
                raw_body.get("symbols"), syms,
                default_cap=default_cap, default_risk=default_risk, default_strat=default_strat,
            ),
        }

    # Ensure `default` always exists (migrating v1 top-level `symbols` if present).
    if DEFAULT_PRESET_NAME not in presets_map:
        presets_map[DEFAULT_PRESET_NAME] = {
            "updated_at": doc.get("updated_at"),
            "symbols": _merge_symbols(
                doc.get("symbols"), syms,
                default_cap=default_cap, default_risk=default_risk, default_strat=default_strat,
            ),
        }

    active = str(doc.get("active_preset") or DEFAULT_PRESET_NAME).strip()
    if active not in presets_map:
        active = DEFAULT_PRESET_NAME

    return {
        "schema": PRESETS_SCHEMA,
        "active_preset": active,
        "preset_names": _ordered_names(presets_map),
        "updated_at": presets_map[active].get("updated_at") or doc.get("updated_at"),
        "default_cap_usdt": default_cap,
        "default_risk_pct": default_risk,
        "default_strategy_mode": default_strat,
        "symbols": presets_map[active]["symbols"],
        "presets": presets_map,
    }


def save_live_presets(
    payload: dict[str, Any],
    cfg: Optional[dict] = None,
    *,
    symbols: Optional[Iterable[str]] = None,
    name: Optional[str] = None,
) -> dict[str, Any]:
    """Validate and atomically save a named (or active) live session preset."""
    if not isinstance(payload, dict):
        raise ValueError("presets payload must be a JSON object")
    with _PRESETS_LOCK:
        return _save_live_presets_unlocked(payload, cfg, symbols=symbols, name=name)


def _save_live_presets_unlocked(
    payload: dict[str, Any],
    cfg: Optional[dict] = None,
    *,
    symbols: Optional[Iterable[str]] = None,
    name: Optional[str] = None,
) -> dict[str, Any]:
    cfg = cfg or load_system_config()
    syms = sorted({str(s).upper() for s in (symbols if symbols is not None else all_symbols())})
    current = load_live_presets(cfg, symbols=syms)

    target_name = normalize_preset_name(
        name if name is not None else payload.get("name", current["active_preset"])
    )
    def_cap_raw = payload.get("default_cap_usdt", current["default_cap_usdt"])
    default_cap = None if (def_cap_raw is None or str(def_cap_raw).strip() == "") else validate_cap_usdt(float(def_cap_raw))
    def_risk_raw = payload.get("default_risk_pct", current["default_risk_pct"])
    if def_risk_raw is None or str(def_risk_raw).strip() == "":
        default_risk = DEFAULT_RISK_PCT
    else:
        default_risk = float(validate_risk_pct(float(def_risk_raw)) or DEFAULT_RISK_PCT)
    default_strat = str(payload.get("default_strategy_mode", current["default_strategy_mode"]) or DEFAULT_STRATEGY_MODE).strip().lower()
    if default_strat != "llm":
        raise ValueError(f"unsupported default_strategy_mode: {default_strat!r} (only 'llm' is active)")

    incoming = payload.get("symbols")
    if incoming is not None and not isinstance(incoming, dict):
        raise ValueError("presets.symbols must be a mapping")
    base_syms = (current["presets"].get(target_name) or {}).get("symbols") or current["symbols"]
    merged_in: dict[str, Any] = {k: dict(v) for k, v in base_syms.items() if isinstance(v, dict)}
    for raw_k, raw_v in (incoming or {}).items():
        uk = str(raw_k).upper()
        if isinstance(raw_v, dict):
            merged_in[uk] = {**(merged_in.get(uk) or {}), **raw_v}
        else:
            merged_in[uk] = raw_v
    out_syms = _merge_symbols(
        merged_in, syms,
        default_cap=default_cap, default_risk=default_risk, default_strat=default_strat,
        strict=True,
    )

    ts_now = now_iso()
    presets_map = dict(current["presets"])
    presets_map[target_name] = {"updated_at": ts_now, "symbols": out_syms}
    saved = {
        "schema": PRESETS_SCHEMA,
        "active_preset": target_name,
        "preset_names": _ordered_names(presets_map),
        "updated_at": ts_now,
        "default_cap_usdt": default_cap,
        "default_risk_pct": default_risk,
        "default_strategy_mode": default_strat,
        "symbols": out_syms,
        "presets": presets_map,
    }
    write_json(presets_path(cfg), saved)
    return saved


def select_live_preset(
    name: str,
    cfg: Optional[dict] = None,
    *,
    symbols: Optional[Iterable[str]] = None,
) -> dict[str, Any]:
    """Switch active preset to an existing named preset and persist."""
    with _PRESETS_LOCK:
        cfg = cfg or load_system_config()
        syms = sorted({str(s).upper() for s in (symbols if symbols is not None else all_symbols())})
        current = load_live_presets(cfg, symbols=syms)
        target = normalize_preset_name(name)
        if target not in current["presets"]:
            raise ValueError(f"preset not found: {target!r}")
        current["active_preset"] = target
        current["symbols"] = current["presets"][target]["symbols"]
        current["updated_at"] = current["presets"][target].get("updated_at") or current["updated_at"]
        write_json(presets_path(cfg), current)
        return current


def delete_live_preset(
    name: str,
    cfg: Optional[dict] = None,
    *,
    symbols: Optional[Iterable[str]] = None,
) -> dict[str, Any]:
    """Delete a custom named preset (cannot delete `default`)."""
    with _PRESETS_LOCK:
        cfg = cfg or load_system_config()
        syms = sorted({str(s).upper() for s in (symbols if symbols is not None else all_symbols())})
        current = load_live_presets(cfg, symbols=syms)
        target = normalize_preset_name(name)
        if target == DEFAULT_PRESET_NAME:
            raise ValueError("cannot delete the built-in 'default' preset")
        if target not in current["presets"]:
            raise ValueError(f"preset not found: {target!r}")
        del current["presets"][target]
        if current["active_preset"] == target:
            current["active_preset"] = DEFAULT_PRESET_NAME
        active = current["active_preset"]
        current["preset_names"] = _ordered_names(current["presets"])
        current["symbols"] = current["presets"][active]["symbols"]
        current["updated_at"] = now_iso()
        write_json(presets_path(cfg), current)
        return current
