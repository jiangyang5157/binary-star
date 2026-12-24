import os
import requests
from datetime import datetime, timezone
from typing import Dict, List, Any, Optional

from binance.um_futures import UMFutures
from binance.error import ClientError, ServerError
import yaml
import tenacity
from src.utils.logger_utils import setup_logger
from src.infrastructure.binance.net_config import get_api_timeout_seconds
from src.utils.path_utils import resolve_project_root

from src.infrastructure.exchange.base_client import AbstractExchangeClient
from src.infrastructure.exchange.models import (
    KlineData,
    OpenInterestData,
    RatioData,
    LiquidationData,
    FundingRateData,
    GenericOrderBook
)

# Initialize project-standard logger
logger = setup_logger(__name__)

class BinanceFuturesClient(AbstractExchangeClient):
    """
    Unified Data Service for Binance USD-M Futures.
    
    Provides high-integrity access to both 'Technical' (Price/Volume) and 
    'Psychological' (OI, LS Ratio, Funding) market data.
    """
    
    # Standard Binance intervals in seconds
    INTERVAL_SECONDS = {
        "1m": 60, "3m": 180, "5m": 300, "15m": 900, "30m": 1800,
        "1h": 3600, "2h": 7200, "4h": 14400, "6h": 21600, "8h": 28800, "12h": 43200,
        "1d": 86400, "3d": 259200, "1w": 604800, "1M": 2592000
    }
    
    def __init__(self, api_key: Optional[str] = None, api_secret: Optional[str] = None,
                 network_config: Optional[Dict[str, Any]] = None):
        """
        Initializes the Binance client. Uses environment variables or explicit keys.

        ``network_config`` lets a caller supply the ``network.binance`` block
        directly (new pipeline, no legacy config dependency).  When omitted the
        legacy behaviour (read global_config.yaml) is kept.
        """
        key = api_key or os.environ.get("BINANCE_API_KEY")
        secret = api_secret or os.environ.get("BINANCE_API_SECRET")

        if network_config is not None:
            self.network_cfg = {"network": {"binance": network_config}}
            binance_net = network_config
            try:
                self.timeout = int(network_config.get("api_timeout_seconds", 30))
            except (ValueError, TypeError):
                self.timeout = 30
        else:
            # Load network config BEFORE creating client — fail fast on bad config
            self.network_cfg = self._load_network_config()
            binance_net = self.network_cfg.get('network', {}).get('binance', {})
            self.timeout = get_api_timeout_seconds()
        try:
            self.retry_count = int(binance_net.get('retry_count', 3))
        except (ValueError, TypeError) as e:
            logger.error(f"invalid retry_count | error={e}")
            self.retry_count = 3

        # ★ A real timeout is mandatory: binance.um_futures defaults to
        #   timeout=None ("wait forever"), which let a dead socket freeze the
        #   whole pulse loop after the host suspended.
        if key and secret:
            logger.info("authenticated")
            self.client = UMFutures(key=key, secret=secret, timeout=self.timeout)
        else:
            logger.warning("initialized in public mode | write endpoints unavailable")
            self.client = UMFutures(timeout=self.timeout)
        logger.info(f"futures client HTTP timeout | {self.timeout}s | retries={self.retry_count}")

        self.is_authenticated = bool(key and secret)

    def _get_retryer(self, method_name: str) -> tenacity.Retrying:
        return tenacity.Retrying(
            stop=tenacity.stop_after_attempt(self.retry_count),
            wait=tenacity.wait_random_exponential(multiplier=1, max=10),
            retry=tenacity.retry_if_exception_type((ClientError, ServerError, requests.exceptions.RequestException)),
            before_sleep=lambda retry_state: logger.warning(
                f"retrying | method={method_name} | attempt={retry_state.attempt_number}/{self.retry_count}"
            ),
            reraise=True
        )

    def _load_network_config(self) -> Dict[str, Any]:
        """Loads the global configuration from YAML (for network settings)."""
        try:
            cfg_path = os.path.join(resolve_project_root(), "config", "global_config.yaml")
            if os.path.exists(cfg_path):
                with open(cfg_path, 'r') as f:
                    return yaml.safe_load(f)
        except Exception as e:
            logger.error(f"load config failed | file=global_config.yaml | error={e}")
            raise
        return {}

    # --- Technical Market Data ---

    def fetch_historical_klines(self, symbol: str, interval: str, limit: int, **kwargs: Any) -> List[KlineData]:
        try:
            MAX_CHUNK = 1000
            
            if limit <= MAX_CHUNK:
                logger.debug(f"fetching klines | symbol={symbol} | interval={interval}")
                for attempt in self._get_retryer("klines"):
                    with attempt:
                        raw_klines = self.client.klines(symbol=symbol, interval=interval, limit=limit, **kwargs)
                        return self._map_klines(raw_klines)
            
            all_klines: List[List[Any]] = []
            remaining = limit
            current_kwargs = kwargs.copy()
            is_forward = 'startTime' in current_kwargs
            while remaining > 0:
                fetch_count = min(remaining, MAX_CHUNK)
                logger.debug(f"paginating klines | dir={'FWD' if is_forward else 'BWD'} | symbol={symbol} | remaining={remaining}")

                try:
                    for attempt in self._get_retryer("klines_paginated"):
                        with attempt:
                            chunk = self.client.klines(symbol=symbol, interval=interval, limit=fetch_count, **current_kwargs)
                except (ClientError, ServerError, requests.exceptions.RequestException) as e:
                    raise RuntimeError(
                        f"Binance: Chunk fetch failed mid-pagination for {symbol} "
                        f"({len(all_klines)} klines accumulated, {remaining} remaining). "
                        f"Partial data is unreliable — aborting fetch."
                    ) from e

                if not chunk:
                    break

                if is_forward:
                    all_klines.extend(chunk)
                    latest_open = int(chunk[-1][0])
                    current_kwargs['startTime'] = latest_open + 1
                    if 'endTime' in current_kwargs and current_kwargs['startTime'] > current_kwargs['endTime']:
                        break
                else:
                    all_klines = chunk + all_klines
                    earliest_open = int(chunk[0][0])
                    current_kwargs['endTime'] = earliest_open - 1

                remaining -= len(chunk)
                if len(chunk) < fetch_count:
                    break

            unique_klines = {k[0]: k for k in all_klines}
            sorted_unique = [unique_klines[ts] for ts in sorted(unique_klines.keys())]

            logger.info(f"fetched klines | symbol={symbol} | count={len(sorted_unique)}")
            return self._map_klines(sorted_unique)
            
        except (ClientError, ServerError, requests.exceptions.RequestException) as e:
            logger.error(f"klines fetch failed | symbol={symbol} | error={getattr(e, 'error_message', None) or getattr(e, 'message', None) or e}")
            return []
        except Exception as e:
            if isinstance(e, (KeyboardInterrupt, SystemExit)):
                raise
            logger.error(f"kline pagination error | error={e}", exc_info=True)
            return []

    # NOTE: Data mappers below use .get() defaults (e.g., .get('field', 0)).
    # Missing API fields silently become 0/1.0 rather than raising — this
    # keeps the pipeline running but masks upstream data-quality issues.
    # Better to add structured data-quality logging when API responses diverge
    # from the expected schema.

    def _map_klines(self, raw_data: List[List[Any]]) -> List[KlineData]:
        """
        Maps raw Binance API responses to domain KlineData objects.

        Binance API Original Kline/Candlestick payload schema:
        [
            0: Open time (开盘时间)
            1: Open (开盘价)
            2: High (最高价)
            3: Low (最低价)
            4: Close (收盘价)
            5: Volume (成交量)
            6: Close time (收盘时间)
            7: Quote asset volume (成交额)
            8: Number of trades (成交笔数)
            9: Taker buy base asset volume (主动买入的成交量)
            10: Taker buy quote asset volume (主动买入的成交额)
            11: Ignore (忽略)
        ]
        """
        return [
            KlineData(
                open_time=int(k[0]),
                open=float(k[1]),
                high=float(k[2]),
                low=float(k[3]),
                close=float(k[4]),
                volume=float(k[5]),
                close_time=int(k[6]),
                quote_volume=float(k[7]),
                trades=int(k[8]),
                taker_buy_base=float(k[9]),
                taker_buy_quote=float(k[10])
            )
            for k in raw_data
        ]

    def fetch_order_book(self, symbol: str, limit: int = 1000) -> GenericOrderBook:
        try:
            logger.debug(f"fetching order book | symbol={symbol} | limit={limit}")
            raw_depth = {}
            for attempt in self._get_retryer("depth"):
                with attempt:
                    raw_depth = self.client.depth(symbol=symbol, limit=limit)
            
            return GenericOrderBook(
                bids=[[float(p), float(q)] for p, q in raw_depth.get('bids', [])],
                asks=[[float(p), float(q)] for p, q in raw_depth.get('asks', [])],
                timestamp=int(datetime.now(timezone.utc).timestamp() * 1000)
            )
        except (ClientError, ServerError, requests.exceptions.RequestException) as e:
            logger.error(f"order book fetch failed | symbol={symbol} | error={getattr(e, 'error_message', None) or getattr(e, 'message', None) or e}")
            return GenericOrderBook([], [], 0)

    def fetch_liquidations(self, symbol: str, limit: int = 100, **kwargs: Any) -> Optional[List[LiquidationData]]:
        """
        Fetches recent forced liquidation orders.

        NOTE: Binance API does not provide a public liquidation data endpoint.
        - The /fapi/v1/forceOrders endpoint requires a listen key (user data stream),
          which is scoped to the user's own account — not market-wide liquidations.
        - The /fapi/v1/allForceOrders endpoint was deprecated/restricted and is no
          longer available on the public API.
        - Without a viable data source, this method returns None. Downstream metrics
          (e.g., LiquidationEstimator, liquidation cluster triggers) gracefully handle
          the absence of this data.
        """
        return None

    # --- Sentiment & Psychology Data ---

    def fetch_open_interest(self, symbol: str, period: str = "1h", limit: int = 1, **kwargs: Any) -> List[OpenInterestData]:
        try:
            if 'endTime' in kwargs:
                # 1. Forensic Boundary Check (Binance limit: 30 days)
                if not self._is_within_30_days(kwargs['endTime']):
                    logger.debug(f"OI skipped | symbol={symbol} | reason=30-day limit")
                    return []
                
                # 2. Historical Sequence Fetch (Requires Period)
                for attempt in self._get_retryer("open_interest_hist"):
                    with attempt:
                        resp = self.client.open_interest_hist(symbol=symbol, period=period, limit=limit, **kwargs)
                
                if not resp:
                    return []
                
                return [
                    OpenInterestData(
                        symbol=symbol,
                        open_interest=float(r.get('sumOpenInterest', 0)),
                        timestamp=int(r.get('timestamp', 0))
                    ) for r in resp
                ]
            
            # 3. Real-time Snapshot Fetch (No Period Required)
            for attempt in self._get_retryer("open_interest"):
                with attempt:
                    resp = self.client.open_interest(symbol=symbol)
                    return [
                        OpenInterestData(
                            symbol=symbol,
                            open_interest=float(resp.get('openInterest', 0)),
                            timestamp=int(resp.get('time', 0))
                        )
                    ]
        except (ClientError, ServerError, requests.exceptions.RequestException) as e:
            logger.error(f"OI fetch failed | symbol={symbol} | error={getattr(e, 'error_message', None) or getattr(e, 'message', None) or e}", exc_info=True)
            return []
        except Exception as e:
            if isinstance(e, (KeyboardInterrupt, SystemExit)):
                raise
            logger.error(f"OI fetch error | symbol={symbol} | error={e}", exc_info=True)
            return []

    def fetch_long_short_ratio(self, symbol: str, period: str, limit: int = 1, **kwargs: Any) -> List[RatioData]:
        try:
            if 'endTime' in kwargs and not self._is_within_30_days(kwargs['endTime']):
                logger.debug(f"L/S ratio skipped | symbol={symbol} | reason=30-day limit")
                return []
            
            for attempt in self._get_retryer("long_short_account_ratio"):
                with attempt:
                    resp = self.client.long_short_account_ratio(symbol=symbol, period=period, limit=limit, **kwargs)
                    return [
                        RatioData(
                            long_short_ratio=float(r.get('longShortRatio', 1.0)),
                            timestamp=int(r.get('timestamp', 0))
                        ) for r in resp
                    ]
        except (ClientError, ServerError, requests.exceptions.RequestException) as e:
            logger.error(f"L/S ratio fetch failed | symbol={symbol} | error={getattr(e, 'error_message', None) or getattr(e, 'message', None) or e}")
            return []

    def fetch_taker_long_short_ratio(self, symbol: str, period: str, limit: int = 1, **kwargs: Any) -> List[RatioData]:
        try:
            for attempt in self._get_retryer("taker_long_short_ratio"):
                with attempt:
                    # SDK method: taker_long_short_ratio
                    resp = self.client.taker_long_short_ratio(symbol=symbol, period=period, limit=limit, **kwargs)
                    return [
                        RatioData(
                            long_short_ratio=float(r.get('buySellRatio', 1.0)),
                            timestamp=int(r.get('timestamp', 0))
                        ) for r in resp
                    ]
        except (ClientError, ServerError, requests.exceptions.RequestException) as e:
            logger.error(f"taker L/S ratio fetch failed | symbol={symbol} | error={getattr(e, 'error_message', None) or getattr(e, 'message', None) or e}", exc_info=True)
            return []
        except Exception as e:
            if isinstance(e, (KeyboardInterrupt, SystemExit)):
                raise
            logger.error(f"taker L/S ratio fetch error | error={e}", exc_info=True)
            return []

    def fetch_top_long_short_accounts(self, symbol: str, period: str, limit: int = 1, **kwargs: Any) -> List[RatioData]:
        try:
            for attempt in self._get_retryer("top_long_short_account_ratio"):
                with attempt:
                    resp = self.client.top_long_short_account_ratio(symbol=symbol, period=period, limit=limit, **kwargs)
                    return [
                        RatioData(
                            long_short_ratio=float(r.get('longShortRatio', 1.0)),
                            timestamp=int(r.get('timestamp', 0))
                        ) for r in resp
                    ]
        except (ClientError, ServerError, requests.exceptions.RequestException) as e:
            logger.error(f"top L/S ratio fetch failed | symbol={symbol} | error={getattr(e, 'error_message', None) or getattr(e, 'message', None) or e}")
            return []

    def fetch_funding_rate(self, symbol: str, limit: int = 100, **kwargs: Any) -> List[FundingRateData]:
        try:
            for attempt in self._get_retryer("funding_rate"):
                with attempt:
                    resp = self.client.funding_rate(symbol=symbol, limit=limit, **kwargs)
                    return [
                        FundingRateData(
                            funding_rate=float(r.get('fundingRate', 0)),
                            timestamp=int(r.get('fundingTime', 0))
                        ) for r in resp
                    ]
        except (ClientError, ServerError, requests.exceptions.RequestException) as e:
            logger.error(f"funding rate fetch failed | symbol={symbol} | error={getattr(e, 'error_message', None) or getattr(e, 'message', None) or e}")
            return []

    # --- Internal Utilities ---

    def _is_within_30_days(self, timestamp_ms: int) -> bool:
        now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
        thirty_days_ms = 30 * 24 * 60 * 60 * 1000
        return (now_ms - timestamp_ms) < thirty_days_ms

    def close(self):
        """Closes the underlying HTTP session to prevent connection leaks."""
        try:
            self.client.session.close()
        except Exception as e:
            logger.warning("futures client close failed | error=%s", e)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
