"""测试隔离：run_log 一律写临时目录，不污染 data/prod/logs/app.jsonl。"""
import pytest

from src.utils import run_log


@pytest.fixture(autouse=True)
def _isolate_run_log(tmp_path, monkeypatch):
    monkeypatch.setattr(run_log, "logs_dir", lambda: tmp_path / "logs")
