"""数据根下的路径辅助（统一从 env / config data.root / data_root() 解析）。

优先级：``DATA_ROOT``（env；legacy ``BINARY_STAR_DATA_ROOT`` 兼容）> 显式 ``cfg.data.root`` > system.yaml ``data.root``。
（env 覆盖是 server `--data-root` / 测试切换数据根的入口。）"""
from __future__ import annotations

from pathlib import Path
from typing import Optional

from src.utils.path_utils import data_root, resolve_project_root


def data_root_for(cfg: Optional[dict] = None, *, root: Optional[Path] = None) -> Path:
    """数据根：显式 root > env > cfg.data.root > data_root()。"""
    if root is not None:
        p = Path(root)
        return p if p.is_absolute() else Path(resolve_project_root()) / p
    from src.utils.env_switch import env_data_root
    if env_data_root():
        return data_root()
    cfg_root = (cfg or {}).get("data", {}).get("root") if cfg else None
    if cfg_root:
        p = Path(cfg_root)
        return p if p.is_absolute() else Path(resolve_project_root()) / p
    return data_root()


def symbol_dir(symbol: str, cfg: Optional[dict] = None, *, root: Optional[Path] = None) -> Path:
    return data_root_for(cfg, root=root) / str(symbol).upper()


def manifest_path(symbol: str, cfg: Optional[dict] = None, *, root: Optional[Path] = None) -> Path:
    return symbol_dir(symbol, cfg, root=root) / "manifest.json"


# ── history ──
def history_dir(symbol: str, cfg: Optional[dict] = None, *, root: Optional[Path] = None) -> Path:
    return symbol_dir(symbol, cfg, root=root) / "history"


def klines_path(symbol: str, interval: str, cfg: Optional[dict] = None, *, root: Optional[Path] = None) -> Path:
    return history_dir(symbol, cfg, root=root) / f"{interval}.jsonl"


def derived_dir(symbol: str, cfg: Optional[dict] = None, *, root: Optional[Path] = None) -> Path:
    return history_dir(symbol, cfg, root=root) / "derived"


def derived_path(symbol: str, kind: str, cfg: Optional[dict] = None, *, root: Optional[Path] = None) -> Path:
    return derived_dir(symbol, cfg, root=root) / f"{kind}.jsonl"


# ── artifacts ──
def feature_dir(symbol: str, cfg: Optional[dict] = None, *, root: Optional[Path] = None) -> Path:
    return symbol_dir(symbol, cfg, root=root) / "feature"


def observation_dir(symbol: str, cfg: Optional[dict] = None, *, root: Optional[Path] = None) -> Path:
    """Step 2 Observation 产物目录（独立于旧 feature/read/decision）。"""
    return symbol_dir(symbol, cfg, root=root) / "observation"


def observation_read_dir(symbol: str, cfg: Optional[dict] = None, *, root: Optional[Path] = None) -> Path:
    """Step 3 observation_read 产物目录（LLM read；独立旧 read）。"""
    return symbol_dir(symbol, cfg, root=root) / "observation_read"


def read_dir(symbol: str, cfg: Optional[dict] = None, *, root: Optional[Path] = None) -> Path:
    return symbol_dir(symbol, cfg, root=root) / "read"


def execution_outcome_audit_dir(symbol: str, cfg: Optional[dict] = None, *, root: Optional[Path] = None) -> Path:
    """Actual execution outcome audit（basis=executed_order；source=execution ledger）。"""
    return symbol_dir(symbol, cfg, root=root) / "execution_outcome_audit"


def llm_outcome_audit_dir(symbol: str, cfg: Optional[dict] = None, *, root: Optional[Path] = None) -> Path:
    """LLM counterfactual outcome audit（basis=llm_counterfactual；covers live_loop + api + chat_manual）。"""
    return symbol_dir(symbol, cfg, root=root) / "llm_outcome_audit"


def decision_dir(symbol: str, cfg: Optional[dict] = None, *, root: Optional[Path] = None) -> Path:
    return symbol_dir(symbol, cfg, root=root) / "decision"


def audit_dir(symbol: str, cfg: Optional[dict] = None, *, root: Optional[Path] = None) -> Path:
    return symbol_dir(symbol, cfg, root=root) / "audit"


def patch_dir(symbol: str, cfg: Optional[dict] = None, *, root: Optional[Path] = None) -> Path:
    return symbol_dir(symbol, cfg, root=root) / "patch"


def advice_dir(symbol: str, cfg: Optional[dict] = None, *, root: Optional[Path] = None) -> Path:
    """LLM 进化提议的原始记录（prompt/响应/校验），与 patch 报告分开存，不进 patch 列表。"""
    return symbol_dir(symbol, cfg, root=root) / "advice"


# ── live（唯一 mutable 运行态）──
def live_dir(symbol: str, cfg: Optional[dict] = None, *, root: Optional[Path] = None) -> Path:
    return symbol_dir(symbol, cfg, root=root) / "live"


def loop_state_path(symbol: str, cfg: Optional[dict] = None, *, root: Optional[Path] = None) -> Path:
    return live_dir(symbol, cfg, root=root) / "loop_state.json"


def trades_path(symbol: str, cfg: Optional[dict] = None, *, root: Optional[Path] = None) -> Path:
    return live_dir(symbol, cfg, root=root) / "trades.jsonl"
