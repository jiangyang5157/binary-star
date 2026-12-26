"""Step 2 observation 配置加载与版本哈希。"""
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
from typing import Optional

import yaml

from src.utils.path_utils import resolve_project_root

BASE_CONFIG = Path("config/observation.yaml")
SCHEMA_VERSION = 1


def _deep_merge(a: dict, b: dict) -> dict:
    out = copy.deepcopy(a)
    for k, v in (b or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def load_observation_config(profile_id: Optional[str] = None,
                            root: Optional[Path] = None) -> dict:
    """config/observation.yaml → 可选 config/timeframes/<profile>/observation.yaml 覆盖。"""
    root = Path(root) if root is not None else Path(resolve_project_root())
    base = yaml.safe_load((root / BASE_CONFIG).read_text(encoding="utf-8")) or {}
    if config_schema(base) != SCHEMA_VERSION:
        raise ValueError(f"observation schema 只支持 {SCHEMA_VERSION}: {base.get('schema')!r}")
    from src.pipeline import profile as _profile
    prof = _profile.active_profile(profile_id=profile_id)
    override_path = root / "config" / "timeframes" / prof["id"] / "observation.yaml"
    if override_path.is_file():
        ov = yaml.safe_load(override_path.read_text(encoding="utf-8")) or {}
        base = _deep_merge(base, ov)
    return validate_observation_config(base, profile_id=profile_id)


def config_schema(cfg: dict) -> int:
    return int((cfg or {}).get("schema", 0))


def resolve_timeframe_config(cfg: dict, tfname: str) -> dict:
    """timeframe 有效配置 = 全局基础配置 + 可选 ``micro:``/``macro:`` 覆盖（只影响该 timeframe 块）。"""
    base = {k: v for k, v in (cfg or {}).items() if k not in ("micro", "macro")}
    ov = (cfg or {}).get(tfname) or {}
    if not isinstance(ov, dict):
        raise ValueError(f"observation.{tfname} 覆盖必须是 mapping")
    return _deep_merge(base, ov)


def observation_config_hash(cfg: Optional[dict] = None,
                            profile_id: Optional[str] = None) -> str:
    """配置+profile 身份 hash（12 hex）：配置变化 → 新 observation 版本/新 key；不影响旧 feature/read。"""
    from src.pipeline import profile as _profile
    prof = _profile.active_profile(profile_id=profile_id)
    c = cfg if cfg is not None else load_observation_config(profile_id=profile_id)
    identity = {
        "schema": SCHEMA_VERSION,
        "config": c,
        "profile": {k: prof.get(k) for k in ("id", "legacy", "micro", "macro", "windows",
                                             "profile_hash", "scheme_hash")},
    }
    payload = json.dumps(identity, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:12]


def observation_version(cfg: Optional[dict] = None, profile_id: Optional[str] = None) -> str:
    return f"{SCHEMA_VERSION}-{observation_config_hash(cfg, profile_id)}"


_REQUIRED = {
    "trend": ("ema_periods", "adx_period", "efficiency_lookback", "linreg_lookback", "swing_left", "swing_right"),
    "momentum": ("rsi_periods", "macd", "stochastic", "kdj", "cci_period", "williams_r_period", "mfi_period", "stoch_rsi"),
    "volatility": ("atr_period", "bollinger", "keltner", "donchian_period", "realized_vol_hours"),
    "volume": ("ma_bars", "cvd_windows", "obv_slope_bars", "cmf_period", "vwap_hours", "sessions"),
    "volume_profile": ("value_area_ratio", "resolution_bins", "max_volume_node_count"),
    "levels": ("merge_atr", "max_per_side", "fibonacci", "round_numbers"),
    "structure": ("lookback_bars", "event_lookback_bars"),
    "cross": ("enabled", "assets", "corr_hours_micro", "corr_hours_macro", "leadlag_bars"),
    "divergence": ("lookback_bars", "pivot_left", "pivot_right", "max_age_bars", "indicators"),
    "thresholds": ("rsi_overbought", "rsi_oversold", "volume_surge", "near_level_atr"),
    "liquidation_estimates": (
        "enabled", "lookback_bars", "volume_moving_average_period",
        "volume_surge_vs_ma_ratio", "max_clusters_per_side",
        "long_taker_threshold", "short_taker_threshold", "gaussian_sigma",
        "grid_bins", "grid_padding_atr", "leverage_levels", "max_staleness_ms",
    ),
}


def validate_observation_config(cfg: Optional[dict] = None, profile_id: Optional[str] = None) -> dict:
    """校验 observation 配置（缺失/空列表/负值/非法顺序 → ValueError）；返回 cfg。"""
    cfg = cfg if cfg is not None else load_observation_config(profile_id=profile_id)
    if config_schema(cfg) != SCHEMA_VERSION:
        raise ValueError(f"observation schema 必须为 {SCHEMA_VERSION}")
    for sec, keys in _REQUIRED.items():
        blk = cfg.get(sec)
        if not isinstance(blk, dict):
            raise ValueError(f"observation 缺少 section: {sec}")
        for k in keys:
            if k not in blk or blk[k] is None:
                raise ValueError(f"observation.{sec}.{k} 缺失")
    for sec, key in (("trend", "ema_periods"), ("momentum", "rsi_periods")):
        vals = cfg[sec][key]
        if not isinstance(vals, list) or not vals:
            raise ValueError(f"observation.{sec}.{key} 不能为空")
        iv = [int(x) for x in vals]
        if iv != sorted(set(iv)) or any(x <= 1 for x in iv):
            raise ValueError(f"observation.{sec}.{key} 需为 >1 的升序唯一整数: {vals}")
    divs = cfg["divergence"]["indicators"]
    if not isinstance(divs, list) or not divs:
        raise ValueError("observation.divergence.indicators 不能为空")
    for ch_key in ("corr_hours_micro", "corr_hours_macro"):
        ch_vals = cfg["cross"].get(ch_key)
        if not isinstance(ch_vals, list) or not ch_vals or any(float(x) <= 0 for x in ch_vals):
            raise ValueError(f"observation.cross.{ch_key} 必须为正数非空列表")
    if not (0.5 <= float(cfg["volume_profile"]["value_area_ratio"]) <= 0.95):
        raise ValueError("observation.volume_profile.value_area_ratio 应在 0.5..0.95")
    if int(cfg["volume_profile"]["resolution_bins"]) < 20:
        raise ValueError("observation.volume_profile.resolution_bins 过小")
    if float(cfg["levels"]["merge_atr"]) <= 0 or int(cfg["levels"]["max_per_side"]) < 1:
        raise ValueError("observation.levels 参数非法")
    if int(cfg["divergence"]["max_age_bars"]) < 1 or int(cfg["divergence"]["pivot_left"]) < 1:
        raise ValueError("observation.divergence 参数非法")
    if not (0 < float(cfg["thresholds"]["rsi_oversold"]) < float(cfg["thresholds"]["rsi_overbought"]) < 100):
        raise ValueError("observation.thresholds RSI 阈值非法")
    if not cfg["cross"]["assets"] or not isinstance(cfg["cross"]["assets"], list):
        raise ValueError("observation.cross.assets 不能为空")
    if not isinstance(cfg["levels"]["fibonacci"], dict) or not cfg["levels"]["fibonacci"].get("ratios"):
        raise ValueError("observation.levels.fibonacci.ratios 不能为空")
    if not isinstance(cfg["levels"]["round_numbers"], dict):
        raise ValueError("observation.levels.round_numbers 必须是 mapping")
    if not isinstance(cfg["volume"]["sessions"], dict) or not cfg["volume"]["sessions"]:
        raise ValueError("observation.volume.sessions 不能为空")
    # 选择性启发式旋钮校验（算法语义仍由代码保证）
    wts = (cfg["levels"].get("weights") or {})
    if not isinstance(wts, dict) or any(not isinstance(v, (int, float)) or v < 0 for v in wts.values()):
        raise ValueError("observation.levels.weights 必须是数值 mapping（>=0）")
    fc = cfg["levels"].get("fibonacci") or {}
    if str(fc.get("basis", "auto")).lower() not in ("auto", "up", "down"):
        raise ValueError("observation.levels.fibonacci.basis 必须是 auto|up|down")
    tiers = (cfg["levels"].get("round_numbers") or {}).get("tiers")
    if tiers is not None and (not isinstance(tiers, list) or not tiers or any("major" not in t or "minor" not in t for t in tiers)):
        raise ValueError("observation.levels.round_numbers.tiers 非法")
    tb = (cfg.get("volume_profile") or {}).get("touch_bars")
    if tb is not None and (not isinstance(tb, int) or tb <= 0):
        raise ValueError("observation.volume_profile.touch_bars 必须是正整数或 null")
    pth = cfg.get("patterns", {}).get("thresholds") or {}
    if any(not isinstance(v, (int, float)) or v <= 0 for v in pth.values()):
        raise ValueError("observation.patterns.thresholds 必须是正数")
    ch = float(cfg["cross"].get("state_corr_high", 0.7)); cm = float(cfg["cross"].get("state_corr_medium", 0.4))
    if not (0 < cm < ch <= 1):
        raise ValueError("observation.cross.state_corr_medium/high 需满足 0 < medium < high <= 1")
    li = cfg["liquidation_estimates"]
    if not isinstance(li.get("enabled"), bool):
        raise ValueError("observation.liquidation_estimates.enabled 必须是 bool")
    if (int(li["lookback_bars"]) < 2
            or int(li["volume_moving_average_period"]) < 2
            or int(li["lookback_bars"]) < int(li["volume_moving_average_period"])):
        raise ValueError("observation.liquidation_estimates lookback/MA period 非法")
    if (float(li["volume_surge_vs_ma_ratio"]) <= 0
            or int(li["max_clusters_per_side"]) < 1
            or float(li["gaussian_sigma"]) <= 0
            or int(li["grid_bins"]) < 20
            or float(li["grid_padding_atr"]) < 0
            or int(li["max_staleness_ms"]) <= 0):
        raise ValueError("observation.liquidation_estimates 参数非法")
    if not (0 < float(li["short_taker_threshold"]) < float(li["long_taker_threshold"])):
        raise ValueError("observation.liquidation_estimates taker thresholds 非法")
    if (not isinstance(li["leverage_levels"], list) or not li["leverage_levels"]
            or any(float(x) <= 1 for x in li["leverage_levels"])):
        raise ValueError("observation.liquidation_estimates.leverage_levels 必须是 >1 的列表")
    for tfname in ("micro", "macro"):
        if tfname in cfg:
            if not isinstance(cfg[tfname], dict):
                raise ValueError(f"observation.{tfname} 覆盖必须是 mapping")
            resolve_timeframe_config(cfg, tfname)   # 合并校验（覆盖键可部分）
    return cfg
