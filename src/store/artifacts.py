"""content-addressed 产物的读写 / 列举（feature / read / decision / audit / patch）。

文件名：``<stage>/<YYYYMMDDTHHMMSSZ>_<key>.json``（ts = 决策 bar open_time，UTC）。
patch：``patch/<run_id>.json``（进化是一次 run，不做内容寻址）。
"""
from __future__ import annotations

from pathlib import Path
from typing import List, Optional

from src.store import keys
from src.store.io import read_json, write_json
from src.store.paths import (advice_dir, audit_dir, decision_dir, feature_dir, observation_dir,
                             observation_read_dir, patch_dir, portfolio_decision_dir,
                             execution_outcome_audit_dir, llm_outcome_audit_dir,
                             portfolio_outcome_audit_dir, read_dir,
                             strategy_decision_dir)

STAGE_DIRS = {
    "feature": feature_dir,
    "observation": observation_dir,
    "observation_read": observation_read_dir,
    "strategy_decision": strategy_decision_dir,
    "portfolio_decision": portfolio_decision_dir,
    "portfolio_outcome_audit": portfolio_outcome_audit_dir,
    "execution_outcome_audit": execution_outcome_audit_dir,
    "llm_outcome_audit": llm_outcome_audit_dir,
    "read": read_dir,
    "decision": decision_dir,
    "audit": audit_dir,
}


def artifact_path(stage: str, symbol: str, ts: int, key: str, cfg: Optional[dict] = None) -> Path:
    if stage not in STAGE_DIRS:
        raise ValueError(f"unknown artifact stage: {stage}")
    return STAGE_DIRS[stage](symbol, cfg) / f"{keys.ts_name(ts)}_{key}.json"


def write_artifact(stage: str, symbol: str, ts: int, key: str, payload: dict,
                   cfg: Optional[dict] = None) -> Path:
    p = artifact_path(stage, symbol, ts, key, cfg)
    if not p.is_file():                      # 不可变：已存在不覆盖
        write_json(p, payload)
    return p


def load_artifact(stage: str, symbol: str, ts: int, key: str,
                  cfg: Optional[dict] = None) -> Optional[dict]:
    return read_json(artifact_path(stage, symbol, ts, key, cfg), default=None)


def has_artifact(stage: str, symbol: str, ts: int, key: str, cfg: Optional[dict] = None) -> bool:
    return artifact_path(stage, symbol, ts, key, cfg).is_file()


def list_artifacts(stage: str, symbol: str, cfg: Optional[dict] = None) -> List[dict]:
    """该 stage 的全部产物（按 ts 升序；读文件内容，含 key/ts）。"""
    if stage not in STAGE_DIRS:
        raise ValueError(f"unknown artifact stage: {stage}")
    d = STAGE_DIRS[stage](symbol, cfg)
    if not d.is_dir():
        return []
    out: List[dict] = []
    for p in sorted(d.glob("*.json")):
        rec = read_json(p, default=None)
        if isinstance(rec, dict):
            rec["_file"] = p.name
            out.append(rec)
    out.sort(key=lambda r: (int(r.get("ts") or 0), str(r.get("key") or "")))
    return out


def artifacts_at(stage: str, symbol: str, ts: int, cfg: Optional[dict] = None) -> List[dict]:
    """某个 ts 的全部版本（同 ts 可能有不同 key：不同版本/配置）。"""
    return [r for r in list_artifacts(stage, symbol, cfg) if int(r.get("ts") or 0) == int(ts)]


# ── patch（按 run_id）──────────────────────────────────────────────
def patch_path(symbol: str, run_id: str, cfg: Optional[dict] = None) -> Path:
    return patch_dir(symbol, cfg) / f"{run_id}.json"


def write_patch(symbol: str, run_id: str, payload: dict, cfg: Optional[dict] = None) -> Path:
    p = patch_path(symbol, run_id, cfg)
    write_json(p, payload)
    return p


def load_patch(symbol: str, run_id: str, cfg: Optional[dict] = None) -> Optional[dict]:
    return read_json(patch_path(symbol, run_id, cfg), default=None)


def list_patches(symbol: str, cfg: Optional[dict] = None) -> List[dict]:
    d = patch_dir(symbol, cfg)
    if not d.is_dir():
        return []
    out: List[dict] = []
    for p in sorted(d.glob("*.json")):
        rec = read_json(p, default=None)
        if isinstance(rec, dict):
            rec["_file"] = p.name
            out.append(rec)
    out.sort(key=lambda r: str(r.get("created_at") or ""), reverse=True)
    return out


# ── advice（LLM 进化提议原始记录；不是 patch 报告）──────────────────
def advice_path(symbol: str, run_id: str, cfg: Optional[dict] = None) -> Path:
    return advice_dir(symbol, cfg) / f"{run_id}.json"


def write_advice(symbol: str, run_id: str, payload: dict, cfg: Optional[dict] = None) -> Path:
    p = advice_path(symbol, run_id, cfg)
    write_json(p, payload)
    return p


def load_advice(symbol: str, run_id: str, cfg: Optional[dict] = None) -> Optional[dict]:
    return read_json(advice_path(symbol, run_id, cfg), default=None)
