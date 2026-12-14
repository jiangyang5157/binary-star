"""每标的执行参数（config/symbols/<SYMBOL>.yaml）加载测试。"""
from src.pipeline.symbol_config import all_symbols, executor_cfg, load_symbol_config


def test_symbol_config_has_both_symbols():
    assert "XAUTUSDT" in all_symbols()
    assert "BTCUSDT" in all_symbols()


def test_xaut_execution_params():
    cfg = load_symbol_config("XAUTUSDT")
    assert cfg["precision_qty"] == 3
    assert cfg["min_order_qty"] == 0.01
    assert cfg["sl_slippage_buffer"] == 1.0
    assert cfg["exit_policy"]["breakeven_r"] == 1.5


def test_missing_symbol_falls_back_to_defaults():
    cfg = load_symbol_config("NOPEUSDT")
    assert cfg["symbol"] == "NOPEUSDT"
    assert cfg["precision_qty"] == 3
    assert cfg["sl_slippage_buffer"] == 0.0


def test_executor_cfg_from_symbol():
    ec = executor_cfg("BTCUSDT")
    assert ec.precision_qty == 4
    assert ec.min_order_qty == 0.001
