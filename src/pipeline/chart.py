"""Step 2.5 — 快照渲染（市场信息的可视化，策略无关）。

从 M1 的 K 线 + Step 2 蒸馏出的 VP 结构，用现有高价值绘图引擎
(`ChartGenerator` + `VisualContextSummarizer` + `visual_config.yaml`) 生成：
- 每个周期一张 PNG（K 线 + VP + 清算热力图）；
- 每个周期一份文本快照（给 LLM 的文本输入）。
"""
from __future__ import annotations

import argparse
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml

from src.analyzer.chart_generator import ChartGenerator
from src.analyzer.visual_context_summarizer import VisualContextSummarizer
from src.analyzer.volume_profile import VolumeProfileAnalyzer, VolumeProfileConfig
from src.pipeline.data import RawMarketData, load_raw, load_system_config
from src.pipeline.distill import load_distill_config
from src.pipeline.models import SnapshotBundle, TimeframeSnapshot
from src.utils.path_utils import resolve_project_root
from src.utils.symbol_utils import resolve_symbol


def load_visual_config(path: str = "config/visual_config.yaml") -> dict:
    root = resolve_project_root()
    with open(os.path.join(root, path), encoding="utf-8") as f:
        cfg = yaml.safe_load(f) or {}
    if "chart" not in cfg or "volume_profile" not in cfg:
        raise ValueError("visual_config.yaml 缺少 chart / volume_profile 段")
    return cfg


def build_chart_generator(output_dir: str, vis: dict) -> ChartGenerator:
    """用 visual_config.yaml 直接构造绘图引擎（不依赖旧的 MarketObserverConfig）。"""
    chart = vis["chart"]
    layout = vis.get("chart_layout", {})
    vp = vis["volume_profile"]
    trend = vis.get("chart_trendline", {})
    liq = vis.get("liquidation_heatmap", {})
    return ChartGenerator(
        output_dir=output_dir,
        up_color=chart["up_color"],
        down_color=chart["down_color"],
        bg_color=chart["bg_color"],
        poc_color=chart["poc_color"],
        vah_val_color=chart["vah_val_color"],
        current_price_color=chart["current_price_color"],
        volume_profile_width_ratio=vp["width_ratio"],
        render_dpi=chart["render_dpi"],
        volume_profile_smoothing_sigma=vp["smoothing_sigma"],
        volume_profile_color=vp["color"],
        volume_profile_alpha=vp["alpha"],
        chart_main_panel_weight=layout.get("main_panel_weight", 4),
        chart_volume_panel_weight=layout.get("volume_panel_weight", 1),
        liquidation_cluster_atr_multiplier=liq.get("liq_radar_atr_multiplier", 0.5),
        liq_max_alpha=liq.get("liq_max_alpha", 0.3),
        liq_min_alpha=liq.get("liq_min_alpha", 0.1),
        liq_legacy_alpha_factor=liq.get("liq_legacy_alpha_factor", 5.0),
        liq_legacy_min_alpha=liq.get("liq_legacy_min_alpha", 0.1),
        liq_legacy_max_alpha=liq.get("liq_legacy_max_alpha", 0.5),
        chart_trendline_peak_count=trend.get("peak_count", 7),
        chart_trendline_window=trend.get("window", 14),
    )


def _build_vp_analyzer(distill_cfg: dict) -> VolumeProfileAnalyzer:
    s = distill_cfg["structure"]
    return VolumeProfileAnalyzer(config=VolumeProfileConfig(
        value_area_ratio=s["value_area_ratio"],
        atr_period=s["atr_period"],
        max_volume_node_count=s["max_volume_node_count"],
        high_volume_node_detection_threshold=s["high_volume_node_detection_threshold"],
        low_volume_node_detection_threshold=s["low_volume_node_detection_threshold"],
        min_node_gap_atr=s["min_node_gap_atr"],
        resolution_bins=s["resolution_bins"],
    ))


def _anchors(profile: dict, nodes: dict, current_price: float, limit: int):
    """结构锚点（HVN/LVN）按价格分到现价上下两侧。"""
    all_nodes = (
        [{**n, "type": "HVN"} for n in nodes.get("hvn", [])]
        + [{**n, "type": "LVN"} for n in nodes.get("lvn", [])]
    )
    above = sorted([n for n in all_nodes if n["price"] > current_price], key=lambda x: x["price"])[:limit]
    below = sorted([n for n in all_nodes if n["price"] < current_price], key=lambda x: x["price"], reverse=True)[:limit]
    return above, below


