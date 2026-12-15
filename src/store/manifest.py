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
    m = {
        "schema": keys.SCHEMA_VERSION,
        "symbol": str(symbol).upper(),
        "timeframes": _timeframes(cfg),
        "default_grid_step": int((cfg.get("data") or {}).get("grid_step", 4)),
        "created_at": keys.now_iso(),
    }
    write_json(p, m)
    return m


def verify_manifest(symbol: str, cfg: Optional[dict] = None) -> dict:
    """校验 config timeframes 与 manifest 一致；不一致 → ManifestMismatch。"""
    cfg = cfg or load_system_config()
    m = ensure_manifest(symbol, cfg)
    want = _timeframes(cfg)
    have = m.get("timeframes") or want
    if have != want:
        raise ManifestMismatch(
            f"{symbol}: manifest.timeframes={have} 与 config timeframes={want} 不一致；"
            f"换周期请新建数据根（或显式重建 manifest）")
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
