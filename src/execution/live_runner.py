"""Live loop runner：后台线程跑 ExecutionLoop，持久化状态供 dashboard 读取。

- dry_run=True（默认）：NullClient + 模拟成交，不碰交易所；
- dry_run=False：构造 MarginOrderExecutor（cap/risk 注入）真实下单；
  新 loop 的 ExitPolicy 通过 GuardianExitAdapter 管理仓位。
运行态：data/<SYMBOL>/live/{loop_state.json,trades.jsonl}
"""
from __future__ import annotations

import json
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

from src.execution.exit_policy import load_exit_policy, pending_timeout_minutes
from src.execution.gate import ExecutionGate
from src.execution.loop import ExecutionLoop
from src.pipeline.symbol_config import executor_cfg
from src.utils.path_utils import data_root, data_root_rel


def _storage_root() -> Path:
    return data_root()


def _read_json(path: Path) -> Optional[dict]:
    try:
        return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None
    except Exception:
        return None


class LiveRunner:
    """单例式后台 runner：一次只跑一个 symbol。"""

    def __init__(self, symbol: str, strategies: List[str], sys_cfg: dict,
                 dry_run: bool = True, cap_usdt: float = 100.0, risk_usdt: float = 1.0,
                 interval_seconds: float = 60.0, decide_interval_minutes: Optional[float] = None,
                 data_root: Optional[str] = None):
        self.symbol = symbol.upper()
        self.strategies = strategies
        self.sys_cfg = sys_cfg
        self.dry_run = dry_run
        self.cap_usdt = cap_usdt
        self.risk_usdt = risk_usdt
        self.interval_seconds = max(5.0, interval_seconds)
        self.data_root = data_root or data_root_rel()

        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()
        self._price_client = None
        self._last_decision: Optional[dict] = None
        self._started_at: Optional[str] = None
        self._started_ts: Optional[float] = None

        if decide_interval_minutes is None:
            try:
                from src.pipeline import profile as _profile
                decide_interval_minutes = _profile.decision_interval_minutes(self.symbol, sys_cfg)
            except Exception:  # noqa: BLE001
                decide_interval_minutes = 15.0
        self.decide_interval_minutes = float(decide_interval_minutes)
        self.loop = self._build_loop(self.decide_interval_minutes)
        from src.store.paths import loop_state_path, trades_path
        self.state_path = loop_state_path(self.symbol)
        self.trades_path = trades_path(self.symbol)

    # ── construction ───────────────────────────────────────────────
    def _decide(self):
        """跑一次 one-off（1→4）：写 feature/read/decision 产物，返回 chosen 或带原因的 hold。"""
        from src.store import keys
        from src.stages.run import decide_action
        action, result = decide_action(self.symbol, self.strategies, self.sys_cfg)
        if result.get("decision_key"):
            ts = int(result.get("ts") or 0)
            self._last_decision = {
                "ts": ts, "key": result["decision_key"],
                "file": f"decision/{keys.ts_name(ts)}_{result['decision_key']}.json",
            }
        return action

    def _build_loop(self, decide_interval_minutes: float) -> ExecutionLoop:
        loop = ExecutionLoop(
            self.symbol, self._decide, policy=load_exit_policy(symbol=self.symbol),
            dry_run=self.dry_run,
            gate=ExecutionGate(interval_minutes=decide_interval_minutes),
            on_trade=self._log_trade,
            pending_timeout_ms=int(pending_timeout_minutes(self.sys_cfg) * 60_000),
        )
        if not self.dry_run:
            from src.execution.executor import Executor
            from src.infrastructure.binance.margin_client import BinanceMarginClient

            client = BinanceMarginClient()
            loop.executor = Executor(
                client=client, symbol=self.symbol,
                cap_usdt=self.cap_usdt, risk_usdt=self.risk_usdt,
            )
            loop.client = client
            loop.cfg = executor_cfg(self.symbol)
        return loop

    def _price(self) -> float:
        if self._price_client is None:
            from src.infrastructure.binance.client import BinanceFuturesClient
            self._price_client = BinanceFuturesClient(
                network_config=(self.sys_cfg.get("network") or {}).get("binance"))
        bars = self._price_client.fetch_historical_klines(self.symbol, "1m", 1)
        return float(bars[-1].close) if bars else 0.0

    # ── lifecycle ──────────────────────────────────────────────────
    def start(self) -> dict:
        with self._lock:
            if self._thread and self._thread.is_alive():
                return self.status()
            self._stop.clear()
            self._started_at = datetime.now(timezone.utc).isoformat()
            self._started_ts = time.time()
            self._thread = threading.Thread(target=self._run, name=f"live-{self.symbol}", daemon=True)
            self._thread.start()
            from src.utils.run_log import log_event
            log_event("live", "start", symbol=self.symbol, strategies=self.strategies,
                      dry_run=self.dry_run, cap=self.cap_usdt, risk=self.risk_usdt)
        return self.status()

    def stop(self) -> dict:
        self._stop.set()
        with self._lock:
            thread = self._thread
        if thread:
            thread.join(timeout=35)
        from src.utils.run_log import log_event
        log_event("live", "stop", symbol=self.symbol, reason="user")
        return self.status()

    @property
    def running(self) -> bool:
        return bool(self._thread and self._thread.is_alive())

    # ── loop body ──────────────────────────────────────────────────
    def _run(self) -> None:
        last_price = 0.0
        while not self._stop.is_set():
            try:
                price = self._price()
                if price > 0:
                    last_price = price
                    self.loop.tick(price, now_ms=int(time.time() * 1000))
                self._persist(last_price)
            except Exception as exc:  # noqa: BLE001 - keep the thread alive
                self._persist(last_price, error=str(exc))
                try:
                    from src.utils.run_log import log_event
                    log_event("live", "error", symbol=self.symbol, error=str(exc)[:300])
                except Exception:  # noqa: BLE001
                    pass
            self._stop.wait(self.interval_seconds)
        self._persist(last_price, running=False)

    def _log_trade(self, record: dict) -> None:
        """把平仓交易追加到 data/<SYMBOL>/live/trades.jsonl（引用 decision_key）。"""
        path = self.trades_path
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(record, ensure_ascii=False) + "\n")
        except Exception:  # noqa: BLE001 - logging must never break trading
            pass

    def _persist(self, price: float, error: str = "", running: Optional[bool] = None) -> None:
        if price <= 0:
            price = (_read_json(self.state_path) or {}).get("price", 0.0)
        pos = self.loop.position
        state = {
            "symbol": self.symbol,
            "running": self.running if running is None else running,
            "dry_run": self.dry_run,
            "cap_usdt": self.cap_usdt,
            "risk_usdt": self.risk_usdt,
            "price": price,
            "updated_at": datetime.now(timezone.utc).isoformat(),
            "error": error,
            "position": None,
            "last_decision": self._last_decision,
            "events": [
                {"tick": e.tick, "price": e.price, "event": e.event, "detail": e.detail}
                for e in self.loop.events[-30:]
            ],
        }
        if pos is not None:
            state["position"] = {
                "status": pos.status, "direction": pos.direction, "entry": pos.entry,
                "sl": pos.state.sl if pos.state else pos.sl,
                "tp": pos.tp, "qty": pos.qty, "meta": pos.meta,
            }
        try:
            self.state_path.parent.mkdir(parents=True, exist_ok=True)
            self.state_path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass

    def status(self) -> dict:
        """当前 runner 状态：运行参数用内存里的值，持仓/事件/价格来自落盘。"""
        persisted = _read_json(self.state_path) or {}
        uptime = None
        if self.running and self._started_ts is not None:
            uptime = int(max(0.0, time.time() - self._started_ts))
        return {
            "symbol": self.symbol,
            "running": self.running,
            "started_at": self._started_at if self.running else None,
            "uptime_seconds": uptime,
            "dry_run": self.dry_run,
            "cap_usdt": self.cap_usdt,
            "risk_usdt": self.risk_usdt,
            "price": persisted.get("price", 0.0),
            "updated_at": persisted.get("updated_at"),
            "error": persisted.get("error", ""),
            "position": persisted.get("position"),
            "events": persisted.get("events", []),
        }


