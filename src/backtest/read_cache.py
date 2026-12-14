"""LLM read 缓存（数据集的核心不可变单元）。

MarketRead 是昂贵的、策略无关的输出，是数据集里唯一"永久"的东西：
- live 和 backtest 都通过 ``write_read`` 写进同一个 ``reads/``；
- 按 features 内容哈希去重 → 同一个 features 只调一次 LLM。
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict
from pathlib import Path
from typing import Any, Optional

from src.pipeline.data import symbol_root
from src.pipeline.read import MarketRead

READ_CACHE_DIR = "reads"


def features_key_from_dict(features: dict) -> str:
    """只哈希稳定特征内容（排除 distilled_at），接受已 asdict 的 dict。"""
    payload = dict(features)
    payload.pop("distilled_at", None)
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()[:16]


def features_key(features: Any) -> str:
    """只哈希稳定特征内容（排除 distilled_at 构建时间戳）。"""
    return features_key_from_dict(asdict(features))


def read_cache_path(symbol: str, cfg: dict, key: str) -> Path:
    return symbol_root(symbol, cfg) / READ_CACHE_DIR / f"{key}.json"


def load_read(symbol: str, cfg: dict, key: str) -> Optional[MarketRead]:
    path = read_cache_path(symbol, cfg, key)
    if not path.is_file():
        return None
    payload = json.loads(path.read_text(encoding="utf-8"))
    return MarketRead(payload["macro"], payload["micro"], payload["reasoning"],
                      payload.get("raw"), payload.get("macro_confidence"))


def write_read(symbol: str, cfg: dict, features: Any, read: MarketRead) -> str:
    """把 read 写进 reads/<key>.json（已存在则跳过，read 视为不可变）。返回 key。"""
    key = features_key(features)
    path = read_cache_path(symbol, cfg, key)
    if not path.is_file():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(asdict(read), ensure_ascii=False), encoding="utf-8")
    return key
