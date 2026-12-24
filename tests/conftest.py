"""测试隔离：run_log 一律写临时目录，并全局阻断真实 SMTP 发信。"""
import smtplib

import pytest

from src.utils import run_log


class _BlockedSMTP:
    def __init__(self, *args, **kwargs):
        raise RuntimeError("Real SMTP is blocked during pytest; mock smtplib.SMTP explicitly.")


@pytest.fixture(autouse=True)
def _isolate_run_log(tmp_path, monkeypatch):
    monkeypatch.setattr(run_log, "logs_dir", lambda: tmp_path / "logs")


@pytest.fixture(autouse=True)
def _block_real_smtp(monkeypatch):
    monkeypatch.setattr(smtplib, "SMTP", _BlockedSMTP)
    monkeypatch.setattr(smtplib, "SMTP_SSL", _BlockedSMTP)
