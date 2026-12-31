"""Exit policies for the execution core.

v1: FixedSlTpPolicy — fixed SL/TP only (SL-first, gap-through).
v2: OneShotPartialBePolicy — LiveLoop-only one-shot exit management (configured
    via ``config/execution.yaml -> one_shot_exit``):
    - Below ``trigger_r`` (default +1.0R): untouched (original SL/TP OCO stays active).
    - Once unrealized profit reaches ``trigger_r`` (checked on the 15s fast heartbeat
      in Real Live, or intrabar in Paper Live):
        1) Close ``partial_frac`` (default 70%) to lock main profit;
        2) Move remaining SL to ``entry + be_offset_r * risk`` (default +0.15R);
        3) Set remaining TP to ``max(orig_tp, min_runner_tp_r * risk)`` (default 2.0R).
      If split violates ``min_order_qty`` or ``min_notional_usdt``, falls back cleanly
      to pure breakeven (0% partial, 100% SL moved to ``entry + be_offset_r * risk``).
"""
from __future__ import annotations

import copy
from dataclasses import dataclass
from decimal import Decimal, ROUND_DOWN
import math
import os
from pathlib import Path
from typing import Any, Optional, Protocol

import yaml

from src.execution.brokers import Position
from src.utils.path_utils import resolve_project_root


@dataclass(frozen=True)
class ExitDecision:
    price: float
    reason: str               # tp | sl | be | timeout | manual
    ts: int
    gap_stop: bool = False


@dataclass(frozen=True)
class HeartbeatConfig:
    idle_tick_seconds: float = 15.0
    active_tick_seconds: float = 5.0


@dataclass(frozen=True)
class OneShotExitConfig:
    enabled: bool = False
    trigger_r: float = 1.0
    partial_frac: float = 0.70
    be_offset_r: float = 0.15
    min_runner_tp_r: float = 2.0
    min_notional_usdt: float = 10.0


