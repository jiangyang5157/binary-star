#!/usr/bin/env python3
"""按预注册 selection 生成 Step3 v1.1 reads（LLM；可 resume：已有 read 直接复用，不重调）。"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import List

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv  # noqa: E402

from src.pipeline.data import load_system_config  # noqa: E402
from src.stages import observation_read as or_stage  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Step3 standalone: generate pre-registered reads")
    ap.add_argument("--selection", default="docs/notes/step3-standalone-selection.json")
    ap.add_argument("--out", default="docs/notes/step3-standalone-read-run.json")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--symbols", default="")
    ap.add_argument("--data-root", default=None)
    args = ap.parse_args(argv)
    if args.data_root:
        import os; os.environ["DATA_ROOT"] = args.data_root
    load_dotenv(".env")
    cfg = load_system_config()
    sel = json.loads(Path(args.selection).read_text(encoding="utf-8"))["all_selected"]
    if args.symbols:
        keep = {s.strip().upper() for s in args.symbols.split(",")}
        sel = [x for x in sel if x["symbol"] in keep]
    if args.limit:
        sel = sel[:args.limit]
    started = time.time()
    rows: List[dict] = []; failures: List[dict] = []; reused = 0
    for i, x in enumerate(sel, 1):
        sym = x["symbol"]; ts = int(x["ts"]); seg = x.get("segment")
        t0 = time.time()
        try:
            existing = or_stage.existing_observation_read(sym, ts, cfg)
            if existing is not None:
                rec = existing; reused += 1
            else:
                rec = or_stage.build_observation_read(sym, ts, cfg, write=True)
            llm = rec.get("llm") or {}; rd = rec.get("read") or {}
            row = {"symbol": sym, "ts": ts, "segment": seg, "key": rec.get("key"),
                   "attempts": llm.get("attempts"), "usage_total": llm.get("usage_total") or llm.get("usage"),
                   "elapsed_ms": llm.get("elapsed_ms"), "reused": existing is not None,
                   "bias": rd.get("bias"), "horizon": rd.get("horizon"), "confidence": rd.get("confidence"),
                   "alignment": rd.get("timeframe_alignment"), "attempt_errors": llm.get("attempt_errors")}
            rows.append(row)
            print(f"[{i}/{len(sel)}] OK {sym} ts={ts} key={row['key']} attempts={row['attempts']} "
                  f"tokens={(row['usage_total'] or {}).get('total')} bias={row['bias']} {row['horizon']} "
                  f"conf={row['confidence']} align={row['alignment']} reused={row['reused']} ({time.time()-t0:.1f}s)", flush=True)
        except Exception as e:  # noqa: BLE001
            failures.append({"symbol": sym, "ts": ts, "segment": seg, "error": f"{type(e).__name__}: {str(e)[:500]}",
                             "elapsed_s": round(time.time()-t0, 1)})
            print(f"[{i}/{len(sel)}] FAIL {sym} ts={ts} {type(e).__name__}: {str(e)[:240]} ({time.time()-t0:.1f}s)", flush=True)
        # incremental save
        Path(args.out).write_text(json.dumps({"selection": str(args.selection), "planned": len(sel), "completed": len(rows),
                                              "reused": reused, "failures": failures, "rows": rows,
                                              "elapsed_s": round(time.time()-started, 1)}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"DONE planned={len(sel)} completed={len(rows)} reused={reused} failures={len(failures)} elapsed_s={time.time()-started:.1f}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
