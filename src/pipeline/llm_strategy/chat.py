"""Manual chat transport for LLM strategy single runs (same prompt/input/output/save)."""
from __future__ import annotations

import secrets
import threading
from pathlib import Path
from typing import Optional

from src.pipeline.data import load_system_config
from src.store.io import read_json, write_json
from src.store.keys import now_iso
from src.store.paths import data_root_for

from . import runner
REQUEST_SCHEMA = "llm_strategy_chat_request/v1"
_CHAT_LOCK = threading.Lock()


def configured_channel() -> str:
    from .contract import load_llm_strategy_config
    ch = str(load_llm_strategy_config().get("channel") or "api")
    if ch not in ("api", "chat_manual"):
        raise ValueError(f"unsupported llm_strategy channel: {ch!r}")
    return ch


def _request_dir(symbol: str, cfg: Optional[dict] = None) -> Path:
    return data_root_for(cfg or load_system_config()) / str(symbol).upper() / "llm_strategy_chat_request"


def _request_path(symbol: str, request_id: str, cfg: Optional[dict] = None) -> Optional[Path]:
    if not request_id or "/" in request_id or "\\" in request_id or request_id.startswith("."):
        return None
    return _request_dir(symbol, cfg) / (request_id + ".json")


def read_chat_request(symbol: str, request_id: str, cfg: Optional[dict] = None) -> Optional[dict]:
    p = _request_path(symbol, request_id, cfg)
    if p is None:
        return None
    req = read_json(p, default=None)
    if isinstance(req, dict) and req.get("schema") == REQUEST_SCHEMA and req.get("request_id") == request_id:
        return req
    return None


def list_chat_requests(symbol: str, cfg: Optional[dict] = None) -> list[dict]:
    d = _request_dir(symbol, cfg)
    if not d.is_dir():
        return []
    out = []
    for p in sorted(d.glob("*.json"), key=lambda x: (x.stat().st_mtime, x.name)):
        req = read_json(p, default=None)
        if isinstance(req, dict) and req.get("schema") == REQUEST_SCHEMA:
            out.append(req)
    return out


def latest_pending_chat_request(symbol: str, cfg: Optional[dict] = None) -> Optional[dict]:
    for req in reversed(list_chat_requests(symbol, cfg)):
        if req.get("status") == "awaiting_chat":
            return req
    return None


def discard_chat_request(symbol: str, request_id: str, cfg: Optional[dict] = None) -> bool:
    """Mark an un-imported pending chat request as discarded so /tools no longer prompts for it."""
    p = _request_path(symbol, request_id, cfg)
    if p is None:
        return False
    req = read_json(p, default=None)
    if not isinstance(req, dict) or req.get("schema") != REQUEST_SCHEMA:
        return False
    if req.get("status") != "awaiting_chat":
        return False
    req["status"] = "discarded"
    req["discarded_at"] = now_iso()
    write_json(p, req)
    return True


def build_chat_bundle(messages: list[dict[str, str]]) -> str:
    """Wrap the exact API system/user messages for single-input chat interfaces."""
    system = "\n".join(str(m.get("content") or "") for m in messages if m.get("role") == "system")
    user = "\n".join(str(m.get("content") or "") for m in messages if m.get("role") == "user")
    return (
        "Follow the system instructions below exactly. This is a single-turn task.\n\n"
        "<SYSTEM_INSTRUCTIONS>\n" + system + "\n</SYSTEM_INSTRUCTIONS>\n\n"
        "<USER_MESSAGE>\n" + user + "\n</USER_MESSAGE>\n\n"
        "Return only the JSON object required by the system instructions. "
        "Do not use tools or external information and do not add markdown fences or commentary."
    )


