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
OBSERVATION_VERSION = "1"
READ_VERSION = "1"
RULE_READ_VERSION = "1"
OBSERVATION_READ_VERSION = "3"
STRATEGY_DECISION_VERSION = "1"
PORTFOLIO_DECISION_VERSION = "1"
PORTFOLIO_OUTCOME_AUDIT_VERSION = "1"
EXECUTION_OUTCOME_AUDIT_VERSION = "1"
DECISION_VERSION = "1"
AUDIT_VERSION = "3"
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
    """feature 版本：legacy = 常量+distill.yaml canon（与旧一致）；非 legacy = effective distill + profile_hash。"""
    from src.pipeline import profile as _profile

    return _profile.distill_version_str()


def prompt_hash() -> str:
    """读盘 prompt 文件文本的 canonical hash（profile 可指定自己的 prompt 文件；legacy = 基础模板）。"""
    from src.pipeline import profile as _profile

    prof = _profile.active_profile()
    rel = prof.get("prompt_path") or "config/prompts/market_read.md"
    p = Path(resolve_project_root()) / rel
    return canon_hash(p.read_text(encoding="utf-8") if p.is_file() else "")


def visual_hash() -> str:
    """visual.yaml 的 canonical hash（图渲染样式）。"""
    return canon_hash(_config("visual.yaml"))


def exit_policy_hash(symbol: Optional[str] = None, strategy: Optional[str] = None) -> str:
    """解析后的 exit_policy（含 legacy symbol 覆盖 + strategy override）的 canonical hash。"""
    from src.execution.exit_policy import load_exit_policy

    return canon_hash(asdict(load_exit_policy(symbol=symbol, strategy=strategy)))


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


def observation_version(cfg: Optional[dict] = None) -> str:
    """Step 2 observation 版本：schema + 配置/周期 hash（独立旧 distill_version；不改旧 key）。"""
    from src.pipeline.observation.config import observation_version as _v
    return _v(cfg)


def observation_key(symbol: str, ts: int, klines_hash: str, derived_hash: str,
                    extra_derived_hash: str = "", observation_version_str: Optional[str] = None) -> str:
    """Observation 内容寻址 key：symbol/ts/window hashes/额外 derived/config+profile 版本。"""
    return H("observation", str(symbol).upper(), int(ts), klines_hash, derived_hash,
             extra_derived_hash or "", observation_version_str or observation_version())


def observation_read_key(observation_key_str: str, model: str, prompt_hash_str: str,
                         read_config_hash: str, image_preset: str, visual_hash_str: Optional[str] = None,
                         read_version: str = OBSERVATION_READ_VERSION) -> str:
    """Step3 observation_read key（新公式；不复用旧 read_key）：observation_key + model/prompt/config/image/visual/version。"""
    return H("observation_read", observation_key_str, model, prompt_hash_str, read_config_hash,
             image_preset, visual_hash_str or visual_hash(), read_version)


def rule_read_key(feature_key_str: str, profile_hash_str: str = "",
                  rule_version: str = RULE_READ_VERSION) -> str:
    """rule-read 的 read key：feature_key + rule 版本 + profile（0 LLM；不含 prompt/visual/model）。"""
    if profile_hash_str:
        return H("read", feature_key_str, "rule_momentum", rule_version, profile_hash_str)
    return H("read", feature_key_str, "rule_momentum", rule_version)


def read_key(feature_key_str: str, model: str, prompt_hash_str: Optional[str] = None,
             visual_hash_str: Optional[str] = None,
             read_version: str = READ_VERSION,
             profile_hash: Optional[str] = None) -> str:
    from src.pipeline import profile as _profile

    ph = _profile.active_profile()["profile_hash"]
    if profile_hash is None:
        profile_hash = ph
    base = [feature_key_str, model, prompt_hash_str or prompt_hash(),
            visual_hash_str or visual_hash(), read_version]
    # legacy：公式与旧版完全一致（不追加 profile_hash）；新 profile：追加 profile_hash
    return H("read", *base) if not profile_hash else H("read", *base, profile_hash)


