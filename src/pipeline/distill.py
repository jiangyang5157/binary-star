"""Step 2 — 通用数据蒸馏 / 特征工程（策略无关）。

把 M1 的 `RawMarketData` 蒸馏成一份 `FeaturePack`：结构（VP/POC/VAH/VAL/HVN/LVN）、
常用指标（EMA/RSI/KDJ/ATR/BB/KC/trend）、量能与资金流（CVD/vol participation）、
以及 12 个 regime 布尔值。VP 复用 `src/analyzer/volume_profile.py`。
"""
from __future__ import annotations

import argparse
import json
import os
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd
import yaml

from src.analyzer.volume_profile import VolumeProfileAnalyzer, VolumeProfileConfig
from src.pipeline import indicators as ind
from src.pipeline.data import (
    RawMarketData,
    Candle,
    load_raw,
    load_system_config,
)
from src.utils.path_utils import resolve_project_root
from src.utils.symbol_utils import resolve_symbol


@dataclass
class FeaturePack:
    """Step 2 输出：一个 symbol 的完整蒸馏特征包。"""

    symbol: str
    distilled_at: str
    macro: Dict[str, Any]
    micro: Dict[str, Any]
    regime: Dict[str, bool]
    derived: Dict[str, Any] = field(default_factory=dict)


def load_distill_config(path: str = "config/distill.yaml") -> dict:
    root = resolve_project_root()
    with open(os.path.join(root, path), encoding="utf-8") as f:
        cfg = yaml.safe_load(f) or {}
    if "indicators" not in cfg or "regime" not in cfg:
        raise ValueError("distill.yaml 缺少 indicators / regime 段")
    return cfg


def _candles_to_df(candles: List[Candle]) -> pd.DataFrame:
    if not candles:
        return pd.DataFrame()
    return pd.DataFrame([vars(c) for c in candles])


def _last(series: Optional[pd.Series]) -> Optional[float]:
    if series is None or len(series) == 0:
        return None
    value = float(series.iloc[-1])
    return None if pd.isna(value) else value


def _get(obj: Any, key: str) -> Any:
    if obj is None:
        return None
    if isinstance(obj, dict):
        return obj.get(key)
    return getattr(obj, key, None)


def _timeframe_features(candles: List[Candle], ind_cfg: dict,
                        vp_cfg: VolumeProfileConfig) -> Dict[str, Any]:
    analyzer = VolumeProfileAnalyzer(config=vp_cfg)
    df = analyzer.process_klines(candles)
    if df.empty:
        return {"empty": True}

    atr_last = _last(df["atr"]) or 0.0
    profile = analyzer.calculate_profile(df)
    nodes = analyzer.find_significant_nodes(profile, atr=atr_last) if atr_last > 0 else {"hvn": [], "lvn": []}

    emas = {str(p): _last(ind.ema(df["close"], p)) for p in ind_cfg["ema_periods"]}
    kdj_cfg = ind_cfg["kdj"]
    k, d, j = ind.kdj(df["high"], df["low"], df["close"],
                      period=kdj_cfg["period"], k_smooth=kdj_cfg["k_smooth"], d_smooth=kdj_cfg["d_smooth"])
    bb_u, bb_m, bb_l, bb_w = ind.bollinger(df["close"], ind_cfg["bollinger"]["period"], ind_cfg["bollinger"]["std_dev"])
    kc_u, kc_m, kc_l, kc_w = ind.keltner(df["high"], df["low"], df["close"],
                                         ind_cfg["keltner"]["period"], ind_cfg["keltner"]["multiplier"])
    trend = _last(ind.efficiency_ratio(df["close"], ind_cfg["trend_lookback"]))
    vol_ma = df["volume"].rolling(ind_cfg["volume_ma_period"]).mean()
    vol_part = _last(df["volume"] / vol_ma) if _last(vol_ma) else None
    cvd = _last(ind.cvd_intensity_ratio(
        df["quote_volume"].fillna(0), df["taker_buy_quote"].fillna(0), ind_cfg["cvd_window"]))

    atr_base = _last(df["atr"].rolling(ind_cfg["volatility_baseline_window"]).mean())
    vol_exp = (atr_last / atr_base) if atr_base and atr_base > 0 else None
    bb_w_last = _last(bb_w)
    kc_w_last = _last(kc_w)
    squeeze = (bb_w_last / kc_w_last) if (bb_w_last is not None and kc_w_last) else None

    return {
        "empty": False,
        "last": {
            "close": _last(df["close"]),
            "open_time": int(df.index[-1].timestamp() * 1000),
            "volume": _last(df["volume"]),
        },
        "indicators": {
            "ema": emas,
            "rsi": _last(ind.rsi(df["close"], ind_cfg["rsi_period"])),
            "kdj": {"k": _last(k), "d": _last(d), "j": _last(j)},
            "atr": atr_last,
            "bb": {"upper": _last(bb_u), "mid": _last(bb_m), "lower": _last(bb_l), "width": bb_w_last},
            "kc": {"upper": _last(kc_u), "mid": _last(kc_m), "lower": _last(kc_l), "width": kc_w_last},
            "trend_intensity": trend,
            "volume_participation_ratio": vol_part,
            "cvd_intensity_ratio": cvd,
            "volatility_expansion_index": vol_exp,
            "squeeze_factor": squeeze,
        },
        "structure": {
            "poc": profile.get("poc"),
            "vah": profile.get("vah"),
            "val": profile.get("val"),
            "hvn": nodes.get("hvn", []),
            "lvn": nodes.get("lvn", []),
        },
    }


