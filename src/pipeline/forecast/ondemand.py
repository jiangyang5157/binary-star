"""On-demand latest forecast refresh for the read-only dashboard Tool.

The service builds point-in-time snapshots from the latest closed 1h bar and
writes a Forecast only if the content-addressed pair does not already exist.
With ``fetch=True`` it first calls the existing Step1 incremental history and
rebuilds the latest Observation only for dashboard context. Forecast input never
reads that Observation; it never creates orders or touches strategy settings.
"""
from __future__ import annotations

from contextlib import contextmanager
import fcntl
import os
import threading
import time
from pathlib import Path
from typing import Optional

from src.pipeline.data import load_system_config
from src.store.history import interval_ms, load_derived
from src.store.io import count_jsonl_lines, read_jsonl_tail_before
from src.store.paths import data_root_for, klines_path

from .contract import (
    PAST_DERIVED_FIELDS,
    forecast_key,
    load_forecast_input_spec,
    load_forecast_model_profile,
)
from .input import build_forecast_input
from .runner import run_forecast
from .storage import forecast_path
from .view import MODEL_ID, _summary_for, view_targets_for_cfg

_FORECAST_LOCK_GUARD = threading.Lock()
_FORECAST_THREAD_LOCKS: dict[str, threading.Lock] = {}


@contextmanager
def forecast_lock(cfg: Optional[dict] = None):
    """Cross-process + in-process exclusive lock on ``<DATA_ROOT>/forecast.lock``.

    Serializes TimesFM/MLX subprocess execution across LiveLoop threads and
    Dashboard/CLI processes sharing the same DATA_ROOT.
    """
    root = data_root_for(cfg or load_system_config())
    root.mkdir(parents=True, exist_ok=True)
    lock_path = str((root / "forecast.lock").resolve())
    with _FORECAST_LOCK_GUARD:
        tlock = _FORECAST_THREAD_LOCKS.setdefault(lock_path, threading.Lock())
    with tlock:
        fd = os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            try:
                yield Path(lock_path)
            finally:
                fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)


def view_specs(symbol: str, cfg: Optional[dict] = None) -> list[str]:
    """The four displayed risk target specs for a symbol (profile-aware horizons)."""
    active_targets = view_targets_for_cfg(cfg)
    summary = _summary_for(symbol.upper(), cfg)
    out = []
    for target_id in active_targets:
        meta = (summary.get("targets") or {}).get(target_id)
        if isinstance(meta, dict) and meta.get("spec_id"):
            out.append(str(meta["spec_id"]))
    return out


def latest_closed_bar_ts(
    symbol: str, cfg: dict, *, now_ms: Optional[int] = None, interval: str = "1h"
) -> Optional[int]:
    """Last completed interval bar's open timestamp; never a partially formed bar (O(1) tail seek)."""
    step = interval_ms(interval)
    now = int(now_ms if now_ms is not None else time.time() * 1000)
    max_open = now - step
    if max_open < 0:
        return None
    tail = read_jsonl_tail_before(klines_path(symbol, interval, cfg), "open_time", max_open, 1)
    return int(tail[-1]["open_time"]) if tail else None


def _has_contiguous_trailing_bars(kpath: Path, now_ms: int, need_bars: int, interval: str = "1h") -> bool:
    """Return True iff at least ``need_bars`` closed bars exist and the trailing ``need_bars`` are contiguous."""
    if need_bars <= 1:
        return True
    step = interval_ms(interval)
    max_open = int(now_ms) - step
    if max_open < 0:
        return False
    tail = read_jsonl_tail_before(kpath, "open_time", max_open, need_bars)
    if len(tail) < need_bars:
        return False
    prev_ot = int(tail[0].get("open_time") or 0)
    for b in tail[1:]:
        cur_ot = int(b.get("open_time") or 0)
        if cur_ot - prev_ot != step:
            return False
        prev_ot = cur_ot
    return True


