"""Standard DecisionSource + live cycle adapter for Light Gate -> LLM -> Hard Guard.

Bridges `llm_strategy_run` records into `ExecutionRunner` via the canonical
`DecisionSource` protocol without coupling order management to LLM internals:

1. Pre-check (cost-saving): if a position is already open, skip Light Gate and LLM.
   (Unfilled pending orders do NOT block Gate/LLM; `ExecutionRunner` handles safe
   cancel-and-replace only if the LLM emits a newer valid hard-guarded LIMIT.)
2. Only evaluate at closed 1h macro boundaries (`(ts + 15m) % 1h == 0`).
3. Ensure history + Step2 Observation, then run deterministic Python Light Gate
   with cooldown. If not triggered, skip TimesFM and LLM.
4. Refresh TimesFM forecast and call `run_single_llm_strategy`. Provider errors
   (`429` rate limit, `503` overload, timeout) are persisted as `status="error"`
   and treated as non-fatal per-bar skips so `LiveLoop` never crashes.
5. `LLMDecisionSource` reads `llm_strategy_run` records and enforces
   `check_live_hard_guard` so only structurally valid, fee-safe, feasible LIMIT
   proposals become executable `OrderIntent`s.
"""
from __future__ import annotations

from collections import OrderedDict
from datetime import datetime, timezone
import math
import os
from pathlib import Path
import re
import subprocess
import threading
import time
from typing import Callable, Iterator, Optional

from src.execution.decision_sources import DecisionView
from src.execution.intents import OrderIntent
from src.pipeline.data import load_system_config
from src.store.io import read_json
from src.store.paths import data_root_for
from src.utils.run_log import current_context, log_event

from . import runner
from .contract import RUN_SCHEMA
from .light_gate import (
    DEFAULT_LIGHT_GATE,
    FRESH_EVENT_TRIGGERS,
    LightGateConfig,
    evaluate_light_gate,
    load_light_gate_config,
)
from .validation import DEFAULT_HARD_GUARD, check_live_hard_guard, load_hard_guard_config

HOUR = 3_600_000
MICRO = 900_000
_STAGE = "llm_live"
# Only records produced by the automated LiveLoop cycle are executable by LiveLoop.
# Manual Tools runs (api / chat_manual) live in the same directory but must never be
# auto-executed (they have their own user-confirmed OTOCO path).
LIVE_TRANSPORT_KIND = "live_loop"
_TS_PREFIX_RE = re.compile(r"^(\d{8}T\d{6}Z)_")


def _normalize_mode(mode: Optional[str]) -> Optional[str]:
    if mode is None:
        return None
    m = str(mode).strip().lower()
    return m if m in ("paper", "live") else None


def _matches_live_transport(record: dict, mode: Optional[str]) -> bool:
    t = record.get("transport") or {}
    if t.get("kind") != LIVE_TRANSPORT_KIND:
        return False
    if mode is None:
        return True
    rec_mode = t.get("mode")
    return str(rec_mode).strip().lower() == mode if rec_mode is not None else False


