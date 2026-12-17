"""DEPRECATED（A′ P1b）：apply/evolution 已改用 src/pipeline/override_patch.py 写 strategies/<name>/overrides/<SYM>.yaml；本模块仅保留 legacy 兼容/旧测试工具（effective_exit_values 等）。

per-symbol 策略参数写回：行级 patch ``config/strategies/<name>/symbols/<SYMBOL>.yaml``（仅该 symbol 覆盖）。

- 生效值 = 全局 ``config/strategies/<name>/config.yaml`` ⊕ 该 symbol 覆盖文件（浅合并，覆盖优先）；
- 「应用采纳」**只写该文件**，绝不改全局 ``config.yaml``（global 只是新 symbol 的默认值 / 可手动改）；
- 未知键报错；写后回读（合并后）校验，失败回滚；保留已有行尾注释；文件不存在时新建（带说明头）。
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

import yaml

from src.pipeline.config_patch import format_scalar, patch_config_value
from src.utils.path_utils import resolve_project_root

_HEADER = ("# 由「应用采纳」写入：仅 {symbol} 的策略参数覆盖（生效值 = 全局 config.yaml ⊕ 本文件）。\n"
           "# 其它 symbol 不受影响；global 默认请手动改 config/strategies/<name>/config.yaml。\n")


def _same(a: Any, b: Any) -> bool:
    if isinstance(a, bool) or isinstance(b, bool):
        return a == b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(float(a) - float(b)) < 1e-12
    return a == b


def patch_symbol_strategy(symbol: str, strategy_name: str, overrides: Dict[str, Any], *,
                          root: Optional[Path] = None) -> dict:
    """把 overrides 写进该 symbol 的覆盖文件；返回 ``{path, written, skipped, changed, effective}``。"""
    root = Path(root) if root else Path(resolve_project_root())
    sym = str(symbol).upper()
    if not overrides:
        return {"path": "", "written": {}, "skipped": [], "changed": False, "effective": {}}
    base_dir = root / "config" / "strategies" / strategy_name
    global_path = base_dir / "config.yaml"
    target = base_dir / "symbols" / f"{sym}.yaml"
    global_cfg = (yaml.safe_load(global_path.read_text(encoding="utf-8")) or {}) if global_path.exists() else {}
    before_text: Optional[str] = target.read_text(encoding="utf-8") if target.exists() else None
    existing = (yaml.safe_load(before_text) or {}) if before_text is not None else {}
    if not isinstance(existing, dict):
        existing = {}
    skipped = []
    new_vals: Dict[str, Any] = {}
    for k, v in overrides.items():
        if k not in global_cfg and k not in existing:
            raise ValueError(f"策略配置缺少参数 {k}（config/strategies/{strategy_name}/config.yaml），无法写回")
        old = existing.get(k, global_cfg.get(k))
        if _same(old, v):
            skipped.append(k)
            continue
        new_vals[k] = v
    if not new_vals:
        rel = f"config/strategies/{strategy_name}/symbols/{sym}.yaml" if target.exists() else ""
        return {"path": rel, "written": {}, "skipped": skipped, "changed": False,
                "effective": {**global_cfg, **existing}}
    if target.exists():
        for k, v in new_vals.items():
            if not patch_config_value(target, k, v):      # 文件里还没有这个键 → 追加一行
                lines = target.read_text(encoding="utf-8").splitlines()
                lines.append(f"{k}: {format_scalar(v)}")
                target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    else:
        target.parent.mkdir(parents=True, exist_ok=True)
        lines = [_HEADER.format(symbol=sym).rstrip("\n")]
        lines += [f"{k}: {format_scalar(v)}" for k, v in new_vals.items()]
        target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    # 回读校验（合并后的生效值）；失败回滚
    try:
        after = yaml.safe_load(target.read_text(encoding="utf-8")) or {}
        eff = {**global_cfg, **after}
        bad = [k for k, v in new_vals.items() if not _same(eff.get(k), v)]
        if bad:
            raise ValueError(f"策略写回校验失败：{bad} 期望 {new_vals[bad[0]]} 实际 {eff.get(bad[0])}")
    except Exception as exc:
        if before_text is not None:
            target.write_text(before_text, encoding="utf-8")
        elif target.exists():
            target.unlink()
        if isinstance(exc, ValueError):
            raise
        raise ValueError(f"策略写回校验失败：{exc}") from exc
    written = {k: {"old": existing.get(k, global_cfg.get(k)), "new": v, "scope": f"symbol:{sym}"}
               for k, v in new_vals.items()}
    return {"path": f"config/strategies/{strategy_name}/symbols/{sym}.yaml",
            "written": written, "skipped": skipped, "changed": True, "effective": eff}
