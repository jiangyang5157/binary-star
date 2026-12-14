"""决策数据集统一视图：decisions（ts+features）+ reads + audit outcomes。

一条决策 = 该 ts 的 read（LLM）+ 该决策点的 outcome（audit 模拟结果，1:1）。
live 和 backtest 都往 reads/ 写，audit 往 outcomes.jsonl 写；这里把它们对齐。
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, List, Optional

from src.backtest.read_cache import features_key_from_dict, load_live_decisions
from src.pipeline.data import load_system_config, symbol_root


def _read_of(base, key: str) -> dict:
    rp = base / "reads" / f"{key}.json"
    if rp.is_file():
        try:
            return json.loads(rp.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def load_dataset(symbol: str, cfg: Optional[dict] = None) -> List[dict]:
    """返回该 symbol 的决策列表（按 ts 升序）= 网格（manifest） ∪ live（sidecar）。

    每条 {key, ts, symbol, read, outcome, source}；live 行还有 run_id/chosen（无 outcome）。
    """
    cfg = cfg or load_system_config()
    base = symbol_root(symbol, cfg)
    rows: List[dict] = []

    decisions: list = []
    dec_path = base / "reads" / "_decisions.json"
    if dec_path.is_file():
        try:
            decisions = json.loads(dec_path.read_text(encoding="utf-8"))
        except Exception:
            decisions = []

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
        rows.append({
            "key": key, "ts": d["timestamp"], "symbol": symbol,
            "read": _read_of(base, key), "outcome": outcomes.get(key), "source": "grid",
        })

    # live（网格外）决策：从 sidecar 合并；与网格同 key 的以网格（有 outcome）为准
    seen = {r["key"] for r in rows}
    for rec in load_live_decisions(symbol, cfg):
        key = rec.get("key")
        if not key or key in seen:
            continue
        rows.append({
            "key": key, "ts": rec.get("ts"), "symbol": symbol,
            "read": _read_of(base, key), "outcome": None, "source": "live",
            "run_id": rec.get("run_id"), "chosen": rec.get("chosen"),
        })
    rows.sort(key=lambda r: int(r.get("ts") or 0))
    return rows


def ts_to_iso(ts_ms: Any) -> str:
    try:
        return datetime.fromtimestamp(int(ts_ms) / 1000, tz=timezone.utc).isoformat()
    except Exception:
        return ""