def prepare_chat_request(symbol: str, cfg: Optional[dict] = None, *,
                         include_forecast: bool = True,
                         risk_pct: float = 1.0, cap_usdt: Optional[float] = None) -> dict:
    """Build the same frozen prompt/input and persist a pending chat request."""
    cfg = cfg or load_system_config()
    sym = str(symbol).upper()
    plan = runner.build_call_plan(sym, cfg, include_forecast=include_forecast,
                                  risk_pct=risk_pct, cap_usdt=cap_usdt)
    inp = plan["input"]
    bundle = build_chat_bundle(plan["messages"])
    request_id = "chat_" + secrets.token_hex(8)
    public_params = {k: v for k, v in plan["params"].items() if k not in ("base_url", "fallback")}
    req = {
        "schema": REQUEST_SCHEMA,
        "request_id": request_id,
        "created_at": now_iso(),
        "symbol": sym,
        "status": "awaiting_chat",
        "decision_as_of_ms": inp["decision_as_of_ms"],
        "information_cutoff_ms": inp["information_cutoff_ms"],
        "input_hash": inp["provenance"]["input_hash"],
        "prompt_hash": plan["prompt_hash"],
        "request_hash": plan["request_hash"],
        "prompt_id": plan.get("prompt_id"),
        "provenance": plan.get("provenance") or {},
        "input": inp,
        "messages": plan["messages"],
        "params": public_params,
        "chat_bundle_text": bundle,
        "chat_bundle_hash": runner.sha256_text(bundle),
    }
    p = _request_path(sym, request_id, cfg)
    assert p is not None
    p.parent.mkdir(parents=True, exist_ok=True)
    with _CHAT_LOCK:
        for old_req in list_chat_requests(sym, cfg):
            if old_req.get("status") == "awaiting_chat" and old_req.get("request_id") != request_id:
                old_p = _request_path(sym, str(old_req.get("request_id") or ""), cfg)
                if old_p is not None and old_p.is_file():
                    old_req["status"] = "superseded"
                    old_req["superseded_at"] = now_iso()
                    old_req["superseded_by"] = request_id
                    write_json(old_p, old_req)
        write_json(p, req)
    return req


def import_chat_response(symbol: str, request_id: str, raw_text: str, *,
                         provider_label: str = "",
                         model_label: str = "", chat_url: str = "",
                         cfg: Optional[dict] = None) -> dict:
    """Record a pasted chat answer through the exact same validation/save path."""
    sym = str(symbol).upper()
    cfg = cfg or load_system_config()
    if not isinstance(raw_text, str) or not raw_text.strip():
        raise ValueError("chat response is empty")
    with _CHAT_LOCK:
        req = read_chat_request(sym, request_id, cfg)
        if req is None:
            raise ValueError("chat request not found")
        if req.get("status") != "awaiting_chat":
            raise ValueError("chat request is not awaiting a response (already imported or cancelled)")
        plan = {k: req.get(k) for k in (
            "input", "messages", "params", "prompt_hash", "prompt_id",
            "request_hash", "provenance")}
        if not isinstance(plan.get("input"), dict):
            raise ValueError("chat request has no frozen input")
        transport = {
            "kind": "chat_manual",
            "request_id": request_id,
            "request_created_at": req.get("created_at"),
            "imported_at": now_iso(),
            "chat_bundle_hash": req.get("chat_bundle_hash"),
            "usage": None,
        }
        # Optional caller-supplied labels only. The standard UI no longer asks
        # for them: chat can be any LLM.
        for k, v in (("provider_label", provider_label), ("model_label", model_label),
                     ("chat_url", chat_url)):
            if v and str(v).strip():
                transport[k] = str(v).strip()[:500]
        record = runner.build_run_record(sym, plan, run_id=request_id, transport=transport)
        configured_model = record["model"].get("id")
        record["model"] = {"id": "chat_manual", "temperature": None,
                           "configured_model": configured_model}
        runner.finalize_model_response(
            sym, record, raw_text,
            meta={"usage": None, "finish_reason": None, "response_id": None,
                  "latency_ms": None, "reasoning_content": None},
            runtime_ms=None,
        )
        runner._write_record(sym, cfg, record)
        req["status"] = "imported"
        req["imported_at"] = transport["imported_at"]
        req["run_id"] = request_id
        req["import_status"] = record.get("status")
        req["transport"] = transport
        p = _request_path(sym, request_id, cfg)
        if p is not None:
            write_json(p, req)
        return record