def strategy_decision_key(observation_key_str: str, strategy_id: str, strategy_hash: str,
                          read_mode: str = "none", observation_read_key: str = "",
                          risk_hash: str = "", cost_model_hash: str = "",
                          decision_version: str = STRATEGY_DECISION_VERSION) -> str:
    """Step4 strategy_decision key（新公式；不复用旧 decision_key）。"""
    return H("strategy_decision", observation_key_str, strategy_id, strategy_hash,
             read_mode, observation_read_key or "", decision_version, risk_hash, cost_model_hash)


def portfolio_decision_key(observation_key_str: str, binding_hash: str,
                           observation_read_key: str = "",
                           decision_version: str = PORTFOLIO_DECISION_VERSION) -> str:
    """Step4 无状态多策略输出 key：observation + portfolio binding hash + read + version。

    binding_hash 含：release/strategy/priority/read_mode/exits/params/risk/cost/pending。
    不包含 busy/owner/仓位（这些属 order management/live loop，不参与 Step4 key）。
    """
    return H("portfolio_decision", observation_key_str, binding_hash, observation_read_key or "",
             decision_version)


def portfolio_outcome_audit_key(source_key: str, symbol: str, audit_params_hash_str: str,
                                basis: str = "selected_decision",
                                audit_version: str = PORTFOLIO_OUTCOME_AUDIT_VERSION) -> str:
    """Step4 post-trade outcome audit key（source = portfolio_decision or strategy_decision key）。"""
    return H("portfolio_outcome_audit", source_key, str(symbol).upper(), audit_params_hash_str,
             basis, audit_version)


def execution_outcome_audit_key(execution_ref: str, symbol: str, audit_params_hash_str: str,
                                audit_version: str = EXECUTION_OUTCOME_AUDIT_VERSION) -> str:
    """Actual execution outcome audit key（basis=executed_order；source=execution ledger）。"""
    return H("execution_outcome_audit", execution_ref, str(symbol).upper(), audit_params_hash_str,
             "executed_order", audit_version)


def decision_key(read_key_str: str, strategies: Dict[str, str],
                 decision_version: str = DECISION_VERSION) -> str:
    return H("decision", read_key_str, strategies, decision_version)


def audit_params_hash(symbol: Optional[str] = None, strategy: Optional[str] = None) -> str:
    """审计口径参数 hash：fee/边 + SL buffer + pending/fill_window + profile（改任一项都换 audit key）。

    不含 funding（不做合约；Spot Margin 借币利息暂不计）。AUDIT_VERSION=3 起包含 fill_window/profile；
    旧 v1/v2 audit 仍保留（legacy_audit_key / 旧版本号可读）。
    """
    from src.execution.exit_policy import audit_params

    return H("audit_params", audit_params(symbol, strategy=strategy))


def legacy_audit_key(decision_key_str: str, exit_policy_hash_str: Optional[str] = None,
                     audit_version: str = "1", symbol: Optional[str] = None,
                     strategy: Optional[str] = None) -> str:
    """v1 旧 audit key（无 audit_params_hash；AUDIT_VERSION="1"）——仅用于读取历史 audit/复现旧报告。"""
    return H("audit", decision_key_str,
             exit_policy_hash_str or exit_policy_hash(symbol, strategy=strategy), audit_version)


def audit_key(decision_key_str: str, exit_policy_hash_str: Optional[str] = None,
              audit_version: str = AUDIT_VERSION, symbol: Optional[str] = None,
              params_hash: Optional[str] = None, strategy: Optional[str] = None) -> str:
    return H("audit", decision_key_str,
             exit_policy_hash_str or exit_policy_hash(symbol, strategy=strategy),
             params_hash or audit_params_hash(symbol, strategy=strategy), audit_version)


# ── 网格 ──────────────────────────────────────────────────────────
def grid_interval_ms(step: int, micro_ms: int) -> int:
    return int(step) * int(micro_ms)


def is_grid_ts(ts: int, step: int, micro_ms: int) -> bool:
    """网格 ts：UTC epoch 对齐（``ts % (step·micro) == 0``）。"""
    return int(ts) % grid_interval_ms(step, micro_ms) == 0
