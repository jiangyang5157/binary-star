"""内容寻址 key + 版本口径（canonical）。

核心约定
--------
- ``H(*parts)`` = sha256( canonical JSON of parts )[:12]；
  canonical JSON = ``json.dumps(parts, sort_keys=True, ensure_ascii=False, separators=(",", ":"))``。
  所有 key 都是 **input-addressed**：同样的输入+版本 → 同样的 key（可先去重再计算），
  版本变了 → 新 key（旧产物保留）。

- 版本 = **配置的 canonical hash（自动） + 显式 stage version 常量（行为变了才 bump）**：
  纯代码重构不误伤数据；改配置自动产生新 key。
  - feature  : ``distill_version()`` = ``f"{DISTILL_VERSION}-{canon_hash(distill.yaml)}"``
  - read     : ``model`` + ``prompt_hash()`` + ``visual_hash()`` + ``READ_VERSION``
  - decision : ``strategy_versions``（AST+config，``strategy_hash``）+ ``DECISION_VERSION``
  - audit    : ``exit_policy_hash()`` + ``audit_params_hash(symbol)``（fee/SL buffer）+ ``AUDIT_VERSION``
  - patch    : ``EVOLVE_VERSION`` + selection

- ``ts`` = 决策 bar 的 ``open_time``（ms）；文件名 ``<UTC ts>_<key>.json``。
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, Optional

import yaml

from src.utils.path_utils import resolve_project_root

# ── 显式 stage 版本（行为变了才 bump）──────────────────────────────
DISTILL_VERSION = "1"
READ_VERSION = "1"
DECISION_VERSION = "1"
AUDIT_VERSION = "2"
EVOLVE_VERSION = "1"

SCHEMA_VERSION = 1


def H(*parts: Any) -> str:
    """canonical hash（12 hex）：对 parts 做 stable JSON → sha256。"""
    payload = json.dumps(parts, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:12]


def canon_hash(obj: Any) -> str:
    """任意可 JSON 化对象的 canonical hash（12 hex）。"""
    payload = json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:12]


def ts_name(ts_ms: int) -> str:
    """ms → UTC ``YYYYMMDDTHHMMSSZ``（文件名前缀；可排序）。"""
    return datetime.fromtimestamp(int(ts_ms) / 1000, tz=timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def iso_of(ts_ms: int) -> str:
    return datetime.fromtimestamp(int(ts_ms) / 1000, tz=timezone.utc).isoformat()


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


# ── 配置 hash ─────────────────────────────────────────────────────
def _config(name: str) -> dict:
    p = Path(resolve_project_root()) / "config" / name
    if not p.is_file():
        return {}
    return yaml.safe_load(p.read_text(encoding="utf-8")) or {}


def distill_version() -> str:
    """feature 版本：显式常量 + distill.yaml 的 canonical hash。"""
    return f"{DISTILL_VERSION}-{canon_hash(_config('distill.yaml'))}"


def prompt_hash() -> str:
    """读盘 prompt 文件文本的 canonical hash。"""
    p = Path(resolve_project_root()) / "config" / "prompts" / "market_read.md"
    return canon_hash(p.read_text(encoding="utf-8") if p.is_file() else "")


def visual_hash() -> str:
    """visual.yaml 的 canonical hash（图渲染样式）。"""
    return canon_hash(_config("visual.yaml"))


def exit_policy_hash(symbol: Optional[str] = None) -> str:
    """解析后的 exit_policy（含 per-symbol 覆盖）的 canonical hash。"""
    from src.execution.exit_policy import load_exit_policy

    return canon_hash(asdict(load_exit_policy(symbol=symbol)))


def strategy_versions(names: Iterable[str], symbol: Optional[str] = None) -> Dict[str, str]:
    """{策略名: strategy_hash}（AST + 生效配置：全局 ⊕ 该 symbol 覆盖）。"""
    from src.strategies.base import strategy_hash

    return {name: strategy_hash(name, symbol) for name in names}


def model_of(sys_cfg: Optional[dict] = None) -> str:
    cfg = sys_cfg or _config("system.yaml")
    return str((cfg.get("llm") or {}).get("model", "deepseek-flash"))


# ── artifact key 公式 ─────────────────────────────────────────────
def feature_key(symbol: str, ts: int, klines_hash: str, derived_hash: str,
                distill_version_str: Optional[str] = None) -> str:
    return H("feature", symbol, ts, klines_hash, derived_hash,
             distill_version_str or distill_version())


def read_key(feature_key_str: str, model: str, prompt_hash_str: Optional[str] = None,
             visual_hash_str: Optional[str] = None,
             read_version: str = READ_VERSION) -> str:
    return H("read", feature_key_str, model,
             prompt_hash_str or prompt_hash(),
             visual_hash_str or visual_hash(), read_version)


def decision_key(read_key_str: str, strategies: Dict[str, str],
                 decision_version: str = DECISION_VERSION) -> str:
    return H("decision", read_key_str, strategies, decision_version)


def audit_params_hash(symbol: Optional[str] = None) -> str:
    """审计/回测成本参数 hash：taker_fee_rate（每边，来自 execution.yaml）+ sl_slippage_buffer（该 symbol）。

    改 fee / SL buffer 会自动换 audit key（避免静默复用旧 audit）；不含 funding（不做合约；
    Spot Margin 借币利息暂不计）。
    """
    from src.execution.exit_policy import audit_cost_params

    fee, buf = audit_cost_params(symbol)
    return H("audit_params", {"taker_fee_rate": fee, "sl_slippage_buffer": buf})


def legacy_audit_key(decision_key_str: str, exit_policy_hash_str: Optional[str] = None,
                     audit_version: str = "1", symbol: Optional[str] = None) -> str:
    """v1 旧 audit key（无 audit_params_hash；AUDIT_VERSION="1"）——仅用于读取历史 audit/复现旧报告。"""
    return H("audit", decision_key_str,
             exit_policy_hash_str or exit_policy_hash(symbol), audit_version)


def audit_key(decision_key_str: str, exit_policy_hash_str: Optional[str] = None,
              audit_version: str = AUDIT_VERSION, symbol: Optional[str] = None,
              params_hash: Optional[str] = None) -> str:
    return H("audit", decision_key_str,
             exit_policy_hash_str or exit_policy_hash(symbol),
             params_hash or audit_params_hash(symbol), audit_version)


# ── 网格 ──────────────────────────────────────────────────────────
def grid_interval_ms(step: int, micro_ms: int) -> int:
    return int(step) * int(micro_ms)


def is_grid_ts(ts: int, step: int, micro_ms: int) -> bool:
    """网格 ts：UTC epoch 对齐（``ts % (step·micro) == 0``）。"""
    return int(ts) % grid_interval_ms(step, micro_ms) == 0
