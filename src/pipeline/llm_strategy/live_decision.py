"""Live cycle orchestrator for Light Gate -> Cooldown -> TimesFM -> LLM -> Hard Guard.

Delegates persisted run reading to `decision_source.py` and outcome-aware
cooldown evaluation to `cooldown.py`, keeping backwards-compatible re-exports
(`LLMDecisionSource`, `record_to_decision_view`, etc.) intact.
"""
from __future__ import annotations

import math
import os
import subprocess
import time
from typing import Any, Callable, Optional

from src.pipeline import profile as _profile
from src.store.paths import data_root_for
from src.utils.run_log import current_context, log_event

from . import runner
from .cooldown import evaluate_pre_gate_cooldown, hold_cooldown_allows_trigger
from .decision_source import (
    HOUR,
    LIVE_TRANSPORT_KIND,
    MICRO,
    LLMDecisionSource,
    _make_decision_view,
    _matches_live_transport,
    _normalize_mode,
    _parse_ts_prefix_ms,
    _profile_bar_ms,
    _rec_sort_key,
    record_to_decision_view,
)
from .light_gate import (
    DEFAULT_LIGHT_GATE,
    LightGateConfig,
    evaluate_light_gate,
    load_light_gate_config,
)

__all__ = [
    "HOUR",
    "LIVE_TRANSPORT_KIND",
    "MICRO",
    "LLMDecisionSource",
    "LLMLiveCycle",
    "_configured_cross_peers",
    "_make_decision_view",
    "_matches_live_transport",
    "_normalize_mode",
    "_parse_ts_prefix_ms",
    "_profile_bar_ms",
    "_rec_sort_key",
    "_refresh_forecast_subprocess",
    "record_to_decision_view",
]

_STAGE = "llm_live"
_REAL_SUBPROCESS_RUN = subprocess.run


def _configured_cross_peers(symbol: str, cfg: dict) -> list[str]:
    sym = str(symbol).upper()
    raw_assets: list = []
    try:
        from src.pipeline.observation.config import load_observation_config
        obs_cfg = load_observation_config()
        ccfg = obs_cfg.get("cross") or {}
        if ccfg.get("enabled", True) is False:
            return []
        raw_assets = list(ccfg.get("assets") or (cfg.get("data") or {}).get("cross_assets") or [])
    except Exception:  # noqa: BLE001
        raw_assets = list((cfg.get("data") or {}).get("cross_assets") or [])
    peers: list[str] = []
    for a in raw_assets:
        p = str(a or "").upper()
        if p and p != sym and p not in peers:
            peers.append(p)
    return peers


def _refresh_forecast_subprocess(symbol: str, cfg: dict, *, timeout_seconds: int = 300) -> dict:
    """Refresh TimesFM forecast via the warm persistent `.venv-forecast` worker (with one-shot fallback).

    Serialized via cross-process ``forecast_lock(cfg)`` so multiple live symbols
    and Dashboard Tools refreshes never contend for MLX/GPU memory simultaneously.
    """
    from src.pipeline.forecast.ondemand import forecast_lock, forecast_python
    from src.pipeline.forecast.view import build_forecast_tool_view
    from src.pipeline.forecast.warm_worker import WarmWorkerError, refresh_via_warm_worker
    from src.utils.path_utils import resolve_project_root

    sym = symbol.upper()
    with forecast_lock(cfg):
        cur = build_forecast_tool_view(sym, cfg)
        if (cur.get("freshness") or {}).get("is_latest"):
            return {"status": "already_latest", "symbol": sym}
        py = forecast_python()
        if not py:
            raise RuntimeError("TimesFM runtime not configured (.venv-forecast missing)")
        use_warm = (
            subprocess.run is _REAL_SUBPROCESS_RUN
            and os.environ.get("BINARYSTAR_TIMESFM_WARM_WORKER", "1") != "0"
        )
        if use_warm:
            try:
                try:
                    res = refresh_via_warm_worker(sym, cfg, python_bin=py, timeout_seconds=timeout_seconds)
                except RuntimeError as exc:
                    if isinstance(exc, WarmWorkerError) or "incomplete" not in str(exc).lower():
                        raise
                    log_event(_STAGE, "forecast_gap_backfill", level="warn", symbol=sym, error=str(exc)[:200])
                    res = refresh_via_warm_worker(
                        sym, cfg, python_bin=py, fetch=True, timeout_seconds=timeout_seconds
                    )
                return {"status": "refreshed", "symbol": sym, "worker": "warm", "result": res}
            except WarmWorkerError as exc:
                log_event(_STAGE, "warm_worker_fallback", level="warn", symbol=sym, error=str(exc)[:200])
        env = os.environ.copy()
        env["DATA_ROOT"] = str(data_root_for(cfg))
        env["BINARYSTAR_FORECAST_LOCK_HELD"] = "1"
        prof_name = (
            ((cfg.get("data") or {}).get("profile") or (cfg.get("timeframes") or {}).get("profile"))
            if isinstance(cfg, dict) else None
        )
        if prof_name:
            env["TIMEFRAME_PROFILE"] = str(prof_name)
        cmd = [py, "-m", "src.stages.forecast", "refresh", "--symbol", sym]
        proc = subprocess.run(
            cmd,
            cwd=str(resolve_project_root()),
            env=env,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            check=False,
        )
        if proc.returncode != 0 and "incomplete" in ((proc.stderr or "") + (proc.stdout or "")).lower():
            log_event(_STAGE, "forecast_gap_backfill", level="warn", symbol=sym, worker="oneshot")
            proc = subprocess.run(
                cmd + ["--fetch"],
                cwd=str(resolve_project_root()),
                env=env,
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
                check=False,
            )
        if proc.returncode != 0:
            detail = ((proc.stderr or "") + "\n" + (proc.stdout or "")).strip()[-600:]
            raise RuntimeError(f"TimesFM subprocess failed (rc={proc.returncode}): {detail}")
        return {"status": "refreshed", "symbol": sym, "worker": "oneshot"}


