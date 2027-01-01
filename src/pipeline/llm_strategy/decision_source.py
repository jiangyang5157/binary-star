"""Read-only DecisionSource adapter for persisted `llm_strategy_run` artifacts.

Bridges `llm_strategy_run/v1` records into canonical `DecisionView` + `OrderIntent`
for `ExecutionRunner` while enforcing `check_live_hard_guard` and paper/live
transport isolation.
"""
from __future__ import annotations

from collections import OrderedDict
from datetime import datetime, timezone
from pathlib import Path
import re
import threading
from typing import Iterator, Optional

from src.execution.decision_sources import DecisionView
from src.execution.intents import OrderIntent
from src.pipeline import profile as _profile
from src.pipeline.data import load_system_config
from src.store.io import read_json

from . import runner
from .contract import RUN_SCHEMA
from .validation import DEFAULT_HARD_GUARD, check_live_hard_guard, load_hard_guard_config

HOUR = 3_600_000
MICRO = 900_000
# Only records produced by the automated LiveLoop cycle are executable by LiveLoop.
# Manual Tools runs (api / chat_manual) live in the same directory but must never be
# auto-executed (they have their own user-confirmed OTOCO path).
LIVE_TRANSPORT_KIND = "live_loop"
_TS_PREFIX_RE = re.compile(r"^(\d{8}T\d{6}Z)_")


def _normalize_mode(mode: Optional[str]) -> Optional[str]:
    if mode is None:
        return None
    m = str(mode).strip().lower()
    return m if m in ("paper", "live") else None


def _matches_live_transport(record: dict, mode: Optional[str]) -> bool:
    t = record.get("transport") or {}
    if t.get("kind") != LIVE_TRANSPORT_KIND:
        return False
    if mode is None:
        return True
    rec_mode = t.get("mode")
    return str(rec_mode).strip().lower() == mode if rec_mode is not None else False


