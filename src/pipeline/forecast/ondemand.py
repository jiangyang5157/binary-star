"""On-demand latest forecast refresh for the read-only dashboard Tool.

The service builds point-in-time snapshots from the latest closed 1h bar and
writes a Forecast only if the content-addressed pair does not already exist.
With ``fetch=True`` it first calls the existing Step1 incremental history and
rebuilds the latest Observation only for dashboard context. Forecast input never
reads that Observation; it never creates orders or touches strategy settings.
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Optional

from src.pipeline.data import load_system_config
from src.store.history import interval_ms, load_derived, load_klines

from .contract import PAST_DERIVED_FIELDS, load_forecast_input_spec, load_forecast_model_profile
from .input import build_forecast_input
from .runner import run_forecast
from .view import VIEW_TARGETS, MODEL_ID, _summary_for


def view_specs(symbol: str) -> list[str]:
    """The four displayed risk target specs for a symbol (from its capability summary)."""
    summary = _summary_for(symbol.upper())
    out = []
    for target_id in VIEW_TARGETS:
        meta = (summary.get("targets") or {}).get(target_id)
        if isinstance(meta, dict) and meta.get("spec_id"):
            out.append(str(meta["spec_id"]))
    return out


def latest_closed_bar_ts(
    symbol: str, cfg: dict, *, now_ms: Optional[int] = None, interval: str = "1h"
) -> Optional[int]:
    """Last completed interval bar's open timestamp; never a partially formed bar."""
    bars = load_klines(symbol, interval, cfg)
    step = interval_ms(interval)
    now = int(now_ms if now_ms is not None else time.time() * 1000)
    eligible = [int(b["open_time"]) for b in bars if int(b["open_time"]) + step <= now]
    return eligible[-1] if eligible else None


def refresh_latest(
    symbol: str,
    cfg: Optional[dict] = None,
    *,
    spec_ids: Optional[list[str]] = None,
    now_ms: Optional[int] = None,
    backend=None,
    write: bool = True,
    fetch: bool = False,
) -> dict:
    symbol = str(symbol).upper()
    cfg = cfg or load_system_config()
    now = int(now_ms if now_ms is not None else time.time() * 1000)
    specs = [load_forecast_input_spec(s) for s in (spec_ids or view_specs(symbol))]
    if not specs:
        raise ValueError(f"no forecast targets configured for {symbol}")
    if any(s.target_symbol != symbol for s in specs):
        raise ValueError(f"spec target symbol does not match {symbol}")
    history_stats = None
    observation_stats = None
    if fetch:
        from src.store.history import ensure_history

        existing = load_klines(symbol, "1h", cfg)
        # A fresh data root needs a full context window, not just the latest bar.
        start_ms = None if existing else now - 60 * 86_400_000
        try:
            history_stats = ensure_history(symbol, cfg, start_ms=start_ms, end_ms=now, log=False)
        except Exception as exc:  # noqa: BLE001
            return {
                "symbol": symbol, "requested_ts_ms": None, "status": "fetch_failed",
                "targets": [], "error": f"{type(exc).__name__}: {str(exc)[:500]}",
            }
        # The context view uses the latest 15m observation. Rebuild it after history;
        # a failure here must not erase the forecast result.
        obs_ts = latest_closed_bar_ts(symbol, cfg, now_ms=now, interval="15m")
        if obs_ts is not None:
            try:
                from src.stages.observation import ensure_observation

                ensure_observation(symbol, obs_ts, cfg)
                observation_stats = {"ts_ms": obs_ts, "status": "ok"}
            except Exception as exc:  # noqa: BLE001
                observation_stats = {"ts_ms": obs_ts, "status": "error",
                                     "error": f"{type(exc).__name__}: {str(exc)[:300]}"}
    ts = latest_closed_bar_ts(symbol, cfg, now_ms=now)
    if ts is None:
        return {"symbol": symbol, "requested_ts_ms": None, "status": "no_closed_1h_bar", "targets": []}
    bars = load_klines(symbol, "1h", cfg)
    profile = load_forecast_model_profile(MODEL_ID)
    if backend is None:
        from .backends import make_backend

        backend = make_backend(profile)
    targets = []
    for spec in specs:
        needed_derived = {
            PAST_DERIVED_FIELDS[c["field"]]
            for c in spec.past_covariates if c["source"] == "derived"
        }
        derived = {kind: load_derived(symbol, kind, cfg) for kind in needed_derived}
        snap = build_forecast_input(spec, ts, cfg, bars=bars, derived=derived, write=write)
        if snap is None:
            targets.append({"spec_id": spec.id, "status": "skipped", "reason": "snapshot_unavailable"})
            continue
        fc, status = run_forecast(snap, profile, backend=backend, cfg=cfg, write=write)
        targets.append({
            "spec_id": spec.id, "status": status,
            "as_of_ts_ms": ts, "forecast_key": fc.get("key"),
            "input_key": snap.get("key"),
        })
    out = {
        "symbol": symbol,
        "requested_ts_ms": ts,
        "status": "ok",
        "targets": targets,
        "built": sum(t["status"] == "built" for t in targets),
        "reused": sum(t["status"] == "reused" for t in targets),
        "skipped": sum(t["status"] == "skipped" for t in targets),
        "model": {"id": MODEL_ID, "profile_hash": profile_hash(profile)},
    }
    if history_stats is not None:
        out["history"] = history_stats
        out["observation"] = observation_stats
    return out


def profile_hash(profile) -> str:
    from .contract import forecast_model_hash

    return forecast_model_hash(profile)


_FORECAST_PYTHON_ENV = ("BINARYSTAR_TIMESFM_PYTHON", "TIMESFM_PYTHON", "FORECAST_PYTHON")


def forecast_python() -> Optional[str]:
    """Return a Python that can run TimesFM, or None.

    The dashboard's main interpreter normally has no timesfm/mlx; use the
    documented .venv-forecast or an explicitly configured interpreter.
    """
    import os
    import sys

    for key in _FORECAST_PYTHON_ENV:
        value = os.environ.get(key)
        if value:
            p = Path(value).expanduser()
            if p.is_file():
                return str(p)
    root = Path(__file__).resolve().parents[3]
    for rel in (".venv-forecast/bin/python", "venv/bin/python"):
        p = root / rel
        if p.is_file():
            return str(p)
    try:
        import importlib.util

        if importlib.util.find_spec("timesfm") is not None:
            return sys.executable
    except Exception:
        pass
    return None
