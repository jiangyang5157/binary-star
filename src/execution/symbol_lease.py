"""Cross-process multi-timeframe symbol coordination for a shared Binance account.

Enables two independent Dashboard/LiveLoop processes running DIFFERENT timeframe
profiles (e.g. ``15m_1h`` on :8123 and ``1h_4h`` on :8124) to safely share one
Binance Cross Margin account and even the same symbol under a strict single-owner
slot model:

1. **Peer Presence Lock** (``peer_<acct>_<SYM>_<profile>.lock``):
   - Prevents two processes running the *same* profile on the same ``(account, symbol)``.
   - Allows different profiles (``15m_1h`` vs ``1h_4h``) to both stay armed while flat.
   - OS kernel ``fcntl.flock`` auto-releases immediately on crash / ``kill -9``.

2. **Active Trade Slot Lease** (``lease_<acct>_<SYM>.lock`` + ``last_claim_<acct>_<SYM>.json``):
   - Acquired ONLY while a process is submitting an order or owns a pending order /
     open position on the exchange; released automatically once flat.
   - While another live profile holds the lease, sibling processes skip broker/cycle
     activity (0 LLM tokens, zero OCO/order interference).
   - If the lease owner crashes with ``kill -9`` while holding a trade, OS releases the
     flock but ``last_claim`` remains intact so sibling processes fail CLOSED until the
     owner recovers or the exchange is verified completely flat.

3. **Higher-Timeframe Priority Barrier** (``barrier_<acct>_<SYM>_<cutoff_ms>.json``):
   - At macro boundaries shared with a live higher-timeframe peer (e.g. 4h closes for
     ``1h_4h``), lower-timeframe peers (``15m_1h``) wait up to ``timeout_seconds``
     (default 90s) inside their async cycle for the higher-timeframe peer to publish
     ``claimed`` or ``passed``. Fail-open on peer death or timeout.

Single-process deployments see zero active peers and incur zero wait overhead.
"""
from __future__ import annotations

import fcntl
import hashlib
import json
import os
import threading
import time
from pathlib import Path
from typing import Any, Callable, Optional

from src.store.io import read_json, write_json
from src.utils.path_utils import resolve_project_root

_LOCK = threading.Lock()
_PEER_FDS: dict[tuple[str, str, str], tuple[int, Path]] = {}
_LEASE_FDS: dict[tuple[str, str], tuple[int, Path, dict[str, Any]]] = {}


def _default_lock_dir() -> Path:
    env_dir = os.environ.get("BINARYSTAR_LOCK_DIR", "").strip()
    if env_dir:
        return Path(env_dir)
    return Path(resolve_project_root()) / "data" / ".account_locks"


def account_key(api_key: Optional[str] = None) -> Optional[str]:
    """Stable 12-char hash of BINANCE_API_KEY (or None when unconfigured)."""
    raw = (api_key if api_key is not None else os.environ.get("BINANCE_API_KEY", "")).strip()
    if not raw:
        return None
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:12]


def _safe_token(value: str) -> str:
    return "".join(ch if (ch.isalnum() or ch in ("_", "-")) else "_" for ch in str(value or "").strip())


def _peer_path(acct: str, symbol: str, profile_id: str, lock_dir: Optional[Path] = None) -> Path:
    d = Path(lock_dir) if lock_dir is not None else _default_lock_dir()
    return d / f"peer_{acct}_{_safe_token(symbol.upper())}_{_safe_token(profile_id)}.lock"


def _lease_path(acct: str, symbol: str, lock_dir: Optional[Path] = None) -> Path:
    d = Path(lock_dir) if lock_dir is not None else _default_lock_dir()
    return d / f"lease_{acct}_{_safe_token(symbol.upper())}.lock"


def _last_claim_path(acct: str, symbol: str, lock_dir: Optional[Path] = None) -> Path:
    d = Path(lock_dir) if lock_dir is not None else _default_lock_dir()
    return d / f"last_claim_{acct}_{_safe_token(symbol.upper())}.json"


def _barrier_path(acct: str, symbol: str, cutoff_ms: int, lock_dir: Optional[Path] = None) -> Path:
    d = Path(lock_dir) if lock_dir is not None else _default_lock_dir()
    return d / f"barrier_{acct}_{_safe_token(symbol.upper())}_{int(cutoff_ms)}.json"


