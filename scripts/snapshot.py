#!/usr/bin/env python3
"""Snapshot 生成器（Observation → 按需 overlay PNG；默认不落盘图片/不写数据根；无文本 digest）。

用法：
  # 输出 metadata JSON（不落盘；observation 缺失时内存构建）
  python3 scripts/snapshot.py BTC --ts 1796052600000
  # runtime 临时渲染两周期 PNG（默认临时目录；可 --out-dir 指定；不落数据根）
  python3 scripts/snapshot.py BTC --ts 1796052600000 --png --preset structure
  python3 scripts/snapshot.py BTC --ts 1796052600000 --png --preset volatility --out-dir /tmp/snap-demo
"""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.pipeline.data import load_system_config  # noqa: E402
from src.pipeline.snapshot import render_snapshot  # noqa: E402
from src.stages import common  # noqa: E402
from src.utils.env_switch import add_switch_args, apply_switch_args  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="按需生成 Observation snapshot（JSON metadata + 可选 overlay PNG；默认不保存图片）")
    ap.add_argument("symbol", help="如 BTC / BTCUSDT")
    ap.add_argument("--ts", default="now", help="ts（ms / ISO / now）")
    ap.add_argument("--png", action="store_true", help="runtime 临时渲染 overlay PNG（默认临时目录，不落数据根）")
    ap.add_argument("--preset", choices=["structure", "volatility", "levels", "events"], default="structure",
                    help="overlay preset（默认 structure；仅 --png 时生效）")
    ap.add_argument("--out-dir", default=None, help="PNG 输出目录（不指定 → 临时目录；用完由调用方清理）")
    ap.add_argument("--write-observation", action="store_true", help="observation 缺失时落盘 artifact（默认只在内存构建）")
    add_switch_args(ap)
    args = ap.parse_args(argv)
    try:
        apply_switch_args(args)
    except Exception as e:  # noqa: BLE001
        ap.error(f"timeframe/data-root 无效: {e}")
    cfg = load_system_config()
    symbol = common.resolve(args.symbol, cfg)
    ts = common.parse_ts(args.ts, cfg)
    snap = render_snapshot(symbol, ts, cfg, render_png=args.png, out_dir=args.out_dir,
                           write_observation=args.write_observation, preset=args.preset)
    print(json.dumps(snap, ensure_ascii=False, indent=1))
    return 0 if snap.get("available") else 1


if __name__ == "__main__":
    raise SystemExit(main())
