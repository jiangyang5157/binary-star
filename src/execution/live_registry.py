"""Process-wide Live & Paper Live session registry, process lock, and validators.

Extracted from `live_loop.py` so single-symbol `LiveLoop` orchestration stays
cleanly decoupled from multi-symbol lifecycle management (`start_live`,
`start_paper_live`, `stop_live`, `live_status`, `paper_status`).
"""
from __future__ import annotations

import fcntl
import hashlib
import math
import os
import threading
import time
from pathlib import Path
from typing import Dict, Optional

from src.execution.brokers import Broker, Position
from src.execution.protocols import LiveLoopHandle, accepts_kwarg as _accepts_kwarg
from src.pipeline.data import load_system_config
from src.store.paths import data_root_for
from src.utils.path_utils import resolve_project_root
from src.utils.run_log import log_event

_STAGE = "live"
_PROCESS_LOCK_FD: Optional[int] = None
_PROCESS_LOCK_PATH: Optional[str] = None
_ACCOUNT_SYMBOL_LOCK_FDS: Dict[str, int] = {}

_LIVE: Dict[str, LiveLoopHandle] = {}
_PAPER: Dict[str, LiveLoopHandle] = {}
_STARTING_LIVE: set[str] = set()
_STARTING_PAPER: set[str] = set()
_LOCK = threading.Lock()
_ARMED: bool = False  # in-memory, per server process; resets on restart


def validate_risk_pct(value) -> Optional[float]:
    """Risk override: optional; if set must be > 0, <= 100, and one decimal place."""
    if value is None or value == "":
        return None
    try:
        v = float(value)
    except (TypeError, ValueError):
        raise ValueError("risk_pct must be a number with one decimal place (0.1–100)")
    if not math.isfinite(v) or v <= 0 or v > 100 or abs(v * 10 - round(v * 10)) > 1e-9:
        raise ValueError("risk_pct must be > 0, <= 100, with one decimal place (e.g. 0.1, 0.5, 1.0)")
    return round(v, 1)


def validate_cap_usdt(value) -> Optional[float]:
    """Optional cap: blank = no cap; if set must be finite and > 0."""
    if value is None or value == "":
        return None
    try:
        v = float(value)
    except (TypeError, ValueError):
        raise ValueError("cap_usdt must be a positive number or blank")
    if not math.isfinite(v) or v <= 0:
        raise ValueError("cap_usdt must be > 0 (or blank for no cap)")
    return round(v, 8)


