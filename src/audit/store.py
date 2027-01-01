"""Unified Audit Store: canonical reader, logical-key deduplication & filled/no_fill split.

Eliminates double-counting when config evolution updates `audit_params_hash` (e.g. tuning
One-Shot ExitPolicy or switching execution pair to FDUSD) and centralizes Actual (Live +
Paper) and LLM Counterfactual loading for both Dashboard APIs and the Evolution Layer.
"""
from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
import threading
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

from src.execution.audit_params import cost_model
from src.execution.exit_policies import load_one_shot_exit_config
from src.execution.ledger import ExecutionLedger
from src.execution.live_registry import paper_live_root
from src.pipeline import profile as _profile
from src.pipeline.data import load_system_config
from src.pipeline.execution_outcome_audit import (
    actual_unfilled_payloads,
    build_actual_payload,
    build_actual_unfilled_payload,
)
from src.pipeline.llm_strategy import runner as llm_runner
from src.store import artifacts, keys
from src.store.history import interval_ms, load_klines
from src.store.io import _clone_json
from src.store.paths import data_root_for, klines_path

_PAPER_AUDIT_LOCK = threading.Lock()
# (paper_root, data_root, symbol, micro_iv, include_unfilled, with_bars)
#   -> ((ledger_sig, klines_sig, aph), [payload_dicts])
_PAPER_AUDIT_CACHE: Dict[
    Tuple[str, str, str, str, bool, bool],
    Tuple[Tuple[Optional[Tuple[int, int, int]], Optional[Tuple[int, int, int]], str], List[dict]],
] = {}


def clear_paper_audit_cache() -> None:
    """Clear cached per-symbol Paper Live actual audit snapshots."""
    with _PAPER_AUDIT_LOCK:
        _PAPER_AUDIT_CACHE.clear()


def _file_sig(path: Optional[Path]) -> Optional[Tuple[int, int, int]]:
    if path is None:
        return None
    try:
        st = Path(path).stat()
        return (st.st_mtime_ns, st.st_size, st.st_ino)
    except OSError:
        return None


def _min_closed_trade_start_ms(closed: List[dict], bar_ms: int) -> Optional[int]:
    ts_vals: List[int] = []
    for st in closed:
        fill_ts = int((st.get("filled") or {}).get("ts") or 0)
        sub_ts = int((st.get("submitted") or {}).get("ts") or 0)
        t = fill_ts if fill_ts > 0 else sub_ts
        if t > 0:
            ts_vals.append(t)
    if not ts_vals:
        return None
    return max(0, min(ts_vals) - max(1, int(bar_ms)))


def is_filled_audit(record: dict) -> bool:
    """Return True if an audit payload or flattened view represents a filled trade (not `no_fill`)."""
    if not isinstance(record, dict):
        return False
    raw_out = record.get("outcome")
    out: dict[str, Any] = raw_out if isinstance(raw_out, dict) else record
    if out.get("filled") is False:
        return False
    reason = str(out.get("exit_reason") or "").strip().lower()
    if reason == "no_fill":
        return False
    return True


def split_filled_and_unfilled(records: Iterable[dict]) -> Tuple[List[dict], List[dict]]:
    """Split audit records into `(filled_trades, unfilled_no_fill_records)`."""
    filled: List[dict] = []
    unfilled: List[dict] = []
    for r in records:
        if is_filled_audit(r):
            filled.append(r)
        else:
            unfilled.append(r)
    return filled, unfilled


