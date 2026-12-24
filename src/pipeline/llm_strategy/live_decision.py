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

import os
import subprocess
import threading
import time
from typing import Callable, Optional

from src.execution.decision_sources import DecisionView
from src.execution.intents import OrderIntent
from src.pipeline.data import load_system_config
from src.utils.run_log import current_context, log_event

from . import runner
from .light_gate import DEFAULT_LIGHT_GATE, LightGateConfig, evaluate_light_gate
from .validation import check_live_hard_guard

HOUR = 3_600_000
MICRO = 900_000
_STAGE = "llm_live"
_FORECAST_LOCK = threading.Lock()
# Only records produced by the automated LiveLoop cycle are executable by LiveLoop.
# Manual Tools runs (api / chat_manual) live in the same directory but must never be
# auto-executed (they have their own user-confirmed OTOCO path).
LIVE_TRANSPORT_KIND = "live_loop"


def record_to_decision_view(
    record: dict,
    *,
    max_fee_r: float = 0.25,
    min_rr_gross: float = 1.0,
) -> Optional[DecisionView]:
    """Convert one `llm_strategy_run/v1` record into a `DecisionView` with live hard-guard."""
    if not isinstance(record, dict):
        return None
    symbol = str(record.get("symbol") or "").upper()
    run_id = str(record.get("run_id") or "")
    cutoff_ms = int(record.get("decision_as_of_ms") or 0)
    if not symbol or not run_id or cutoff_ms <= 0:
        return None
    # Align DecisionView.ts with canonical bar open_time (cutoff_ms - 15m), matching
    # StrategyDecisionSource / PortfolioDecisionSource and ExecutionRunner.on_bar(as_of=bar.open_time).
    ts = cutoff_ms - MICRO if cutoff_ms > MICRO else cutoff_ms

    model_id = str((record.get("model") or {}).get("id") or "llm")
    prompt_id = str(record.get("prompt_id") or "llm_strategy")
    decision_ref = f"llm_strategy_run:{run_id}"
    status = str(record.get("status") or "")
    dec = record.get("decision") or {}
    action_raw = str(dec.get("action") or "").upper()

    if status != "ok":
        reason = f"llm_{status or 'error'}"
        return DecisionView(
            symbol=symbol, ts=ts, action="hold", decision_ref=decision_ref,
            source_stage="llm_strategy_run", release=prompt_id, strategy=model_id,
            intent=None, reason_codes=(reason,),
        )

    if action_raw not in ("LIMIT", "MARKET"):
        return DecisionView(
            symbol=symbol, ts=ts, action="hold", decision_ref=decision_ref,
            source_stage="llm_strategy_run", release=prompt_id, strategy=model_id,
            intent=None, reason_codes=("llm_hold",),
        )

    guard = check_live_hard_guard(
        record.get("input") or {},
        dec,
        record.get("facts"),
        record.get("sizing"),
        max_fee_r=max_fee_r,
        min_rr_gross=min_rr_gross,
    )
    if not guard["allowed"]:
        reasons = tuple("hard_guard:" + str(b) for b in (guard.get("blocks") or ()))
        return DecisionView(
            symbol=symbol, ts=ts, action="hold", decision_ref=decision_ref,
            source_stage="llm_strategy_run", release=prompt_id, strategy=model_id,
            intent=None, reason_codes=reasons or ("hard_guard:blocked",),
        )

    order = dec.get("order") or {}
    side = str(order.get("side") or "").upper()
    if side not in ("LONG", "SHORT"):
        return DecisionView(
            symbol=symbol, ts=ts, action="hold", decision_ref=decision_ref,
            source_stage="llm_strategy_run", release=prompt_id, strategy=model_id,
            intent=None, reason_codes=("invalid_side",),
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
            valid_hours = int(order["valid_for_hours"])
            timeout_min = max(60, valid_hours * 60)
            ok_code = "llm_limit_hard_guard_ok"
        else:
            order_type = "market"
            limit_price = None
            timeout_min = 0
            ok_code = "llm_market_hard_guard_ok"
    except (KeyError, TypeError, ValueError):
        return DecisionView(
            symbol=symbol, ts=ts, action="hold", decision_ref=decision_ref,
            source_stage="llm_strategy_run", release=prompt_id, strategy=model_id,
            intent=None, reason_codes=("malformed_order",),
        )

    intent = OrderIntent(
        symbol=symbol,
        side=side,
        order_type=order_type,
        entry_ref=ref_price,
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
    return DecisionView(
        symbol=symbol,
        ts=ts,
        action="enter",
        decision_ref=decision_ref,
        source_stage="llm_strategy_run",
        release=prompt_id,
        strategy=model_id,
        intent=intent,
        reason_codes=(ok_code,),
    )


class LLMDecisionSource:
    """DecisionSource reading persisted `llm_strategy_run` records with live hard-guard."""

    def __init__(
        self,
        cfg: Optional[dict] = None,
        *,
        max_fee_r: float = 0.25,
        min_rr_gross: float = 1.0,
    ) -> None:
        self.cfg = cfg
        self.max_fee_r = float(max_fee_r)
        self.min_rr_gross = float(min_rr_gross)

    def latest(self, symbol: str, *, as_of: Optional[int] = None) -> Optional[DecisionView]:
        sym = symbol.upper()
        runs = [r for r in runner.list_runs(sym, self.cfg)
                if (r.get("transport") or {}).get("kind") == LIVE_TRANSPORT_KIND]
        if not runs:
            return None
        if as_of is not None:
            runs = [
                r for r in runs
                if (int(r.get("decision_as_of_ms") or 0) - MICRO) <= int(as_of)
            ]
            if not runs:
                return None
        return record_to_decision_view(
            runs[-1], max_fee_r=self.max_fee_r, min_rr_gross=self.min_rr_gross,
        )


def _refresh_forecast_subprocess(symbol: str, cfg: dict, *, timeout_seconds: int = 300) -> dict:
    """Refresh TimesFM forecast via the configured `.venv-forecast` Python subprocess.

    Serialized with `_FORECAST_LOCK` so multiple live symbols (BTC/ETH/SOL/XAUT)
    never contend for MLX/GPU memory simultaneously.
    """
    from src.pipeline.forecast.ondemand import forecast_python
    from src.pipeline.forecast.view import build_forecast_tool_view
    from src.utils.path_utils import resolve_project_root

    sym = symbol.upper()
    with _FORECAST_LOCK:
        cur = build_forecast_tool_view(sym, cfg)
        if (cur.get("freshness") or {}).get("is_latest"):
            return {"status": "already_latest", "symbol": sym}
        py = forecast_python()
        if not py:
            raise RuntimeError("TimesFM runtime not configured (.venv-forecast missing)")
        env = os.environ.copy()
        root_override = (cfg.get("data") or {}).get("root")
        if root_override:
            env["DATA_ROOT"] = str(root_override)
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
        return {"status": "refreshed", "symbol": sym}


class LLMLiveCycle:
    """Stateful per-symbol 1h Light Gate -> TimesFM -> LLM cycle callable for LiveLoop."""

    def __init__(
        self,
        *,
        gate_cfg: LightGateConfig = DEFAULT_LIGHT_GATE,
        has_open_position_fn: Optional[Callable[[], bool]] = None,
        risk_pct_fn: Optional[Callable[[], float]] = None,
        cap_usdt_fn: Optional[Callable[[], float]] = None,
        include_forecast: bool = True,
        llm_call: Optional[Callable[[list[dict], dict], dict]] = None,
        refresh_forecast_fn: Optional[Callable[[str, dict], dict]] = None,
    ) -> None:
        self.gate_cfg = gate_cfg
        self.has_open_position_fn = has_open_position_fn
        self.risk_pct_fn = risk_pct_fn
        self.cap_usdt_fn = cap_usdt_fn
        self.include_forecast = bool(include_forecast)
        self.llm_call = llm_call
        self.refresh_forecast_fn = refresh_forecast_fn
        self._last_trigger_cutoff_ms: Optional[int] = None

    def __call__(self, symbol: str, cfg: dict, ts: int, run_id: Optional[str] = None) -> dict:
        from src.stages import observation as obs_stage
        from src.stages.observation import ensure_observation
        from src.store.history import ensure_history

        sym = symbol.upper()
        ts = int(ts)
        cutoff_ms = ts + MICRO
        run_id = run_id or current_context().get("run_id")

        # 1) Always keep history fresh FIRST so PaperBroker continues receiving 15m bars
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

        # 3) Only evaluate Light Gate + LLM on closed 1h macro boundaries.
        if cutoff_ms % HOUR != 0:
            return {"ts": ts, "cutoff_ms": cutoff_ms, "history": h, "skipped": "not_hourly_boundary"}

        # 4) Seed cooldown from persisted live_loop runs on restart so restarts don't bypass cooldown.
        if self._last_trigger_cutoff_ms is None:
            prev_ok = [
                int(r.get("decision_as_of_ms") or 0)
                for r in runner.list_runs(sym, cfg)
                if (r.get("transport") or {}).get("kind") == LIVE_TRANSPORT_KIND
                and r.get("status") == "ok"
            ]
            if prev_ok:
                self._last_trigger_cutoff_ms = max(prev_ok)

        # 5) Cooldown check before observation/forecast
        cooldown_ms = int(self.gate_cfg.cooldown_hours) * HOUR
        if self._last_trigger_cutoff_ms is not None and (cutoff_ms - self._last_trigger_cutoff_ms) < cooldown_ms:
            log_event(_STAGE, "cycle_skipped", symbol=sym, run_id=run_id,
                      ts=ts, cutoff_ms=cutoff_ms, reason="light_gate_cooldown")
            return {"ts": ts, "cutoff_ms": cutoff_ms, "history": h, "skipped": "light_gate_cooldown"}

        # 4) Build Step2 Observation at ts and evaluate deterministic Python Light Gate
        obs = ensure_observation(sym, ts, cfg)
        if not isinstance(obs, dict):
            log_event(_STAGE, "cycle_skipped", level="warn", symbol=sym, run_id=run_id,
                      ts=ts, cutoff_ms=cutoff_ms, reason="missing_observation")
            return {"ts": ts, "cutoff_ms": cutoff_ms, "history": h, "skipped": "missing_observation"}
        gate = evaluate_light_gate(obs, self.gate_cfg)
        gate_dict = gate.to_dict()
        if not gate.triggered:
            log_event(_STAGE, "light_gate_miss", symbol=sym, run_id=run_id,
                      ts=ts, cutoff_ms=cutoff_ms,
                      blocked_reason=gate.blocked_reason,
                      atr_pct=(gate.metrics or {}).get("micro_atr_pct"))
            return {"ts": ts, "cutoff_ms": cutoff_ms, "history": h, "gate": gate_dict, "skipped": "light_gate"}

        log_event(_STAGE, "light_gate_hit", symbol=sym, run_id=run_id,
                  ts=ts, cutoff_ms=cutoff_ms,
                  gate_triggers=list(gate.reasons),
                  atr_pct=(gate.metrics or {}).get("micro_atr_pct"))

        # 5) Gate triggered: refresh TimesFM forecast (if enabled) and call LLM once.
        fc_res = None
        if self.include_forecast:
            refresh_fn = self.refresh_forecast_fn or _refresh_forecast_subprocess
            fc_res = refresh_fn(sym, cfg)

        risk_pct = float(self.risk_pct_fn()) if callable(self.risk_pct_fn) else 1.0
        cap_usdt = float(self.cap_usdt_fn()) if callable(self.cap_usdt_fn) else 500.0
        if cap_usdt <= 0:
            cap_usdt = 500.0

        rec = runner.run_single_llm_strategy(
            sym, cfg,
            llm_call=self.llm_call,
            include_forecast=self.include_forecast,
            risk_pct=risk_pct,
            cap_usdt=cap_usdt,
            transport_kind=LIVE_TRANSPORT_KIND,
            light_gate=gate_dict,
        )
        # Only arm cooldown when the LLM call actually produced a valid decision (not transient 429/503).
        if rec.get("status") == "ok":
            self._last_trigger_cutoff_ms = cutoff_ms
        log_event(
            _STAGE, "llm_cycle_done",
            level=(None if rec.get("status") == "ok" else "warn"),
            symbol=sym, run_id=run_id, ts=ts, cutoff_ms=cutoff_ms,
            llm_run_id=rec.get("run_id"), status=rec.get("status"),
            action=(rec.get("decision") or {}).get("action"),
            gate_triggers=list(gate.reasons),
            error=str(rec.get("error") or "")[:200] or None,
        )
        return {
            "ts": ts,
            "cutoff_ms": cutoff_ms,
            "history": h,
            "gate": gate_dict,
            "forecast": fc_res,
            "llm_run_id": rec.get("run_id"),
            "status": rec.get("status"),
        }