def _acquire_process_lock(cfg: dict) -> None:
    """One server process may own live loops; a second process must not start another."""
    global _PROCESS_LOCK_FD, _PROCESS_LOCK_PATH
    if _PROCESS_LOCK_FD is not None:
        return
    try:
        root = data_root_for(cfg)
        root.mkdir(parents=True, exist_ok=True)
        path = str(root / "live.lock")
        fd = os.open(path, os.O_CREAT | os.O_RDWR, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            os.close(fd)
            raise RuntimeError(
                "another process is already running live sessions (data/live.lock); "
                "do not start a second dashboard/server for the same DATA_ROOT"
            )
        os.ftruncate(fd, 0)
        os.write(fd, f"{os.getpid()}\n".encode())
        _PROCESS_LOCK_FD = fd
        _PROCESS_LOCK_PATH = path
    except RuntimeError:
        raise
    except Exception:  # noqa: BLE001 - lock is best-effort on unusual platforms
        return


def _account_symbol_lock_path(symbol: str) -> Optional[Path]:
    """Cross-DATA_ROOT flock path keyed by (Binance API key hash, symbol)."""
    api_key = os.environ.get("BINANCE_API_KEY", "").strip()
    if not api_key:
        return None
    acct_hash = hashlib.sha256(api_key.encode("utf-8")).hexdigest()[:12]
    sym = str(symbol).upper().strip()
    if not sym:
        return None
    lock_dir = Path(resolve_project_root()) / "data" / ".account_locks"
    return lock_dir / f"live_{acct_hash}_{sym}.lock"


def _read_lock_owner(path: Path) -> str:
    try:
        txt = path.read_text(encoding="utf-8", errors="ignore").strip()
        return txt[:160] if txt else "unknown owner"
    except OSError:
        return "unknown owner"


def _acquire_account_symbol_lock(symbol: str, cfg: dict) -> None:
    """Prevent two processes on different DATA_ROOTs from trading the same Real Live symbol on one Binance account."""
    sym = str(symbol).upper()
    if sym in _ACCOUNT_SYMBOL_LOCK_FDS:
        return
    path = _account_symbol_lock_path(sym)
    if path is None:
        return
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(str(path), os.O_CREAT | os.O_RDWR, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            os.close(fd)
            owner = _read_lock_owner(path)
            raise RuntimeError(
                f"{sym} is already running Real Live in another process on the same Binance account "
                f"({owner}); stop it before starting {sym} here"
            )
        os.ftruncate(fd, 0)
        meta = f"pid={os.getpid()} root={data_root_for(cfg)} symbol={sym}\n"
        os.write(fd, meta.encode("utf-8"))
        _ACCOUNT_SYMBOL_LOCK_FDS[sym] = fd
    except RuntimeError:
        raise
    except Exception:  # noqa: BLE001 - best-effort on unusual filesystems
        return


def _release_account_symbol_lock(symbol: str) -> None:
    sym = str(symbol).upper()
    fd = _ACCOUNT_SYMBOL_LOCK_FDS.pop(sym, None)
    if fd is not None:
        try:
            fcntl.flock(fd, fcntl.LOCK_UN)
        except OSError:
            pass
        try:
            os.close(fd)
        except OSError:
            pass


def account_symbol_locked_by_other_process(symbol: str) -> Optional[str]:
    """Return owner info string if another process holds the Real Live lock for (BINANCE_API_KEY, symbol)."""
    sym = str(symbol).upper()
    if sym in _ACCOUNT_SYMBOL_LOCK_FDS:
        return None
    path = _account_symbol_lock_path(sym)
    if path is None or not path.exists():
        return None
    try:
        fd = os.open(str(path), os.O_RDWR, 0o600)
    except OSError:
        return None
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return _read_lock_owner(path)
        fcntl.flock(fd, fcntl.LOCK_UN)
        return None
    except OSError:
        return None
    finally:
        try:
            os.close(fd)
        except OSError:
            pass


def _running_loop(symbol: str) -> Optional[LiveLoopHandle]:
    for registry in (_LIVE, _PAPER):
        loop = registry.get(symbol.upper())
        if loop is not None and (loop.status().get("running") or loop.status().get("stopping")):
            return loop
    return None


def _unresolved(loop: LiveLoopHandle) -> bool:
    """True while a loop needs operator attention: live worker, pending entry, or position."""
    st = loop.status()
    return bool(st.get("running") or st.get("stopping") or st.get("pending") or st.get("position"))


def hydrate_paper_broker_from_ledger(broker: Broker, ledger, symbol: str) -> int:
    """Re-hydrate an in-memory PaperBroker from ledger open_state() before reconcile().

    Returns the latest fill/partial_exit timestamp (ms) if hydrated, else 0.
    """
    sym = str(symbol).upper()
    tracker = getattr(broker, "track_existing", None)
    if not callable(tracker):
        return 0
    try:
        if broker.get_position(sym) is not None:
            return 0
    except Exception:  # noqa: BLE001
        return 0
    open_state = ledger.open_state()
    if not isinstance(open_state, dict):
        return 0
    sub = open_state.get("submitted") or {}
    filled = open_state.get("filled") or {}
    if not sub or not filled or open_state.get("closed") or open_state.get("cancelled"):
        return 0
    side = str(sub.get("side") or "").upper()
    if side not in ("LONG", "SHORT"):
        return 0
    entry_px = float(filled.get("price") or sub.get("limit_price") or sub.get("entry_ref") or 0.0)
    filled_qty = float(filled.get("qty") or sub.get("qty") or 0.0)
    if entry_px <= 0 or filled_qty <= 0:
        return 0
    pe = open_state.get("partial_exit") if isinstance(open_state.get("partial_exit"), dict) else None
    orig_sl = sub.get("stop_loss")
    orig_tp = sub.get("take_profit")
    eff_sl = (pe.get("new_sl") if (pe is not None and pe.get("new_sl") is not None) else orig_sl)
    eff_tp = (pe.get("new_tp") if (pe is not None and pe.get("new_tp") is not None) else orig_tp)
    rem_qty = (
        float(pe["remaining_qty"])
        if (pe is not None and pe.get("remaining_qty") is not None and float(pe["remaining_qty"]) > 0)
        else filled_qty
    )
    fill_ts = int(filled.get("ts") or sub.get("ts") or 0)
    pe_ts = int((pe or {}).get("ts") or 0)
    pos = Position(
        symbol=sym,
        side=side,
        qty=rem_qty,
        entry_price=entry_px,
        stop_loss=(float(eff_sl) if eff_sl is not None else None),
        take_profit=(float(eff_tp) if eff_tp is not None else None),
    )
    tk_kwargs: dict = {
        "sl": (float(eff_sl) if eff_sl is not None else None),
        "tp": (float(eff_tp) if eff_tp is not None else None),
    }
    if _accepts_kwarg(tracker, "orig_entry"):
        tk_kwargs["orig_entry"] = entry_px
    if _accepts_kwarg(tracker, "orig_sl"):
        tk_kwargs["orig_sl"] = (float(orig_sl) if orig_sl is not None else None)
    if _accepts_kwarg(tracker, "orig_tp"):
        tk_kwargs["orig_tp"] = (float(orig_tp) if orig_tp is not None else None)
    if _accepts_kwarg(tracker, "partial_done"):
        tk_kwargs["partial_done"] = pe is not None
    if _accepts_kwarg(tracker, "partial_ts"):
        tk_kwargs["partial_ts"] = pe_ts
    if _accepts_kwarg(tracker, "partial_exit"):
        tk_kwargs["partial_exit"] = pe
    if _accepts_kwarg(tracker, "entry_order_id"):
        tk_kwargs["entry_order_id"] = filled.get("order_id")
    if _accepts_kwarg(tracker, "partial_order_id"):
        tk_kwargs["partial_order_id"] = (pe.get("order_id") if pe is not None else None)
    tracker(pos, fill_ts, **tk_kwargs)
    return max(fill_ts, pe_ts)


def _refresh_stopped_unresolved(loop: LiveLoopHandle) -> bool:
    """Re-probe broker once for a stopped loop that cached a position/pending so manual closes unblock Start."""
    st = loop.status()
    if st.get("running") or st.get("stopping"):
        return True
    if not (st.get("pending") or st.get("position")):
        return False
    runner = getattr(loop, "runner", None)
    if st.get("pending") and runner is not None:
        cancel_fn = getattr(runner, "cancel_pending_for_stop", None)
        if callable(cancel_fn):
            try:
                cancel_fn()
            except Exception:  # noqa: BLE001 - stay conservative (still unresolved)
                return True
    broker = getattr(loop, "broker", None)
    sym = getattr(loop, "symbol", None)
    if broker is not None and sym:
        try:
            pos = broker.get_position(sym)
            lock = getattr(loop, "_state_lock", None)
            if lock is not None:
                with lock:
                    loop._position_cache = pos
            else:
                loop._position_cache = pos
            cap = getattr(loop, "_capture_snapshot", None)
            if callable(cap):
                cap()
        except Exception:  # noqa: BLE001 - stay conservative (still unresolved)
            return True
    else:
        cap = getattr(loop, "_capture_snapshot", None)
        if callable(cap):
            cap()
    still_unresolved = _unresolved(loop)
    if not still_unresolved and broker is not None:
        close_fn = getattr(broker, "close", None)
        if callable(close_fn):
            try:
                close_fn()
            except Exception:  # noqa: BLE001
                pass
    return still_unresolved


def live_available() -> bool:
    """Binance Spot Margin Cross credentials are configured (does NOT arm trading)."""
    return bool(os.environ.get("BINANCE_API_KEY") and os.environ.get("BINANCE_API_SECRET"))


def live_armed() -> bool:
    """True only after explicit UI/API Arm in this server process; resets on restart."""
    return _ARMED


def arm_live() -> dict:
    """Unlock per-symbol Start for this server process; does not start loops or place orders."""
    global _ARMED
    if not live_available():
        raise RuntimeError("Binance Spot Margin Cross credentials not configured")
    with _LOCK:
        _ARMED = True
    log_event(_STAGE, "arm", mode="live", available=True)
    return {"armed": True}


def disarm_live() -> dict:
    """Stop all running loops (do NOT close positions) and return to unarmed."""
    global _ARMED
    with _LOCK:
        _ARMED = False
        loops = dict(_LIVE)
    for sym, loop in loops.items():
        try:
            loop.stop()
        except Exception:  # noqa: BLE001
            pass
    log_event(_STAGE, "disarm", mode="live", stopped=sorted(loops))
    return {"armed": False, "stopped": sorted(loops)}


def paper_live_root(cfg: Optional[dict] = None) -> Path:
    """Root of the separate Paper Live ledger (never mixed with real live ledger)."""
    return Path(data_root_for(cfg)) / "paper_live"


def start_live(
    symbol: str,
    *,
    risk_pct_override: Optional[float] = None,
    cap_usdt: Optional[float] = None,
    min_decision_ts: Optional[int] = None,
    broker: Optional[Broker] = None,
    cycle_fn=None,
    decision_source=None,
    tick_seconds: Optional[float] = None,
    active_tick_seconds: Optional[float] = None,
    strategy_mode: str = "llm",
):
    from src.execution.live_loop import LiveLoop
    from src.pipeline.symbol_config import load_symbol_config

    symbol = symbol.upper()
    cfg = load_system_config()
    if not live_available():
        raise RuntimeError("Binance Spot Margin Cross credentials not configured")
    if str(strategy_mode).lower() != "llm" and cycle_fn is None:
        raise RuntimeError(f"legacy python strategy_mode retired for {symbol}; use strategy_mode='llm'")
    try:
        load_symbol_config(symbol)
    except Exception as exc:  # noqa: BLE001 - unregistered symbol must never start live
        raise RuntimeError(f"live disabled for {symbol}: {exc}") from exc
    # Re-probe any stopped unresolved loops (same-symbol LIVE + opposite-mode PAPER) OUTSIDE _LOCK
    # so network calls never block /api/live and manual closes unblock cross-mode starts.
    with _LOCK:
        probe_loops: list[LiveLoopHandle] = []
        stale_cur = _LIVE.get(symbol)
        if (
            stale_cur is not None
            and _unresolved(stale_cur)
            and not (stale_cur.status().get("running") or stale_cur.status().get("stopping"))
        ):
            probe_loops.append(stale_cur)
        for lp in _PAPER.values():
            if _unresolved(lp) and not (lp.status().get("running") or lp.status().get("stopping")):
                probe_loops.append(lp)
    for lp in probe_loops:
        _refresh_stopped_unresolved(lp)

    with _LOCK:
        _acquire_process_lock(cfg)
        cur = _LIVE.get(symbol)
        if cur is not None and _unresolved(cur):
            raise RuntimeError(
                f"live session already running or unresolved for {symbol}; "
                "resolve pending/position before starting again"
            )
        if cur is not None:
            _LIVE.pop(symbol, None)
        if symbol in _STARTING_LIVE:
            raise RuntimeError(f"live session is already starting for {symbol}")
        paper_running = [s for s, lp in _PAPER.items() if _unresolved(lp)] + sorted(_STARTING_PAPER)
        if paper_running:
            raise RuntimeError(
                "Paper Live session(s) running/unresolved ("
                + ", ".join(sorted(set(paper_running)))
                + ") — stop all sessions before switching to Live"
            )
        if broker is None:
            _acquire_account_symbol_lock(symbol, cfg)
        _STARTING_LIVE.add(symbol)
    loop: Optional[LiveLoop] = None
    try:
        loop = LiveLoop(
            symbol, cfg=cfg, risk_pct_override=risk_pct_override,
            cap_usdt=cap_usdt, min_decision_ts=min_decision_ts, broker=broker,
            cycle_fn=cycle_fn, decision_source=decision_source,
            tick_seconds=tick_seconds, active_tick_seconds=active_tick_seconds,
            strategy_mode=strategy_mode, async_cycle=(cycle_fn is None),
        )
        loop.start()
        if loop.cap_usdt is None and float(loop.status().get("equity_usdt") or 0.0) <= 0:
            loop.stop()
            raise RuntimeError("realtime equity unavailable/invalid and no cap set — Start refused; retry or set Cap")
        with _LOCK:
            _LIVE[symbol] = loop
            _STARTING_LIVE.discard(symbol)
        return loop
    except Exception:
        if loop is not None:
            try:
                loop.stop()
            except Exception:  # noqa: BLE001
                pass
        with _LOCK:
            _STARTING_LIVE.discard(symbol)
            if symbol not in _LIVE:
                _release_account_symbol_lock(symbol)
        raise


def start_paper_live(
    symbol: str,
    *,
    risk_pct_override: Optional[float] = None,
    cap_usdt: Optional[float] = None,
    equity_usdt: float = 1000.0,
    min_decision_ts: Optional[int] = None,
    broker: Optional[Broker] = None,
    cycle_fn=None,
    decision_source=None,
    tick_seconds: Optional[float] = None,
    active_tick_seconds: Optional[float] = None,
    strategy_mode: str = "llm",
):
    """Start a Paper Live session: same live clock/decision/risk path, PaperBroker fills,
    separate paper ledger, no Binance credentials/arm/orders."""
    from src.execution.live_loop import LiveLoop, latest_closed_grid_ts, next_unclosed_grid_ts
    from src.pipeline.symbol_config import load_symbol_config

    symbol = symbol.upper()
    cfg = load_system_config()
    if str(strategy_mode).lower() != "llm" and cycle_fn is None:
        raise RuntimeError(f"legacy python strategy_mode retired for {symbol}; use strategy_mode='llm'")
    try:
        load_symbol_config(symbol)
    except Exception as exc:  # noqa: BLE001 - unregistered symbol must never start
        raise RuntimeError(f"paper live disabled for {symbol}: {exc}") from exc
    try:
        eq = float(equity_usdt)
    except (TypeError, ValueError):
        raise ValueError("equity_usdt must be a positive number")
    if not math.isfinite(eq) or eq <= 0:
        raise ValueError("equity_usdt must be > 0")
    risk_pct_override = validate_risk_pct(risk_pct_override)
    cap_usdt = validate_cap_usdt(cap_usdt)
    if min_decision_ts is None:
        # Avoid HTTP-blocking initial synchronous LLM/TimesFM cycle during production Start;
        # injected test cycle_fn still starts at latest_closed_grid_ts so synchronous tests run immediately.
        min_decision_ts = (
            next_unclosed_grid_ts(int(time.time() * 1000), cfg)
            if cycle_fn is None
            else latest_closed_grid_ts(int(time.time() * 1000), cfg)
        )
    with _LOCK:
        probe_p_loops: list[LiveLoopHandle] = []
        stale_p = _PAPER.get(symbol)
        if (
            stale_p is not None
            and _unresolved(stale_p)
            and not (stale_p.status().get("running") or stale_p.status().get("stopping"))
        ):
            probe_p_loops.append(stale_p)
        for lp in _LIVE.values():
            if _unresolved(lp) and not (lp.status().get("running") or lp.status().get("stopping")):
                probe_p_loops.append(lp)
    for lp in probe_p_loops:
        _refresh_stopped_unresolved(lp)

    with _LOCK:
        _acquire_process_lock(cfg)
        live_running = [s for s, lp in _LIVE.items() if _unresolved(lp)] + sorted(_STARTING_LIVE)
        if live_running:
            raise RuntimeError(
                "Live session(s) running/unresolved ("
                + ", ".join(sorted(set(live_running)))
                + ") — stop all sessions before switching to Paper Live"
            )
        cur = _PAPER.get(symbol)
        if cur is not None and _unresolved(cur):
            raise RuntimeError(
                f"paper session already running or unresolved for {symbol}; "
                "resolve pending/position before starting again"
            )
        if cur is not None:
            _PAPER.pop(symbol, None)
        if symbol in _STARTING_PAPER:
            raise RuntimeError(f"paper session is already starting for {symbol}")
        _STARTING_PAPER.add(symbol)
    loop: Optional[LiveLoop] = None
    try:
        ledger_root = paper_live_root(cfg)
        loop = LiveLoop(
            symbol, cfg=cfg, risk_pct_override=risk_pct_override,
            cap_usdt=cap_usdt, min_decision_ts=min_decision_ts, broker=broker,
            cycle_fn=cycle_fn, decision_source=decision_source,
            tick_seconds=tick_seconds, active_tick_seconds=active_tick_seconds,
            mode="paper", equity_usdt=eq,
            ledger_root=ledger_root, strategy_mode=strategy_mode,
        )
        loop.start()
        with _LOCK:
            _PAPER[symbol] = loop
            _STARTING_PAPER.discard(symbol)
        return loop
    except Exception:
        if loop is not None:
            try:
                loop.stop()
            except Exception:  # noqa: BLE001
                pass
        with _LOCK:
            _STARTING_PAPER.discard(symbol)
        raise


def paper_status() -> dict:
    with _LOCK:
        loops = dict(_PAPER)
    return {s: loop.status() for s, loop in loops.items()}


def stop_live(symbol: str) -> Optional[dict]:
    """Stop the *running/stopping* session for symbol (live or paper; never both)."""
    sym = symbol.upper()
    with _LOCK:
        loop = None
        for registry in (_LIVE, _PAPER):
            lp = registry.get(sym)
            if lp is not None and (lp.status().get("running") or lp.status().get("stopping")):
                loop = lp
                break
        if loop is None:
            return None
    out = loop.stop()
    st = loop.status()
    unresolved = bool(st.get("stopping") or st.get("pending") or st.get("position"))
    with _LOCK:
        if not unresolved:
            for reg in (_LIVE, _PAPER):
                cur = reg.get(sym)
                if cur is loop or (cur is not None and not _unresolved(cur)):
                    reg.pop(sym, None)
            if sym not in _LIVE:
                _release_account_symbol_lock(sym)
    return out


def live_status() -> dict:
    with _LOCK:
        loops = dict(_LIVE)
    return {s: loop.status() for s, loop in loops.items()}


def get_live(symbol: str) -> Optional[LiveLoopHandle]:
    with _LOCK:
        return _LIVE.get(symbol.upper())