def _parse_ts_prefix_ms(filename: str) -> Optional[int]:
    m = _TS_PREFIX_RE.match(filename)
    if not m:
        return None
    try:
        dt = datetime.strptime(m.group(1), "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
        return int(dt.timestamp() * 1000)
    except ValueError:
        return None


def _rec_sort_key(rec: dict) -> tuple[int, str, str]:
    return (
        int(rec.get("decision_as_of_ms") or 0),
        str(rec.get("created_at") or ""),
        str(rec.get("run_id") or ""),
    )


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


def _profile_bar_ms(cfg: Optional[dict]) -> tuple[int, int]:
    """Resolve (micro_ms, macro_ms) from active timeframe profile, falling back to (15m, 1h)."""
    try:
        from src.pipeline import profile as _profile
        from src.store.history import interval_ms
        prof = _profile.active_profile(cfg)
        micro_ms = int(interval_ms(str(prof["micro"])))
        macro_ms = int(interval_ms(str(prof["macro"])))
        if micro_ms > 0 and macro_ms >= micro_ms:
            return micro_ms, macro_ms
    except Exception:  # noqa: BLE001 - minimal synthetic cfg in tests falls back cleanly
        pass
    return MICRO, HOUR


def _make_decision_view(*, rationale: str = "", **kwargs) -> DecisionView:
    return DecisionView(rationale=rationale, **kwargs)


def record_to_decision_view(
    record: dict,
    *,
    max_fee_r: Optional[float] = None,
    min_rr_gross: Optional[float] = None,
    min_rr_net: Optional[float] = None,
    micro_ms: int = MICRO,
    now_ms: Optional[int] = None,
) -> Optional[DecisionView]:
    """Convert one `llm_strategy_run/v1` record into a `DecisionView` with live hard-guard."""
    if not isinstance(record, dict):
        return None
    symbol = str(record.get("symbol") or "").upper()
    run_id = str(record.get("run_id") or "")
    cutoff_ms = int(record.get("decision_as_of_ms") or 0)
    if not symbol or not run_id or cutoff_ms <= 0:
        return None
    # Align DecisionView.ts with canonical micro bar open_time (cutoff_ms - micro_ms), matching
    # StrategyDecisionSource / PortfolioDecisionSource and ExecutionRunner.on_bar(as_of=bar.open_time).
    bar_ms = max(1, int(micro_ms))
    ts = cutoff_ms - bar_ms if cutoff_ms > bar_ms else cutoff_ms

    model_id = str((record.get("model") or {}).get("id") or "llm")
    prompt_id = str(record.get("prompt_id") or "llm_strategy")
    decision_ref = f"llm_strategy_run:{run_id}"
    status = str(record.get("status") or "")
    raw_dec = record.get("decision")
    dec = raw_dec if isinstance(raw_dec, dict) else {}
    action_raw = str(dec.get("action") or "").upper()
    rationale = str(dec.get("rationale") or "").strip()

    if status != "ok":
        reason = f"llm_{status or 'error'}"
        return _make_decision_view(
            symbol=symbol, ts=ts, action="hold", decision_ref=decision_ref,
            source_stage="llm_strategy_run", release=prompt_id, strategy=model_id,
            intent=None, reason_codes=(reason,), rationale=rationale,
        )

    if action_raw not in ("LIMIT", "MARKET"):
        return _make_decision_view(
            symbol=symbol, ts=ts, action="hold", decision_ref=decision_ref,
            source_stage="llm_strategy_run", release=prompt_id, strategy=model_id,
            intent=None, reason_codes=("llm_hold",), rationale=rationale,
        )

    guard = check_live_hard_guard(
        record.get("input") or {},
        dec,
        record.get("facts"),
        record.get("sizing"),
        max_fee_r=max_fee_r,
        min_rr_gross=min_rr_gross,
        min_rr_net=min_rr_net,
        now_ms=now_ms,
        decision_as_of_ms=cutoff_ms,
    )
    if not guard["allowed"]:
        reasons = tuple("hard_guard:" + str(b) for b in (guard.get("blocks") or ()))
        return _make_decision_view(
            symbol=symbol, ts=ts, action="hold", decision_ref=decision_ref,
            source_stage="llm_strategy_run", release=prompt_id, strategy=model_id,
            intent=None, reason_codes=reasons or ("hard_guard:blocked",),
            rationale=rationale,
        )

    order = dec.get("order") or {}
    side = str(order.get("side") or "").upper()
    if side not in ("LONG", "SHORT"):
        return _make_decision_view(
            symbol=symbol, ts=ts, action="hold", decision_ref=decision_ref,
            source_stage="llm_strategy_run", release=prompt_id, strategy=model_id,
            intent=None, reason_codes=("invalid_side",), rationale=rationale,
        )

    try:
        ref_price = float(dec["reference_price"])
        stop_loss = float(order["stop_loss"])
        take_profit = float(order["take_profit"])
        acct = (record.get("input") or {}).get("account_context") or {}
        risk_pct = float(acct.get("risk_pct") or 1.0)
        if action_raw == "LIMIT":
            order_type = "limit"
            limit_price: Optional[float] = float(order["limit_price"])
            entry_ref = limit_price
            valid_hours = int(order["valid_for_hours"])
            timeout_min = max(60, valid_hours * 60)
            ok_code = "llm_limit_hard_guard_ok"
        else:
            order_type = "market"
            limit_price = None
            entry_ref = ref_price
            timeout_min = 0
            ok_code = "llm_market_hard_guard_ok"
    except (KeyError, TypeError, ValueError):
        return _make_decision_view(
            symbol=symbol, ts=ts, action="hold", decision_ref=decision_ref,
            source_stage="llm_strategy_run", release=prompt_id, strategy=model_id,
            intent=None, reason_codes=("malformed_order",), rationale=rationale,
        )

    intent = OrderIntent(
        symbol=symbol,
        side=side,
        order_type=order_type,
        entry_ref=entry_ref,
        stop_loss=stop_loss,
        take_profit=take_profit,
        risk_pct=risk_pct,
        decision_ref=decision_ref,
        release=prompt_id,
        strategy=model_id,
        source_stage="llm_strategy_run",
        limit_price=limit_price,
        pending_timeout_min=timeout_min,
    )
    return _make_decision_view(
        symbol=symbol,
        ts=ts,
        action="enter",
        decision_ref=decision_ref,
        source_stage="llm_strategy_run",
        release=prompt_id,
        strategy=model_id,
        intent=intent,
        reason_codes=(ok_code,),
        rationale=rationale,
    )


class LLMDecisionSource:
    """DecisionSource reading persisted `llm_strategy_run` records with live hard-guard.

    Scans ``<DATA_ROOT>/<SYM>/llm_strategy_run/*.json`` newest-first with
    per-file ``(mtime_ns, size, ino)`` caching so 15s polling avoids reparsing
    every ~160 KB JSON file on disk.
    """

    def __init__(
        self,
        cfg: Optional[dict] = None,
        *,
        max_fee_r: Optional[float] = None,
        min_rr_gross: Optional[float] = None,
        min_rr_net: Optional[float] = None,
        mode: Optional[str] = None,
    ) -> None:
        self.cfg = cfg
        try:
            hg = load_hard_guard_config()
        except Exception:  # noqa: BLE001
            hg = DEFAULT_HARD_GUARD
        self.max_fee_r = float(hg.max_fee_r if max_fee_r is None else max_fee_r)
        self.min_rr_gross = float(hg.min_rr_gross if min_rr_gross is None else min_rr_gross)
        self.min_rr_net = float(hg.min_rr_net if min_rr_net is None else min_rr_net)
        self.mode = _normalize_mode(mode)
        self._micro_ms, self._macro_ms = _profile_bar_ms(cfg)
        self._cache_lock = threading.Lock()
        self._file_cache: OrderedDict[str, tuple[tuple[int, int, int], Optional[dict]]] = OrderedDict()
        self._dir_cache: dict[str, tuple[tuple[int, int], list[Path]]] = {}

    def _list_json_paths_cached(self, d: Path) -> list[Path]:
        key = str(d)
        try:
            st = d.stat()
            sig = (st.st_mtime_ns, st.st_ino)
        except OSError:
            with self._cache_lock:
                self._dir_cache.pop(key, None)
            return []
        with self._cache_lock:
            hit = self._dir_cache.get(key)
            if hit is not None and hit[0] == sig:
                return list(hit[1])
        paths = sorted(d.glob("*.json"), key=lambda p: p.name, reverse=True)
        with self._cache_lock:
            self._dir_cache[key] = (sig, paths)
        return list(paths)

    def _read_cached(self, path: Path) -> Optional[dict]:
        key = str(path)
        try:
            st = path.stat()
            sig = (st.st_mtime_ns, st.st_size, st.st_ino)
        except OSError:
            with self._cache_lock:
                self._file_cache.pop(key, None)
            return None
        with self._cache_lock:
            hit = self._file_cache.get(key)
            if hit is not None and hit[0] == sig:
                self._file_cache.move_to_end(key)
                return hit[1]
        rec = read_json(path, default=None)
        with self._cache_lock:
            self._file_cache[key] = (sig, rec)
            self._file_cache.move_to_end(key)
            while len(self._file_cache) > 512:
                self._file_cache.popitem(last=False)
        return rec

    def _iter_live_runs_newest_first(
        self,
        symbol: str,
        *,
        as_of: Optional[int] = None,
    ) -> Iterator[dict]:
        sym = symbol.upper()
        cfg = self.cfg or load_system_config()
        d = runner._run_dir(sym, cfg)
        if not d.is_dir():
            return
        paths = self._list_json_paths_cached(d)
        if not paths:
            return
        as_of_i = int(as_of) if as_of is not None else None

        ts_groups: list[tuple[int, list[Path]]] = []
        other_paths: list[Path] = []
        for p in paths:
            file_ts = _parse_ts_prefix_ms(p.name)
            if file_ts is None:
                other_paths.append(p)
            else:
                if ts_groups and ts_groups[-1][0] == file_ts:
                    ts_groups[-1][1].append(p)
                else:
                    ts_groups.append((file_ts, [p]))

        other_recs: list[dict] = []
        micro_ms = self._micro_ms
        for p in other_paths:
            rec = self._read_cached(p)
            if not isinstance(rec, dict) or rec.get("schema") != RUN_SCHEMA:
                continue
            if not _matches_live_transport(rec, self.mode):
                continue
            if as_of_i is not None and (int(rec.get("decision_as_of_ms") or 0) - micro_ms) > as_of_i:
                continue
            other_recs.append(rec)
        other_recs.sort(key=_rec_sort_key, reverse=True)
        other_idx = 0

        for file_ts, group_paths in ts_groups:
            if as_of_i is not None and (file_ts - micro_ms) > as_of_i:
                continue
            while other_idx < len(other_recs) and int(other_recs[other_idx].get("decision_as_of_ms") or 0) > file_ts:
                yield other_recs[other_idx]
                other_idx += 1
            batch: list[dict] = []
            for p in group_paths:
                rec = self._read_cached(p)
                if not isinstance(rec, dict) or rec.get("schema") != RUN_SCHEMA:
                    continue
                if not _matches_live_transport(rec, self.mode):
                    continue
                if as_of_i is not None and (int(rec.get("decision_as_of_ms") or 0) - micro_ms) > as_of_i:
                    continue
                batch.append(rec)
            while other_idx < len(other_recs) and int(other_recs[other_idx].get("decision_as_of_ms") or 0) == file_ts:
                batch.append(other_recs[other_idx])
                other_idx += 1
            if len(batch) > 1:
                batch.sort(key=_rec_sort_key, reverse=True)
            for rec in batch:
                yield rec

        while other_idx < len(other_recs):
            yield other_recs[other_idx]
            other_idx += 1

    def latest(self, symbol: str, *, as_of: Optional[int] = None, now_ms: Optional[int] = None) -> Optional[DecisionView]:
        for rec in self._iter_live_runs_newest_first(symbol, as_of=as_of):
            return record_to_decision_view(
                rec, max_fee_r=self.max_fee_r, min_rr_gross=self.min_rr_gross,
                min_rr_net=self.min_rr_net, micro_ms=self._micro_ms, now_ms=now_ms,
            )
        return None

    def latest_selected(self, symbol: str, as_of: Optional[int] = None, now_ms: Optional[int] = None) -> Optional[DecisionView]:
        """Most recent live_loop decision with a valid hard-guarded ENTER intent."""
        for rec in self._iter_live_runs_newest_first(symbol, as_of=as_of):
            view = record_to_decision_view(
                rec, max_fee_r=self.max_fee_r, min_rr_gross=self.min_rr_gross,
                min_rr_net=self.min_rr_net, micro_ms=self._micro_ms, now_ms=now_ms,
            )
            if view is not None and view.intent is not None:
                return view
        return None


_REAL_SUBPROCESS_RUN = subprocess.run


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
                res = refresh_via_warm_worker(sym, cfg, python_bin=py, timeout_seconds=timeout_seconds)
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
        proc = subprocess.run(
            [py, "-m", "src.stages.forecast", "refresh", "--symbol", sym],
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
        self.mode = _normalize_mode(mode)
        self.max_cutoff_retries = max(1, int(max_cutoff_retries))
        self._last_trigger_cutoff_ms: Optional[int] = None
        self._last_trigger_was_order: bool = False
        self._cooldown_seeded: bool = False
        self._cutoff_failures: dict[int, int] = {}

    def _active_gate_cfg(self) -> LightGateConfig:
        if self._gate_cfg_pinned:
            return self.gate_cfg
        try:
            self.gate_cfg = load_light_gate_config()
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

    def __call__(self, symbol: str, cfg: dict, ts: int, run_id: Optional[str] = None) -> dict:
        from src.stages.observation import ensure_observation
        from src.store.history import ensure_history

        sym = symbol.upper()
        ts = int(ts)
        micro_ms, macro_ms = _profile_bar_ms(cfg)
        cutoff_ms = ts + micro_ms
        run_id = run_id or current_context().get("run_id")

        # 1) Always keep history fresh FIRST so PaperBroker continues receiving micro bars
        #    while a position is open (otherwise Paper Live positions would never hit TP/SL).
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

        # 4) Seed cooldown from persisted live_loop runs (filtered by mode) on restart.
        if not self._cooldown_seeded and self._last_trigger_cutoff_ms is None:
            self._seed_cooldown(sym, cfg, as_of=ts)

        # 5) Outcome-aware cooldown check (scaled in macro bars from active timeframe profile):
        #    - Never re-run on the same (or older) macro cutoff even with fresh events.
        #    - After an active ORDER (LIMIT/MARKET): cooldown_macro_bars * macro_ms anchored to
        #      max(decision_cutoff_ms, latest_fill_or_exit_ms) so post-SL whipsaws cool off.
        #    - After HOLD / blocked order: hold_cooldown_macro_bars * macro_ms (default 2 macro bars),
        #      and fresh directional events (breakout / volume_surge) bypass immediately.
        gate_cfg = self._active_gate_cfg()
        order_cd_ms = gate_cfg.order_cooldown_ms(macro_ms)
        hold_cd_ms = gate_cfg.hold_cooldown_ms(macro_ms)
        hold_bypass = bool(getattr(gate_cfg, "hold_fresh_event_bypass", False))
        in_hold_cooldown = False

        def _record_early_cooldown(cooldown_kind: str) -> None:
            from src.evolution.telemetry import append_gate_event
            append_gate_event(
                sym,
                ts_ms=ts,
                cutoff_ms=cutoff_ms,
                outcome="cooldown",
                triggered=False,
                reasons=[],
                blocked_reason=f"cooldown:{cooldown_kind}",
                mode=self.mode,
                cooldown_kind=cooldown_kind,
                hold_cooldown_bypassed=False,
                cfg=cfg,
            )

        if self._last_trigger_cutoff_ms is not None:
            elapsed_ms = cutoff_ms - self._last_trigger_cutoff_ms
            if elapsed_ms <= 0:
                _record_early_cooldown("same_cutoff")
                log_event(_STAGE, "cycle_skipped", symbol=sym, run_id=run_id,
                          ts=ts, cutoff_ms=cutoff_ms, reason="light_gate_cooldown",
                          cooldown_kind="same_cutoff", macro_ms=macro_ms)
                return {"ts": ts, "cutoff_ms": cutoff_ms, "history": h, "skipped": "light_gate_cooldown"}
            if self._last_trigger_was_order:
                anchor_ms = self._last_trigger_cutoff_ms
                if callable(self.last_execution_ts_fn):
                    try:
                        exec_ts = self.last_execution_ts_fn()
                        if exec_ts is not None and int(exec_ts) > anchor_ms:
                            anchor_ms = int(exec_ts)
                    except Exception:  # noqa: BLE001
                        pass
                order_elapsed_ms = cutoff_ms - anchor_ms
                if order_cd_ms > 0 and order_elapsed_ms < order_cd_ms:
                    _record_early_cooldown("order")
                    log_event(_STAGE, "cycle_skipped", symbol=sym, run_id=run_id,
                              ts=ts, cutoff_ms=cutoff_ms, reason="light_gate_cooldown",
                              cooldown_kind="order", macro_ms=macro_ms, cooldown_ms=order_cd_ms)
                    return {"ts": ts, "cutoff_ms": cutoff_ms, "history": h, "skipped": "light_gate_cooldown"}
            elif hold_cd_ms > 0 and elapsed_ms < hold_cd_ms:
                if not hold_bypass:
                    _record_early_cooldown("hold")
                    log_event(_STAGE, "cycle_skipped", symbol=sym, run_id=run_id,
                              ts=ts, cutoff_ms=cutoff_ms, reason="light_gate_cooldown",
                              cooldown_kind="hold", macro_ms=macro_ms, cooldown_ms=hold_cd_ms)
                    return {"ts": ts, "cutoff_ms": cutoff_ms, "history": h, "skipped": "light_gate_cooldown"}
                in_hold_cooldown = True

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

        # 7) Refresh configured cross_assets peers (best-effort) before building Observation
        #    so ETH/SOL always see fresh BTC/XAUT instead of stale peer bars.
        for peer in _configured_cross_peers(sym, cfg):
            try:
                ensure_history(peer, cfg, start_ms=now - 3 * 86_400_000, end_ms=now, log=False, run_id=run_id)
            except Exception as exc:  # noqa: BLE001 - peer degrades to available=False
                log_event(_STAGE, "peer_history_warn", level="warn", symbol=sym,
                          peer=peer, run_id=run_id, ts=ts, error=str(exc)[:200])

        # 8) Build Step2 Observation at ts and evaluate deterministic Python Light Gate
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
            from src.evolution.telemetry import append_gate_event
            append_gate_event(
                sym,
                ts_ms=ts,
                cutoff_ms=cutoff_ms,
                outcome=outcome,
                triggered=bool(gate.triggered),
                reasons=list(gate.reasons),
                blocked_reason=gate.blocked_reason,
                micro_atr=micro_atr_val,
                micro_atr_pct=(gate.metrics or {}).get("micro_atr_pct"),
                close_price=micro_close_val,
                mode=self.mode,
                cooldown_kind=cooldown_kind,
                hold_cooldown_bypassed=bypassed,
                cfg=cfg,
            )

        if not gate.triggered:
            _record_gate("miss")
            log_event(_STAGE, "light_gate_miss", symbol=sym, run_id=run_id,
                      ts=ts, cutoff_ms=cutoff_ms,
                      blocked_reason=gate.blocked_reason,
                      atr_pct=(gate.metrics or {}).get("micro_atr_pct"))
            return {"ts": ts, "cutoff_ms": cutoff_ms, "history": h, "gate": gate_dict, "skipped": "light_gate"}

        if in_hold_cooldown and not (set(gate.reasons) & FRESH_EVENT_TRIGGERS):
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
            self._last_trigger_was_order = self._rec_produced_order(rec)
            self._cutoff_failures.pop(cutoff_ms, None)
        elif rec.get("status") in ("error", "invalid"):
            attempts = self._record_cutoff_failure(cutoff_ms)
            # Fail fast on HTTP 429 rate-limit or non-retryable 4xx/auth errors; only retry transient errors/truncations.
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
        }
        if retryable:
            out["retryable"] = True
        return out