def refresh_latest(
    symbol: str,
    cfg: Optional[dict] = None,
    *,
    spec_ids: Optional[list[str]] = None,
    now_ms: Optional[int] = None,
    backend=None,
    backend_factory=None,
    write: bool = True,
    fetch: bool = False,
) -> dict:
    symbol = str(symbol).upper()
    cfg = cfg or load_system_config()
    now = int(now_ms if now_ms is not None else time.time() * 1000)
    specs = [load_forecast_input_spec(s) for s in (spec_ids or view_specs(symbol, cfg))]
    if not specs:
        raise ValueError(f"no forecast targets configured for {symbol}")
    if any(s.target_symbol != symbol for s in specs):
        raise ValueError(f"spec target symbol does not match {symbol}")
    from src.pipeline.forecast.input import ROLLING_TARGET_WINDOW_HOURS

    max_ctx = max((int(s.context_bars) for s in specs), default=1024)
    max_need = max(
        (
            int(s.context_bars) + int(round(ROLLING_TARGET_WINDOW_HOURS.get(s.transform, 0) * 3_600_000 / max(60_000, int(s.step_ms))))
            for s in specs
        ),
        default=max_ctx,
    )
    history_stats = None
    observation_stats = None
    if fetch:
        from src.store.history import ensure_history

        kpath = klines_path(symbol, "1h", cfg)
        existing_n = count_jsonl_lines(kpath)
        # A fresh, short, or interior-gapped data root needs a full context+warmup backfill, not just tail append.
        has_contiguous = (
            existing_n >= max(1200, max_need)
            and _has_contiguous_trailing_bars(kpath, now, max_need, interval="1h")
        )
        start_ms = None if has_contiguous else now - 60 * 86_400_000
        try:
            history_stats = ensure_history(symbol, cfg, start_ms=start_ms, end_ms=now, log=False)
        except Exception as exc:  # noqa: BLE001
            return {
                "symbol": symbol, "requested_ts_ms": None, "status": "fetch_failed",
                "targets": [], "error": f"{type(exc).__name__}: {str(exc)[:500]}",
            }
        # The context view uses the active profile's micro bar observation. Rebuild it after history;
        # a failure here must not erase the forecast result.
        from src.pipeline import profile as _profile
        micro_iv = str(_profile.active_profile(cfg).get("micro") or "15m")
        obs_ts = latest_closed_bar_ts(symbol, cfg, now_ms=now, interval=micro_iv)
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
    bars = read_jsonl_tail_before(klines_path(symbol, "1h", cfg), "open_time", ts, max_ctx + 128)
    profile = load_forecast_model_profile(MODEL_ID)
    p_hash = profile_hash(profile)

    # Build/check all input snapshots BEFORE loading/verifying TimesFM checkpoint weights.
    snaps: list[tuple] = []
    needs_inference = False
    derived_cache: dict[str, list[dict]] = {}
    for spec in specs:
        needed_derived = {
            PAST_DERIVED_FIELDS[c["field"]]
            for c in spec.past_covariates if c["source"] == "derived"
        }
        for kind in needed_derived:
            if kind not in derived_cache:
                derived_cache[kind] = load_derived(symbol, kind, cfg)
        derived = {kind: derived_cache[kind] for kind in needed_derived}
        snap = build_forecast_input(spec, ts, cfg, bars=bars, derived=derived, write=write)
        snaps.append((spec, snap))
        if snap is not None and not needs_inference:
            input_key = str(snap.get("key") or "")
            if not input_key:
                needs_inference = True
            else:
                fc_p = forecast_path(profile.id, int(snap["ts_ms"]), forecast_key(input_key, p_hash), cfg)
                if not fc_p.exists():
                    needs_inference = True

    if backend is None and needs_inference:
        if callable(backend_factory):
            backend = backend_factory(profile)
        else:
            from .backends import make_backend

            backend = make_backend(profile)

    targets = []
    for spec, snap in snaps:
        if snap is None:
            targets.append({"spec_id": spec.id, "status": "skipped", "reason": "snapshot_unavailable"})
            continue
        fc, status = run_forecast(snap, profile, backend=backend, cfg=cfg, write=write)
        targets.append({
            "spec_id": spec.id, "status": status,
            "as_of_ts_ms": ts, "forecast_key": fc.get("key"),
            "input_key": snap.get("key"),
        })
    skipped = sum(t["status"] == "skipped" for t in targets)
    out = {
        "symbol": symbol,
        "requested_ts_ms": ts,
        "status": "incomplete" if skipped > 0 else "ok",
        "targets": targets,
        "built": sum(t["status"] == "built" for t in targets),
        "reused": sum(t["status"] == "reused" for t in targets),
        "skipped": skipped,
        "model": {"id": MODEL_ID, "profile_hash": p_hash},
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
