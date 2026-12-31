"""Regression tests for /tools manual OTOCO LiveLoop conflict guard & chat draft discard."""
from __future__ import annotations

from pathlib import Path
import pytest

from src.pipeline.llm_strategy import chat as chat_mod
from src.pipeline.llm_strategy import otoco_submit
from src.pipeline.llm_strategy.live_submit import LiveSubmitError
from src.store.io import write_json


def test_submit_otoco_blocked_when_live_loop_running(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(otoco_submit.live_loop_module, "live_available", lambda: True)
    monkeypatch.setattr(
        otoco_submit.live_loop_module,
        "live_status",
        lambda: {"XAUTUSDT": {"running": True, "stopping": False, "position": None, "pending": None}},
    )
    rec = {"symbol": "XAUTUSDT", "run_id": "run_manual_1", "transport": {"kind": "api_single"}}
    with pytest.raises(LiveSubmitError, match="active LiveLoop"):
        otoco_submit.submit_otoco_order(rec)


def test_discard_chat_request_clears_pending(tmp_path: Path) -> None:
    cfg = {"data_root": str(tmp_path)}
    p = chat_mod._request_path("XAUTUSDT", "chat_old123", cfg)
    write_json(p, {
        "schema": chat_mod.REQUEST_SCHEMA,
        "request_id": "chat_old123",
        "symbol": "XAUTUSDT",
        "status": "awaiting_chat",
    })
    assert chat_mod.latest_pending_chat_request("XAUTUSDT", cfg) is not None
    assert chat_mod.discard_chat_request("XAUTUSDT", "chat_old123", cfg) is True
    assert chat_mod.latest_pending_chat_request("XAUTUSDT", cfg) is None
    assert chat_mod.discard_chat_request("XAUTUSDT", "chat_old123", cfg) is False