def active_llm_audit_params_hash(symbol: str, cfg: Optional[dict] = None) -> str:
    """Compute the currently active `llm_outcome_audit` params hash for a symbol."""
    cfg = cfg or load_system_config()
    prof = _profile.active_profile(cfg)
    macro_minutes = int(prof.get("macro_minutes") or (interval_ms(str(prof["macro"])) // 60_000))
    to_raw = prof.get("audit_timeout_macro_bars")
    timeout_macro_bars = int(to_raw) if to_raw is not None else 72
    prof_id = str(prof.get("id") or "").strip() or None
    try:
        os_cfg = load_one_shot_exit_config(profile_id=prof_id)
    except TypeError:
        os_cfg = load_one_shot_exit_config()
    ep_sig = {"one_shot": asdict(os_cfg)} if (os_cfg is not None and getattr(os_cfg, "enabled", False)) else {"one_shot_enabled": False}
    return keys.canon_hash({
        "audit_params": keys.audit_params_hash(symbol),
        "audit_timeout_macro_bars": timeout_macro_bars,
        "macro_minutes": macro_minutes,
        "exit_policy": ep_sig,
    })


def _llm_logical_key(a: dict) -> Tuple[str, str]:
    sym = str(a.get("symbol") or "").upper()
    ref = str(a.get("decision_ref") or a.get("source_key") or a.get("decision_key") or "")
    if not ref and a.get("run_id"):
        ref = f"llm_strategy_run:{a['run_id']}"
    if not ref:
        ref = str(a.get("key") or "")
    return sym, ref


def _actual_logical_key(a: dict) -> Tuple[str, str]:
    sym = str(a.get("symbol") or "").upper()
    eref = str(a.get("execution_ref") or a.get("owner") or a.get("key") or "")
    return sym, eref


def dedup_llm_audits(
    items: Iterable[dict],
    *,
    preferred_aph_by_sym: Optional[Dict[str, str]] = None,
) -> List[dict]:
    """Deduplicate counterfactual LLM audits by `(symbol, decision_ref)`.

    When multiple audits exist for the same decision (e.g. after One-Shot or fee-model
    evolution), prefers the artifact matching the active `audit_params_hash`, then the
    newest `created_at` timestamp.
    """
    best: Dict[Tuple[str, str], Tuple[Tuple[int, str, str], dict]] = {}
    pref = preferred_aph_by_sym or {}
    for a in items:
        if not isinstance(a, dict):
            continue
        lk = _llm_logical_key(a)
        sym = lk[0]
        matches_active = 1 if (pref.get(sym) and str(a.get("audit_params_hash") or "") == pref[sym]) else 0
        rank = (matches_active, str(a.get("created_at") or ""), str(a.get("key") or ""))
        prev = best.get(lk)
        if prev is None or rank > prev[0]:
            best[lk] = (rank, a)
    return [v[1] for v in best.values()]


def dedup_actual_audits(items: Iterable[dict]) -> List[dict]:
    """Deduplicate actual execution audits by `(symbol, execution_ref, mode)`, preferring filled then newest."""
    best: Dict[Tuple[Tuple[str, str], str], Tuple[Tuple[int, str, str], dict]] = {}
    for a in items:
        if not isinstance(a, dict):
            continue
        mode = str((a.get("outcome") or {}).get("mode") or "live").strip().lower()
        lk = (_actual_logical_key(a), mode)
        rank = (1 if is_filled_audit(a) else 0, str(a.get("created_at") or ""), str(a.get("key") or ""))
        prev = best.get(lk)
        if prev is None or rank > prev[0]:
            best[lk] = (rank, a)
    return [v[1] for v in best.values()]


def load_llm_audits(
    symbols: Iterable[str],
    cfg: Optional[dict] = None,
    *,
    include_unfilled: bool = False,
    prefer_active_params: bool = True,
    ts_from: Optional[int] = None,
    ts_to: Optional[int] = None,
) -> List[dict]:
    """Load deduplicated `llm_outcome_audit` artifacts across `symbols`."""
    cfg = cfg or load_system_config()
    syms = [str(s).upper() for s in symbols]
    raw: List[dict] = []
    pref: Dict[str, str] = {}
    for s in syms:
        if prefer_active_params:
            try:
                pref[s] = active_llm_audit_params_hash(s, cfg)
            except Exception:  # noqa: BLE001
                pass
        raw.extend(artifacts.list_artifacts("llm_outcome_audit", s, cfg))

    deduped = dedup_llm_audits(raw, preferred_aph_by_sym=pref if prefer_active_params else None)
    out: List[dict] = []
    for a in deduped:
        if not include_unfilled and not is_filled_audit(a):
            continue
        ts_val = int((a.get("outcome") or {}).get("exit_ts") or a.get("ts") or 0)
        if ts_from is not None and ts_val < int(ts_from):
            continue
        if ts_to is not None and ts_val > int(ts_to):
            continue
        out.append(a)
    return out


def _lookup_llm_run(symbol: str, decision_ref: Any, cfg: dict) -> Optional[dict]:
    ref = str(decision_ref or "")
    if not ref.startswith("llm_strategy_run:"):
        return None
    rid = ref.split(":", 1)[1].strip()
    if not rid:
        return None
    try:
        return llm_runner.read_run(symbol, rid, cfg)
    except Exception:  # noqa: BLE001
        return None


def load_paper_actual_audits(
    symbols: Iterable[str],
    cfg: Optional[dict] = None,
    *,
    include_unfilled: bool = False,
    with_bars: bool = True,
    on_error: Optional[Callable[[str, Optional[str], Exception], None]] = None,
) -> List[dict]:
    """Build read-only actual audit payloads from isolated Paper Live ledgers (with MFE/MAE & attribution)."""
    cfg = cfg or load_system_config()
    p_root = paper_live_root(cfg)
    d_root = data_root_for(cfg)
    try:
        p_root_key = str(Path(p_root).resolve())
    except OSError:
        p_root_key = str(p_root)
    try:
        d_root_key = str(Path(d_root).resolve())
    except OSError:
        d_root_key = str(d_root)

    micro_iv = "15m"
    if with_bars:
        try:
            micro_iv = str(_profile.active_profile(cfg).get("micro") or "15m")
        except Exception:  # noqa: BLE001
            micro_iv = "15m"
    bar_ms = max(1, int(interval_ms(micro_iv)))

    payloads: List[dict] = []
    for s_raw in symbols:
        s = str(s_raw).upper()
        try:
            cost = cost_model(s)
            aph = keys.audit_params_hash(s)
            ledger = ExecutionLedger(s, root=p_root)
            ledger_sig = _file_sig(ledger.path)
            kl_path = klines_path(s, micro_iv, cfg) if with_bars else None
            klines_sig = _file_sig(kl_path)
            cache_key = (p_root_key, d_root_key, s, micro_iv, bool(include_unfilled), bool(with_bars))
            sig = (ledger_sig, klines_sig, aph)
            with _PAPER_AUDIT_LOCK:
                hit = _PAPER_AUDIT_CACHE.get(cache_key)
                if hit is not None and hit[0] == sig:
                    payloads.extend(_clone_json(p) for p in hit[1])
                    continue

            closed = ledger.closed_trades()
            unfilled = ledger.unfilled_orders() if include_unfilled else []
        except Exception as exc:  # noqa: BLE001
            if callable(on_error):
                on_error(s, None, exc)
            continue

        bars: Optional[List[dict]] = None
        had_error = False
        if with_bars and closed:
            try:
                start_ms = _min_closed_trade_start_ms(closed, bar_ms)
                bars = load_klines(s, micro_iv, cfg, start_ms=start_ms)
            except Exception:  # noqa: BLE001
                bars = None
                had_error = True

        sym_payloads: List[dict] = []
        for st in closed:
            try:
                dref = (st.get("submitted") or {}).get("decision_ref")
                rec = _lookup_llm_run(s, dref, cfg)
                sym_payloads.append(build_actual_payload(s, st, cost, aph, bars=bars, run_rec=rec))
            except Exception as exc:  # noqa: BLE001
                had_error = True
                if callable(on_error):
                    on_error(s, st.get("execution_ref"), exc)
        for st in unfilled:
            try:
                dref = (st.get("submitted") or {}).get("decision_ref")
                rec = _lookup_llm_run(s, dref, cfg)
                sym_payloads.append(build_actual_unfilled_payload(s, st, cost, aph, run_rec=rec))
            except Exception as exc:  # noqa: BLE001
                had_error = True
                if callable(on_error):
                    on_error(s, st.get("execution_ref"), exc)

        if not had_error:
            # Verify files did not mutate mid-build before caching
            sig_after = (_file_sig(ledger.path), _file_sig(kl_path), aph)
            if sig_after == sig:
                with _PAPER_AUDIT_LOCK:
                    _PAPER_AUDIT_CACHE[cache_key] = (sig, [_clone_json(p) for p in sym_payloads])
        payloads.extend(sym_payloads)
    return dedup_actual_audits(payloads)


def load_actual_audits(
    symbols: Iterable[str],
    cfg: Optional[dict] = None,
    *,
    include_live: bool = True,
    include_paper: bool = True,
    include_unfilled: bool = False,
    with_bars: bool = True,
    ts_from: Optional[int] = None,
    ts_to: Optional[int] = None,
    on_paper_error: Optional[Callable[[str, Optional[str], Exception], None]] = None,
) -> List[dict]:
    """Load deduplicated Actual (Live + optional Paper Live + optional unfilled `no_fill`) payloads."""
    cfg = cfg or load_system_config()
    syms = [str(s).upper() for s in symbols]
    raw: List[dict] = []
    if include_live:
        for s in syms:
            for a in artifacts.list_artifacts("execution_outcome_audit", s, cfg):
                # Never leak Paper Live records into Live-only queries (include_paper=False)
                if (not include_paper) and str((a.get("outcome") or {}).get("mode") or "").strip().lower() == "paper":
                    continue
                raw.append(a)
            if include_unfilled:
                try:
                    raw.extend(actual_unfilled_payloads(s, cfg=cfg))
                except Exception:  # noqa: BLE001
                    pass
    live_dedup = dedup_actual_audits(raw)
    if not include_unfilled:
        live_dedup = [a for a in live_dedup if is_filled_audit(a)]
    combined = list(live_dedup)
    if include_paper:
        paper_dedup = load_paper_actual_audits(
            syms, cfg, include_unfilled=include_unfilled, with_bars=with_bars, on_error=on_paper_error
        )
        # Keep Live and Paper namespaces distinct by including mode in the cross-ledger key
        seen_live = {
            (_actual_logical_key(a), str((a.get("outcome") or {}).get("mode") or "live").strip().lower())
            for a in live_dedup
        }
        for p in paper_dedup:
            p_mode = str((p.get("outcome") or {}).get("mode") or "paper").strip().lower()
            if (_actual_logical_key(p), p_mode) not in seen_live:
                combined.append(p)

    if ts_from is None and ts_to is None:
        return combined
    out: List[dict] = []
    for a in combined:
        ts_val = int((a.get("outcome") or {}).get("exit_ts") or a.get("ts") or 0)
        if ts_from is not None and ts_val < int(ts_from):
            continue
        if ts_to is not None and ts_val > int(ts_to):
            continue
        out.append(a)
    return out
