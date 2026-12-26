"""One-click, one-call LLM strategy research run.

This module writes only LLMStrategyRun records; explicit user-confirmed live
submission lives in live_submit.py.
"""
from __future__ import annotations

import asyncio
import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional

from src.pipeline.data import load_system_config
from src.pipeline.forecast.view import build_forecast_tool_view
from src.stages.observation import ensure_observation
from src.store.history import load_klines
from src.store.io import read_json, write_json
from src.store.keys import now_iso, ts_name
from src.store.paths import data_root_for
from src.utils.path_utils import resolve_project_root

from .client import (
    call_deepseek,
    call_llm,
    default_base_url_for,
    infer_provider,
    normalize_thinking,
)
from .contract import (
    MAX_VALID_FOR_HOURS, PROMPT_ID, RUN_SCHEMA, VALIDATOR_VERSION,
    load_llm_strategy_config,
)
from .input import build_llm_strategy_input, canonical_json, make_account_context, sha256_text
from .validation import check_live_hard_guard, compute_facts, size_proposal, validate_proposal

HOUR = 3_600_000
MICRO = 900_000
_RUN_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def load_prompt_text(cfg: dict) -> str:
    p = Path(resolve_project_root()) / cfg["prompt_path"]
    return p.read_text(encoding="utf-8")


def prompt_hash(text: str) -> str:
    return sha256_text(text)


def build_messages(prompt_text: str, input_payload: dict) -> list[dict[str, str]]:
    user = ("Frozen LLMStrategyInput/v1 follows. Use only this JSON as evidence.\n\n"
            + canonical_json(input_payload))
    return [{"role": "system", "content": prompt_text}, {"role": "user", "content": user}]


def _run_dir(symbol: str, cfg: dict) -> Path:
    return data_root_for(cfg) / str(symbol).upper() / "llm_strategy_run"


def _run_key(inp: dict, *, messages: list[dict], params: dict, prompt_hash_: str) -> str:
    key_obj = {
        "input_hash": inp["provenance"]["input_hash"],
        "prompt_hash": prompt_hash_,
        "request_hash": sha256_text(canonical_json({"messages": messages, "params": params})),
        "model": params.get("model"),
        "validator_version": VALIDATOR_VERSION,
    }
    return sha256_text(canonical_json(key_obj))


def build_call_plan(symbol: str, cfg: Optional[dict] = None, *,
                    include_forecast: bool = True,
                    risk_pct: float = 1.0, cap_usdt: Optional[float] = None,
                    expected_cutoff_ms: Optional[int] = None) -> dict:
    """Build the exact prompt/messages/params shared by API and chat_manual."""
    cfg = cfg or load_system_config()
    lcfg = load_llm_strategy_config()
    if expected_cutoff_ms is None and include_forecast:
        view, obs = prepare_run(symbol, cfg)
    else:
        view, obs = prepare_run(
            symbol, cfg,
            expected_cutoff_ms=expected_cutoff_ms,
            include_forecast=include_forecast,
        )
    if cap_usdt is None:
        raise ValueError("cap_usdt is required for a single-run LLM decision")
    account_context = make_account_context(risk_pct, cap_usdt)
    inp = build_llm_strategy_input(symbol, view, obs, cfg, include_forecast=include_forecast,
                                   account_context=account_context)
    prompt_text = load_prompt_text(lcfg)
    ph = prompt_hash(prompt_text)
    messages = build_messages(prompt_text, inp)
    model_id = str(lcfg.get("model") or "deepseek-flash")
    provider = infer_provider({"provider": lcfg.get("provider"), "model": model_id})
    params = {
        "provider": provider,
        "model": model_id,
        "temperature": float(lcfg.get("temperature", 0.0)),
        "thinking": normalize_thinking(lcfg.get("thinking")),
        "reasoning_effort": str(lcfg.get("reasoning_effort") or ""),
        "max_tokens": int(lcfg.get("max_output_tokens", 900)),
        "response_format": {"type": "json_object"},
        "timeout_seconds": int(lcfg.get("timeout_seconds", 180)),
        "base_url": str(lcfg.get("base_url") or default_base_url_for(provider)),
    }
    if lcfg.get("thinking_budget") is not None and str(lcfg.get("thinking_budget")).strip() != "":
        params["thinking_budget"] = int(lcfg["thinking_budget"])
    if lcfg.get("thinking_level") is not None and str(lcfg.get("thinking_level")).strip() != "":
        params["thinking_level"] = str(lcfg["thinking_level"]).strip()
    if lcfg.get("retry_503_delay_seconds") is not None and str(lcfg.get("retry_503_delay_seconds")).strip() != "":
        params["retry_503_delay_seconds"] = float(lcfg["retry_503_delay_seconds"])
    public_params = {k: v for k, v in params.items() if k != "base_url"}
    return {"input": inp, "messages": messages, "params": params,
            "prompt_hash": ph, "prompt_id": PROMPT_ID,
            "request_hash": sha256_text(canonical_json({"messages": messages, "params": public_params})),
            "provenance": {
                "observation_key": inp["provenance"].get("observation_key"),
                "forecast_keys": inp["provenance"].get("forecast_keys") or {},
            }}


