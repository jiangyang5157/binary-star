"""DEPRECATED（A′ P1b）：apply/evolution 已改用 src/pipeline/override_patch.py 写 strategies/<name>/overrides/<SYM>.yaml；本模块仅保留 legacy 兼容/旧测试工具（effective_exit_values 等）。

per-symbol exit_policy 写回：行级 patch ``config/symbols/<SYMBOL>.yaml``（保留注释）。

生效值 = ``config/execution.yaml`` 的 exit_policy（全局默认）⊕ ``config/symbols/<SYMBOL>.yaml``
的 exit_policy（该 symbol 覆盖，deep merge；trail 逐键合并）。

``--apply`` 只改该 symbol 的覆盖文件，**绝不**改 execution.yaml 全局默认；
写后回读校验，失败则回滚文件。

映射：``breakeven_r → exit_policy.breakeven_r``；
``trail_start_r → exit_policy.trail.start_r``；``trail_distance_r → exit_policy.trail.distance_r``。
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import yaml

from src.utils.path_utils import resolve_project_root

EXIT_KEY_PATHS: Dict[str, Tuple[str, ...]] = {
    "breakeven_r": ("breakeven_r",),
    "trail_start_r": ("trail", "start_r"),
    "trail_distance_r": ("trail", "distance_r"),
}
_KEY_RE = re.compile(r"^(\s*)([A-Za-z_][\w-]*):(.*)$")
_HEADER_RE = re.compile(r"^exit_policy:[ \t]*(.*)$")


def _fmt(v: Any) -> str:
    return f"{float(v):.6g}"


def _indent_of(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def _split_comment(s: str) -> Tuple[str, str]:
    """把 '1.5  # 注释' 拆成 ('1.5  ', '# 注释')；无注释返回 (s, '')。"""
    i = s.find("#")
    if i == -1:
        return s, ""
    head = s[:i]
    # 保留 head 尾部的空白：值部分 strip 后重排
    trail_ws = head[len(head.rstrip()):]
    return head[: len(head.rstrip())], trail_ws + s[i:]


def _deep_merge(base: dict, overlay: dict) -> dict:
    out = dict(base or {})
    for k, v in (overlay or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def effective_exit_values(root: Optional[Path], symbol: str, strategy: Optional[str] = None) -> dict:
    """该 symbol 的 exit 生效值（与 load_exit_policy 同口径；不依赖进程 cwd）。

    层：execution.yaml 默认 ⊕ instruments.exit_policy ⊕ legacy config/symbols（兼容）⊕ strategy override.exit_policy。
    """
    root = Path(root) if root else Path(resolve_project_root())

    def _load(p: Path) -> dict:
        return (yaml.safe_load(p.read_text(encoding="utf-8")) if p.exists() else {}) or {}

    def _norm(ep: dict) -> dict:
        d = dict(ep or {}); tr = dict(d.get("trail") or {}) if isinstance(d.get("trail"), dict) else {}
        if "trail_start_r" in d: tr["start_r"] = d.pop("trail_start_r")
        if "trail_distance_r" in d: tr["distance_r"] = d.pop("trail_distance_r")
        if tr: d["trail"] = tr
        return d
    ex = _norm(_load(root / "config" / "execution.yaml").get("exit_policy") or {})
    inst = (_load(root / "config" / "instruments.yaml").get("symbols") or {}).get(str(symbol).upper()) or {}
    ep = _deep_merge(ex, _norm(inst.get("exit_policy") or {}))
    sy = _norm(_load(root / "config" / "symbols" / f"{symbol}.yaml").get("exit_policy") or {})
    ep = _deep_merge(ep, sy)
    if strategy:
        ov = _load(root / "config" / "strategies" / strategy / "overrides" / f"{str(symbol).upper()}.yaml").get("overrides") or {}
        ep = _deep_merge(ep, _norm(ov.get("exit_policy") or {}))
    trail = ep.get("trail") or {}
    return {
        "breakeven_r": float(ep.get("breakeven_r", 1.0)),
        "trail_start_r": float(trail.get("start_r", 1.0)),
        "trail_distance_r": float(trail.get("distance_r", 1.0)),
        "partial_tp": [(float(p["at_r"]), float(p["ratio"])) for p in (ep.get("partial_tp") or [])],
    }


def _block_end(lines: List[str], header: int) -> Tuple[int, int]:
    """exit_policy 块结束位置（下个顶层 key / EOF）；并返回去掉尾部空行的插入点。"""
    j = header + 1
    while j < len(lines):
        ln = lines[j]
        if ln.strip() == "" or ln.lstrip().startswith("#") or _indent_of(ln) > 0:
            j += 1
        else:
            break
    ins = j
    while ins > header + 1 and lines[ins - 1].strip() == "":
        ins -= 1
    return j, ins


def _find_child(lines: List[str], start: int, end: int, indent: int, key: str) -> Optional[int]:
    for i in range(start, end):
        m = _KEY_RE.match(lines[i])
        if m and len(m.group(1)) == indent and m.group(2) == key:
            return i
    return None


def _insert_block(lines: List[str], at: int, key: str, entries: List[Tuple[Tuple[str, ...], Any]]) -> None:
    """在 at 处插入若干 (path, value)（path 形如 ('breakeven_r',) / ('trail','start_r')），组块合并。"""
    top: Dict[str, Any] = {}
    order: List[str] = []
    for path, val in entries:
        if len(path) == 1:
            if path[0] not in top:
                order.append(path[0])
            top[path[0]] = val
        else:
            if path[0] not in top:
                top[path[0]] = {}
                order.append(path[0])
            top[path[0]][path[1]] = val
    new: List[str] = []
    for k in order:
        v = top[k]
        if isinstance(v, dict):
            new.append(f"  {k}:")
            for kk, vv in v.items():
                new.append(f"    {kk}: {_fmt(vv)}")
        else:
            new.append(f"  {k}: {_fmt(v)}")
    lines[at:at] = new


def _set_exit_override(text: str, path: Tuple[str, ...], value: float) -> str:
    """在 symbols yaml 文本里写入一条 exit_policy 覆盖（行级，保留注释）。"""
    lines = text.split("\n")
    header = None
    for i, ln in enumerate(lines):
        if _HEADER_RE.match(ln):
            header = i
            break
    rendered: List[str] = [f"  {path[0]}: {_fmt(value)}"] if len(path) == 1 else [
        f"  {path[0]}:", f"    {path[1]}: {_fmt(value)}"]
    if header is None:
        # 文件没有 exit_policy 段：追加
        if lines and lines[-1].strip() != "":
            lines.append("")
        lines.append("exit_policy:")
        lines.extend(rendered)
        return "\n".join(lines)

    m = _HEADER_RE.match(lines[header])
    rest = m.group(1) if m else ""
    head_val, comment = _split_comment(rest)
    val_s = head_val.strip()
    inline_obj: Optional[dict] = None
    if val_s and val_s not in ("{}", "null", "~"):
        try:
            loaded = yaml.safe_load(val_s)
        except Exception:  # noqa: BLE001
            loaded = None
        inline_obj = loaded if isinstance(loaded, dict) else None

    if inline_obj is not None or val_s in ("{}", "null", "~"):
        # 行内/空段 → 展开成块（保留原注释）
        existing: Dict[str, Any] = {}
        if inline_obj:
            for k, v in inline_obj.items():
                if k == "trail" and isinstance(v, dict):
                    existing.setdefault("trail", {}).update(v)
                elif k == "trail":
                    continue
                else:
                    existing[k] = v
        if path[0] not in ("trail",) and path[0] in existing:
            existing[path[0]] = value
        elif len(path) == 2:
            existing.setdefault("trail", {})[path[1]] = value
        else:
            existing[path[0]] = value
        lines[header] = "exit_policy:" + (("  " + comment) if comment else "")
        block: List[str] = []
        for k in ("breakeven_r", "trail"):
            if k not in existing:
                continue
            v = existing[k]
            if k == "trail" and isinstance(v, dict):
                block.append("  trail:")
                for kk in ("start_r", "distance_r"):
                    if kk in v:
                        block.append(f"    {kk}: {_fmt(v[kk])}")
            elif not isinstance(v, dict):
                block.append(f"  {k}: {_fmt(v)}")
        for k, v in existing.items():
            if k in ("breakeven_r", "trail"):
                continue
            if not isinstance(v, dict):
                block.append(f"  {k}: {v}")
        lines[header + 1:header + 1] = block
        return "\n".join(lines)

    block_end, ins = _block_end(lines, header)
    if len(path) == 1:
        idx = _find_child(lines, header + 1, block_end, 2, path[0])
        if idx is not None:
            m2 = _KEY_RE.match(lines[idx])
            _, c2 = _split_comment(m2.group(3))
            lines[idx] = f"  {path[0]}: {_fmt(value)}" + (("  " + c2.lstrip()) if c2 else "")
        else:
            _insert_block(lines, ins, path[0], [(path, value)])
        return "\n".join(lines)

    # 嵌套 path（trail.start_r / trail.distance_r）
    parent, child = path[0], path[1]
    pidx = _find_child(lines, header + 1, block_end, 2, parent)
    if pidx is None:
        _insert_block(lines, ins, parent, [(path, value)])
        return "\n".join(lines)
    m2 = _KEY_RE.match(lines[pidx])
    pval_raw, pcomment = _split_comment(m2.group(3))
    pval = pval_raw.strip()
    # 父块范围（缩进 4 的子项）
    sub_end = pidx + 1
    while sub_end < len(lines):
        ln = lines[sub_end]
        if ln.strip() == "" or ln.lstrip().startswith("#") or _indent_of(ln) > 2:
            sub_end += 1
            continue
        break
    children = [i for i in range(pidx + 1, sub_end)
                if _KEY_RE.match(lines[i]) and _indent_of(lines[i]) == 4]
    if pval and pval not in ("{}", "null", "~") and not children:
        # 行内字典/标量 → 展开成块
        try:
            loaded = yaml.safe_load(pval)
        except Exception:  # noqa: BLE001
            loaded = None
        existing = dict(loaded) if isinstance(loaded, dict) else {}
        existing[child] = value
        lines[pidx] = f"  {parent}:" + (("  " + pcomment) if pcomment else "")
        lines[pidx + 1:pidx + 1] = [f"    {k}: {_fmt(v)}" for k, v in existing.items() if not isinstance(v, dict)]
        return "\n".join(lines)
    if not children:  # 空段 / `{}` / 空注释
        lines[pidx] = f"  {parent}:" + (("  " + pcomment) if pcomment else "")
        lines[pidx + 1:pidx + 1] = [f"    {child}: {_fmt(value)}"]
        return "\n".join(lines)
    cidx = _find_child(lines, pidx + 1, sub_end, 4, child)
    if cidx is not None:
        m3 = _KEY_RE.match(lines[cidx])
        _, c3 = _split_comment(m3.group(3))
        lines[cidx] = f"    {child}: {_fmt(value)}" + (("  " + c3.lstrip()) if c3 else "")
    else:
        lines[pidx + 1:pidx + 1] = [f"    {child}: {_fmt(value)}"]
    return "\n".join(lines)


def patch_symbol_exit(symbol: str, overrides: Dict[str, Any], *,
                      root: Optional[Path] = None) -> dict:
    """把 exit 覆盖写进 ``config/symbols/<SYMBOL>.yaml``（行级，保注释）。

    返回 ``{"path","written": {key: {"old","new","scope"}}, "skipped": [...],
    "changed": bool, "effective": {...}}``；无变化时 ``changed=False``。
    写后回读校验；校验失败恢复原文件并 raise ValueError。
    """
    if not overrides:
        return {"path": "", "written": {}, "skipped": [], "changed": False, "effective": {}}
    root = Path(root) if root else Path(resolve_project_root())
    path = root / "config" / "symbols" / f"{symbol}.yaml"
    if not path.exists():
        raise FileNotFoundError(f"缺少 symbol 配置: {path}")
    unknown = [k for k in overrides if k not in EXIT_KEY_PATHS]
    if unknown:
        raise ValueError(f"不支持的 exit 参数: {', '.join(unknown)}（可写回：{', '.join(EXIT_KEY_PATHS)}）")
    before = effective_exit_values(root, symbol)
    old_text = path.read_text(encoding="utf-8")
    text = old_text
    written: Dict[str, dict] = {}
    skipped: List[str] = []
    for key, value in overrides.items():
        new_val = float(value)
        if abs(before[key] - new_val) < 1e-12:
            skipped.append(key)
            continue
        text = _set_exit_override(text, EXIT_KEY_PATHS[key], new_val)
        written[key] = {"old": before[key], "new": new_val, "scope": f"symbol:{symbol}"}
    if not written:
        return {"path": str(path), "written": {}, "skipped": skipped, "changed": False,
                "effective": before}
    if not text.endswith("\n"):
        text += "\n"
    parsed = yaml.safe_load(text) or {}
    if not isinstance(parsed.get("exit_policy"), dict):
        raise ValueError("写回后 exit_policy 不是对象（内部错误，未写入）")
    path.write_text(text, encoding="utf-8")
    try:
        after = effective_exit_values(root, symbol)
        for key, meta in written.items():
            if abs(after[key] - meta["new"]) > 1e-9:
                raise ValueError(f"写回校验失败：{key} 期望 {meta['new']} 实际 {after[key]}")
        for key in ("breakeven_r", "trail_start_r", "trail_distance_r"):
            if key not in written and abs(after[key] - before[key]) > 1e-12:
                raise ValueError(f"写回影响到了未改参数 {key}：{before[key]} → {after[key]}")
    except Exception:
        path.write_text(old_text, encoding="utf-8")   # 回滚
        raise
    return {"path": str(path), "written": written, "skipped": skipped, "changed": True,
            "effective": after}
