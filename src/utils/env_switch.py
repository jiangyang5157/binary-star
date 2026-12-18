"""运行环境切换：Timeframe Profile + 数据根（项目无关命名，旧 env 兼容）。

新名（推荐）：
  - TIMEFRAME_PROFILE : 当前 Timeframe Profile id（等价 system.yaml data.profile）
  - DATA_ROOT         : 数据根目录（raw + 全部 artifacts；等价 system.yaml data.root）
旧名兼容（deprecated；新名优先）：
  - BINARY_STAR_PROFILE / BINARY_STAR_DATA_ROOT
优先级：新 env > 旧 env > config。
"""
from __future__ import annotations

import os
from typing import Optional

ENV_TIMEFRAME = "TIMEFRAME_PROFILE"
ENV_DATA_ROOT = "DATA_ROOT"
LEGACY_ENV_TIMEFRAME = "BINARY_STAR_PROFILE"
LEGACY_ENV_DATA_ROOT = "BINARY_STAR_DATA_ROOT"


def env_timeframe() -> str:
    """env 指定的 profile（新名优先，旧名 fallback；未设 → ""）。"""
    return (os.environ.get(ENV_TIMEFRAME) or os.environ.get(LEGACY_ENV_TIMEFRAME) or "").strip()


def env_data_root() -> str:
    """env 指定的数据根（新名优先，旧名 fallback；未设 → ""）。"""
    return (os.environ.get(ENV_DATA_ROOT) or os.environ.get(LEGACY_ENV_DATA_ROOT) or "").strip()


def env_timeframe_source() -> str:
    """用于 status 展示：env 名/空。"""
    if os.environ.get(ENV_TIMEFRAME):
        return ENV_TIMEFRAME
    if os.environ.get(LEGACY_ENV_TIMEFRAME):
        return f"{LEGACY_ENV_TIMEFRAME} (legacy alias)"
    return ""


def env_data_root_source() -> str:
    if os.environ.get(ENV_DATA_ROOT):
        return ENV_DATA_ROOT
    if os.environ.get(LEGACY_ENV_DATA_ROOT):
        return f"{LEGACY_ENV_DATA_ROOT} (legacy alias)"
    return ""


def set_timeframe(profile_id: str) -> None:
    os.environ[ENV_TIMEFRAME] = str(profile_id)


def set_data_root(root: str) -> None:
    os.environ[ENV_DATA_ROOT] = str(root)


def add_switch_args(parser) -> None:
    """给 stage CLI 统一加 --timeframe（别名 --profile）与 --data-root。"""
    parser.add_argument("--timeframe", "--profile", dest="timeframe", default=None,
                        help=f"Timeframe Profile（等价 export {ENV_TIMEFRAME}；--profile 为兼容别名；默认当前）")
    parser.add_argument("--data-root", dest="data_root", default=None,
                        help=f"数据根（等价 export {ENV_DATA_ROOT}；默认当前/约定根）")


def apply_switch_args(args, *, auto_root: bool = True) -> None:
    """在 load_system_config() 之前调用：把 CLI --timeframe/--data-root 落到 env。

    - 显式 --timeframe 会校验 profile 并写 TIMEFRAME_PROFILE；
    - 显式 --data-root 写 DATA_ROOT；
    - 显式 --timeframe 且未给根、且 env 无根 → 用约定根（legacy: backtest；其它: backtest_<id>；research: shadow_root）；
    - 解析失败抛 ValueError（由 CLI 转成 parser.error）。
    """
    from src.pipeline import profile as _profile
    tf = getattr(args, "timeframe", None)
    dr = getattr(args, "data_root", None)
    if tf:
        try:
            _profile.active_profile(profile_id=tf)  # 校验存在/合法
        except Exception as e:  # noqa: BLE001
            raise ValueError(f"profile {tf!r} 无效: {e}") from e
        set_timeframe(tf)
    if dr:
        set_data_root(dr)
    elif tf and auto_root and not env_data_root():
        set_data_root(_profile.default_data_root(tf))
