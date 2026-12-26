"""Minimal public Binance Spot klines client for spot-margin-aligned research/live symbols.

Only implements the subset used by ``store.history.fetch_klines``:
``fetch_historical_klines(symbol, interval, limit, startTime=..., endTime=...)``.
No API key; no account endpoints; no futures/derived data.
"""
from __future__ import annotations
import time
from types import SimpleNamespace
from typing import Any, List, Dict
import requests

from src.utils.logger_utils import setup_logger

logger = setup_logger(__name__)


class BinanceSpotKlinesClient:
    def __init__(self, network_config: Dict[str, Any] | None = None, *, base_url: str = "https://api.binance.com"):
        net = network_config or {}
        self.base_url = base_url.rstrip("/")
        self.timeout = float(net.get("api_timeout_seconds", 30) or 30)
        self.retry_count = int(net.get("retry_count", 2) or 2)
        self._session = requests.Session()

    def close(self) -> None:
        try:
            self._session.close()
        except Exception as exc:  # noqa: BLE001
            logger.warning("spot client close failed | error=%s", exc)

    def __enter__(self) -> "BinanceSpotKlinesClient":
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()

    def _klines(self, params: Dict[str, Any]) -> List[List[Any]]:
        last_exc: Exception | None = None
        for attempt in range(max(1, self.retry_count + 1)):
            try:
                r = self._session.get(f"{self.base_url}/api/v3/klines", params=params, timeout=self.timeout)
                r.raise_for_status()
                return r.json()
            except Exception as exc:  # noqa: BLE001 - retry public HTTP
                last_exc = exc
                if attempt < self.retry_count:
                    time.sleep(min(2.0, 0.3 * (attempt + 1)))
        raise RuntimeError(f"Binance spot klines failed: {last_exc}")

    def fetch_historical_klines(self, symbol: str, interval: str, limit: int, **kwargs: Any) -> List[Any]:
        """Fetch up to ``limit`` bars, forwarding startTime/endTime (ms)."""
        kwargs.pop("raise_on_error", None)
        start = kwargs.pop("startTime", None)
        end = kwargs.pop("endTime", None)
        remaining = int(limit or 1000)
        out: List[Any] = []
        while remaining > 0:
            n = min(remaining, 1000)
            params = {"symbol": symbol.upper(), "interval": interval, "limit": n}
            if start is not None:
                params["startTime"] = int(start)
            if end is not None:
                params["endTime"] = int(end)
            rows = self._klines(params)
            if not rows:
                break
            for r in rows:
                out.append(SimpleNamespace(
                    open_time=int(r[0]), open=float(r[1]), high=float(r[2]), low=float(r[3]),
                    close=float(r[4]), volume=float(r[5]), close_time=int(r[6]),
                    quote_volume=float(r[7]), trades=int(r[8]),
                    taker_buy_base=float(r[9]), taker_buy_quote=float(r[10]),
                ))
            start = int(rows[-1][0]) + 1
            if end is not None and start > int(end):
                break
            if len(rows) < n:
                break
            remaining -= len(rows)
        return out
