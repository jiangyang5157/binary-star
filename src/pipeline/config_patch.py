"""行级 YAML 标量 patch（保留行尾注释）—— 策略配置 / per-symbol 策略覆盖共用。"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def format_scalar(value: Any) -> str:
    """YAML 标量写法（bool→true/false；str 必要时加引号）。"""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return repr(value)
    s = str(value)
    if (s == "" or s.strip() != s or any(c in s for c in ":#[]{},&*!|>'\"%@`")
            or s.lower() in ("true", "false", "null", "~", "yes", "no", "on", "off")):
        return json.dumps(s, ensure_ascii=False)
    return s


def patch_config_value(path: Path, key: str, value: Any) -> bool:
    """行级替换顶层 ``key: value``，保留行尾注释；找不到 key 返回 False。"""
    lines = path.read_text(encoding="utf-8").splitlines()
    txt = format_scalar(value)
    for i, line in enumerate(lines):
        stripped = line.lstrip()
        if stripped.startswith(key + ":"):
            indent = line[: len(line) - len(stripped)]
            comment = ""
            if "#" in line:
                comment = "  " + line[line.index("#"):]
            lines[i] = f"{indent}{key}: {txt}{comment}"
            path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            return True
    return False