def _read_lock_meta(path: Path) -> dict[str, Any]:
    try:
        raw = path.read_text(encoding="utf-8", errors="ignore").strip()
        if not raw:
            return {}
        data = json.loads(raw)
        return data if isinstance(data, dict) else {"raw": raw[:160]}
    except Exception:  # noqa: BLE001
        return {}


def _probe_flock_held(path: Path) -> Optional[dict[str, Any]]:
    """Return lock metadata dict if another process holds an exclusive flock on ``path``, else None."""
    if not path.exists():
        return None
    try:
        fd = os.open(str(path), os.O_RDWR, 0o600)
    except OSError:
        return None
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return _read_lock_meta(path) or {"locked": True}
        fcntl.flock(fd, fcntl.LOCK_UN)
        return None
    except OSError:
        return None
    finally:
        try:
            os.close(fd)
        except OSError:
            pass


# ── 1. Peer Presence Registration ───────────────────────────────────────────

def register_peer(
    symbol: str,
    profile_id: str,
    macro_ms: int,
    data_root: str,
    *,
    api_key: Optional[str] = None,
    lock_dir: Optional[Path] = None,
) -> bool:
    """Register this live process as an active watcher of ``(account, symbol, profile_id)``.

    Raises ``RuntimeError`` if *another* process already registered the exact same
    ``(account, symbol, profile_id)``. Returns False if no API key is configured.
    """
    acct = account_key(api_key)
    if not acct:
        return False
    sym = str(symbol).upper().strip()
    pid_str = str(profile_id or "default").strip()
    key = (acct, sym, pid_str)
    with _LOCK:
        if key in _PEER_FDS:
            return True
        path = _peer_path(acct, sym, pid_str, lock_dir=lock_dir)
        path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(str(path), os.O_CREAT | os.O_RDWR, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            os.close(fd)
            meta = _read_lock_meta(path)
            owner = f"pid={meta.get('pid', '?')} root={meta.get('data_root', '?')} profile={meta.get('profile', pid_str)}"
            raise RuntimeError(
                f"{sym} ({pid_str}) is already running Real Live in another process on the same Binance account "
                f"({owner}); stop it before starting {sym} here"
            )
        meta = {
            "pid": os.getpid(),
            "profile": pid_str,
            "macro_ms": int(macro_ms),
            "data_root": str(data_root),
            "symbol": sym,
            "started_ms": int(time.time() * 1000),
        }
        os.ftruncate(fd, 0)
        os.write(fd, (json.dumps(meta, ensure_ascii=False) + "\n").encode("utf-8"))
        _PEER_FDS[key] = (fd, path)
        return True


def unregister_peer(
    symbol: str,
    profile_id: str,
    *,
    api_key: Optional[str] = None,
    lock_dir: Optional[Path] = None,
) -> None:
    """Release peer presence flock for ``(account, symbol, profile_id)``."""
    acct = account_key(api_key)
    if not acct:
        return
    sym = str(symbol).upper().strip()
    pid_str = str(profile_id or "default").strip()
    key = (acct, sym, pid_str)
    with _LOCK:
        entry = _PEER_FDS.pop(key, None)
        if entry is None:
            return
        fd, _path = entry
        try:
            fcntl.flock(fd, fcntl.LOCK_UN)
        except OSError:
            pass
        try:
            os.close(fd)
        except OSError:
            pass


def active_peers(
    symbol: str,
    *,
    exclude_profile: Optional[str] = None,
    api_key: Optional[str] = None,
    lock_dir: Optional[Path] = None,
) -> list[dict[str, Any]]:
    """Return metadata dicts for all *live* sibling processes watching ``symbol`` on this account."""
    acct = account_key(api_key)
    if not acct:
        return []
    sym = str(symbol).upper().strip()
    d = Path(lock_dir) if lock_dir is not None else _default_lock_dir()
    if not d.is_dir():
        return []
    prefix = f"peer_{acct}_{_safe_token(sym)}_"
    excl = str(exclude_profile or "").strip()
    with _LOCK:
        own_paths = {p.resolve() for _k, (_fd, p) in _PEER_FDS.items()}
    out: list[dict[str, Any]] = []
    for p in sorted(d.glob(f"{prefix}*.lock")):
        try:
            rp = p.resolve()
        except OSError:
            continue
        if rp in own_paths:
            continue
        meta = _probe_flock_held(p)
        if meta is None:
            continue
        prof = str(meta.get("profile") or "")
        if excl and prof == excl:
            continue
        out.append(meta)
    return out


def any_other_live_peer(
    symbol: str,
    *,
    api_key: Optional[str] = None,
    lock_dir: Optional[Path] = None,
) -> Optional[str]:
    """Return formatted owner summary if ANY other process has registered a live peer for ``symbol``."""
    peers = active_peers(symbol, api_key=api_key, lock_dir=lock_dir)
    if not peers:
        return None
    first = peers[0]
    return f"pid={first.get('pid', '?')} profile={first.get('profile', '?')} symbol={symbol.upper()} root={first.get('data_root', '?')}"


# ── 2. Active Trade Slot Lease (Pending / Open Exclusivity) ─────────────────

def acquire_trade_lease(
    symbol: str,
    profile_id: str,
    data_root: str,
    *,
    state: str = "active",
    api_key: Optional[str] = None,
    lock_dir: Optional[Path] = None,
) -> tuple[bool, Optional[dict[str, Any]]]:
    """Atomically claim the exclusive active-trade lease for ``(account, symbol)``.

    Returns ``(True, own_meta)`` if acquired (or already held by this process), or
    ``(False, holder_meta)`` if another live process currently holds the trade slot.
    Also persists ``last_claim_<acct>_<SYM>.json`` so a ``kill -9`` crash leaves a
    fail-closed breadcrumb for sibling processes.
    """
    acct = account_key(api_key)
    if not acct:
        return True, None
    sym = str(symbol).upper().strip()
    pid_str = str(profile_id or "default").strip()
    key = (acct, sym)
    now_ms = int(time.time() * 1000)
    with _LOCK:
        existing = _LEASE_FDS.get(key)
        if existing is not None:
            fd, path, meta = existing
            if meta.get("profile") != pid_str:
                return False, dict(meta)
            meta = {**meta, "state": str(state), "updated_ms": now_ms}
            try:
                os.ftruncate(fd, 0)
                os.lseek(fd, 0, os.SEEK_SET)
                os.write(fd, (json.dumps(meta, ensure_ascii=False) + "\n").encode("utf-8"))
            except OSError:
                pass
            _LEASE_FDS[key] = (fd, path, meta)
            return True, dict(meta)

        path = _lease_path(acct, sym, lock_dir=lock_dir)
        path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(str(path), os.O_CREAT | os.O_RDWR, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            os.close(fd)
            holder = _read_lock_meta(path) or {"locked": True}
            return False, holder

        meta = {
            "pid": os.getpid(),
            "profile": pid_str,
            "data_root": str(data_root),
            "symbol": sym,
            "state": str(state),
            "acquired_ms": now_ms,
            "updated_ms": now_ms,
        }
        os.ftruncate(fd, 0)
        os.write(fd, (json.dumps(meta, ensure_ascii=False) + "\n").encode("utf-8"))
        _LEASE_FDS[key] = (fd, path, meta)
        try:
            write_json(_last_claim_path(acct, sym, lock_dir=lock_dir), meta)
        except OSError:
            pass
        return True, dict(meta)


def release_trade_lease(
    symbol: str,
    profile_id: Optional[str] = None,
    *,
    clear_breadcrumb: bool = True,
    api_key: Optional[str] = None,
    lock_dir: Optional[Path] = None,
) -> None:
    """Release the exclusive trade lease for ``(account, symbol)`` once cleanly flat."""
    acct = account_key(api_key)
    if not acct:
        return
    sym = str(symbol).upper().strip()
    key = (acct, sym)
    with _LOCK:
        existing = _LEASE_FDS.get(key)
        if existing is None:
            return
        fd, _path, meta = existing
        if profile_id and meta.get("profile") != str(profile_id):
            return
        _LEASE_FDS.pop(key, None)
        if clear_breadcrumb:
            bc = _last_claim_path(acct, sym, lock_dir=lock_dir)
            try:
                cur_bc = read_json(bc)
                if not isinstance(cur_bc, dict) or cur_bc.get("profile") == meta.get("profile"):
                    bc.unlink(missing_ok=True)
            except OSError:
                pass
        try:
            fcntl.flock(fd, fcntl.LOCK_UN)
        except OSError:
            pass
        try:
            os.close(fd)
        except OSError:
            pass


def inspect_trade_lease(
    symbol: str,
    my_profile: Optional[str] = None,
    *,
    api_key: Optional[str] = None,
    lock_dir: Optional[Path] = None,
) -> dict[str, Any]:
    """Read-only inspection of the trade slot for ``(account, symbol)``.

    Returns dict with keys:
      - ``status``: ``"free"`` | ``"held_by_self"`` | ``"held_by_other"`` | ``"unclean_other"``
      - ``holder``: metadata dict of current/unclean holder (or None)
    """
    acct = account_key(api_key)
    if not acct:
        return {"status": "free", "holder": None}
    sym = str(symbol).upper().strip()
    mine = str(my_profile or "").strip()
    key = (acct, sym)
    with _LOCK:
        existing = _LEASE_FDS.get(key)
    if existing is not None:
        _, _, meta = existing
        if not mine or meta.get("profile") == mine:
            return {"status": "held_by_self", "holder": dict(meta)}
        return {"status": "held_by_other", "holder": dict(meta)}

    lpath = _lease_path(acct, sym, lock_dir=lock_dir)
    other = _probe_flock_held(lpath)
    if other is not None:
        return {"status": "held_by_other", "holder": other}

    # Flock is free — check if a different profile crashed without cleanly releasing flat.
    bc_path = _last_claim_path(acct, sym, lock_dir=lock_dir)
    bc = read_json(bc_path) if bc_path.is_file() else None
    if isinstance(bc, dict):
        bc_prof = str(bc.get("profile") or "").strip()
        if bc_prof and (not mine or bc_prof != mine):
            return {"status": "unclean_other", "holder": bc}
    return {"status": "free", "holder": None}


def clear_unclean_breadcrumb(
    symbol: str,
    *,
    api_key: Optional[str] = None,
    lock_dir: Optional[Path] = None,
) -> bool:
    """Clear a stale ``last_claim`` breadcrumb ONLY after verifying the exchange is completely flat.

    Acquires a brief non-blocking lease flock before unlinking so a sibling process that
    just restarted and claimed the lease concurrently never loses its fresh breadcrumb.
    Returns True if the breadcrumb was cleared (or absent), False if the lease is now held.
    """
    acct = account_key(api_key)
    if not acct:
        return True
    sym = str(symbol).upper().strip()
    key = (acct, sym)
    lpath = _lease_path(acct, sym, lock_dir=lock_dir)
    bc_path = _last_claim_path(acct, sym, lock_dir=lock_dir)
    with _LOCK:
        if key in _LEASE_FDS:
            return False
        lpath.parent.mkdir(parents=True, exist_ok=True)
        fd = -1
        try:
            fd = os.open(str(lpath), os.O_CREAT | os.O_RDWR, 0o600)
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            if fd >= 0:
                try:
                    os.close(fd)
                except OSError:
                    pass
            return False
        except OSError:
            if fd >= 0:
                try:
                    os.close(fd)
                except OSError:
                    pass
            return False
        try:
            bc_path.unlink(missing_ok=True)
            return True
        except OSError:
            return False
        finally:
            try:
                fcntl.flock(fd, fcntl.LOCK_UN)
            except OSError:
                pass
            try:
                os.close(fd)
            except OSError:
                pass


# ── 3. Higher-Timeframe Macro-Boundary Priority Barrier ─────────────────────

def publish_macro_barrier(
    symbol: str,
    profile_id: str,
    cutoff_ms: int,
    outcome: str,
    *,
    api_key: Optional[str] = None,
    lock_dir: Optional[Path] = None,
) -> None:
    """Publish this profile's outcome (``claimed`` or ``passed``) at a shared macro cutoff."""
    acct = account_key(api_key)
    if not acct:
        return
    sym = str(symbol).upper().strip()
    path = _barrier_path(acct, sym, cutoff_ms, lock_dir=lock_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "symbol": sym,
        "profile": str(profile_id),
        "cutoff_ms": int(cutoff_ms),
        "outcome": str(outcome),
        "pid": os.getpid(),
        "ts_ms": int(time.time() * 1000),
    }
    try:
        write_json(path, payload)
        _prune_old_barriers(path.parent, acct, sym)
    except OSError:
        pass


def _prune_old_barriers(lock_dir: Path, acct: str, sym: str, max_age_ms: int = 86_400_000) -> None:
    cutoff = int(time.time() * 1000) - max_age_ms
    prefix = f"barrier_{acct}_{_safe_token(sym)}_"
    for p in lock_dir.glob(f"{prefix}*.json"):
        try:
            stem_ts = int(p.stem.rsplit("_", 1)[-1])
            if stem_ts < cutoff:
                p.unlink(missing_ok=True)
        except (ValueError, OSError):
            continue


def wait_for_higher_timeframe_peers(
    symbol: str,
    my_profile: str,
    my_macro_ms: int,
    cutoff_ms: int,
    *,
    timeout_seconds: float = 90.0,
    poll_interval: float = 0.5,
    on_wait_start: Optional[Callable[[list[str]], None]] = None,
    stop_event: Optional[threading.Event] = None,
    api_key: Optional[str] = None,
    lock_dir: Optional[Path] = None,
) -> tuple[str, Optional[str]]:
    """Wait for any live higher-timeframe peer whose macro boundary aligns with ``cutoff_ms``.

    Returns ``(decision, peer_profile)`` where ``decision`` is one of:
      - ``"proceed"``: no higher-timeframe peer active on this cutoff, peer passed, peer died, or timeout (fail-open).
      - ``"claimed"``: a higher-timeframe peer claimed the trade slot at this cutoff (skip cycle, 0 LLM tokens).
      - ``"held_by_other"``: another profile acquired the trade lease while waiting.
      - ``"stopped"``: ``stop_event`` was set while waiting.
    """
    acct = account_key(api_key)
    if not acct:
        return "proceed", None
    sym = str(symbol).upper().strip()
    htf_peers = [
        p for p in active_peers(sym, exclude_profile=my_profile, api_key=api_key, lock_dir=lock_dir)
        if int(p.get("macro_ms") or 0) > int(my_macro_ms)
        and int(cutoff_ms) % int(p.get("macro_ms") or 1) == 0
    ]
    if not htf_peers:
        return "proceed", None

    if callable(on_wait_start):
        try:
            on_wait_start([str(p.get("profile") or "") for p in htf_peers])
        except Exception:  # noqa: BLE001
            pass

    bpath = _barrier_path(acct, sym, cutoff_ms, lock_dir=lock_dir)
    deadline = time.monotonic() + max(0.0, float(timeout_seconds))
    while True:
        if stop_event is not None and stop_event.is_set():
            return "stopped", None
        lease = inspect_trade_lease(sym, my_profile, api_key=api_key, lock_dir=lock_dir)
        if lease["status"] in ("held_by_other", "unclean_other"):
            holder = lease.get("holder") or {}
            return "held_by_other", str(holder.get("profile") or "")
        if bpath.is_file():
            doc = read_json(bpath)
            if isinstance(doc, dict) and str(doc.get("profile") or "") != str(my_profile):
                out = str(doc.get("outcome") or "").strip().lower()
                if out == "claimed":
                    return "claimed", str(doc.get("profile") or "")
                if out == "passed":
                    return "proceed", str(doc.get("profile") or "")
        # Re-check whether any higher-timeframe peer is still alive (fail-open if it died)
        still_alive = [
            p for p in active_peers(sym, exclude_profile=my_profile, api_key=api_key, lock_dir=lock_dir)
            if int(p.get("macro_ms") or 0) > int(my_macro_ms)
            and int(cutoff_ms) % int(p.get("macro_ms") or 1) == 0
        ]
        if not still_alive:
            return "proceed", None
        if time.monotonic() >= deadline:
            return "proceed", None
        time.sleep(max(0.05, min(float(poll_interval), max(0.05, deadline - time.monotonic()))))


class SymbolLeaseCoordinator:
    """Per-LiveLoop adapter wrapping cross-process peer, lease, and barrier coordination.

    When ``enabled=False`` (Paper Live, fake unit-test brokers, or no BINANCE_API_KEY),
    every method is a zero-overhead pass-through.
    """

    def __init__(
        self,
        symbol: str,
        profile_id: str,
        macro_ms: int,
        data_root: str,
        *,
        enabled: bool = True,
        barrier_timeout_seconds: float = 90.0,
        api_key: Optional[str] = None,
        lock_dir: Optional[Path] = None,
    ) -> None:
        self.symbol = str(symbol).upper()
        self.profile_id = str(profile_id or "15m_1h")
        self.macro_ms = int(macro_ms)
        self.data_root = str(data_root)
        self.enabled = bool(enabled and account_key(api_key) is not None)
        self.barrier_timeout_seconds = float(barrier_timeout_seconds)
        self._api_key = api_key
        self._lock_dir = lock_dir
        self._status: dict[str, Any] = {"status": "free", "holder": None, "peers": []}
        self._deferred_reconcile = False
        self._barrier_claim_lock = threading.Lock()
        self._barrier_claim_cutoff_ms: Optional[int] = None

    def status_dict(self) -> dict[str, Any]:
        return dict(self._status)

    def is_blocked_by_other(self) -> bool:
        """True if another profile currently holds the trade lease or left an unclean exit (fresh local flock check)."""
        if not self.enabled:
            return False
        insp = inspect_trade_lease(self.symbol, self.profile_id, api_key=self._api_key, lock_dir=self._lock_dir)
        self._update_status(insp)
        return insp["status"] in ("held_by_other", "unclean_other")

    def pending_barrier_cutoff(self) -> Optional[int]:
        with self._barrier_claim_lock:
            return self._barrier_claim_cutoff_ms

    def clear_barrier_claim(self, expected_cutoff_ms: Optional[int] = None) -> None:
        with self._barrier_claim_lock:
            if expected_cutoff_ms is None or self._barrier_claim_cutoff_ms == expected_cutoff_ms:
                self._barrier_claim_cutoff_ms = None

    def has_sibling_peers(self) -> bool:
        if not self.enabled:
            return False
        return bool(
            active_peers(
                self.symbol,
                exclude_profile=self.profile_id,
                api_key=self._api_key,
                lock_dir=self._lock_dir,
            )
        )

    def should_skip_initial_reconcile(self) -> bool:
        if not self.enabled:
            return False
        insp = inspect_trade_lease(self.symbol, self.profile_id, api_key=self._api_key, lock_dir=self._lock_dir)
        if insp["status"] in ("held_by_other", "unclean_other"):
            self._deferred_reconcile = True
            self._update_status(insp)
            return True
        return False

    def _update_status(self, insp: dict[str, Any]) -> None:
        peers = [
            str(p.get("profile") or "")
            for p in active_peers(
                self.symbol,
                exclude_profile=self.profile_id,
                api_key=self._api_key,
                lock_dir=self._lock_dir,
            )
            if p.get("profile")
        ]
        holder = insp.get("holder")
        self._status = {
            "status": str(insp.get("status") or "free"),
            "holder": (str(holder.get("profile") or "") if isinstance(holder, dict) else None),
            "peers": peers,
        }

    def before_tick(self, broker: Any, runner: Any) -> tuple[bool, Optional[str]]:
        """Check cross-process lease before running broker/cycle work.

        Returns ``(can_trade, block_reason)``. When ``can_trade`` is False, the caller
        must skip ``runner.on_bar()``, ``broker.get_position()``, and ``async_cycle``.
        """
        if not self.enabled:
            return True, None
        insp = inspect_trade_lease(self.symbol, self.profile_id, api_key=self._api_key, lock_dir=self._lock_dir)
        self._update_status(insp)
        st = insp["status"]
        holder_prof = self._status.get("holder") or "other"
        if st == "held_by_other":
            self._deferred_reconcile = True
            return False, f"other_profile_active:{holder_prof}"
        if st == "unclean_other":
            # Sibling crashed without releasing flat -> read-only exchange check (Fail-Closed).
            try:
                pos = broker.get_position(self.symbol)
                open_fn = getattr(broker, "open_order_count", None)
                ext_n = int(open_fn(self.symbol) or 0) if callable(open_fn) else 0
            except Exception:  # noqa: BLE001 - fail closed on broker error
                return False, f"unclean_peer_exit:{holder_prof}"
            if pos is not None or ext_n > 0:
                self._deferred_reconcile = True
                return False, f"unclean_peer_exit:{holder_prof}"
            # Verified completely flat on exchange -> atomically clear stale breadcrumb (only if still unheld)
            cleared = clear_unclean_breadcrumb(self.symbol, api_key=self._api_key, lock_dir=self._lock_dir)
            insp = inspect_trade_lease(self.symbol, self.profile_id, api_key=self._api_key, lock_dir=self._lock_dir)
            self._update_status(insp)
            if (not cleared) or insp["status"] in ("held_by_other", "unclean_other"):
                self._deferred_reconcile = True
                hp = self._status.get("holder") or "other"
                prefix = "other_profile_active" if insp["status"] == "held_by_other" else "unclean_peer_exit"
                return False, f"{prefix}:{hp}"
        if self._deferred_reconcile:
            try:
                runner.reconcile()
            except Exception as exc:  # noqa: BLE001 - keep deferred flag & retry next tick (fail closed)
                return False, f"deferred_reconcile_error:{type(exc).__name__}"
            self._deferred_reconcile = False
        return True, None

    def claim_for_entry(self) -> tuple[bool, Optional[str]]:
        if not self.enabled:
            return True, None
        ok, meta = acquire_trade_lease(
            self.symbol,
            self.profile_id,
            self.data_root,
            state="submitting",
            api_key=self._api_key,
            lock_dir=self._lock_dir,
        )
        if ok:
            self._update_status({"status": "held_by_self", "holder": meta})
            return True, None
        holder_prof = str((meta or {}).get("profile") or "other")
        self._update_status({"status": "held_by_other", "holder": meta})
        return False, holder_prof

    def after_tick(self, has_active_trade: bool) -> None:
        if not self.enabled:
            return
        if has_active_trade:
            acquire_trade_lease(
                self.symbol,
                self.profile_id,
                self.data_root,
                state="active",
                api_key=self._api_key,
                lock_dir=self._lock_dir,
            )
            insp = inspect_trade_lease(self.symbol, self.profile_id, api_key=self._api_key, lock_dir=self._lock_dir)
            self._update_status(insp)
        else:
            release_trade_lease(
                self.symbol,
                self.profile_id,
                clear_breadcrumb=True,
                api_key=self._api_key,
                lock_dir=self._lock_dir,
            )
            insp = inspect_trade_lease(self.symbol, self.profile_id, api_key=self._api_key, lock_dir=self._lock_dir)
            self._update_status(insp)

    def wait_barrier(
        self,
        symbol: str,
        cutoff_ms: int,
        *,
        on_stage: Optional[Callable[[str], None]] = None,
        stop_event: Optional[threading.Event] = None,
    ) -> tuple[str, Optional[str]]:
        if not self.enabled:
            return "proceed", None
        return wait_for_higher_timeframe_peers(
            symbol,
            self.profile_id,
            self.macro_ms,
            cutoff_ms,
            timeout_seconds=self.barrier_timeout_seconds,
            on_wait_start=(lambda _peers: on_stage("wait_peer")) if callable(on_stage) else None,
            stop_event=stop_event,
            api_key=self._api_key,
            lock_dir=self._lock_dir,
        )

    def publish_barrier(
        self,
        symbol: str,
        cutoff_ms: int,
        produced_order: bool,
        *,
        stop_event: Optional[threading.Event] = None,
    ) -> None:
        if not self.enabled:
            return
        if not self.has_sibling_peers():
            return
        stopping = bool(stop_event is not None and stop_event.is_set())
        if produced_order and not stopping:
            ok, _ = self.claim_for_entry()
            if ok and stop_event is not None and stop_event.is_set():
                # Loop stopped concurrently while claiming -> immediately undo claim so sibling isn't wedged
                self.clear_barrier_claim()
                release_trade_lease(
                    symbol,
                    self.profile_id,
                    clear_breadcrumb=True,
                    api_key=self._api_key,
                    lock_dir=self._lock_dir,
                )
                ok = False
            elif ok:
                with self._barrier_claim_lock:
                    self._barrier_claim_cutoff_ms = int(cutoff_ms)
            publish_macro_barrier(
                symbol,
                self.profile_id,
                cutoff_ms,
                "claimed" if ok else "passed",
                api_key=self._api_key,
                lock_dir=self._lock_dir,
            )
        else:
            publish_macro_barrier(
                symbol,
                self.profile_id,
                cutoff_ms,
                "passed",
                api_key=self._api_key,
                lock_dir=self._lock_dir,
            )