class LLMLiveCycle:
    """Stateful per-symbol 1h Light Gate -> TimesFM -> LLM cycle callable for LiveLoop."""

    def __init__(
        self,
        *,
        gate_cfg: Optional[LightGateConfig] = None,
        has_open_position_fn: Optional[Callable[[], bool]] = None,
        risk_pct_fn: Optional[Callable[[], float]] = None,
        cap_usdt_fn: Optional[Callable[[], float]] = None,
        last_execution_ts_fn: Optional[Callable[[], Optional[int]]] = None,
        open_orders_fn: Optional[Callable[[], int]] = None,
        include_forecast: bool = True,
        llm_call: Optional[Callable[[list[dict], dict], dict]] = None,
        refresh_forecast_fn: Optional[Callable[[str, dict], dict]] = None,
        on_stage: Optional[Callable[[str], None]] = None,
        wait_peer_barrier_fn: Optional[Callable[[str, int], tuple[str, Optional[str]]]] = None,
        publish_peer_barrier_fn: Optional[Callable[[str, int, bool], None]] = None,
        mode: Optional[str] = None,
        max_cutoff_retries: int = 3,
    ) -> None:
        self._gate_cfg_pinned = gate_cfg is not None
        if gate_cfg is None:
            try:
                gate_cfg = load_light_gate_config()
            except Exception as exc:  # noqa: BLE001
                log_event(_STAGE, "light_gate_config_fallback", level="warn", error=str(exc)[:200])
                gate_cfg = DEFAULT_LIGHT_GATE
        self.gate_cfg = gate_cfg
        self.has_open_position_fn = has_open_position_fn
        self.risk_pct_fn = risk_pct_fn
        self.cap_usdt_fn = cap_usdt_fn
        self.last_execution_ts_fn = last_execution_ts_fn
        self.open_orders_fn = open_orders_fn
        self.include_forecast = bool(include_forecast)
        self.llm_call = llm_call
        self.refresh_forecast_fn = refresh_forecast_fn
        self.on_stage = on_stage
        self.wait_peer_barrier_fn = wait_peer_barrier_fn
        self.publish_peer_barrier_fn = publish_peer_barrier_fn
        self.mode = _normalize_mode(mode)
        self.max_cutoff_retries = max(1, int(max_cutoff_retries))
        self._last_trigger_cutoff_ms: Optional[int] = None
        self._last_trigger_was_order: bool = False
        self._cooldown_seeded: bool = False
        self._cutoff_failures: dict[int, int] = {}

    def _emit_stage(self, stage: str) -> None:
        cb = getattr(self, "on_stage", None)
        if callable(cb):
            try:
                cb(str(stage))
            except Exception:  # noqa: BLE001 - UI telemetry must never affect trading cycle
                pass

    def _active_gate_cfg(self, cfg: Optional[dict] = None) -> LightGateConfig:
        if self._gate_cfg_pinned:
            return self.gate_cfg
        try:
            pid = _profile.profile_id_of(cfg) if cfg is not None else None
            self.gate_cfg = load_light_gate_config(profile_id=pid)
        except Exception as exc:  # noqa: BLE001 - keep previous valid config on bad reload
            log_event(_STAGE, "light_gate_config_reload_warn", level="warn", error=str(exc)[:200])
        return self.gate_cfg

    @staticmethod
    def _rec_produced_order(rec: dict) -> bool:
        view = record_to_decision_view(rec)
        return bool(view is not None and view.intent is not None)

    def _record_cutoff_failure(self, cutoff_ms: int) -> int:
        count = self._cutoff_failures.get(cutoff_ms, 0) + 1
        self._cutoff_failures[cutoff_ms] = count
        if len(self._cutoff_failures) > 16:
            for old_k in sorted(self._cutoff_failures)[:-16]:
                self._cutoff_failures.pop(old_k, None)
        return count

    def _seed_cooldown(self, sym: str, cfg: dict, *, as_of: Optional[int] = None) -> None:
        self._cooldown_seeded = True
        src = LLMDecisionSource(cfg, mode=self.mode)
        for rec in src._iter_live_runs_newest_first(sym, as_of=as_of):
            if rec.get("status") == "ok":
                cutoff = int(rec.get("decision_as_of_ms") or 0)
                if cutoff > 0:
                    self._last_trigger_cutoff_ms = cutoff
                    self._last_trigger_was_order = self._rec_produced_order(rec)
                break

    def _last_execution_ts(self) -> Optional[int]:
        if not callable(self.last_execution_ts_fn):
            return None
        try:
            val = self.last_execution_ts_fn()
            return int(val) if val is not None else None
        except Exception:  # noqa: BLE001
            return None

    def __call__(self, symbol: str, cfg: dict, ts: int, run_id: Optional[str] = None) -> dict:
        from src.store.history import ensure_history

        sym = symbol.upper()
        ts = int(ts)
        micro_ms, macro_ms = _profile_bar_ms(cfg)
        cutoff_ms = ts + micro_ms
        run_id = run_id or current_context().get("run_id")

        # 1) Always keep history fresh FIRST so PaperBroker continues receiving micro bars
        #    while a position is open (otherwise Paper Live positions would never hit TP/SL).
        self._emit_stage("feed")
        now = int(time.time() * 1000)
        h = ensure_history(sym, cfg, start_ms=now - 3 * 86_400_000, end_ms=now, log=True, run_id=run_id)

        # 2) Pre-check: skip Observation / Gate / TimesFM / LLM while a position is open.
        if callable(self.has_open_position_fn):
            try:
                if self.has_open_position_fn():
                    log_event(_STAGE, "cycle_skipped", symbol=sym, run_id=run_id,
                              ts=ts, cutoff_ms=cutoff_ms, reason="open_position")
                    return {"ts": ts, "cutoff_ms": cutoff_ms, "history": h, "skipped": "open_position"}
            except Exception as exc:  # noqa: BLE001 - unknown position -> fail closed (skip)
                log_event(_STAGE, "cycle_skipped", level="warn", symbol=sym, run_id=run_id,
                          ts=ts, reason="position_check_error", error=str(exc)[:200])
                return {"ts": ts, "cutoff_ms": cutoff_ms, "history": h, "skipped": "position_check_error"}

        # 3) Only evaluate Light Gate + LLM on closed macro bar boundaries (from active profile).
        if cutoff_ms % macro_ms != 0:
            return {"ts": ts, "cutoff_ms": cutoff_ms, "history": h, "skipped": "not_macro_boundary"}

        # 3b) Multi-timeframe priority barrier: if a live higher-timeframe peer (e.g. 1h_4h)
        #     shares this macro cutoff, let it evaluate first before spending tokens here.
        if callable(self.wait_peer_barrier_fn):
            try:
                b_dec, b_peer = self.wait_peer_barrier_fn(sym, cutoff_ms)
            except Exception:  # noqa: BLE001 - fail open on barrier probe error
                b_dec, b_peer = "proceed", None
            if b_dec in ("claimed", "held_by_other", "stopped"):
                skip_code = "other_profile_active" if b_dec == "held_by_other" else f"peer_{b_dec}"
                log_event(_STAGE, "cycle_skipped", symbol=sym, run_id=run_id,
                          ts=ts, cutoff_ms=cutoff_ms, reason=skip_code, peer_profile=b_peer)
                return {
                    "ts": ts, "cutoff_ms": cutoff_ms, "history": h,
                    "skipped": skip_code, "peer_profile": b_peer,
                }

        produced_order = False
        try:
            res_out = self._run_macro_cycle(sym, cfg, ts, cutoff_ms, h, now, run_id)
            produced_order = bool(res_out.pop("_produced_order", False))
            return res_out
        finally:
            if callable(self.publish_peer_barrier_fn):
                try:
                    self.publish_peer_barrier_fn(sym, cutoff_ms, produced_order)
                except Exception:  # noqa: BLE001 - barrier publish must never disrupt trading
                    pass

    def _run_macro_cycle(
        self,
        sym: str,
        cfg: dict,
        ts: int,
        cutoff_ms: int,
        h: Any,
        now: int,
        run_id: Optional[str],
    ) -> dict:
        from src.evolution.telemetry import append_gate_event
        from src.stages.observation import ensure_observation
        from src.store.history import ensure_history

        _micro_ms, macro_ms = _profile_bar_ms(cfg)
        # 4) Seed cooldown from persisted live_loop runs (filtered by mode) on restart.
        if not self._cooldown_seeded and self._last_trigger_cutoff_ms is None:
            self._seed_cooldown(sym, cfg, as_of=ts)

        # 5) Outcome-aware cooldown check (delegated to pure `cooldown.evaluate_pre_gate_cooldown`).
        gate_cfg = self._active_gate_cfg(cfg)
        cd_eval = evaluate_pre_gate_cooldown(
            cutoff_ms=cutoff_ms,
            last_trigger_cutoff_ms=self._last_trigger_cutoff_ms,
            last_trigger_was_order=self._last_trigger_was_order,
            gate_cfg=gate_cfg,
            macro_ms=macro_ms,
            last_execution_ts_ms=self._last_execution_ts() if self._last_trigger_was_order else None,
        )
        if cd_eval.blocked:
            kind = cd_eval.cooldown_kind or "order"
            append_gate_event(
                sym, ts_ms=ts, cutoff_ms=cutoff_ms, outcome="cooldown",
                triggered=False, reasons=[], blocked_reason=f"cooldown:{kind}",
                mode=self.mode, cooldown_kind=kind, hold_cooldown_bypassed=False, cfg=cfg,
            )
            log_fields: dict = {"cooldown_kind": kind, "macro_ms": macro_ms}
            if cd_eval.cooldown_ms > 0:
                log_fields["cooldown_ms"] = cd_eval.cooldown_ms
            log_event(_STAGE, "cycle_skipped", symbol=sym, run_id=run_id,
                      ts=ts, cutoff_ms=cutoff_ms, reason="light_gate_cooldown", **log_fields)
            return {"ts": ts, "cutoff_ms": cutoff_ms, "history": h, "skipped": "light_gate_cooldown"}
        in_hold_cooldown = cd_eval.in_hold_cooldown

        # 6) Bounded per-cutoff retry guard so persistent forecast/prepare errors never spin forever.
        prev_failures = self._cutoff_failures.get(cutoff_ms, 0)
        if prev_failures >= self.max_cutoff_retries:
            log_event(_STAGE, "cycle_skipped", level="warn", symbol=sym, run_id=run_id,
                      ts=ts, cutoff_ms=cutoff_ms, reason="cutoff_retry_exhausted",
                      attempts=prev_failures)
            return {
                "ts": ts, "cutoff_ms": cutoff_ms, "history": h,
                "skipped": "cutoff_retry_exhausted", "attempts": prev_failures,
            }

        # 7) Refresh configured cross_assets peers (best-effort) before building Observation.
        self._emit_stage("gate")
        for peer in _configured_cross_peers(sym, cfg):
            try:
                ensure_history(peer, cfg, start_ms=now - 3 * 86_400_000, end_ms=now, log=False, run_id=run_id)
            except Exception as exc:  # noqa: BLE001 - peer degrades to available=False
                log_event(_STAGE, "peer_history_warn", level="warn", symbol=sym,
                          peer=peer, run_id=run_id, ts=ts, error=str(exc)[:200])

        # 8) Build Step2 Observation at ts and evaluate deterministic Python Light Gate.
        obs = ensure_observation(sym, ts, cfg)
        if not isinstance(obs, dict):
            attempts = self._record_cutoff_failure(cutoff_ms)
            log_event(_STAGE, "cycle_skipped", level="warn", symbol=sym, run_id=run_id,
                      ts=ts, cutoff_ms=cutoff_ms, reason="missing_observation",
                      attempts=attempts, max_retries=self.max_cutoff_retries)
            return {
                "ts": ts, "cutoff_ms": cutoff_ms, "history": h,
                "skipped": "missing_observation", "attempts": attempts,
                "retryable": attempts < self.max_cutoff_retries,
            }
        gate = evaluate_light_gate(obs, gate_cfg)
        gate_dict = gate.to_dict()
        micro_tf = ((obs.get("timeframes") or {}).get("micro") or {})
        micro_atr_val = ((micro_tf.get("volatility") or {}).get("atr") or {}).get("value")
        micro_close_val = (micro_tf.get("price") or {}).get("close")

        def _record_gate(outcome: str, *, cooldown_kind: Optional[str] = None, bypassed: bool = False) -> None:
            append_gate_event(
                sym, ts_ms=ts, cutoff_ms=cutoff_ms, outcome=outcome,
                triggered=bool(gate.triggered), reasons=list(gate.reasons),
                blocked_reason=gate.blocked_reason, micro_atr=micro_atr_val,
                micro_atr_pct=(gate.metrics or {}).get("micro_atr_pct"),
                close_price=micro_close_val, mode=self.mode,
                cooldown_kind=cooldown_kind, hold_cooldown_bypassed=bypassed, cfg=cfg,
            )

        if not gate.triggered:
            _record_gate("miss")
            log_event(_STAGE, "light_gate_miss", symbol=sym, run_id=run_id,
                      ts=ts, cutoff_ms=cutoff_ms,
                      blocked_reason=gate.blocked_reason,
                      atr_pct=(gate.metrics or {}).get("micro_atr_pct"))
            return {"ts": ts, "cutoff_ms": cutoff_ms, "history": h, "gate": gate_dict, "skipped": "light_gate"}

        if not hold_cooldown_allows_trigger(gate.reasons, in_hold_cooldown=in_hold_cooldown):
            _record_gate("cooldown", cooldown_kind="hold")
            log_event(_STAGE, "cycle_skipped", symbol=sym, run_id=run_id,
                      ts=ts, cutoff_ms=cutoff_ms, reason="light_gate_cooldown",
                      cooldown_kind="hold", gate_triggers=list(gate.reasons))
            return {"ts": ts, "cutoff_ms": cutoff_ms, "history": h, "gate": gate_dict, "skipped": "light_gate_cooldown"}

        _record_gate("hit", bypassed=bool(in_hold_cooldown))
        log_event(_STAGE, "light_gate_hit", symbol=sym, run_id=run_id,
                  ts=ts, cutoff_ms=cutoff_ms,
                  gate_triggers=list(gate.reasons),
                  hold_cooldown_bypassed=bool(in_hold_cooldown),
                  atr_pct=(gate.metrics or {}).get("micro_atr_pct"))

        # 9) Gate triggered: refresh TimesFM forecast (if enabled) and call LLM once.
        fc_res = None
        if self.include_forecast:
            self._emit_stage("forecast")
            refresh_fn = self.refresh_forecast_fn or _refresh_forecast_subprocess
            try:
                fc_res = refresh_fn(sym, cfg)
            except Exception as exc:  # noqa: BLE001 - return structured skip so LiveLoop never spins
                attempts = self._record_cutoff_failure(cutoff_ms)
                err = f"{type(exc).__name__}: {str(exc)[:300]}"
                log_event(
                    _STAGE, "forecast_refresh_error", level="warn",
                    symbol=sym, run_id=run_id, ts=ts, cutoff_ms=cutoff_ms,
                    attempts=attempts, max_retries=self.max_cutoff_retries, error=err,
                )
                return {
                    "ts": ts, "cutoff_ms": cutoff_ms, "history": h, "gate": gate_dict,
                    "skipped": "forecast_error", "status": "error", "error": err,
                    "attempts": attempts, "retryable": attempts < self.max_cutoff_retries,
                }

        risk_pct = float(self.risk_pct_fn()) if callable(self.risk_pct_fn) else 1.0
        if callable(self.cap_usdt_fn):
            try:
                cap_usdt = float(self.cap_usdt_fn())
            except (TypeError, ValueError):
                cap_usdt = 0.0
            if not math.isfinite(cap_usdt) or cap_usdt <= 0:
                log_event(_STAGE, "cycle_skipped", level="warn", symbol=sym, run_id=run_id,
                          ts=ts, cutoff_ms=cutoff_ms, reason="invalid_cap_usdt", cap_usdt=cap_usdt)
                return {
                    "ts": ts, "cutoff_ms": cutoff_ms, "history": h, "gate": gate_dict,
                    "skipped": "invalid_cap_usdt", "status": "error", "retryable": True,
                }
        else:
            cap_usdt = 500.0

        open_orders = 0
        if callable(self.open_orders_fn):
            try:
                open_orders = max(0, int(self.open_orders_fn() or 0))
            except Exception:  # noqa: BLE001
                open_orders = 0

        self._emit_stage("llm")
        try:
            rec = runner.run_single_llm_strategy(
                sym, cfg,
                llm_call=self.llm_call,
                include_forecast=self.include_forecast,
                risk_pct=risk_pct,
                cap_usdt=cap_usdt,
                transport_kind=LIVE_TRANSPORT_KIND,
                transport_mode=self.mode,
                light_gate=gate_dict,
                expected_cutoff_ms=cutoff_ms,
                open_orders=open_orders,
            )
        except Exception as exc:  # noqa: BLE001 - prepare_run / cutoff mismatch -> structured skip
            attempts = self._record_cutoff_failure(cutoff_ms)
            err = f"{type(exc).__name__}: {str(exc)[:300]}"
            log_event(
                _STAGE, "llm_prepare_error", level="warn",
                symbol=sym, run_id=run_id, ts=ts, cutoff_ms=cutoff_ms,
                attempts=attempts, max_retries=self.max_cutoff_retries, error=err,
            )
            return {
                "ts": ts, "cutoff_ms": cutoff_ms, "history": h, "gate": gate_dict,
                "forecast": fc_res, "skipped": "prepare_error", "status": "error",
                "error": err, "attempts": attempts, "retryable": attempts < self.max_cutoff_retries,
            }

        # Only arm cooldown when the LLM call actually produced a valid decision AT cutoff_ms.
        retryable = False
        if rec.get("status") == "ok" and int(rec.get("decision_as_of_ms") or 0) == cutoff_ms:
            self._last_trigger_cutoff_ms = cutoff_ms
            produced_order_flag = self._rec_produced_order(rec)
            self._last_trigger_was_order = produced_order_flag
            self._cutoff_failures.pop(cutoff_ms, None)
        else:
            produced_order_flag = False
            if rec.get("status") in ("error", "invalid"):
                attempts = self._record_cutoff_failure(cutoff_ms)
                is_rl = bool(rec.get("is_rate_limit"))
                is_retryable_err = bool(rec.get("retryable", True)) or bool(rec.get("truncated"))
                retryable = rec.get("status") == "error" and is_retryable_err and (not is_rl) and attempts < self.max_cutoff_retries
        log_event(
            _STAGE, "llm_cycle_done",
            level=(None if rec.get("status") == "ok" else "warn"),
            symbol=sym, run_id=run_id, ts=ts, cutoff_ms=cutoff_ms,
            llm_run_id=rec.get("run_id"), status=rec.get("status"),
            action=(rec.get("decision") or {}).get("action"),
            gate_triggers=list(gate.reasons),
            error=str(rec.get("error") or "")[:200] or None,
        )
        out = {
            "ts": ts,
            "cutoff_ms": cutoff_ms,
            "history": h,
            "gate": gate_dict,
            "forecast": fc_res,
            "llm_run_id": rec.get("run_id"),
            "status": rec.get("status"),
            "_produced_order": produced_order_flag,
            "llm": {
                "run_id": rec.get("run_id"),
                "status": rec.get("status"),
                "raw_action": (rec.get("decision") or {}).get("action"),
                "confidence": (rec.get("decision") or {}).get("confidence"),
            },
        }
        if retryable:
            out["retryable"] = True
        return out