def prepare_run(
    symbol: str,
    cfg: Optional[dict] = None,
    *,
    expected_cutoff_ms: Optional[int] = None,
    include_forecast: bool = True,
) -> tuple[dict, dict]:
    """Return a co-timed (ForecastView, raw Step2 Observation).

    This does not fetch. The HTTP route first runs the existing forecast
    refresh path, then this function ensures the exact Step2 snapshot exists.
    When ``include_forecast=False``, stored TimesFM forecast files are not required.
    """
    cfg = cfg or load_system_config()
    sym = str(symbol).upper()
    if not include_forecast:
        if expected_cutoff_ms is not None:
            cutoff = int(expected_cutoff_ms)
            bar_open_ms = cutoff - HOUR
            bars = load_klines(sym, "1h", cfg, start_ms=bar_open_ms, end_ms=bar_open_ms)
            if not bars or int(bars[-1].get("open_time") or -1) != bar_open_ms:
                raise ValueError(f"missing 1h bar at {bar_open_ms} for expected_cutoff_ms={cutoff}")
        else:
            bars = load_klines(sym, "1h", cfg)
            if not bars:
                raise ValueError(f"no 1h klines available for {sym}")
            bar_open_ms = int(bars[-1]["open_time"])
            cutoff = bar_open_ms + HOUR
        obs_ts = cutoff - MICRO
        obs = ensure_observation(sym, obs_ts, cfg)
        if not isinstance(obs, dict) or int(obs.get("ts") or -1) != obs_ts:
            raise ValueError("could not build the Step2 Observation at information cutoff")
        view = {
            "schema": "forecast_tool_view/v1",
            "symbol": sym,
            "read_only": True,
            "freshness": {
                "latest_1h_bar_ts_ms": bar_open_ms,
                "latest_forecast_as_of_ms": None,
                "forecast_information_cutoff_ms": cutoff,
                "lag_hours": 0.0,
                "is_latest": True,
            },
            "context": {"as_of_ts": obs_ts, "last_price": (obs.get("context") or {}).get("last_price")},
            "targets": [],
        }
        return view, obs

    view = build_forecast_tool_view(sym, cfg)
    f = view.get("freshness") or {}
    if not f.get("is_latest"):
        raise ValueError("forecast view is not aligned to the latest 1h bar")
    cutoff = int(f["forecast_information_cutoff_ms"])
    if expected_cutoff_ms is not None and cutoff != int(expected_cutoff_ms):
        raise ValueError(f"forecast cutoff {cutoff} does not match expected_cutoff_ms {int(expected_cutoff_ms)}")
    obs_ts = cutoff - MICRO
    obs = ensure_observation(sym, obs_ts, cfg)
    if not isinstance(obs, dict) or int(obs.get("ts") or -1) != obs_ts:
        raise ValueError("could not build the Step2 Observation at information cutoff")
    # rebuild the view after ensuring context exists (context may be independent)
    view = build_forecast_tool_view(sym, cfg)
    if ((view.get("freshness") or {}).get("forecast_information_cutoff_ms")) != cutoff:
        raise ValueError("forecast cutoff changed while preparing the run")
    return view, obs


def _write_record(symbol: str, cfg: dict, record: dict) -> Path:
    d = _run_dir(symbol, cfg)
    d.mkdir(parents=True, exist_ok=True)
    path = d / (ts_name(record["decision_as_of_ms"]) + "_" + record["run_id"] + ".json")
    write_json(path, record)
    return path


def read_latest_run(symbol: str, cfg: Optional[dict] = None) -> Optional[dict]:
    cfg = cfg or load_system_config()
    runs = list_runs(symbol, cfg)
    return runs[-1] if runs else None


