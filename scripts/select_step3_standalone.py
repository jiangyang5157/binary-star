#!/usr/bin/env python3
"""Step3 standalone 评测：预注册 120 个 ts（BTC 60 + XAUT 60；6 个时间层 × 每 symbol 10）。

- 只看 Step2 observation（合法 ts）；不看 read 结果、不看 Step4 候选。
- 时间分层：在 eligible ts 的全局范围（max_ts - 8h 以前，保证 8 macro bars 未来数据）等分 6 段；
  each (symbol, segment) 用固定 seed 随机取 10 个 ts。样本 list 写盘后固定。
- 输出 JSON：selection；随后只对这些 ts 调 Step3 read（v1.1 契约不变）。
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path
from typing import Dict, List

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.pipeline.data import load_system_config  # noqa: E402
from src.store import artifacts  # noqa: E402

SEED = 20261219
N_PER_SYMBOL = 60
SEGMENTS = 6
PER_SEG = 10


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="预注册 Step3 standalone 120 ts")
    ap.add_argument("--symbols", default="BTCUSDT,XAUTUSDT")
    ap.add_argument("--out", required=True)
    ap.add_argument("--seed", type=int, default=SEED)
    args = ap.parse_args(argv)
    cfg = load_system_config()
    symbols = [s.strip().upper() for s in args.symbols.split(",") if s.strip()]
    obs_by_sym: Dict[str, List[int]] = {}
    max_ts = 0
    for sym in symbols:
        recs = artifacts.list_artifacts("observation", sym, cfg)
        tss = sorted({int(r["ts"]) for r in recs})
        obs_by_sym[sym] = tss
        if tss:
            max_ts = max(max_ts, tss[-1])
    if not max_ts:
        raise SystemExit("no observations; run Step2 first")
    # 保证至少 8 个 macro bars（8h）未来数据；micro 8 bars=2h，macro更严
    eligible_cutoff = max_ts - 8 * 3600_000
    all_elig = [t for sym in symbols for t in obs_by_sym[sym] if t <= eligible_cutoff]
    lo, hi = min(all_elig), max(all_elig)
    span = hi - lo + 1
    seg_bounds = [(lo + span * i // SEGMENTS, lo + span * (i + 1) // SEGMENTS) for i in range(SEGMENTS)]
    rng = random.Random(int(args.seed))
    selected: List[dict] = []
    for sym in symbols:
        tss = [t for t in obs_by_sym[sym] if t <= eligible_cutoff]
        for si, (a, b) in enumerate(seg_bounds):
            pool = [t for t in tss if a <= t < b]
            k = min(PER_SEG, len(pool))
            picks = sorted(rng.sample(pool, k)) if k else []
            for t in picks:
                selected.append({"symbol": sym, "ts": int(t), "segment": si,
                                 "segment_start": int(a), "segment_end": int(b),
                                 "selection": "pre-registered random time-stratified"})
    out = {"seed": int(args.seed), "n_per_symbol_planned": N_PER_SYMBOL, "segments": SEGMENTS,
           "per_segment_per_symbol": PER_SEG, "eligible_cutoff_ts": int(eligible_cutoff),
           "eligible_range": [int(lo), int(hi)], "all_selected": selected,
           "counts": {sym: sum(1 for x in selected if x["symbol"] == sym) for sym in symbols}}
    Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("written", args.out, "counts", out["counts"], "eligible_cutoff", eligible_cutoff)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
