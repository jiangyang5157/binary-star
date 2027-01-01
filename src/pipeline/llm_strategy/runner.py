"""One-click, one-call LLM strategy research run.

This module writes only LLMStrategyRun records; explicit user-confirmed live
submission lives in live_submit.py.
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any, Callable, Optional

from src.pipeline import profile as _profile
from src.pipeline.data import load_system_config
from src.pipeline.forecast.view import build_forecast_tool_view
from src.stages.observation import ensure_observation
from src.store.history import load_klines
from src.store.io import read_json, scan_json_dir, write_json
from src.store.keys import now_iso, ts_name
from src.store.paths import data_root_for
from src.utils.path_utils import resolve_project_root

from .client import (
    call_llm,
    default_base_url_for,
    infer_provider,
    normalize_thinking,
)
from .contract import (
    PROMPT_ID, RUN_SCHEMA, VALIDATOR_VERSION,
    load_llm_strategy_config,
)
from .input import (
    DEFAULT_PAYLOAD_PROFILE,
    _resolve_profile_tfs,
    build_llm_prompt_payload,
    build_llm_strategy_input,
    canonical_json,
    htf_label_for_macro,
    make_account_context,
    normalize_payload_profile,
    sha256_text,
)
from .validation import (
    MAX_VALID_FOR_HOURS,
    _resolve_hard_guard,
    _resolve_macro_ms,
    check_live_hard_guard,
    compute_facts,
    size_proposal,
    validate_proposal,
)

HOUR = 3_600_000
MICRO = 900_000
_RUN_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_CODE_FENCE_RE = re.compile(r"^\s*```(?:json)?\s*\n?(.*?)\n?\s*```\s*$", re.DOTALL | re.IGNORECASE)
_TRUNCATED_FINISH_REASONS = frozenset({"MAX_TOKENS", "LENGTH"})


def _strip_json_fences(text: str) -> str:
    s = text.strip()
    m = _CODE_FENCE_RE.match(s)
    return m.group(1).strip() if m else s


def _reject_json_constant(val: str) -> Any:
    raise ValueError(f"non-finite JSON constant not allowed: {val}")


def _sanitize_public_params(params: dict) -> dict:
    """Strip transport URLs and internal fallback config consistently with request_hash."""
    return {k: v for k, v in (params or {}).items() if k not in ("base_url", "fallback")}


def render_prompt_text(
    raw_text: str,
    *,
    cfg: Optional[dict] = None,
    lcfg: Optional[dict] = None,
    input_payload: Optional[dict] = None,
) -> str:
    """Render parameterized ``{{var}}`` placeholders in a prompt template from active runtime config.

    Static prompts without ``{{`` placeholders (such as ``llm_strategy_v1.md`` and ``llm_strategy_v2.md``)
    pass through byte-for-byte unchanged.
    """
    if "{{" not in raw_text:
        return raw_text
    from src.execution.exit_policies import load_one_shot_exit_config
    from src.pipeline import profile as _profile
    from src.pipeline.forecast.view import view_targets_for_cfg
    from .contract import normalize_decision_posture
    from .validation import load_hard_guard_config, parse_hard_guard_config

    eff_cfg = cfg or load_system_config()
    eff_pid = _profile.profile_id_of(eff_cfg)
    micro_tf, _micro_ms, macro_tf, macro_ms = _resolve_profile_tfs(eff_cfg)
    htf_tf = htf_label_for_macro(macro_ms)
    hg_cfg = (
        parse_hard_guard_config(lcfg)
        if isinstance(lcfg, dict) and lcfg.get("hard_guard") is not None
        else load_hard_guard_config(profile_id=eff_pid)
    )
    os_cfg = load_one_shot_exit_config(profile_id=eff_pid)
    raw_posture = (
        lcfg.get("decision_posture")
        if isinstance(lcfg, dict) and lcfg.get("decision_posture") is not None
        else load_llm_strategy_config(profile_id=eff_pid).get("decision_posture")
    )
    posture = normalize_decision_posture(raw_posture)
    if posture == "strict":
        decision_posture_text = (
            "No strategy, template, or direction is prescribed; treat `long` and `short`, and\n"
            "`HOLD`, `LIMIT`, and `MARKET`, with complete symmetry. This snapshot passed a\n"
            "deterministic volatility and market-event pre-filter, which is only a wake-up screen\n"
            "and not a signal to trade: `HOLD` is the right decision whenever structure, trend,\n"
            "or reward-to-risk is unclear, choppy, or conflicted across timeframes. Emit `LIMIT`\n"
            "or `MARKET` only when the evidence presents a clear, asymmetric setup with well-defined\n"
            "structural invalidation."
        )
    else:
        decision_posture_text = (
            "No strategy, template, or direction is prescribed; treat `long` and `short` with complete\n"
            "symmetry. This snapshot already passed a deterministic volatility and market-event\n"
            "pre-filter: choose `HOLD` when direction is genuinely unclear or reward-to-risk is poor,\n"
            "and emit `LIMIT` or `MARKET` whenever structure, trend/momentum, and key levels present\n"
            "a clean, asymmetric trade—do not wait for perfection (healthy pullbacks into support in an\n"
            "uptrend naturally show soft short-term micro momentum, and real breakouts naturally show\n"
            "elevated RSI). When `regime.cross_timeframe.trend_alignment` is `conflict`, prefer `HOLD`\n"
            "unless clear structural reversal or exhaustion aligns across multiple signals."
        )

    valid_min_h = max(1, int(round(macro_ms / HOUR)))
    valid_max_h = max(valid_min_h, int(round(hg_cfg.max_limit_valid_hours(macro_ms))))
    typ_min_h = max(valid_min_h, 4 * valid_min_h)
    typ_max_h = min(valid_max_h, 12 * valid_min_h)

    fc_targets: list[str] = []
    if isinstance(input_payload, dict):
        raw_t = ((input_payload.get("forecast") or {}).get("targets")) or []
        if isinstance(raw_t, dict):
            fc_targets = [str(k) for k in raw_t.keys() if k]
        elif isinstance(raw_t, list):
            fc_targets = [str(t.get("target_id")) for t in raw_t if isinstance(t, dict) and t.get("target_id")]
    if not fc_targets:
        fc_targets = list(view_targets_for_cfg(eff_cfg))
    range_targets = [t for t in fc_targets if t.startswith("range_")]
    stop_range_target = "range_24h" if "range_24h" in range_targets else (range_targets[0] if range_targets else "range_24h")
    tp_range_target = range_targets[-1] if range_targets else "range_72h"
    fc_list_md = ", ".join(f"`{t}`" for t in fc_targets)

    if os_cfg.enabled and os_cfg.partial_frac > 0:
        p_pct = int(round(os_cfg.partial_frac * 100))
        r_pct = max(0, 100 - p_pct)
        one_shot_rule = (
            f"At `+{os_cfg.trigger_r:.1f}R` unrealized profit, {p_pct}% of the position is closed at market to lock profit, "
            f"stop-loss is moved to `+{os_cfg.be_offset_r:.2f}R` (fee-covered breakeven), and the remaining {r_pct}% runner "
            f"targets `max(take_profit, {os_cfg.min_runner_tp_r:.1f}R)`."
        )
        one_shot_guidance = (
            f"Verify that the `+{os_cfg.trigger_r:.1f}R` milestone has clean structural room before major opposing "
            f"S/R walls, and favor clean `>= {os_cfg.min_runner_tp_r:.1f}R` structural targets when supported by levels "
            "and `forecast` range rather than cramped scalps."
        )
        one_shot_rationale_clause = (
            f", and (2) why the `+{os_cfg.trigger_r:.1f}R` milestone has clean room before opposing S/R walls"
        )
    elif os_cfg.enabled:
        one_shot_rule = (
            f"At `+{os_cfg.trigger_r:.1f}R` unrealized profit, stop-loss is moved to `+{os_cfg.be_offset_r:.2f}R` "
            "(fee-covered breakeven) while holding 100% of the position to `take_profit`."
        )
        one_shot_guidance = (
            f"Verify that the `+{os_cfg.trigger_r:.1f}R` breakeven trigger has clean structural room before major opposing "
            "S/R walls."
        )
        one_shot_rationale_clause = (
            f", and (2) why the `+{os_cfg.trigger_r:.1f}R` breakeven milestone has clean room before opposing S/R walls"
        )
    else:
        one_shot_rule = "Positions use fixed SL/TP OCO only (no partial take-profit or automated breakeven move)."
        one_shot_guidance = (
            "Ensure the path from entry to `take_profit` has clean structural room before major opposing S/R walls."
        )
        one_shot_rationale_clause = (
            ", and (2) why the chosen entry type (`LIMIT` vs `MARKET`) and path to `take_profit` fit the nearby structure"
        )

    values = {
        "decision_posture": decision_posture_text,
        "micro_tf": micro_tf,
        "macro_tf": macro_tf,
        "htf_tf": htf_tf,
        "valid_min_hours": str(valid_min_h),
        "valid_max_hours": str(valid_max_h),
        "valid_typical_min_hours": str(typ_min_h),
        "valid_typical_max_hours": str(typ_max_h),
        "forecast_target_list": fc_list_md,
        "stop_range_target": stop_range_target,
        "tp_range_target": tp_range_target,
        "hard_guard_max_fee_r": f"{hg_cfg.max_fee_r:g}",
        "hard_guard_min_rr_gross": f"{hg_cfg.min_rr_gross:.1f}" if float(hg_cfg.min_rr_gross).is_integer() else f"{hg_cfg.min_rr_gross:g}",
        "hard_guard_min_rr_net": f"{hg_cfg.min_rr_net:g}",
        "hard_guard_max_stop_pct": f"{hg_cfg.max_stop_distance_pct:g}%",
        "hard_guard_max_limit_pct": f"{hg_cfg.max_limit_distance_pct:g}%",
        "one_shot_rule": one_shot_rule,
        "one_shot_guidance": one_shot_guidance,
        "one_shot_rationale_clause": one_shot_rationale_clause,
    }

    def _sub(match: re.Match[str]) -> str:
        key = match.group(1).strip()
        if key not in values:
            raise ValueError(f"unknown prompt template placeholder: {{{{{key}}}}}")
        return values[key]

    return re.sub(r"\{\{\s*([a-zA-Z0-9_]+)\s*\}\}", _sub, raw_text)


def load_prompt_text(
    lcfg: dict,
    *,
    cfg: Optional[dict] = None,
    input_payload: Optional[dict] = None,
) -> str:
    p = Path(resolve_project_root()) / lcfg["prompt_path"]
    raw = p.read_text(encoding="utf-8")
    return render_prompt_text(raw, cfg=cfg, lcfg=lcfg, input_payload=input_payload)


def prompt_hash(text: str) -> str:
    return sha256_text(text)


def build_messages(
    prompt_text: str,
    input_payload: dict,
    *,
    payload_profile: str = DEFAULT_PAYLOAD_PROFILE,
) -> list[dict[str, str]]:
    compact = build_llm_prompt_payload(input_payload, profile=payload_profile)
    user = ("Frozen LLMStrategyInput/v1 follows. Use only this JSON as evidence.\n\n"
            + canonical_json(compact))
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
                    expected_cutoff_ms: Optional[int] = None,
                    open_orders: int = 0) -> dict:
    """Build the exact prompt/messages/params shared by API and chat_manual."""
    cfg = cfg or load_system_config()
    from src.execution.protocols import accepts_kwarg
    lcfg = (
        load_llm_strategy_config(profile_id=_profile.profile_id_of(cfg))
        if accepts_kwarg(load_llm_strategy_config, "profile_id")
        else load_llm_strategy_config()
    )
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
    account_context = make_account_context(risk_pct, cap_usdt, symbol=symbol, open_orders=open_orders)
    inp = build_llm_strategy_input(symbol, view, obs, cfg, include_forecast=include_forecast,
                                   account_context=account_context)
    prompt_text = load_prompt_text(lcfg, cfg=cfg, input_payload=inp)
    ph = prompt_hash(prompt_text)
    prompt_id = str(lcfg.get("prompt_id") or PROMPT_ID)
    payload_profile = normalize_payload_profile(lcfg.get("payload_profile"))
    messages = build_messages(prompt_text, inp, payload_profile=payload_profile)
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
    raw_fb = lcfg.get("fallback")
    if isinstance(raw_fb, dict) and bool(raw_fb.get("enabled")):
        fb_model = str(raw_fb.get("model") or "").strip()
        if fb_model:
            fb_provider = infer_provider({"provider": raw_fb.get("provider"), "model": fb_model})
            fb_params: dict[str, Any] = {
                "enabled": True,
                "provider": fb_provider,
                "model": fb_model,
                "temperature": float(raw_fb.get("temperature", 0.0)),
                "thinking": normalize_thinking(raw_fb.get("thinking")),
                "reasoning_effort": str(raw_fb.get("reasoning_effort") or ""),
                "max_tokens": int(raw_fb.get("max_output_tokens") or raw_fb.get("max_tokens") or 900),
                "response_format": {"type": "json_object"},
                "timeout_seconds": int(raw_fb.get("timeout_seconds", 180)),
                "base_url": str(raw_fb.get("base_url") or default_base_url_for(fb_provider)),
            }
            if raw_fb.get("thinking_budget") is not None and str(raw_fb.get("thinking_budget")).strip() != "":
                fb_params["thinking_budget"] = int(raw_fb["thinking_budget"])
            if raw_fb.get("thinking_level") is not None and str(raw_fb.get("thinking_level")).strip() != "":
                fb_params["thinking_level"] = str(raw_fb["thinking_level"]).strip()
            if raw_fb.get("retry_503_delay_seconds") is not None and str(raw_fb.get("retry_503_delay_seconds")).strip() != "":
                fb_params["retry_503_delay_seconds"] = float(raw_fb["retry_503_delay_seconds"])
            params["fallback"] = fb_params
    public_params = _sanitize_public_params(params)
    return {"input": inp, "messages": messages, "params": params,
            "prompt_hash": ph, "prompt_id": prompt_id,
            "request_hash": sha256_text(canonical_json({"messages": messages, "params": public_params})),
            "provenance": {
                "profile": _profile.profile_id_of(cfg),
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
    _micro_tf, micro_ms, macro_tf, macro_ms = _resolve_profile_tfs(cfg)
    if not include_forecast:
        if expected_cutoff_ms is not None:
            cutoff = int(expected_cutoff_ms)
            bar_open_ms = cutoff - macro_ms
            bars = load_klines(sym, macro_tf, cfg, start_ms=bar_open_ms, end_ms=bar_open_ms)
            if not bars or int(bars[-1].get("open_time") or -1) != bar_open_ms:
                raise ValueError(f"missing {macro_tf} bar at {bar_open_ms} for expected_cutoff_ms={cutoff}")
        else:
            bars = load_klines(sym, macro_tf, cfg)
            if not bars:
                raise ValueError(f"no {macro_tf} klines available for {sym}")
            bar_open_ms = int(bars[-1]["open_time"])
            cutoff = bar_open_ms + macro_ms
        obs_ts = cutoff - micro_ms
        obs = ensure_observation(sym, obs_ts, cfg)
        if not isinstance(obs, dict) or int(obs.get("ts") or -1) != obs_ts:
            raise ValueError("could not build the Step2 Observation at information cutoff")
        view = {
            "schema": "forecast_tool_view/v1",
            "symbol": sym,
            "read_only": True,
            "freshness": {
                "latest_1h_bar_ts_ms": (bar_open_ms if macro_ms == HOUR else None),
                "latest_forecast_as_of_ms": None,
                "forecast_information_cutoff_ms": cutoff,
                "lag_hours": 0.0,
                "is_latest": True,
            },
            "context": {"as_of_ts": obs_ts, "last_price": (obs.get("context") or {}).get("last_price")},
            "targets": [],
        }
        return view, obs

    view_data: dict[str, Any] = build_forecast_tool_view(sym, cfg)
    f_raw = view_data.get("freshness")
    f: dict[str, Any] = f_raw if isinstance(f_raw, dict) else {}
    if not f.get("is_latest"):
        raise ValueError("forecast view is not aligned to the latest 1h bar")
    cutoff = int(f["forecast_information_cutoff_ms"])
    # For macro > 1h (e.g. 4h) invoked manually between macro boundaries, align to the
    # latest closed macro boundary when a historical forecast exists at that cutoff.
    if expected_cutoff_ms is None and macro_ms > HOUR and (cutoff % macro_ms) != 0:
        aligned = (cutoff // macro_ms) * macro_ms
        from .eval_offline import build_historical_forecast_view

        aligned_view = build_historical_forecast_view(sym, aligned, cfg)
        if isinstance(aligned_view, dict):
            view_data = aligned_view
            cutoff = aligned
        else:
            raise ValueError(
                f"latest 1h forecast cutoff {cutoff} is not aligned to a closed {macro_tf} boundary "
                f"(expected {aligned}); refresh forecast at the {macro_tf} close"
            )
    if expected_cutoff_ms is not None and cutoff != int(expected_cutoff_ms):
        from .eval_offline import build_historical_forecast_view

        hist_view = build_historical_forecast_view(sym, int(expected_cutoff_ms), cfg)
        if isinstance(hist_view, dict):
            view_data = hist_view
            cutoff = int(expected_cutoff_ms)
        else:
            raise ValueError(f"forecast cutoff {cutoff} does not match expected_cutoff_ms {int(expected_cutoff_ms)}")
    obs_ts = cutoff - micro_ms
    obs = ensure_observation(sym, obs_ts, cfg)
    if not isinstance(obs, dict) or int(obs.get("ts") or -1) != obs_ts:
        raise ValueError("could not build the Step2 Observation at information cutoff")
    # Sync view context directly from freshly ensured obs instead of re-scanning disk a 2nd time
    ctx_raw = view_data.get("context")
    ctx: dict[str, Any] = dict(ctx_raw) if isinstance(ctx_raw, dict) else {}
    if ctx.get("as_of_ts") != obs_ts or ctx.get("last_price") is None:
        ctx["as_of_ts"] = obs_ts
        if (obs.get("context") or {}).get("last_price") is not None:
            ctx["last_price"] = (obs.get("context") or {}).get("last_price")
        view_data = {**view_data, "context": ctx}
    return view_data, obs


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
    out = [
        rec for _, rec in scan_json_dir(d)
        if rec.get("schema") == RUN_SCHEMA
    ]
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
    public_params = _sanitize_public_params(params)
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
            "profile": _profile.active_profile().get("id"),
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
    finish_reason = str(meta.get("finish_reason") or "").strip().upper()
    is_truncated = finish_reason in _TRUNCATED_FINISH_REASONS
    try:
        parsed = json.loads(_strip_json_fences(content), parse_constant=_reject_json_constant)
    except Exception as exc:
        record["status"] = "error" if is_truncated else "invalid"
        if is_truncated:
            record["truncated"] = True
            record["error"] = f"truncated JSON output (finish_reason={finish_reason}): {exc}"
        record["validation"] = {"valid": False, "errors": [f"invalid JSON: {exc}"],
                                "validator_version": VALIDATOR_VERSION}
        record["decision"] = None
        record["facts"] = None
        record["sizing"] = None
        record["hard_guard"] = {
            "allowed": False,
            "blocks": ["truncated_output" if is_truncated else "invalid_json"],
        }
        record["runtime_ms"] = runtime_ms
        return record

    eff_macro_ms = _resolve_macro_ms(None, inp)
    prov_raw = record.get("provenance")
    prov: dict[str, Any] = prov_raw if isinstance(prov_raw, dict) else {}
    rec_profile_id = str(prov.get("profile") or "").strip() or None
    hg_cfg = _resolve_hard_guard(None, None, None, profile_id=rec_profile_id)
    min_valid_h = max(1, int(round(eff_macro_ms / HOUR)))
    struct_max_vh = max(MAX_VALID_FOR_HOURS, int(-(-hg_cfg.max_limit_valid_hours(eff_macro_ms) // 1)))
    val = validate_proposal(
        parsed, inp["reference_price"],
        min_valid_for_hours=min_valid_h, max_valid_for_hours=struct_max_vh,
    )
    record["validation"] = val
    record["decision"] = parsed
    # Validation is advisory: keep the ticket/facts/sizing available for a
    # parseable LIMIT even when structural checks warn. Missing or non-numeric
    # order fields still cannot produce an executable ticket.
    ann_errors: list[str] = []
    if isinstance(parsed, dict):
        try:
            record["facts"] = compute_facts(inp, parsed)
        except (KeyError, IndexError, TypeError, ValueError, ZeroDivisionError) as exc:
            record["facts"] = None
            ann_errors.append(f"facts: {type(exc).__name__}: {str(exc)[:200]}")
        try:
            record["sizing"] = size_proposal(symbol, inp, parsed)
        except (KeyError, IndexError, TypeError, ValueError, ZeroDivisionError) as exc:
            record["sizing"] = None
            ann_errors.append(f"sizing: {type(exc).__name__}: {str(exc)[:200]}")
    else:
        record["facts"] = None
        record["sizing"] = None
    if ann_errors:
        record["annotation_error"] = "; ".join(ann_errors)
    record["hard_guard"] = check_live_hard_guard(
        inp, parsed, record.get("facts"), record.get("sizing"),
        macro_ms=eff_macro_ms, profile_id=rec_profile_id,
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
    open_orders: int = 0,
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
        open_orders=open_orders,
    )
    inp = plan["input"]
    if expected_cutoff_ms is not None and int(inp.get("decision_as_of_ms") or 0) != int(expected_cutoff_ms):
        raise ValueError(
            f"prepared decision_as_of_ms {inp.get('decision_as_of_ms')} != expected_cutoff_ms {int(expected_cutoff_ms)}"
        )
    messages = plan["messages"]
    params = plan["params"]
    key_params = {k: v for k, v in params.items() if k not in ("base_url", "fallback")}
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
    # Reuse a cached decision, but never a cached provider error (429/503/timeout/truncated):
    # a retry for the same cutoff must actually call the provider again.
    if (isinstance(existing, dict) and existing.get("schema") == RUN_SCHEMA
            and existing.get("status") != "error" and not existing.get("truncated")):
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
        for opt_key in ("thinking_budget", "thinking_level", "retry_503_delay_seconds", "fallback"):
            if opt_key in params:
                call_params[opt_key] = params[opt_key]
        res = call(messages, call_params)
    except Exception as exc:  # provider/service error
        record["status"] = "error"
        record["error"] = f"{type(exc).__name__}: {str(exc)[:3000]}"
        record["retryable"] = bool(getattr(exc, "retryable", False))
        record["is_rate_limit"] = bool(getattr(exc, "is_rate_limit", False))
        record["validation"] = {"valid": False, "errors": [], "validator_version": VALIDATOR_VERSION}
        record["decision"] = None
        record["facts"] = None
        record["sizing"] = None
        record["hard_guard"] = {"allowed": False, "blocks": ["provider_error"]}
        record["runtime_ms"] = int((time.monotonic() - started) * 1000)
        _write_record(symbol, cfg, record)
        return record

    if isinstance(res, dict) and res.get("fallback_used"):
        primary_model = str((record.get("model") or {}).get("id") or params.get("model") or "")
        fb_model = str(res.get("model_used") or primary_model)
        record["model"]["primary_id"] = primary_model
        record["model"]["id"] = fb_model
        record["model"]["fallback_used"] = True
        record["model"]["primary_error"] = str(res.get("primary_error") or "")[:300]
        from src.utils.run_log import log_event
        log_event(
            "llm_strategy", "llm_fallback_used", level="warn", symbol=symbol,
            primary_model=primary_model, fallback_model=fb_model,
            primary_error=record["model"]["primary_error"],
        )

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
