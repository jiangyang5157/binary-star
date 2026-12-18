#!/usr/bin/env python3
"""Snapshot 生成器（按需；默认不保存图片/不写数据根）。

用法：
  # 从 Step2 Observation 生成文本快照（缺失时内存构建，不落盘）
  python3 scripts/snapshot.py BTC --ts 2026-11-30T14:30:00Z --source observation
  # 从 Step1 raw 生成现有文本全景
  python3 scripts/snapshot.py BTC --ts 2026-11-30T14:30:00Z --source raw
  # 需要图时 runtime 临时渲染 PNG（默认临时目录；可 --out-dir 指定；不落数据根）
  python3 scripts/snapshot.py BTC --ts ... --source observation --png
  # 输出 JSON（供 Step3 runtime / dashboard 集成）
  python3 scripts/snapshot.py BTC --ts ... --json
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
    ap = argparse.ArgumentParser(description="按需生成市场快照（Step2 observation 或 Step1 raw；默认不保存图片）")
    ap.add_argument("symbol", help="如 BTC / BTCUSDT")
    ap.add_argument("--ts", default="now", help="ts（ms / ISO / now）")
    ap.add_argument("--source", choices=["observation", "raw"], default="observation")
    ap.add_argument("--png", action="store_true", help="runtime 临时渲染 PNG（默认临时目录，不落数据根）")
    ap.add_argument("--preset", choices=["structure", "volatility", "levels", "events"], default="structure",
                    help="observation PNG overlay preset（默认 structure；source=raw 时忽略）")
    ap.add_argument("--out-dir", default=None, help="PNG 输出目录（不指定 → 临时目录；用完由调用方清理）")
    ap.add_argument("--json", action="store_true", help="输出 JSON（含文本与 PNG 路径）")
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
    snap = render_snapshot(symbol, ts, cfg, source=args.source, render_png=args.png,
                           out_dir=args.out_dir, write_observation=args.write_observation,
                           preset=args.preset)
    if args.json:
        print(json.dumps(snap, ensure_ascii=False, indent=1))
        return 0 if snap.get("available") else 1
    if not snap.get("available"):
        print(f"snapshot unavailable: {snap.get('notes')}")
        return 1
    print(f"# snapshot {snap['symbol']} ts={ts} source={snap['source']} preset={snap.get('preset')} "
          f"obs_key={snap.get('observation_key')} built={snap.get('observation_built')}")
    if snap.get("observation_text"):
        print(snap["observation_text"])
    else:
        print("## macro\n" + snap["macro_text"] + "\n## micro\n" + snap["micro_text"])
    if snap.get("png_dir"):
        print(f"\n# PNG (ephemeral={snap['ephemeral']}): {snap['png']} dir={snap['png_dir']}")
    for n in snap.get("notes") or []:
        print(f"# note: {n}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