# ── 多 symbol 注册表（dashboard 用）─────────────────────────────
_runners: Dict[str, "LiveRunner"] = {}


def get_runners() -> Dict[str, "LiveRunner"]:
    return dict(_runners)


def get_runner(symbol: Optional[str] = None) -> Optional["LiveRunner"]:
    if symbol:
        return _runners.get(symbol.upper())
    for runner in _runners.values():
        if runner.running:
            return runner
    return next(iter(_runners.values()), None)


def start_runners(symbols: List[str], strategies: List[str], sys_cfg: dict,
                  dry_run: bool = True, cap_usdt: float = 100.0, risk_usdt: float = 1.0,
                  interval_seconds: float = 60.0, decide_interval_minutes: Optional[float] = None,
                  data_root: Optional[str] = None) -> dict:
    """启动（或重启）多个 symbol 的 live loop，每个 symbol 一个线程。"""
    stop_runners()
    for sym in symbols:
        runner = LiveRunner(
            sym, strategies, sys_cfg, dry_run=dry_run, cap_usdt=cap_usdt,
            risk_usdt=risk_usdt, interval_seconds=interval_seconds,
            decide_interval_minutes=decide_interval_minutes, data_root=data_root or data_root_rel(),
        )
        _runners[sym.upper()] = runner
        runner.start()
    return status_all()


def stop_runners() -> dict:
    for runner in list(_runners.values()):
        try:
            runner.stop()
        except Exception:  # noqa: BLE001
            pass
    _runners.clear()
    return status_all()


def status_all() -> dict:
    runners = {sym: runner.status() for sym, runner in _runners.items()}
    return {
        "running": any(r.get("running") for r in runners.values()),
        "dry_run": next((r.get("dry_run") for r in runners.values()), True),
        "symbols": sorted(runners.keys()),
        "runners": runners,
    }