def _digest_derived(raw: RawMarketData) -> Dict[str, Any]:
    """衍生数据摘要（只留标量，JSON 安全；兼容 dataclass 与落盘 dict）。"""
    def last_value(lst: List[Any], key: str) -> Any:
        return _get(lst[-1], key) if lst else None

    oi, ls, fr, liq = raw.open_interest, raw.long_short_ratio, raw.funding_rate, raw.liquidations
    oi_delta = None
    if len(oi) >= 2:
        prev, cur = _get(oi[-2], "open_interest"), _get(oi[-1], "open_interest")
        if prev and cur and prev > 0:
            oi_delta = (cur - prev) / prev * 100

    return {
        "open_interest": {"count": len(oi), "last": last_value(oi, "open_interest"), "delta_pct": oi_delta},
        "long_short_ratio": {"count": len(ls), "last": last_value(ls, "long_short_ratio")},
        "funding_rate": {"count": len(fr), "last": last_value(fr, "funding_rate")},
        "liquidations": {"count": len(liq)},
    }


def regime_booleans(macro: Dict[str, Any], micro: Dict[str, Any],
                    derived: Dict[str, Any], th: dict) -> Dict[str, bool]:
    """12 个 regime 布尔值（对齐旧 compute_shared_regime_states 的公式）。"""
    mi = macro.get("indicators", {})
    mii = micro.get("indicators", {})
    vol_exp = mi.get("volatility_expansion_index")
    squeeze = mi.get("squeeze_factor")
    trend = mi.get("trend_intensity") or 0.0
    vol_part = mi.get("volume_participation_ratio")
    cvd = mii.get("cvd_intensity_ratio") or 0.0

    ls = (derived.get("long_short_ratio") or {}).get("last")
    oi_delta = (derived.get("open_interest") or {}).get("delta_pct")

    return {
        "IS_EXPANDING": vol_exp is not None and vol_exp > th["volatility_baseline_ratio"],
        "IS_CHAOS": vol_exp is not None and vol_exp > th["volatility_extreme_ratio"],
        "IS_TREND": abs(trend) >= th["trend_intensity_threshold"],
        "IS_TREND_STRONG": abs(trend) > th["trend_intensity_strong"],
        "IS_SQUEEZING": squeeze is not None and squeeze < th["squeeze_threshold"],
        "HAS_VOLUME_SURGE": vol_part is not None and vol_part > th["min_volume_participation_ratio"],
        "HAS_CVD_MOMENTUM": abs(cvd) > th["cvd_intensity_threshold"],
        "HAS_BULL_FLOW": cvd > th["cvd_intensity_threshold"],
        "HAS_BEAR_FLOW": cvd < -th["cvd_intensity_threshold"],
        "HAS_RETAIL_LONG_IMBALANCE": ls is not None and ls > th["long_short_imbalance_ratio"],
        "HAS_RETAIL_SHORT_IMBALANCE": ls is not None and ls < th["short_heavy_imbalance_ratio"],
        "HAS_ABSORPTION_RISK": oi_delta is not None and oi_delta < 0 and abs(cvd) > th["cvd_intensity_extreme"],
    }


def distill(raw: RawMarketData, distill_cfg: Optional[dict] = None) -> FeaturePack:
    distill_cfg = distill_cfg or load_distill_config()
    s_cfg = distill_cfg["structure"]
    vp_cfg = VolumeProfileConfig(
        value_area_ratio=s_cfg["value_area_ratio"],
        atr_period=s_cfg["atr_period"],
        max_volume_node_count=s_cfg["max_volume_node_count"],
        high_volume_node_detection_threshold=s_cfg["high_volume_node_detection_threshold"],
        low_volume_node_detection_threshold=s_cfg["low_volume_node_detection_threshold"],
        min_node_gap_atr=s_cfg["min_node_gap_atr"],
        resolution_bins=s_cfg["resolution_bins"],
    )
    ind_cfg = distill_cfg["indicators"]
    macro = _timeframe_features(raw.macro, ind_cfg, vp_cfg)
    micro = _timeframe_features(raw.micro, ind_cfg, vp_cfg)
    derived = _digest_derived(raw)
    regime = {} if macro.get("empty") or micro.get("empty") else regime_booleans(
        macro, micro, derived, distill_cfg["regime"])
    return FeaturePack(
        symbol=raw.symbol,
        distilled_at=datetime.now(timezone.utc).isoformat(),
        macro=macro,
        micro=micro,
        regime=regime,
        derived=derived,
    )


def persist(pack: FeaturePack, cfg: dict) -> Path:
    root = resolve_project_root()
    base = Path(root) / cfg["data"]["root"] / pack.symbol / "cache" / "distill"
    base.mkdir(parents=True, exist_ok=True)
    (base / "features.json").write_text(
        json.dumps(asdict(pack), indent=2, default=str), encoding="utf-8")
    return base


def main(argv: Optional[List[str]] = None) -> None:
    parser = argparse.ArgumentParser(description="Step 2: 蒸馏特征")
    parser.add_argument("symbol", help="如 XAUT 或 BTC")
    parser.add_argument("--system-config", default="config/system.yaml")
    parser.add_argument("--distill-config", default="config/distill.yaml")
    args = parser.parse_args(argv)

    sys_cfg = load_system_config(args.system_config)
    raw = load_raw(resolve_symbol(args.symbol), sys_cfg)
    if not raw.macro and not raw.micro:
        raise SystemExit(f"没有找到 {raw.symbol} 的原始数据，请先跑 Step 1（src/pipeline/data.py）")
    pack = distill(raw, load_distill_config(args.distill_config))
    base = persist(pack, sys_cfg)
    active = [k for k, v in pack.regime.items() if v]
    print(f"✅ {pack.symbol}: regime={active} → {base}")


if __name__ == "__main__":
    main()