@dataclass(frozen=True)
class OneShotPlan:
    trigger_price: float
    risk_unit: float
    partial_qty: float
    remaining_qty: float
    can_split: bool
    new_sl: float
    new_tp: float


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(base)
    for k, v in (override or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def execution_config_path(config_path: Optional[Path | str] = None) -> Path:
    """Resolve explicit or default execution.yaml path."""
    raw: Path | str = config_path if config_path is not None else (
        os.environ.get("EXECUTION_CONFIG") or "config/execution.yaml"
    )
    p = Path(raw)
    return p if p.is_absolute() else (Path(resolve_project_root()) / p)


def load_execution_config(
    config_path: Optional[Path | str] = None,
    *,
    profile_id: Optional[str] = None,
) -> dict[str, Any]:
    """Load execution.yaml with optional ``config/timeframes/<profile>/execution.yaml`` override.

    Precedence:
      1. Explicit ``config_path`` argument or ``EXECUTION_CONFIG`` env var -> load that file directly.
      2. Otherwise: ``config/execution.yaml`` deep-merged with optional
         ``config/timeframes/<active_profile>/execution.yaml`` (matching ``observation.yaml``).
    """
    if config_path is not None or os.environ.get("EXECUTION_CONFIG"):
        p = execution_config_path(config_path)
        return (yaml.safe_load(p.read_text(encoding="utf-8")) or {}) if p.is_file() else {}

    root = Path(resolve_project_root())
    base_path = root / "config" / "execution.yaml"
    raw: dict[str, Any] = (yaml.safe_load(base_path.read_text(encoding="utf-8")) or {}) if base_path.is_file() else {}
    pid = str(profile_id).strip() if profile_id else ""
    if not pid:
        from src.pipeline import profile as _profile
        pid = _profile.profile_id_of()
    ov_path = root / "config" / "timeframes" / pid / "execution.yaml"
    if ov_path.is_file():
        ov = yaml.safe_load(ov_path.read_text(encoding="utf-8")) or {}
        if not isinstance(ov, dict):
            raise ValueError(f"{ov_path}: execution override must be a mapping")
        raw = _deep_merge(raw, ov)
    return raw


def load_heartbeat_config(
    config_path: Optional[Path | str] = None,
    *,
    profile_id: Optional[str] = None,
) -> HeartbeatConfig:
    """Load adaptive live heartbeat cadence from ``execution.yaml -> heartbeat``."""
    raw = load_execution_config(config_path, profile_id=profile_id)
    if not raw:
        return HeartbeatConfig()
    sec = raw.get("heartbeat")
    if sec is None:
        return HeartbeatConfig()
    if not isinstance(sec, dict):
        raise ValueError(f"execution.yaml: heartbeat must be a mapping, got {type(sec).__name__}")
    raw_idle = sec.get("idle_tick_seconds", 15.0)
    raw_active = sec.get("active_tick_seconds", 5.0)
    if isinstance(raw_idle, bool) or isinstance(raw_active, bool):
        raise ValueError("execution.yaml: heartbeat tick seconds must be numeric, not boolean")
    idle_s = float(raw_idle)
    active_s = float(raw_active)
    if not (math.isfinite(idle_s) and idle_s >= 1.0):
        raise ValueError(f"execution.yaml: heartbeat.idle_tick_seconds must be >= 1.0, got {idle_s!r}")
    if not (math.isfinite(active_s) and active_s >= 1.0):
        raise ValueError(f"execution.yaml: heartbeat.active_tick_seconds must be >= 1.0, got {active_s!r}")
    if active_s > idle_s:
        raise ValueError(
            f"execution.yaml: heartbeat.active_tick_seconds ({active_s}) must be <= idle_tick_seconds ({idle_s})"
        )
    return HeartbeatConfig(idle_tick_seconds=idle_s, active_tick_seconds=active_s)


def load_cancel_pending_on_tp_hit(
    config_path: Optional[Path | str] = None,
    *,
    profile_id: Optional[str] = None,
) -> bool:
    """Return whether unfilled LIMIT orders should be cancelled if price reaches TP first."""
    raw = load_execution_config(config_path, profile_id=profile_id)
    if not raw:
        return True
    val = raw.get("cancel_pending_on_tp_hit")
    if val is None:
        return True
    if not isinstance(val, bool):
        raise ValueError(f"execution.yaml: cancel_pending_on_tp_hit must be boolean, got {val!r}")
    return val


def load_one_shot_exit_config(
    config_path: Optional[Path | str] = None,
    *,
    profile_id: Optional[str] = None,
) -> OneShotExitConfig:
    raw = load_execution_config(config_path, profile_id=profile_id)
    if not raw:
        return OneShotExitConfig(enabled=False)
    sec = raw.get("one_shot_exit")
    if not isinstance(sec, dict):
        return OneShotExitConfig(enabled=False)
    return OneShotExitConfig(
        enabled=bool(sec.get("enabled", False)),
        trigger_r=max(0.1, float(sec.get("trigger_r", 1.0))),
        partial_frac=min(0.95, max(0.0, float(sec.get("partial_frac", 0.70)))),
        be_offset_r=float(sec.get("be_offset_r", 0.15)),
        min_runner_tp_r=max(0.0, float(sec.get("min_runner_tp_r", 2.0))),
        min_notional_usdt=max(0.0, float(sec.get("min_notional_usdt", 10.0))),
    )


def _v(bar, key: str) -> float:
    return float(bar[key]) if isinstance(bar, dict) else float(getattr(bar, key))


def _ts(bar) -> int:
    return int(bar["open_time"] if isinstance(bar, dict) else bar.open_time)


class ExitPolicy(Protocol):
    def protect(self, broker, position: Position) -> bool: ...
    def on_bar(self, position: Position, bar) -> Optional[ExitDecision]: ...


class FixedSlTpPolicy:
    """Fixed SL/TP, SL-first, gap-through (no BE / trailing / partial)."""

    def __init__(self, sl_slippage_buffer: float = 0.0):
        self.sl_slippage_buffer = float(sl_slippage_buffer or 0.0)

    def protect(self, broker, position: Position) -> bool:
        if position.stop_loss is None or position.take_profit is None:
            return False
        exit_side = "SELL" if position.side == "LONG" else "BUY"
        stop_limit = (position.stop_loss - self.sl_slippage_buffer if position.side == "LONG"
                      else position.stop_loss + self.sl_slippage_buffer)
        return bool(broker.place_oco_order(
            position.symbol, exit_side, position.qty, price=position.take_profit,
            stop_price=position.stop_loss, stop_limit_price=stop_limit))

    def on_bar(self, position: Position, bar) -> Optional[ExitDecision]:
        sl, tp = position.stop_loss, position.take_profit
        if sl is None or tp is None:
            return None
        o, h, l, ts = _v(bar, "open"), _v(bar, "high"), _v(bar, "low"), _ts(bar)
        buf = self.sl_slippage_buffer
        if position.side == "LONG":
            if l <= sl:
                gap = o < sl
                return ExitDecision(price=((o - buf) if gap else (sl - buf)), reason="sl", ts=ts, gap_stop=gap)
            if h >= tp:
                return ExitDecision(price=tp, reason="tp", ts=ts)
        else:
            if h >= sl:
                gap = o > sl
                return ExitDecision(price=((o + buf) if gap else (sl + buf)), reason="sl", ts=ts, gap_stop=gap)
            if l <= tp:
                return ExitDecision(price=tp, reason="tp", ts=ts)
        return None


class OneShotPartialBePolicy(FixedSlTpPolicy):
    """One-shot partial TP + fee-covered breakeven + capped-floor runner TP."""

    def __init__(self, sl_slippage_buffer: float = 0.0,
                 one_shot_cfg: Optional[OneShotExitConfig] = None):
        super().__init__(sl_slippage_buffer=sl_slippage_buffer)
        self.one_shot_cfg = one_shot_cfg or OneShotExitConfig(enabled=True)

    def evaluate_one_shot(
        self,
        position: Position,
        current_price: float,
        *,
        orig_entry: float,
        orig_sl: float,
        orig_tp: float,
        precision_qty: int,
        min_order_qty: float,
        already_triggered: bool = False,
        allow_past_tp: bool = False,
    ) -> Optional[OneShotPlan]:
        cfg = self.one_shot_cfg
        if already_triggered or not cfg.enabled:
            return None
        if current_price <= 0 or orig_entry <= 0 or orig_sl <= 0 or orig_tp <= 0:
            return None
        risk = abs(orig_entry - orig_sl)
        if risk <= 0:
            return None

        is_long = str(position.side).upper() == "LONG"
        # Sanity check: original SL must be on the losing side of entry
        if (is_long and orig_sl >= orig_entry) or ((not is_long) and orig_sl <= orig_entry):
            return None

        trigger_price = (orig_entry + cfg.trigger_r * risk) if is_long else (orig_entry - cfg.trigger_r * risk)
        reached = (current_price >= trigger_price) if is_long else (current_price <= trigger_price)
        if not reached:
            return None

        new_sl = (orig_entry + cfg.be_offset_r * risk) if is_long else (orig_entry - cfg.be_offset_r * risk)
        # Ensure new_sl strictly improves upon current SL and stays strictly on the right side of trigger_price
        cur_sl = float(position.stop_loss) if position.stop_loss is not None else orig_sl
        if is_long:
            new_sl = max(cur_sl, new_sl)
            if new_sl >= current_price:
                return None
        else:
            new_sl = min(cur_sl, new_sl)
            if new_sl <= current_price:
                return None

        orig_tp_dist = abs(orig_tp - orig_entry)
        min_tp_dist = cfg.min_runner_tp_r * risk if cfg.min_runner_tp_r > 0 else 0.0
        target_tp_dist = max(orig_tp_dist, min_tp_dist)
        new_tp = (orig_entry + target_tp_dist) if is_long else max(1e-8, orig_entry - target_tp_dist)
        if (not allow_past_tp) and ((is_long and new_tp <= current_price) or ((not is_long) and new_tp >= current_price)):
            # Live ticker already jumped past new_tp: keep a valid exchange TP above current_price.
            if (is_long and orig_tp > current_price) or ((not is_long) and orig_tp < current_price):
                new_tp = orig_tp
            else:
                new_tp = (current_price + 0.5 * risk) if is_long else max(1e-8, current_price - 0.5 * risk)

        qty = float(position.qty or 0.0)
        p = max(0, int(precision_qty))
        quant = Decimal("1") if p == 0 else Decimal("1e-" + str(p))
        qty_d = Decimal(str(qty)) if (math.isfinite(qty) and qty > 0) else Decimal("0")
        frac_d = Decimal(str(cfg.partial_frac))
        if cfg.partial_frac > 0 and qty_d > 0:
            partial_d = (qty_d * frac_d).quantize(quant, rounding=ROUND_DOWN)
            rem_d = (qty_d - partial_d).quantize(quant, rounding=ROUND_DOWN)
        else:
            partial_d = Decimal("0")
            rem_d = qty_d.quantize(quant, rounding=ROUND_DOWN)
        partial_qty = float(partial_d)
        rem_qty = float(rem_d)
        can_split = (
            cfg.partial_frac > 0
            and partial_qty >= min_order_qty
            and rem_qty >= min_order_qty
            and (partial_qty * current_price) >= cfg.min_notional_usdt
            and (rem_qty * current_price) >= cfg.min_notional_usdt
        )
        if not can_split:
            partial_qty = 0.0
            rem_qty = qty

        return OneShotPlan(
            trigger_price=trigger_price,
            risk_unit=risk,
            partial_qty=partial_qty,
            remaining_qty=rem_qty,
            can_split=can_split,
            new_sl=new_sl,
            new_tp=new_tp,
        )


def load_exit_policy(sl_slippage_buffer: float = 0.0,
                     one_shot_cfg: Optional[OneShotExitConfig] = None) -> FixedSlTpPolicy:
    """Factory used by LiveLoop: returns OneShotPartialBePolicy when enabled in config."""
    cfg = one_shot_cfg if one_shot_cfg is not None else load_one_shot_exit_config()
    if cfg.enabled:
        return OneShotPartialBePolicy(sl_slippage_buffer=sl_slippage_buffer, one_shot_cfg=cfg)
    return FixedSlTpPolicy(sl_slippage_buffer=sl_slippage_buffer)
