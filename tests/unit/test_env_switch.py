"""环境切换命名：TIMEFRAME_PROFILE / DATA_ROOT（旧 BINARY_STAR_* 兼容）、CLI --timeframe/--data-root。"""
from __future__ import annotations

import importlib
from types import SimpleNamespace

import pytest

from src.pipeline import profile as P
from src.utils import env_switch, path_utils


_ENV_KEYS = ("TIMEFRAME_PROFILE", "DATA_ROOT", "BINARY_STAR_PROFILE", "BINARY_STAR_DATA_ROOT")


@pytest.fixture(autouse=True)
def _clean_env():
    import os
    saved = {k: os.environ.get(k) for k in _ENV_KEYS}
    for k in _ENV_KEYS:
        os.environ.pop(k, None)
    try:
        yield
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def test_new_env_precedence_and_legacy_fallback(monkeypatch, tmp_path):
    # 旧名 fallback
    monkeypatch.setenv("BINARY_STAR_PROFILE", "1h_4h")
    monkeypatch.setenv("BINARY_STAR_DATA_ROOT", str(tmp_path / "old"))
    assert env_switch.env_timeframe() == "1h_4h" and "legacy" in env_switch.env_timeframe_source()
    assert env_switch.env_data_root() == str(tmp_path / "old")
    assert P.active_profile()["id"] == "1h_4h"
    # 新名优先
    monkeypatch.setenv("TIMEFRAME_PROFILE", "15m_1h")
    monkeypatch.setenv("DATA_ROOT", str(tmp_path / "new"))
    monkeypatch.setenv("BINARY_STAR_PROFILE", "1h_4h")
    assert env_switch.env_timeframe() == "15m_1h" and env_switch.env_timeframe_source() == "TIMEFRAME_PROFILE"
    assert env_switch.env_data_root() == str(tmp_path / "new")
    assert P.active_profile()["id"] == "15m_1h"
    assert path_utils.data_root() == tmp_path / "new"


def test_apply_switch_args_auto_root_and_validation(monkeypatch):
    env_switch.apply_switch_args(SimpleNamespace(timeframe="1h_4h", data_root=None))
    assert env_switch.env_timeframe() == "1h_4h"
    assert env_switch.env_data_root() == "backtest_1h_4h"      # 约定根
    with pytest.raises(ValueError):
        env_switch.apply_switch_args(SimpleNamespace(timeframe="nope", data_root=None))


@pytest.mark.parametrize("mod", [
    "src.stages.feature", "src.stages.read", "src.stages.decision",
    "src.stages.run", "src.stages.audit", "src.stages.patch", "src.stages.history",
    "src.stages.observation", "src.stages.observation_read", "src.stages.strategy_decision",
])
def test_stage_cli_exposes_switch_flags(mod, capsys):
    m = importlib.import_module(mod)
    with pytest.raises(SystemExit) as ei:
        m.main(["--help"])
    assert ei.value.code == 0
    out = capsys.readouterr().out
    assert "--timeframe" in out and "--data-root" in out
    assert "--profile" in out   # 兼容别名


def test_profile_rejects_macro_shorter_than_micro():
    """macro < micro 会导致 window_at macro cutoff 含未来 bar → profile 校验必须拒绝。"""
    assert P.validate_timeframe_pair("15m", "1h") == (15.0, 60.0)
    assert P.validate_timeframe_pair("1h", "4h") == (60.0, 240.0)
    assert P.validate_timeframe_pair("1h", "1h") == (60.0, 60.0)
    with pytest.raises(ValueError):
        P.validate_timeframe_pair("4h", "1h")
    with pytest.raises(ValueError):
        P.validate_timeframe_pair("1h", "15m", pid="bad")