def list_runs(symbol: str, cfg: Optional[dict] = None) -> list[dict]:
    """All valid LLMStrategyRun records for a symbol, oldest decision first.

    File mtime is save/import time, not decision time: importing an old chat
    request must not make it the latest decision.
    """
    cfg = cfg or load_system_config()
    d = _run_dir(symbol, cfg)
    if not d.is_dir():
        return []
    out = []
    for p in d.glob("*.json"):
        rec = read_json(p, default=None)
        if isinstance(rec, dict) and rec.get("schema") == RUN_SCHEMA:
            out.append(rec)
    out.sort(key=lambda r: (
        int(r.get("decision_as_of_ms") or 0),
        str(r.get("created_at") or ""),
        str(r.get("run_id") or ""),
    ))
    return out


def read_run(symbol: str, run_id: str, cfg: Optional[dict] = None) -> Optional[dict]:
    rid = str(run_id or "")
    if not _RUN_ID_RE.fullmatch(rid):
        return None
    cfg = cfg or load_system_config()
    d = _run_dir(symbol, cfg)
    for p in d.glob("*_" + rid + ".json"):
        rec = read_json(p, default=None)
        if isinstance(rec, dict) and rec.get("schema") == RUN_SCHEMA and rec.get("run_id") == rid:
            return rec
    return None


def build_run_record(symbol: str, plan: dict, *, run_id: str,
                     transport: Optional[dict] = None) -> dict:
    """Build the shared LLMStrategyRun envelope (response is added later)."""
    inp = plan["input"]
    params = plan["params"]
    public_params = {k: v for k, v in params.items() if k != "base_url"}
    try:
        from src.evolution.telemetry import config_fingerprint
        cfg_fp = config_fingerprint()
    except Exception:  # noqa: BLE001
        cfg_fp = None
    return {
        "schema": RUN_SCHEMA,
        "run_id": run_id,
        "created_at": now_iso(),
        "symbol": str(symbol).upper(),
        "decision_as_of_ms": inp["decision_as_of_ms"],
        "information_cutoff_ms": inp["information_cutoff_ms"],
        "read_only": True,
        "config_fingerprint": cfg_fp,
        "model": {"id": params["model"], "temperature": params["temperature"]},
        "prompt_id": plan.get("prompt_id") or PROMPT_ID,
        "prompt_hash": plan["prompt_hash"],
        "input_hash": inp["provenance"]["input_hash"],
        "request_hash": plan["request_hash"],
        "provenance": plan.get("provenance") or {
            "observation_key": inp["provenance"].get("observation_key"),
            "forecast_keys": inp["provenance"].get("forecast_keys") or {},
        },
        "input": inp,
        "request": {"messages": plan["messages"], "params": public_params},
        "transport": transport or {"kind": "api"},
    }


def finalize_model_response(symbol: str, record: dict, content, *,
                            meta: Optional[dict] = None,
                            runtime_ms: Optional[int] = None) -> dict:
    """Parse/validate/annotate any transport's raw response identically."""
    meta = meta or {}
    if not isinstance(content, str):
        content = "" if content is None else str(content)
    record["response"] = {
        "raw_text": content,
        "reasoning_text": meta.get("reasoning_content"),
        "finish_reason": meta.get("finish_reason"),
        "usage": meta.get("usage"),
        "response_id": meta.get("response_id"),
        "latency_ms": meta.get("latency_ms"),
    }
    inp = record["input"]
    try:
        parsed = json.loads(content.strip())
    except Exception as exc:
        record["status"] = "invalid"
        record["validation"] = {"valid": False, "errors": [f"invalid JSON: {exc}"],
                                "validator_version": VALIDATOR_VERSION}
        record["decision"] = None
        record["facts"] = None
        record["sizing"] = None
        record["runtime_ms"] = runtime_ms
        return record

    val = validate_proposal(parsed, inp["reference_price"])
    record["validation"] = val
    record["decision"] = parsed
    # Validation is advisory: keep the ticket/facts/sizing available for a
    # parseable LIMIT even when structural checks warn. Missing or non-numeric
    # order fields still cannot produce an executable ticket.
    if isinstance(parsed, dict):
        try:
            record["facts"] = compute_facts(inp, parsed)
        except (KeyError, TypeError, ValueError, ZeroDivisionError) as exc:
            record["facts"] = None
            record["annotation_error"] = f"facts: {type(exc).__name__}: {str(exc)[:300]}"
        try:
            record["sizing"] = size_proposal(symbol, inp, parsed)
        except (KeyError, TypeError, ValueError, ZeroDivisionError) as exc:
            record["sizing"] = None
            record["annotation_error"] = f"sizing: {type(exc).__name__}: {str(exc)[:300]}"
    else:
        record["facts"] = None
        record["sizing"] = None
    record["hard_guard"] = check_live_hard_guard(
        inp, parsed, record.get("facts"), record.get("sizing"),
    ) if isinstance(parsed, dict) else {"allowed": False, "blocks": ["decision_not_object"]}
    record["status"] = "ok" if val["valid"] else "invalid"
    record["runtime_ms"] = runtime_ms
    return record