def _parse_ts_prefix_ms(filename: str) -> Optional[int]:
    m = _TS_PREFIX_RE.match(filename)
    if not m:
        return None
    try:
        dt = datetime.strptime(m.group(1), "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
        return int(dt.timestamp() * 1000)
    except ValueError:
        return None


def _rec_sort_key(rec: dict) -> tuple[int, str, str]:
    return (
        int(rec.get("decision_as_of_ms") or 0),
        str(rec.get("created_at") or ""),
        str(rec.get("run_id") or ""),
    )


def _profile_bar_ms(cfg: Optional[dict]) -> tuple[int, int]:
    """Resolve (micro_ms, macro_ms) from active timeframe profile, falling back to (15m, 1h)."""
    try:
        from src.pipeline import profile as _profile
        from src.store.history import interval_ms
        prof = _profile.active_profile(cfg)
        micro_ms = int(interval_ms(str(prof["micro"])))
        macro_ms = int(interval_ms(str(prof["macro"])))
        if micro_ms > 0 and macro_ms >= micro_ms:
            return micro_ms, macro_ms
    except Exception:  # noqa: BLE001 - minimal synthetic cfg in tests falls back cleanly
        pass
    return MICRO, HOUR


def _make_decision_view(*, rationale: str = "", **kwargs) -> DecisionView:
    return DecisionView(rationale=rationale, **kwargs)


def record_to_decision_view(
    record: dict,
    *,
    max_fee_r: Optional[float] = None,
    min_rr_gross: Optional[float] = None,
    min_rr_net: Optional[float] = None,
    micro_ms: int = MICRO,
    macro_ms: Optional[int] = None,
    now_ms: Optional[int] = None,
    profile_id: Optional[str] = None,
) -> Optional[DecisionView]:
    """Convert one `llm_strategy_run/v1` record into a `DecisionView` with live hard-guard."""
    if not isinstance(record, dict):
        return None
    symbol = str(record.get("symbol") or "").upper()
    run_id = str(record.get("run_id") or "")
    cutoff_ms = int(record.get("decision_as_of_ms") or 0)
    if not symbol or not run_id or cutoff_ms <= 0:
        return None
    bar_ms = max(1, int(micro_ms))
    ts = cutoff_ms - bar_ms if cutoff_ms > bar_ms else cutoff_ms

    model_id = str((record.get("model") or {}).get("id") or "llm")
    prompt_id = str(record.get("prompt_id") or "llm_strategy")
    decision_ref = f"llm_strategy_run:{run_id}"
    status = str(record.get("status") or "")
    raw_dec = record.get("decision")
    dec = raw_dec if isinstance(raw_dec, dict) else {}
    action_raw = str(dec.get("action") or "").upper()
    rationale = str(dec.get("rationale") or "").strip()

    if status != "ok":
        reason = f"llm_{status or 'error'}"
        return _make_decision_view(
            symbol=symbol, ts=ts, action="hold", decision_ref=decision_ref,
            source_stage="llm_strategy_run", release=prompt_id, strategy=model_id,
            intent=None, reason_codes=(reason,), rationale=rationale,
        )

    if action_raw not in ("LIMIT", "MARKET"):
        return _make_decision_view(
            symbol=symbol, ts=ts, action="hold", decision_ref=decision_ref,
            source_stage="llm_strategy_run", release=prompt_id, strategy=model_id,
            intent=None, reason_codes=("llm_hold",), rationale=rationale,
        )

    guard = check_live_hard_guard(
        record.get("input") or {},
        dec,
        record.get("facts"),
        record.get("sizing"),
        max_fee_r=max_fee_r,
        min_rr_gross=min_rr_gross,
        min_rr_net=min_rr_net,
        now_ms=now_ms,
        decision_as_of_ms=cutoff_ms,
        macro_ms=macro_ms,
        profile_id=profile_id,
    )
    if not guard["allowed"]:
        reasons = tuple("hard_guard:" + str(b) for b in (guard.get("blocks") or ()))
        return _make_decision_view(
            symbol=symbol, ts=ts, action="hold", decision_ref=decision_ref,
            source_stage="llm_strategy_run", release=prompt_id, strategy=model_id,
            intent=None, reason_codes=reasons or ("hard_guard:blocked",),
            rationale=rationale,
        )

    order = dec.get("order") or {}
    side = str(order.get("side") or "").upper()
    if side not in ("LONG", "SHORT"):
        return _make_decision_view(
            symbol=symbol, ts=ts, action="hold", decision_ref=decision_ref,
            source_stage="llm_strategy_run", release=prompt_id, strategy=model_id,
            intent=None, reason_codes=("invalid_side",), rationale=rationale,
        )

    try:
        ref_price = float(dec["reference_price"])
        stop_loss = float(order["stop_loss"])
        take_profit = float(order["take_profit"])
        acct = (record.get("input") or {}).get("account_context") or {}
        risk_pct = float(acct.get("risk_pct") or 1.0)
        if action_raw == "LIMIT":
            order_type = "limit"
            lp_val = float(order["limit_price"])
            limit_price: Optional[float] = lp_val
            entry_ref = lp_val
            valid_hours = int(order["valid_for_hours"])
            timeout_min = max(60, valid_hours * 60)
            ok_code = "llm_limit_hard_guard_ok"
        else:
            order_type = "market"
            limit_price = None
            entry_ref = ref_price
            timeout_min = 0
            ok_code = "llm_market_hard_guard_ok"
    except (KeyError, TypeError, ValueError):
        return _make_decision_view(
            symbol=symbol, ts=ts, action="hold", decision_ref=decision_ref,
            source_stage="llm_strategy_run", release=prompt_id, strategy=model_id,
            intent=None, reason_codes=("malformed_order",), rationale=rationale,
        )

    intent = OrderIntent(
        symbol=symbol,
        side=side,
        order_type=order_type,
        entry_ref=entry_ref,
        stop_loss=stop_loss,
        take_profit=take_profit,
        risk_pct=risk_pct,
        decision_ref=decision_ref,
        release=prompt_id,
        strategy=model_id,
        source_stage="llm_strategy_run",
        limit_price=limit_price,
        pending_timeout_min=timeout_min,
    )
    return _make_decision_view(
        symbol=symbol,
        ts=ts,
        action="enter",
        decision_ref=decision_ref,
        source_stage="llm_strategy_run",
        release=prompt_id,
        strategy=model_id,
        intent=intent,
        reason_codes=(ok_code,),
        rationale=rationale,
    )


class LLMDecisionSource:
    """DecisionSource reading persisted `llm_strategy_run` records with live hard-guard.

    Scans ``<DATA_ROOT>/<SYM>/llm_strategy_run/*.json`` newest-first with
    per-file ``(mtime_ns, size, ino)`` caching so 15s polling avoids reparsing
    every ~160 KB JSON file on disk.
    """

    def __init__(
        self,
        cfg: Optional[dict] = None,
        *,
        max_fee_r: Optional[float] = None,
        min_rr_gross: Optional[float] = None,
        min_rr_net: Optional[float] = None,
        mode: Optional[str] = None,
    ) -> None:
        self.cfg = cfg
        self._profile_id: Optional[str] = _profile.profile_id_of(cfg) if cfg is not None else None
        try:
            hg = load_hard_guard_config(profile_id=self._profile_id)
        except Exception:  # noqa: BLE001
            hg = DEFAULT_HARD_GUARD
        self._max_fee_r_override = float(max_fee_r) if max_fee_r is not None else None
        self._min_rr_gross_override = float(min_rr_gross) if min_rr_gross is not None else None
        self._min_rr_net_override = float(min_rr_net) if min_rr_net is not None else None
        self._startup_hg = hg
        self.mode = _normalize_mode(mode)
        self._micro_ms, self._macro_ms = _profile_bar_ms(cfg)
        self._cache_lock = threading.Lock()
        self._file_cache: OrderedDict[str, tuple[tuple[int, int, int], Optional[dict]]] = OrderedDict()
        self._dir_cache: dict[str, tuple[tuple[int, int], list[Path]]] = {}

    @property
    def max_fee_r(self) -> float:
        if self._max_fee_r_override is not None:
            return self._max_fee_r_override
        try:
            return float(load_hard_guard_config(profile_id=self._profile_id).max_fee_r)
        except Exception:  # noqa: BLE001
            return float(self._startup_hg.max_fee_r)

    @property
    def min_rr_gross(self) -> float:
        if self._min_rr_gross_override is not None:
            return self._min_rr_gross_override
        try:
            return float(load_hard_guard_config(profile_id=self._profile_id).min_rr_gross)
        except Exception:  # noqa: BLE001
            return float(self._startup_hg.min_rr_gross)

    @property
    def min_rr_net(self) -> float:
        if self._min_rr_net_override is not None:
            return self._min_rr_net_override
        try:
            return float(load_hard_guard_config(profile_id=self._profile_id).min_rr_net)
        except Exception:  # noqa: BLE001
            return float(self._startup_hg.min_rr_net)

    def _list_json_paths_cached(self, d: Path) -> list[Path]:
        key = str(d)
        try:
            st = d.stat()
            sig = (st.st_mtime_ns, st.st_ino)
        except OSError:
            with self._cache_lock:
                self._dir_cache.pop(key, None)
            return []
        with self._cache_lock:
            hit = self._dir_cache.get(key)
            if hit is not None and hit[0] == sig:
                return list(hit[1])
        paths = sorted(d.glob("*.json"), key=lambda p: p.name, reverse=True)
        with self._cache_lock:
            self._dir_cache[key] = (sig, paths)
        return list(paths)

    def _read_cached(self, path: Path) -> Optional[dict]:
        key = str(path)
        try:
            st = path.stat()
            sig = (st.st_mtime_ns, st.st_size, st.st_ino)
        except OSError:
            with self._cache_lock:
                self._file_cache.pop(key, None)
            return None
        with self._cache_lock:
            hit = self._file_cache.get(key)
            if hit is not None and hit[0] == sig:
                self._file_cache.move_to_end(key)
                return hit[1]
        rec = read_json(path, default=None)
        with self._cache_lock:
            self._file_cache[key] = (sig, rec)
            self._file_cache.move_to_end(key)
            while len(self._file_cache) > 512:
                self._file_cache.popitem(last=False)
        return rec

    def _iter_live_runs_newest_first(
        self,
        symbol: str,
        *,
        as_of: Optional[int] = None,
    ) -> Iterator[dict]:
        sym = symbol.upper()
        cfg = self.cfg or load_system_config()
        d = runner._run_dir(sym, cfg)
        if not d.is_dir():
            return
        paths = self._list_json_paths_cached(d)
        if not paths:
            return
        as_of_i = int(as_of) if as_of is not None else None

        ts_groups: list[tuple[int, list[Path]]] = []
        other_paths: list[Path] = []
        for p in paths:
            file_ts = _parse_ts_prefix_ms(p.name)
            if file_ts is None:
                other_paths.append(p)
            else:
                if ts_groups and ts_groups[-1][0] == file_ts:
                    ts_groups[-1][1].append(p)
                else:
                    ts_groups.append((file_ts, [p]))

        other_recs: list[dict] = []
        micro_ms = self._micro_ms
        for p in other_paths:
            rec = self._read_cached(p)
            if not isinstance(rec, dict) or rec.get("schema") != RUN_SCHEMA:
                continue
            if not _matches_live_transport(rec, self.mode):
                continue
            if as_of_i is not None and (int(rec.get("decision_as_of_ms") or 0) - micro_ms) > as_of_i:
                continue
            other_recs.append(rec)
        other_recs.sort(key=_rec_sort_key, reverse=True)
        other_idx = 0

        for file_ts, group_paths in ts_groups:
            if as_of_i is not None and (file_ts - micro_ms) > as_of_i:
                continue
            while other_idx < len(other_recs) and int(other_recs[other_idx].get("decision_as_of_ms") or 0) > file_ts:
                yield other_recs[other_idx]
                other_idx += 1
            batch: list[dict] = []
            for p in group_paths:
                rec = self._read_cached(p)
                if not isinstance(rec, dict) or rec.get("schema") != RUN_SCHEMA:
                    continue
                if not _matches_live_transport(rec, self.mode):
                    continue
                if as_of_i is not None and (int(rec.get("decision_as_of_ms") or 0) - micro_ms) > as_of_i:
                    continue
                batch.append(rec)
            while other_idx < len(other_recs) and int(other_recs[other_idx].get("decision_as_of_ms") or 0) == file_ts:
                batch.append(other_recs[other_idx])
                other_idx += 1
            if len(batch) > 1:
                batch.sort(key=_rec_sort_key, reverse=True)
            for rec in batch:
                yield rec

        while other_idx < len(other_recs):
            yield other_recs[other_idx]
            other_idx += 1

    def latest(self, symbol: str, *, as_of: Optional[int] = None, now_ms: Optional[int] = None) -> Optional[DecisionView]:
        for rec in self._iter_live_runs_newest_first(symbol, as_of=as_of):
            return record_to_decision_view(
                rec, max_fee_r=self._max_fee_r_override, min_rr_gross=self._min_rr_gross_override,
                min_rr_net=self._min_rr_net_override, micro_ms=self._micro_ms,
                macro_ms=self._macro_ms, now_ms=now_ms, profile_id=self._profile_id,
            )
        return None

    def latest_selected(self, symbol: str, *, as_of: Optional[int] = None, now_ms: Optional[int] = None) -> Optional[DecisionView]:
        """Most recent live_loop decision with a valid hard-guarded ENTER intent."""
        for rec in self._iter_live_runs_newest_first(symbol, as_of=as_of):
            view = record_to_decision_view(
                rec, max_fee_r=self._max_fee_r_override, min_rr_gross=self._min_rr_gross_override,
                min_rr_net=self._min_rr_net_override, micro_ms=self._micro_ms,
                macro_ms=self._macro_ms, now_ms=now_ms, profile_id=self._profile_id,
            )
            if view is not None and view.intent is not None:
                return view
        return None
