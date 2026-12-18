"""退出管理策略（纯函数，无 IO）：breakeven / trailing / partial TP。

应用到**每一笔策略订单**上；回测适配器（simulator）和实盘适配器（Guardian）
共用同一套决策逻辑。触发点用 R 倍数（与 TP 解耦），比旧 ladder 更简单。
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

import yaml

from src.utils.path_utils import resolve_project_root


@dataclass
class ExitPolicyConfig:
    breakeven_r: float = 1.0
    trail_start_r: float = 1.0
    trail_distance_r: float = 1.0
    partial_tp: List[Tuple[float, float]] = field(default_factory=list)   # (at_r, ratio)


def _deep_merge(base: dict, overlay: dict) -> dict:
    out = dict(base)
    for key, value in overlay.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _deep_merge(out[key], value)
        else:
            out[key] = value
    return out


def _norm_exit(ep: Optional[dict]) -> dict:
    """exit domain 兼容：允许 flat trail_start_r/trail_distance_r（evolution schema 口径）或 nested trail。"""
    d = dict(ep or {})
    trail = dict(d.get("trail") or {}) if isinstance(d.get("trail"), dict) else {}
    if "trail_start_r" in d:
        trail["start_r"] = d.pop("trail_start_r")
    if "trail_distance_r" in d:
        trail["distance_r"] = d.pop("trail_distance_r")
    if trail:
        d["trail"] = trail
    return d


def taker_fee_rate(path: str = "config/execution.yaml") -> float:
    """execution.yaml 的 taker_fee_rate（**每边**，如 0.001 = 0.1%/边）。审计/进化统一读它。"""
    root = resolve_project_root()
    with open(os.path.join(root, path), encoding="utf-8") as f:
        cfg = yaml.safe_load(f) or {}
    return float(cfg.get("taker_fee_rate", 0.001) or 0.0)


def audit_cost_params(symbol: Optional[str] = None,
                      path: str = "config/execution.yaml",
                      strategy: Optional[str] = None) -> Tuple[float, float]:
    """审计/回测 v2 成本口径 → (taker_fee_rate_per_side, sl_slippage_buffer)。

    - taker fee：`execution.yaml → taker_fee_rate`（每边；唯一来源，不硬编码）；
    - SL 滑点缓冲：`config/instruments.yaml → symbols.<SYM>.sl_slippage_buffer`（live executor 对 SL 成交价加 buffer；
      回测 v2 同样计入，含 gap 情形再差 buffer；无 symbol 时 buffer=0）；
    - 本系统为 Spot Margin（不做合约）→ 无 funding；借币利息暂不计。
    """
    from src.pipeline.symbol_config import load_symbol_config

    fee = taker_fee_rate(path)
    buf = 0.0
    if symbol:
        buf = float(load_symbol_config(str(symbol).upper(), strategy).get("sl_slippage_buffer", 0.0) or 0.0)
    return fee, buf


def audit_params(symbol: Optional[str] = None, strategy: Optional[str] = None) -> dict:
    """审计/评估口径参数（全部进 audit key）：fee/边、SL buffer、pending/fill_window、profile。"""
    from src.pipeline import profile as _profile

    fee, buf = audit_cost_params(symbol, strategy=strategy)
    prof = _profile.active_profile()
    fill_window = pending_fill_window()
    return {"taker_fee_rate": fee, "fee_per_side": True, "sl_slippage_buffer": buf,
            "pending_timeout_minutes": float(prof["pending_timeout_minutes"]),
            "fill_window": int(fill_window),
            "profile": prof["key_profile"], "profile_hash": prof["profile_hash"]}


def pending_timeout_macro_bars(path: str = "config/execution.yaml") -> float:
    """legacy/自定义配置的 pending_timeout_macro_bars（当前 profile 的 pending 在 profile.yaml；缺省 2.0）。"""
    root = resolve_project_root()
    with open(os.path.join(root, path), encoding="utf-8") as f:
        cfg = yaml.safe_load(f) or {}
    return float(cfg.get("pending_timeout_macro_bars", 2.0))


def pending_timeout_minutes(sys_cfg: Optional[dict] = None,
                            path: str = "config/execution.yaml") -> float:
    """pending timeout 分钟数：当前 profile 的 pending_timeout_minutes（legacy = macro bars × macro 周期）。"""
    from src.pipeline import profile as _profile

    if path == "config/execution.yaml":
        return float(_profile.active_profile(sys_cfg)["pending_timeout_minutes"])
    from src.utils.datetime_utils import get_interval_minutes
    from src.pipeline.data import load_system_config

    cfg = sys_cfg or load_system_config()
    tf = (cfg.get("data") or {}).get("timeframes") or {}
    macro_min = get_interval_minutes((tf.get("macro") or {}).get("interval", "1h"))
    return pending_timeout_macro_bars(path) * macro_min


def pending_fill_window(sys_cfg: Optional[dict] = None,
                        path: str = "config/execution.yaml") -> int:
    """pending timeout 换算成 micro bars（= macro 周期 / micro 周期 × macro_bar 数）。"""
    from src.pipeline.data import load_system_config
    from src.utils.datetime_utils import get_interval_minutes
    cfg = sys_cfg or load_system_config()
    tf = (cfg.get("data") or {}).get("timeframes") or {}
    micro_min = get_interval_minutes((tf.get("micro") or {}).get("interval", "15m"))
    return max(1, round(pending_timeout_minutes(cfg, path) / micro_min))


def load_exit_policy(path: str = "config/execution.yaml",
                     symbol: Optional[str] = None,
                     strategy: Optional[str] = None) -> ExitPolicyConfig:
    root = resolve_project_root()
    with open(os.path.join(root, path), encoding="utf-8") as f:
        cfg = yaml.safe_load(f) or {}
    ep = _norm_exit(cfg.get("exit_policy") or {})
    legacy_symbols = (cfg.get("exit_policy") or {}).get("symbols") or {}
    if symbol:
        # 品种基线：instruments.yaml 的 exit_policy（A′）
        from src.pipeline.symbol_config import instrument_base
        base_ep = _norm_exit(instrument_base(symbol).get("exit_policy") or {})
        if base_ep:
            ep = _deep_merge(ep, base_ep)
        # 兼容层：legacy config/symbols/<SYMBOL>.yaml（新布局基线见 instruments.yaml）
        from src.pipeline.symbol_config import load_symbol_config
        override = _norm_exit(load_symbol_config(symbol).get("exit_policy") or {})
        if not override:
            override = _norm_exit(legacy_symbols.get(symbol) or {})
        ep = _deep_merge(ep, override)
        # 新布局：strategy override 的 exit_policy domain（最具体，覆盖 legacy/instruments）
        if strategy:
            from src.pipeline.overrides import resolve_override
            ov = _norm_exit(resolve_override(strategy, symbol, "exit_policy"))
            if ov:
                ep = _deep_merge(ep, ov)
    trail = ep.get("trail") or {}
    partials = [(float(p["at_r"]), float(p["ratio"]))
                for p in (ep.get("partial_tp") or [])]
    return ExitPolicyConfig(
        breakeven_r=float(ep.get("breakeven_r", 1.0)),
        trail_start_r=float(trail.get("start_r", 1.0)),
        trail_distance_r=float(trail.get("distance_r", 1.0)),
        partial_tp=partials,
    )


@dataclass
class ExitState:
    direction: str          # "LONG" | "SHORT"
    entry: float
    risk: float             # |entry - initial_sl|（1R 的价格距离）
    sl: float
    tp: float
    qty: float = 1.0        # 剩余数量（归一化）
    initial_qty: float = 1.0
    best: float = 0.0       # 最有利价格（LONG 取 max，SHORT 取 min）
    worst: float = 0.0      # 最不利价格
    be_done: bool = False
    partial_done: bool = False
    realized_price_pnl: float = 0.0   # 已平仓部分的"价格×数量"（方向化）


@dataclass
class StepResult:
    exited: bool = False
    exit_price: Optional[float] = None
    exit_reason: str = ""
    partial_qty: float = 0.0
    partial_price: Optional[float] = None
    moved_sl: Optional[float] = None


def _pnl(direction: str, entry: float, price: float) -> float:
    return (price - entry) if direction == "LONG" else (entry - price)


def step(state: ExitState, bar, cfg: ExitPolicyConfig, fee: float = 0.0) -> StepResult:
    """推进一根 bar（SL 先于 TP 的保守顺序），原地更新 state。"""
    res = StepResult()
    long_side = state.direction == "LONG"
    r = state.risk
    if r <= 0:
        return res

    # 1) SL first（含 gap：开盘已越过 SL 时按开盘价成交）
    sl_hit = bar.low <= state.sl if long_side else bar.high >= state.sl
    if sl_hit:
        gap = (bar.open < state.sl) if long_side else (bar.open > state.sl)
        res.exited, res.exit_price, res.exit_reason = True, (bar.open if gap else state.sl), "sl"
        return res

    # 2) TP
    tp_hit = bar.high >= state.tp if long_side else bar.low <= state.tp
    if tp_hit:
        res.exited, res.exit_price, res.exit_reason = True, state.tp, "tp"
        return res

    # 3) 更新最有利 / 最不利
    if long_side:
        state.best = max(state.best, bar.high)
        state.worst = min(state.worst, bar.low)
    else:
        state.best = min(state.best, bar.low)
        state.worst = max(state.worst, bar.high)

    # 4) partial TP（可选）
    if not state.partial_done and cfg.partial_tp:
        for at_r, ratio in cfg.partial_tp:
            trigger = state.entry + at_r * r if long_side else state.entry - at_r * r
            reached = state.best >= trigger if long_side else state.best <= trigger
            if not reached:
                continue
            qty = state.qty * ratio
            if qty > 0:
                state.realized_price_pnl += _pnl(state.direction, state.entry, trigger) * qty
                state.qty -= qty
                res.partial_qty, res.partial_price = qty, trigger
            state.partial_done = True
            break

    # 5) breakeven：SL 移到 entry（含往返手续费缓冲）
    if not state.be_done and cfg.breakeven_r > 0:
        trigger = state.entry + cfg.breakeven_r * r if long_side else state.entry - cfg.breakeven_r * r
        reached = state.best >= trigger if long_side else state.best <= trigger
        if reached:
            be_sl = state.entry + 2 * fee * state.entry if long_side else state.entry - 2 * fee * state.entry
            if (long_side and be_sl > state.sl) or (not long_side and be_sl < state.sl):
                state.sl = be_sl
                res.moved_sl = be_sl
            state.be_done = True

    # 6) trailing：SL 跟随 best，后撤 distance_r×R，永不放松
    if cfg.trail_start_r > 0 and cfg.trail_distance_r > 0:
        trigger = state.entry + cfg.trail_start_r * r if long_side else state.entry - cfg.trail_start_r * r
        reached = state.best >= trigger if long_side else state.best <= trigger
        if reached:
            new_sl = (state.best - cfg.trail_distance_r * r if long_side
                      else state.best + cfg.trail_distance_r * r)
            if (long_side and new_sl > state.sl) or (not long_side and new_sl < state.sl):
                state.sl = new_sl
                res.moved_sl = new_sl

    return res