def _timeframe_snapshot(candles, symbol: str, interval: str,
                        analyzer: VolumeProfileAnalyzer, chart_gen: ChartGenerator,
                        summarizer: VisualContextSummarizer,
                        liquidations: List[Any],
                        timestamp_override: Optional[str] = None) -> TimeframeSnapshot:
    df = analyzer.process_klines(candles)
    if df.empty:
        return TimeframeSnapshot(interval, None, "")

    atr = float(df["atr"].iloc[-1]) if "atr" in df.columns else 0.0
    profile = analyzer.calculate_profile(df)
    nodes = analyzer.find_significant_nodes(profile, atr=atr) if atr > 0 else {"hvn": [], "lvn": []}
    current_price = float(df["close"].iloc[-1])
    above, below = _anchors(profile, nodes, current_price, limit=5)
    timestamp = timestamp_override or str(df.index[-1])

    profile_rich = {
        **profile,
        "anchors_above": above,
        "anchors_below": below,
        "timestamp": timestamp,
    }
    png_path = chart_gen.generate_chart(
        symbol, df, profile_rich, liquidations, interval, atr=atr)
    text = summarizer.generate(
        symbol, df, profile_rich, liquidations, interval, atr=atr)
    return TimeframeSnapshot(interval, png_path, text)


def render_snapshots(symbol: str, raw: RawMarketData, sys_cfg: dict,
                     distill_cfg: dict, vis_cfg: Optional[dict] = None,
                     run_id: Optional[str] = None) -> SnapshotBundle:
    vis_cfg = vis_cfg or load_visual_config()
    base = Path(resolve_project_root()) / sys_cfg["data"]["root"] / raw.symbol
    output_dir = str(base / "runs" / run_id / "snapshots") if run_id else str(base / "snapshots")
    chart_gen = build_chart_generator(output_dir, vis_cfg)
    summarizer = VisualContextSummarizer()
    vp_analyzer = _build_vp_analyzer(distill_cfg)

    tf = sys_cfg["data"]["timeframes"]
    timestamp_override = None
    if run_id:
        from datetime import datetime as _dt
        timestamp_override = _dt.strptime(run_id, "%Y%m%d_%H%M%S").strftime("%Y-%m-%d %H:%M:%S")
    macro = _timeframe_snapshot(
        raw.macro, raw.symbol, tf["macro"]["interval"], vp_analyzer, chart_gen, summarizer,
        raw.liquidations, timestamp_override)
    micro = _timeframe_snapshot(
        raw.micro, raw.symbol, tf["micro"]["interval"], vp_analyzer, chart_gen, summarizer,
        raw.liquidations, timestamp_override)
    return SnapshotBundle(
        symbol=raw.symbol,
        generated_at=datetime.now(timezone.utc).isoformat(),
        macro=macro,
        micro=micro,
    )


def render_text_snapshots(symbol: str, raw: RawMarketData, sys_cfg: dict,
                          distill_cfg: dict) -> SnapshotBundle:
    """只生成文本快照（不渲染 PNG），供回测/LLM 对比等不需要图的场景。"""
    vp_analyzer = _build_vp_analyzer(distill_cfg)
    summarizer = VisualContextSummarizer()
    tf = sys_cfg["data"]["timeframes"]

    def _one(candles, interval: str) -> TimeframeSnapshot:
        df = vp_analyzer.process_klines(candles)
        if df.empty:
            return TimeframeSnapshot(interval, None, "")
        atr = float(df["atr"].iloc[-1]) if "atr" in df.columns else 0.0
        profile = vp_analyzer.calculate_profile(df)
        nodes = vp_analyzer.find_significant_nodes(profile, atr=atr) if atr > 0 else {"hvn": [], "lvn": []}
        current_price = float(df["close"].iloc[-1])
        above, below = _anchors(profile, nodes, current_price, limit=5)
        rich = {**profile, "anchors_above": above, "anchors_below": below,
                "timestamp": str(df.index[-1])}
        text = summarizer.generate(symbol, df, rich, [], interval, atr=atr)
        return TimeframeSnapshot(interval, None, text)

    return SnapshotBundle(
        symbol=raw.symbol,
        generated_at=datetime.now(timezone.utc).isoformat(),
        macro=_one(raw.macro, tf["macro"]["interval"]),
        micro=_one(raw.micro, tf["micro"]["interval"]),
    )


def main(argv: Optional[List[str]] = None) -> None:
    parser = argparse.ArgumentParser(description="Step 2.5: 生成快照（图 + 文本）")
    parser.add_argument("symbol", help="如 XAUT 或 BTC")
    parser.add_argument("--system-config", default="config/system.yaml")
    parser.add_argument("--distill-config", default="config/distill.yaml")
    args = parser.parse_args(argv)

    sys_cfg = load_system_config(args.system_config)
    raw = load_raw(resolve_symbol(args.symbol), sys_cfg)
    if not raw.macro and not raw.micro:
        raise SystemExit(f"没有找到 {raw.symbol} 的原始数据，请先跑 Step 1")
    bundle = render_snapshots(raw.symbol, raw, sys_cfg, load_distill_config(args.distill_config))
    for tf in (bundle.macro, bundle.micro):
        print(f"✅ {tf.interval}: {tf.png_path}")


if __name__ == "__main__":
    main()
