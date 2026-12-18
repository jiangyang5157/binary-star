"""Snapshot generator（Step 2.5）—— Observation → 按需 overlay PNG（不持久化图片）。

- 只消费 Step 2 Observation（读已有/内存构建；默认不写 artifact，除非 write_observation=True）；
- 文本 digest（旧 observation_digest / snapshot.md）已删除：Step3 默认 = Observation JSON + 两周期 PNG；
- `render_png=True` 用 obs_chart overlay presets（structure 默认 / volatility / levels / events）；
- 默认不落盘图片（渲染到临时目录或显式 out_dir，用完由调用方清理）；不写数据根；
- 旧 `chart.py` / `render_snapshots` 不动，仅 legacy `stages/read.py` 使用；本模块不再提供 raw 源/文本全景。
"""
from __future__ import annotations

import tempfile
from typing import Any, Dict, Optional

from src.pipeline.data import load_system_config
from src.pipeline.observation.config import load_observation_config
from src.stages import common

PRESET_NAMES = ("structure", "volatility", "levels", "events")


def _observation_for(symbol: str, ts: int, cfg: dict, obs_cfg: dict, *,
                     build: bool = True, write: bool = False) -> tuple:
    """读已有 observation；缺失时按 build 构建（默认不落盘）。"""
    from src.stages import observation as obs_stage
    rec = obs_stage.existing_observation(symbol, ts, cfg, obs_cfg)
    built = False
    if rec is None and build:
        rec = obs_stage.build_observation_artifact(symbol, ts, cfg, obs_cfg, write=write)
        built = rec is not None
    return rec, built


def render_snapshot(symbol: str, ts: int, cfg: Optional[dict] = None,
                    render_png: bool = False, out_dir: Optional[str] = None,
                    write_observation: bool = False, obs_cfg: Optional[dict] = None,
                    preset: str = "structure") -> Dict[str, Any]:
    """按需生成 Observation snapshot：JSON 元信息 + 可选 overlay PNG（runtime；不落盘数据根）。

    返回：{available, symbol, ts, preset, observation_key, observation_built,
           png:{macro,micro}, png_dir, ephemeral, notes}
    """
    cfg = cfg or load_system_config()
    symbol = common.resolve(symbol, cfg)
    ts = int(ts)
    obs_cfg = obs_cfg or load_observation_config()
    preset = str(preset or "structure").lower()
    if preset not in PRESET_NAMES:
        raise ValueError(f"unknown preset: {preset!r}（可选: {PRESET_NAMES}）")
    out: Dict[str, Any] = {"available": False, "symbol": symbol, "ts": ts, "preset": preset,
                           "observation_key": None, "observation_built": False,
                           "png": {"macro": None, "micro": None}, "png_dir": None,
                           "ephemeral": True, "notes": []}
    rec, built = _observation_for(symbol, ts, cfg, obs_cfg, build=True, write=write_observation)
    if rec is None:
        out["notes"].append("observation unavailable（窗口不足/无法构建）"); return out
    out["observation_key"] = rec.get("key"); out["observation_built"] = bool(built)
    out["available"] = True
    if render_png:
        from src.store.history import window_at
        win = window_at(symbol, ts, cfg)
        if win is None:
            out["notes"].append("PNG 生成跳过：raw window 不可用"); return out
        from src.pipeline.obs_chart import render_observation_chart
        png_dir = str(out_dir) if out_dir else tempfile.mkdtemp(prefix="snapshot-")
        chart = render_observation_chart(symbol, int(ts), win, rec, cfg=cfg, preset=preset, out_dir=png_dir)
        out["png"] = {"macro": chart.get("macro"), "micro": chart.get("micro")}
        out["png_dir"] = png_dir; out["ephemeral"] = out_dir is None
        out["notes"].append(f"PNG 由 Observation overlays 临时生成（preset={preset}；ephemeral={out['ephemeral']}）；不落数据根；用完由调用方清理；不再画空 liquidation/旧 trendline")
    return out
