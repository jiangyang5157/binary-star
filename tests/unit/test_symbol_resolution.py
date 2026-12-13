"""resolve_symbol must never double-append the quote currency."""
from src.utils.symbol_utils import get_quote_currency, resolve_symbol, resolve_symbols


def test_full_symbol_is_left_alone():
    quote = get_quote_currency()
    full = "BTC" + quote
    assert resolve_symbol(full) == full
    assert resolve_symbol(full.lower()) == full
    assert resolve_symbol(full.upper()) == full


def test_plain_prefix_gets_quote():
    quote = get_quote_currency()
    assert resolve_symbol("btc") == "BTC" + quote


def test_csv_of_full_symbols_is_not_double_suffixed():
    quote = get_quote_currency()
    raw = f"BTC{quote},XAUT{quote}"
    assert resolve_symbols(raw) == [f"BTC{quote}", f"XAUT{quote}"]
