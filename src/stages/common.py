"""Stage 公共工具：symbol / ts 解析、网格枚举、默认策略。"""
from __future__ import annotations

import bisect
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

from src.pipeline.data import load_system_config
from src.store import manifest
from src.store.history import interval_ms, load_derived, load_klines, window_bars
from src.utils.path_utils import resolve_project_root
from src.utils.symbol_utils import resolve_symbol


def resolve(symbol: str, cfg: Optional[dict] = None) -> str:
    cfg = cfg or load_system_config()
    return resolve_symbol(symbol, (cfg.get("data") or {}).get("quote_currency"))


def _tf(cfg: dict) -> dict:
    return (cfg.get("data") or {}).get("timeframes") or {}


def micro_ms_of(cfg: dict) -> int:
    return interval_ms(str((_tf(cfg).get("micro") or {}).get("interval", "15m")))


def macro_ms_of(cfg: dict) -> int:
    return interval_ms(str((_tf(cfg).get("macro") or {}).get("interval", "1h")))


def last_closed_ts(cfg: dict, now_ms: Optional[int] = None) -> int:
    """最后一根**已收盘** micro bar 的 open_time。"""
    micro_ms = micro_ms_of(cfg)
    now_ms = int(now_ms if now_ms is not None else time.time() * 1000)
    return (now_ms // micro_ms) * micro_ms - micro_ms


def parse_ts(value, cfg: Optional[dict] = None) -> int:
    """``now``（默认）/ ms 整数 / ISO 字符串 → 对齐到 micro bar 的 open_time。"""
    cfg = cfg or load_system_config()
    micro_ms = micro_ms_of(cfg)
    if value is None or str(value).strip().lower() in ("", "now"):
        return last_closed_ts(cfg)
    if isinstance(value, (int, float)):
        ts = int(value)
    else:
        s = str(value).strip()
        if s.isdigit():
            ts = int(s)
        else:
            d = datetime.fromisoformat(s.replace("Z", "+00:00"))
            if d.tzinfo is None:
                d = d.replace(tzinfo=timezone.utc)
            ts = int(d.timestamp() * 1000)
    return (ts // micro_ms) * micro_ms


def _derived_ts_maps(symbol: str, cfg: dict) -> dict:
    out = {}
    for kind in ("open_interest", "long_short_ratio", "funding_rate"):
        out[kind] = [int(r["ts"]) for r in load_derived(symbol, kind, cfg)]
    return out


def grid_ts(symbol: str, cfg: Optional[dict] = None, step: Optional[int] = None,
            ts_from: Optional[int] = None, ts_to: Optional[int] = None) -> List[int]:
    """合法网格 ts：UTC epoch 对齐 + 特征窗口满 + 必要 derived 可用（按 ts 升序）。"""
    cfg = cfg or load_system_config()
    symbol = resolve(symbol, cfg)
    manifest.verify_manifest(symbol, cfg)
    step = manifest.grid_step(symbol, cfg, step)
    tf = cfg["data"]["timeframes"]
    micro_iv = tf["micro"]["interval"]
    macro_iv = tf["macro"]["interval"]
    micro_ms = interval_ms(micro_iv)
    micro = load_klines(symbol, micro_iv, cfg)
    macro_ms = interval_ms(macro_iv)
    macro_ts = [int(b["open_time"]) for b in load_klines(symbol, macro_iv, cfg)]
    w_micro, w_macro = window_bars()
    dmaps = _derived_ts_maps(symbol, cfg)
    have_derived = {k: v for k, v in dmaps.items() if v}   # 历史里有的 kind 才要求 ts 之前有
    out: List[int] = []
    for i, b in enumerate(micro):
        ts = int(b["open_time"])
        macro_cutoff = ts + micro_ms - macro_ms      # 只算已收盘的 macro bar
        if ts % (step * micro_ms) != 0:
            continue
        if i + 1 < w_micro:
            continue
        if bisect.bisect_right(macro_ts, macro_cutoff) < w_macro:
            continue
        if any(bisect.bisect_right(v, ts) == 0 for v in have_derived.values()):
            continue
        if ts_from is not None and ts < ts_from:
            continue
        if ts_to is not None and ts > ts_to:
            continue
        out.append(ts)
    return out


def default_strategies() -> List[str]:
    """config/strategies/*/config.yaml 中 enabled 的策略（排序；空则回退默认两个）。"""
    from src.strategies.base import load_strategy_config

    root = Path(resolve_project_root()) / "config" / "strategies"
    out: List[str] = []
    if root.is_dir():
        for d in sorted(root.iterdir()):
            if not (d / "config.yaml").is_file():
                continue
            try:
                c = load_strategy_config(d.name)
            except Exception:
                continue
            if c.get("enabled", True) is not False:
                out.append(d.name)
    return out or ["vp_trend", "vp_range"]


def parse_strategies(value) -> List[str]:
    if not value:
        return default_strategies()
    if isinstance(value, (list, tuple)):
        return [str(x).strip() for x in value if str(x).strip()]
    return [n.strip() for n in str(value).split(",") if n.strip()]
