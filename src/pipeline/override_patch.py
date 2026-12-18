"""统一 override 写回（A′）：把 domain 变更写入 strategy 的 overrides/<SYMBOL>.yaml。

- 目标文件：``config/strategies/<strategy>/overrides/<SYMBOL>.yaml``（单文件承载 strategy/execution/exit_policy/外部域）；
- 校验：domain 名/字段（execution/exit_policy 白名单；strategy 按 schema.yaml 白名单；未知域任意 mapping）；
- 合并：与已有 override deep merge（列表 replace）；未变键记 skipped；全部未变 → ValueError；
- 原子写 + 可选 .bak 备份（保注释由原文件内容尽量保留：我们只重写 YAML，注释/DOM 不保留——evolution 走此入口）；
- 仅影响该 strategy × symbol；不碰 global config / default.yaml / legacy 文件。
"""
from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import yaml

from src.pipeline import overrides as ovmod
from src.utils.path_utils import resolve_project_root


def _root(root: Optional[Path] = None) -> Path:
    return Path(root) if root is not None else Path(resolve_project_root())


def _deep_merge(base: dict, overlay: dict) -> dict:
    out = dict(base)
    for k, v in overlay.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def _validate_strategy_keys(strategy: str, root: Path, changes: dict) -> None:
    schema_path = root / "config" / "strategies" / strategy / "schema.yaml"
    if not schema_path.is_file():
        return
    schema = (yaml.safe_load(schema_path.read_text(encoding="utf-8")) or {}).get("params") or {}
    allowed = set(schema.keys())
    bad = set(changes) - allowed
    if bad:
        raise ValueError(f"strategy override 未知/不可写参数 {sorted(bad)}（schema: {sorted(allowed)}）")


def _diff(domain: str, old: dict, new: dict) -> Tuple[dict, List[str]]:
    written = {}; skipped = []
    for k, v in new.items():
        if old.get(k) == v:
            skipped.append(k)
        else:
            written[k] = {"old": old.get(k), "new": v}
    return written, skipped


def patch_override(symbol: str, strategy: str, domains: Dict[str, dict], *,
                   root: Optional[Path] = None, backup: bool = True,
                   dry_run: bool = False) -> dict:
    """写回 domains（{domain: changes}）到 strategy/symbol override；返回 written/skipped/file/hash。"""
    r = _root(root); sym = str(symbol).upper()
    if not isinstance(domains, dict) or not domains:
        raise ValueError("domains 不能为空")
    path = ovmod.override_path(strategy, sym, root=r)
    existing = None
    if path.is_file():
        existing = ovmod.load_override_doc(strategy, sym, root=r)
    else:
        # 检查 strategy 存在（有 config.yaml）
        if not (r / "config" / "strategies" / strategy / "config.yaml").is_file():
            raise FileNotFoundError(f"策略不存在: {strategy}")
    doc = {
        "schema": 1, "symbol": sym,
        "meta": dict((existing or {}).get("meta") or {}),
        "overrides": {k: dict(v) for k, v in ((existing or {}).get("overrides") or {}).items()},
    }
    written: Dict[str, dict] = {}; skipped: Dict[str, List[str]] = {}
    for domain, changes in domains.items():
        if domain in ovmod.RESERVED or not ovmod.DOMAIN_RE.match(str(domain)):
            raise ValueError(f"override domain 名非法/保留: {domain!r}")
        if not isinstance(changes, dict):
            raise ValueError(f"domain {domain} 的 changes 必须是 mapping")
        if not changes:
            skipped.setdefault(domain, []); continue
        old_dom = dict(doc["overrides"].get(domain) or {})
        if domain == "strategy":
            _validate_strategy_keys(strategy, r, changes)
        elif domain == "execution":
            bad = set(changes) - ovmod.EXEC_KEYS
            if bad: raise ValueError(f"execution override 未知字段 {sorted(bad)}")
        elif domain == "exit_policy":
            bad = set(changes) - ovmod.EXIT_KEYS
            if bad: raise ValueError(f"exit_policy override 未知字段 {sorted(bad)}")
        new_dom = _deep_merge(old_dom, changes)
        w, sk = _diff(domain, old_dom, new_dom)
        if w:
            written[domain] = w
        if sk:
            skipped[domain] = sk
        doc["overrides"][domain] = new_dom
    # 清理空 domain；meta 可选：仅保留真实结构化信息（rationale/owner 等）；为空则不写（不写迁移/历史备注）
    doc["overrides"] = {k: v for k, v in doc["overrides"].items() if v}
    if not doc.get("meta"):
        doc.pop("meta", None)
    # 校验最终文档
    ovmod._validate_doc(doc, path, sym)
    if not written:
        raise ValueError("候选与当前 override 相同（无参数改动），无需写回")
    new_hash = ovmod._canon_hash({"overrides": doc["overrides"], "meta": doc.get("meta") or {}})
    old_hash = (existing or {}).get("hash", "")
    rel = f"config/strategies/{strategy}/overrides/{sym}.yaml"
    backup_rel = None
    if not dry_run:
        path.parent.mkdir(parents=True, exist_ok=True)
        if backup and path.is_file():
            bp = path.with_suffix(path.suffix + ".bak")
            shutil.copy2(path, bp); backup_rel = f"{rel}.bak"
        fd, tmp = tempfile.mkstemp(prefix=".ov-", suffix=".yaml", dir=str(path.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                yaml.safe_dump(doc, fh, sort_keys=False, allow_unicode=True)
            os.replace(tmp, path)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)
    return {"file": rel, "written": written, "skipped": skipped, "hash": new_hash,
            "old_hash": old_hash, "backup": backup_rel, "dry_run": bool(dry_run),
            "file_written": bool((written or (dry_run and written)) and not dry_run)}
