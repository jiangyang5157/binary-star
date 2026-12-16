"""每 symbol 的 manifest：schema / symbol / timeframes / default_grid_step / created_at。

没有 anchor、没有 warmup：
- 网格 = ``ts % (step·micro) == 0``（UTC epoch 对齐）+ 特征窗口已满 → 相位永不漂移；
- 起点由"窗口填满"自动决定（回填只在更早处新增合法 ts；已有 ts 的 feature 不变）。
"""
from __future__ import annotations

from typing import Optional

from src.pipeline.data import load_system_config
from src.store import keys
from src.store.io import read_json, write_json
from src.store.paths import manifest_path


class ManifestMismatch(RuntimeError):
    """config 的 timeframes 与 manifest 不一致（防混用不同周期的数据根）。"""


def _timeframes(cfg: dict) -> dict:
    tf = (cfg.get("data") or {}).get("timeframes") or {}
    return {
        "macro": str((tf.get("macro") or {}).get("interval", "1h")),
        "micro": str((tf.get("micro") or {}).get("interval", "15m")),
    }


def load_manifest(symbol: str, cfg: Optional[dict] = None) -> Optional[dict]:
    return read_json(manifest_path(symbol, cfg), default=None)


def ensure_manifest(symbol: str, cfg: Optional[dict] = None) -> dict:
    """读 manifest；不存在则创建（schema/symbol/timeframes/default_grid_step/created_at）。"""
    cfg = cfg or load_system_config()
    p = manifest_path(symbol, cfg)
    m = read_json(p, default=None)
    if isinstance(m, dict) and m.get("symbol"):
        return m
    from src.pipeline import profile as _profile

    prof = _profile.active_profile(cfg)
    m = {
        "schema": keys.SCHEMA_VERSION,
        "symbol": str(symbol).upper(),
        "timeframes": _timeframes(cfg),
        "default_grid_step": int(prof["grid_step"]) if not prof["legacy"] else int((cfg.get("data") or {}).get("grid_step", 4)),
        "created_at": keys.now_iso(),
    }
    if not prof["legacy"]:
        m.update({"profile": prof["id"], "profile_hash": prof["profile_hash"],
                  "scheme_hash": prof["scheme_hash"],
                  "decision_interval_minutes": prof["decision_interval_minutes"]})
    write_json(p, m)
    return m


def verify_manifest(symbol: str, cfg: Optional[dict] = None) -> dict:
    """校验 config/profile 与 manifest 一致；不一致 → ManifestMismatch（换 profile/周期请新建数据根）。"""
    from src.pipeline import profile as _profile

    cfg = cfg or load_system_config()
    prof = _profile.active_profile(cfg)
    m = ensure_manifest(symbol, cfg)
    want = _timeframes(cfg)
    have = m.get("timeframes") or want
    if have != want:
        raise ManifestMismatch(
            f"{symbol}: manifest.timeframes={have} 与 config timeframes={want} 不一致；"
            f"换周期请新建数据根（或显式重建 manifest）")
    if prof["legacy"]:
        if m.get("profile") not in (None, "", prof["id"]):
            raise ManifestMismatch(
                f"{symbol}: 该数据根属于 profile={m.get('profile')!r}，当前是 {prof['id']}；"
                f"请设置 BINARY_STAR_PROFILE/ data.profile 或换数据根")
        return m
    # 数据根只绑定「数据形状」scheme_hash（周期/网格/窗口/派生 lookback）；
    # distill 重校准/策略覆盖/read 模式变化 → profile_hash 变（新 feature/read/audit key），但可复用同一 raw 数据根。
    have_scheme = m.get("scheme_hash")
    if m.get("profile") != prof["id"] or (
            (have_scheme is not None and have_scheme != prof["scheme_hash"])
            or (have_scheme is None and m.get("profile_hash") != prof["profile_hash"])):
        raise ManifestMismatch(
            f"{symbol}: 数据根 profile={m.get('profile')!r}/{str(m.get('profile_hash') or '')[:8]} 与当前 "
            f"profile={prof['id']!r}/{prof['profile_hash'][:8]} 的数据形状不一致；请为 profile 新建数据根")
    if int(m.get("default_grid_step") or 0) != int(prof["grid_step"]):
        raise ManifestMismatch(
            f"{symbol}: manifest.default_grid_step={m.get('default_grid_step')} 与 profile grid_step={prof['grid_step']} 不一致")
    if m.get("profile_hash") != prof["profile_hash"] or m.get("scheme_hash") != prof["scheme_hash"]:
        # 元数据刷新：窗口/阈值/策略变化后更新 manifest 记录的当前 profile 版本（不改变数据）
        m["profile_hash"] = prof["profile_hash"]
        m["scheme_hash"] = prof["scheme_hash"]
        write_json(manifest_path(symbol, cfg), m)
    return m


def grid_step(symbol: str, cfg: Optional[dict] = None, step: Optional[int] = None) -> int:
    """网格步长：显式 step > manifest.default_grid_step > config data.grid_step > 4。"""
    if step is not None:
        return int(step)
    cfg = cfg or load_system_config()
    m = load_manifest(symbol, cfg) or {}
    if m.get("default_grid_step"):
        return int(m["default_grid_step"])
    return int((cfg.get("data") or {}).get("grid_step", 4))
