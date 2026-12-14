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
LIVE_DECISIONS_FILE = "_live.jsonl"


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


# ── live sidecar：reads/_live.jsonl（网格外 live 决策的旁路清单；不动网格 manifest）──
def live_decisions_path(symbol: str, cfg: dict) -> Path:
    return symbol_root(symbol, cfg) / READ_CACHE_DIR / LIVE_DECISIONS_FILE


def append_live_decision(symbol: str, cfg: dict, key: str, ts: Optional[int],
                         run_id: str, chosen: Optional[dict] = None) -> None:
    """登记一条 live（网格外）决策：{key, ts, run_id, chosen}。失败不影响主流程。"""
    rec: dict = {"key": key, "ts": ts, "run_id": run_id}
    if chosen is not None:
        rec["chosen"] = chosen
    try:
        p = live_decisions_path(symbol, cfg)
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")
    except Exception:  # noqa: BLE001
        pass


def load_live_decisions(symbol: str, cfg: dict) -> list[dict]:
    """读 reads/_live.jsonl（同 key 取最后一条；按 ts 升序）。"""
    p = live_decisions_path(symbol, cfg)
    if not p.is_file():
        return []
    by_key: dict[str, dict] = {}
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rec = json.loads(line)
        except Exception:
            continue
        if rec.get("key"):
            by_key[rec["key"]] = rec
    return sorted(by_key.values(), key=lambda r: int(r.get("ts") or 0))