def run_single_llm_strategy(
    symbol: str,
    cfg: Optional[dict] = None,
    *,
    llm_call: Optional[Callable[[list[dict], dict], dict]] = None,
    include_forecast: bool = True,
    risk_pct: float = 1.0,
    cap_usdt: Optional[float] = None,
    transport_kind: str = "api",
    transport_mode: Optional[str] = None,
    light_gate: Optional[dict] = None,
    expected_cutoff_ms: Optional[int] = None,
) -> dict:
    """Build input, make exactly one call, validate, annotate, persist.

    Caller should first make sure Step1/Step2/Step2F are current (the dashboard
    route does this through the existing refresh path). Errors are persisted as
    a record with status=error/invalid; no proposal is silently rewritten.
    """
    cfg = cfg or load_system_config()
    plan = build_call_plan(
        symbol, cfg,
        include_forecast=include_forecast,
        risk_pct=risk_pct,
        cap_usdt=cap_usdt,
        expected_cutoff_ms=expected_cutoff_ms,
    )
    inp = plan["input"]
    if expected_cutoff_ms is not None and int(inp.get("decision_as_of_ms") or 0) != int(expected_cutoff_ms):
        raise ValueError(
            f"prepared decision_as_of_ms {inp.get('decision_as_of_ms')} != expected_cutoff_ms {int(expected_cutoff_ms)}"
        )
    messages = plan["messages"]
    params = plan["params"]
    key_params = {k: v for k, v in params.items() if k != "base_url"}
    if transport_kind != "api":
        # Separate identity per transport so Tools runs and LiveLoop runs never alias.
        key_params = {**key_params, "transport_kind": transport_kind}
    if transport_mode:
        # Separate Paper Live vs Real Live so they never share run_id / cooldown cache.
        key_params = {**key_params, "transport_mode": str(transport_mode)}
    run_key = _run_key(inp, messages=messages, params=key_params,
                       prompt_hash_=plan["prompt_hash"])
    run_id = run_key[:16]
    path = _run_dir(symbol, cfg) / (ts_name(inp["decision_as_of_ms"]) + "_" + run_id + ".json")
    existing = read_json(path, default=None)
    # Reuse a cached decision, but never a cached provider error (429/503/timeout):
    # a retry for the same cutoff must actually call the provider again.
    if (isinstance(existing, dict) and existing.get("schema") == RUN_SCHEMA
            and existing.get("status") != "error"):
        return existing

    transport: dict[str, Any] = {"kind": transport_kind}
    if transport_mode:
        transport["mode"] = str(transport_mode)
    record = build_run_record(symbol, plan, run_id=run_id, transport=transport)
    if light_gate is not None:
        record["light_gate"] = light_gate
    started = time.monotonic()
    try:
        call = llm_call or call_llm
        call_params: dict[str, Any] = {
            "provider": params.get("provider"),
            "base_url": params["base_url"],
            "model": params["model"],
            "temperature": params["temperature"],
            "thinking": params.get("thinking"),
            "reasoning_effort": params.get("reasoning_effort"),
            "max_tokens": params["max_tokens"],
            "timeout_seconds": params["timeout_seconds"],
        }
        for opt_key in ("thinking_budget", "thinking_level", "retry_503_delay_seconds"):
            if opt_key in params:
                call_params[opt_key] = params[opt_key]
        res = call(messages, call_params)
    except Exception as exc:  # provider/service error
        record["status"] = "error"
        record["error"] = f"{type(exc).__name__}: {str(exc)[:3000]}"
        record["validation"] = {"valid": False, "errors": [], "validator_version": VALIDATOR_VERSION}
        record["decision"] = None
        record["facts"] = None
        record["sizing"] = None
        record["runtime_ms"] = int((time.monotonic() - started) * 1000)
        _write_record(symbol, cfg, record)
        return record

    content = res.get("content") if isinstance(res, dict) else res
    meta = {"reasoning_content": res.get("reasoning_content") if isinstance(res, dict) else None,
            "finish_reason": res.get("finish_reason") if isinstance(res, dict) else None,
            "usage": res.get("usage") if isinstance(res, dict) else {},
            "response_id": res.get("response_id") if isinstance(res, dict) else None,
            "latency_ms": res.get("latency_ms") if isinstance(res, dict) else None}
    finalize_model_response(symbol, record, content, meta=meta,
                            runtime_ms=int((time.monotonic() - started) * 1000))
    _write_record(symbol, cfg, record)
    return record
