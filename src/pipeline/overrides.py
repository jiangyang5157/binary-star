"""Strategy overrides（A′）：per-(strategy, symbol) 的命名空间 override 文件。

Layout:
    config/strategies/<name>/overrides/<SYMBOL>.yaml   （可选；仅差异才需要）
    config/strategies/<name>/overrides/default.yaml    （可选；strategy-wide，先于 symbol 应用）

    schema: 1
    symbol: BTCUSDT
    meta: {...}                  # 可选；只放真实结构化信息（如 rationale/owner）；不进生效配置；不写迁移/历史备注
    overrides:
      strategy: {...}            # 策略参数（schema = strategies/<name>/schema.yaml）
      execution: {...}           # 执行/品种参数覆盖（instrument 基线之上）
      exit_policy: {...}         # exit 覆盖（deep merge）
      read: {...}                # 外部/未来域：如 prompt_variant；未知域原样透传

本模块只做加载/校验/解析/哈希，不决定各消费者如何用；外部 domain 可任意扩展。
保留 key：schema / symbol / meta / overrides；overrides 内 domain 名 ^[a-z][a-z0-9_]*$。
meta 可选且为空时不落盘；迁移/变更历史写 git，不写进 override 文件（meta 参与 override 文档 hash，避免无意义 churn）。
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml

from src.utils.path_utils import resolve_project_root

RESERVED = {"schema", "symbol", "meta", "overrides"}
DOMAIN_RE = re.compile(r"^[a-z][a-z0-9_]*$")
KNOWN_DOMAINS = ("strategy", "execution", "exit_policy", "read")
EXEC_KEYS = {"precision_qty", "precision_price", "min_order_qty", "sl_slippage_buffer", "net_qty_tolerance"}
EXIT_KEYS = {"breakeven_r", "trail_start_r", "trail_distance_r", "trail", "partial_tp"}


def _root(root: Optional[Path] = None) -> Path:
    return Path(root) if root is not None else Path(resolve_project_root())


def _strategy_dir(strategy: str, root: Optional[Path] = None) -> Path:
    return _root(root) / "config" / "strategies" / strategy


def override_path(strategy: str, symbol: str, root: Optional[Path] = None) -> Path:
    return _strategy_dir(strategy, root) / "overrides" / f"{str(symbol).upper()}.yaml"


def default_override_path(strategy: str, root: Optional[Path] = None) -> Path:
    return _strategy_dir(strategy, root) / "overrides" / "default.yaml"


def _deep_merge(base: dict, overlay: dict) -> dict:
    out = dict(base)
    for k, v in overlay.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def _canon_hash(obj: Any) -> str:
    s = json.dumps(obj, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(s.encode("utf-8")).hexdigest()[:12]


def _validate_doc(data: Any, path: Path, expect_symbol: Optional[str]) -> dict:
    if not isinstance(data, dict):
        raise ValueError(f"override 文件不是 mapping: {path}")
    schema = data.get("schema", 1)
    if schema != 1:
        raise ValueError(f"override schema 暂只支持 1: {path} (got {schema!r})")
    sym = data.get("symbol")
    if expect_symbol and sym and str(sym).upper() != str(expect_symbol).upper():
        raise ValueError(f"override symbol 与文件名不一致: {path} (symbol={sym})")
    meta = data.get("meta") or {}
    if not isinstance(meta, dict):
        raise ValueError(f"override meta 必须是 mapping: {path}")
    ov = data.get("overrides")
    if ov is None:
        ov = {}
    if not isinstance(ov, dict):
        raise ValueError(f"override overrides 必须是 mapping: {path}")
    for k, v in ov.items():
        if k in RESERVED or not DOMAIN_RE.match(str(k)):
            raise ValueError(f"override domain 名非法/保留: {k!r} in {path}")
        if not isinstance(v, dict):
            raise ValueError(f"override domain {k} 必须是 mapping: {path}")
        if k == "execution":
            bad = set(v) - EXEC_KEYS
            if bad:
                raise ValueError(f"execution override 未知字段 {sorted(bad)}: {path}")
        elif k == "exit_policy":
            bad = set(v) - EXIT_KEYS
            if bad:
                raise ValueError(f"exit_policy override 未知字段 {sorted(bad)}: {path}")
            if "trail" in v and not isinstance(v["trail"], dict):
                raise ValueError(f"exit_policy.trail 必须是 mapping: {path}")
            if "partial_tp" in v and not isinstance(v["partial_tp"], list):
                raise ValueError(f"exit_policy.partial_tp 必须是 list: {path}")
    return {"schema": schema, "symbol": str(sym).upper() if sym else None, "meta": meta, "overrides": ov}


def load_override_doc(strategy: str, symbol: str, *, default: bool = False,
                      root: Optional[Path] = None) -> Optional[dict]:
    """读单个 override 文件（无 → None）。"""
    path = default_override_path(strategy, root) if default else override_path(strategy, symbol, root)
    if not path.is_file():
        return None
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    doc = _validate_doc(data, path, None if default else symbol)
    doc["path"] = str(path)
    doc["hash"] = _canon_hash({"overrides": doc["overrides"], "meta": doc["meta"]})
    return doc


def override_layers(strategy: str, symbol: str, root: Optional[Path] = None) -> Dict[str, dict]:
    """返回 {default: {...}, symbol: {...}, merged: {...}}（每层只含 overrides）。"""
    d = load_override_doc(strategy, symbol, default=True, root=root)
    s = load_override_doc(strategy, symbol, default=False, root=root)
    dl = (d or {}).get("overrides") or {}
    sl = (s or {}).get("overrides") or {}
    merged = _deep_merge(dl, sl)
    return {"default": dl, "symbol": sl, "merged": merged}


def resolve_override(strategy: str, symbol: str, domain: str, root: Optional[Path] = None) -> dict:
    """某 domain 的最终 override（default → symbol；deep merge）；无 → {}。未知 domain 原样返回。"""
    layers = override_layers(strategy, symbol, root=root)
    return dict(layers["merged"].get(domain) or {})


def effective_override_hash(strategy: str, symbol: str, root: Optional[Path] = None) -> str:
    """整个 strategy override（default+symbol）的 canonical hash；无文件 → ""。"""
    layers = override_layers(strategy, symbol, root=root)
    if not layers["default"] and not layers["symbol"]:
        return ""
    return _canon_hash({"default": layers["default"], "symbol": layers["symbol"]})


def known_override_symbols(strategy: str, root: Optional[Path] = None) -> List[str]:
    d = _strategy_dir(strategy, root) / "overrides"
    if not d.is_dir():
        return []
    return sorted(p.stem for p in d.glob("*.yaml") if p.stem != "default")


def list_configured_strategies() -> List[str]:
    root = Path(resolve_project_root()) / "config" / "strategies"
    return sorted(p.name for p in root.iterdir() if p.is_dir()) if root.is_dir() else []
