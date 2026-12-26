"""测试隔离：run_log 一律写临时目录，并全局阻断真实 SMTP 发信。"""
import smtplib

import pytest

from src.notifications import order_email, trade_lifecycle_email
from src.utils import run_log


class _BlockedSMTP:
    def __init__(self, *args, **kwargs):
        raise RuntimeError("Real SMTP is blocked during pytest; mock smtplib.SMTP explicitly.")


@pytest.fixture(scope="session", autouse=True)
def _block_real_smtp():
    """Session-wide SMTP block so async daemon threads can never race per-test teardown."""
    mp = pytest.MonkeyPatch()
    mp.setattr(smtplib, "SMTP", _BlockedSMTP)
    mp.setattr(smtplib, "SMTP_SSL", _BlockedSMTP)
    try:
        yield
    finally:
        mp.undo()


@pytest.fixture(autouse=True)
def _isolate_run_log(tmp_path, monkeypatch):
    monkeypatch.setattr(run_log, "logs_dir", lambda: tmp_path / "logs")


@pytest.fixture(autouse=True)
def _clear_order_email_sent():
    with order_email._SENT_LOCK:
        order_email._SENT.clear()
    with trade_lifecycle_email._LIFECYCLE_LOCK:
        trade_lifecycle_email._LIFECYCLE_SENT.clear()
    yield
    with order_email._SENT_LOCK:
        order_email._SENT.clear()
    with trade_lifecycle_email._LIFECYCLE_LOCK:
        trade_lifecycle_email._LIFECYCLE_SENT.clear()
