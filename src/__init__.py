"""BinaryStar — AI-driven crypto quantitative trading engine."""

import os as _os
import tempfile as _tempfile
from pathlib import Path as _Path


def _ensure_mpl_config_dir() -> None:
    """matplotlib 默认写 ~/.matplotlib；不可写（沙箱/权限/只读 home）时每个进程都会在临时目录重建
    字体缓存（实测冷启动 +15~20s）。优先指向持久可写目录；设置 MPLCONFIGDIR 只影响缓存位置，不影响行为。"""
    if _os.environ.get("MPLCONFIGDIR"):
        return
    for base in (_Path.home() / ".cache" / "binary-star" / "matplotlib",
                 _Path(_tempfile.gettempdir()) / "binary-star-mpl"):
        try:
            base.mkdir(parents=True, exist_ok=True)
            probe = base / ".write_probe"
            probe.write_text("ok", encoding="utf-8")
            probe.unlink()
            _os.environ["MPLCONFIGDIR"] = str(base)
            return
        except OSError:
            continue


_ensure_mpl_config_dir()

from src.utils.versioning import get_project_version, get_git_commit

__version__ = get_project_version()
__git_commit__ = get_git_commit()
