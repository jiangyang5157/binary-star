"""Backtest 决策点特征缓存：每个决策点只 distill 一次，参数扫描复用。

缓存键 = (macro 根数/末根时间, micro 根数/末根时间, step, warmup, distill 配置 hash)，
数据追加或配置变化时自动失效。缓存落盘到
``<SYMBOL>/backtest/cache/features/<key>.json``。
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from typing import List, Optional

from src.pipeline.data import Candle, RawMarketData, symbol_root
from src.pipeline.distill import FeaturePack, load_distill_config
from src.pipeline.distill import distill


@dataclass
class DecisionPoint:
    index: int
    timestamp: int
    features: FeaturePack


def _cfg_hash(distill_cfg: dict) -> str:
    return hashlib.sha256(json.dumps(distill_cfg, sort_keys=True).encode()).hexdigest()[:12]


def cache_key(macro: List[Candle], micro: List[Candle], step: int, warmup: int,
              distill_cfg: dict) -> str:
    digest = hashlib.sha256()
    digest.update(f"{len(macro)}:{macro[-1].open_time if macro else 0}".encode())
    digest.update(f"{len(micro)}:{micro[-1].open_time if micro else 0}".encode())
    digest.update(f"{step}:{warmup}:{_cfg_hash(distill_cfg)}".encode())
    return digest.hexdigest()[:16]


def _macro_window(macro: List[Candle], upto_ms: int) -> List[Candle]:
    return [c for c in macro if c.open_time <= upto_ms]


def build_decisions(symbol: str, macro: List[Candle], micro: List[Candle],
                    step: int, warmup: int, distill_cfg: dict) -> List[DecisionPoint]:
    decisions: List[DecisionPoint] = []
    for i in range(warmup, len(micro) - 1, step):
        micro_window = micro[: i + 1]
        macro_window = _macro_window(macro, micro_window[-1].open_time)
        if len(macro_window) < 200:          # EMA200 预热
            continue
        raw = RawMarketData(symbol=symbol, collected_at="",
                            macro=macro_window, micro=micro_window)
        decisions.append(DecisionPoint(
            index=i, timestamp=micro_window[-1].open_time,
            features=distill(raw, distill_cfg),
        ))
    return decisions


def cache_path(symbol: str, cfg: dict, key: str):
    return symbol_root(symbol, cfg) / "backtest" / "cache" / "features" / f"{key}.json"


def load_or_build(symbol: str, cfg: dict, macro: List[Candle], micro: List[Candle],
                  step: int, warmup: int, distill_cfg: Optional[dict] = None,
                  refresh: bool = False) -> List[DecisionPoint]:
    distill_cfg = distill_cfg or load_distill_config()
    key = cache_key(macro, micro, step, warmup, distill_cfg)
    path = cache_path(symbol, cfg, key)
    if path.exists() and not refresh:
        data = json.loads(path.read_text(encoding="utf-8"))
        return [DecisionPoint(dp["index"], dp["timestamp"], FeaturePack(**dp["features"]))
                for dp in data]
    decisions = build_decisions(symbol, macro, micro, step, warmup, distill_cfg)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(
        [{"index": d.index, "timestamp": d.timestamp, "features": asdict(d.features)}
         for d in decisions], ensure_ascii=False), encoding="utf-8")
    return decisions
