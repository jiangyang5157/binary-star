"""决策数据集统一视图：decisions（ts+features）+ reads + audit outcomes。

一条决策 = 该 ts 的 read（LLM）+ 该决策点的 outcome（audit 模拟结果，1:1）。
live 和 backtest 都往 reads/ 写，audit 往 outcomes.jsonl 写；这里把它们对齐。
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, List, Optional

from src.backtest.read_cache import features_key_from_dict
from src.pipeline.data import load_system_config, symbol_root


def load_dataset(symbol: str, cfg: Optional[dict] = None) -> List[dict]:
    """返回该 symbol 的决策列表（按 ts 升序），每条 {key, ts, symbol, read, outcome}。"""
    cfg = cfg or load_system_config()
    base = symbol_root(symbol, cfg)
    rows: List[dict] = []
    dec_path = base / "reads" / "_decisions.json"
    if not dec_path.is_file():
        return rows
    try:
        decisions = json.loads(dec_path.read_text(encoding="utf-8"))
    except Exception:
        return rows

    outcomes: dict = {}
    oc_path = base / "audit" / "outcomes.jsonl"
    if oc_path.is_file():
        for line in oc_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except Exception:
                continue
            outcomes[rec["key"]] = rec

    for d in decisions:
        key = features_key_from_dict(d["features"])
        read: dict = {}
        rp = base / "reads" / f"{key}.json"
        if rp.is_file():
            try:
                read = json.loads(rp.read_text(encoding="utf-8"))
            except Exception:
                read = {}
        rows.append({
            "key": key, "ts": d["timestamp"], "symbol": symbol,
            "read": read, "outcome": outcomes.get(key),
        })
    return rows


def ts_to_iso(ts_ms: Any) -> str:
    try:
        return datetime.fromtimestamp(int(ts_ms) / 1000, tz=timezone.utc).isoformat()
    except Exception:
        return ""
