#!/usr/bin/env python3
"""Step3 standalone semantic audit helper（0 LLM；只读已有 read + observation）。

- 生成：全部 read 的摘要/关键位/证据清单 + 自动数值可追溯性 flags（仅提示，不是判决）。
- 供人工抽查：每 (symbol, time segment) 固定取 2 条（共 24 条）打印完整 read 文本。
- 自动检查：evidence 路径/key_levels 已在 grounding；这里额外提取 summary 中数字，
  若在 Observation 数值（四舍五入/±2%）或 key_levels/evidence 数值中找不到 → 标记 unmatched_number。
- 不调用 LLM；不做“语义正确”自动结论。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.pipeline.data import load_system_config  # noqa: E402
from src.store import artifacts  # noqa: E402

NUM_RE = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)(%?)")


def _nums(obj: Any, out: List[float]) -> None:
    if isinstance(obj, bool):
        return
    if isinstance(obj, (int, float)):
        out.append(float(obj))
    elif isinstance(obj, dict):
        for v in obj.values(): _nums(v, out)
    elif isinstance(obj, list):
        for v in obj: _nums(v, out)
    elif isinstance(obj, str):
        for m in NUM_RE.finditer(obj):
            try: out.append(float(m.group(1)))
            except Exception: pass


def _match(x: float, pool: List[float]) -> bool:
    for y in pool:
        if abs(x - y) <= max(1e-6, abs(y) * 0.02):
            return True
    return False


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Step3 standalone semantic audit helper")
    ap.add_argument("--root", default=None)
    ap.add_argument("--symbols", default="BTCUSDT,XAUTUSDT")
    ap.add_argument("--out", default="docs/notes/step3-standalone-semantic-audit.md")
    ap.add_argument("--selection", default=None, help="selection JSON（用于 24 条人工抽查分层）")
    args = ap.parse_args(argv)
    import os
    if args.root: os.environ["DATA_ROOT"] = str(Path(args.root).resolve())
    cfg = load_system_config()
    symbols = [s.strip().upper() for s in args.symbols.split(",") if s.strip()]
    reads: List[dict] = []
    for sym in symbols:
        for r in artifacts.list_artifacts("observation_read", sym, cfg):
            reads.append(r)
    reads.sort(key=lambda r: (int(r["ts"]), str(r.get("symbol"))))
    all_rows = []
    unmatched = Counter(); flagged = []
    for r in reads:
        sym = str(r.get("symbol")); ts = int(r["ts"]); rd = r.get("read") or {}
        obs = artifacts.load_artifact("observation", sym, ts, str(r.get("observation_key") or ""), cfg) or {}
        pool: List[float] = []; _nums(obs, pool); _nums(rd.get("key_levels") or [], pool)
        text = " ".join([str(rd.get("summary") or ""), str(rd.get("scenario") or "")])
        toks = []
        for m in NUM_RE.finditer(text):
            raw = m.group(1); pct = m.group(2) == "%"
            # skip small structural integers / common horizons (1-4, 8, etc.) unless % ; keep >=10 or decimals / percentages
            try: val = float(raw)
            except Exception: continue
            if "%" not in m.group(0) and val < 10 and "." not in raw:
                continue
            toks.append((raw + m.group(2), pct, val))
        unmatched_here = []
        for raw, pct, val in toks:
            if not _match(val, pool):
                unmatched_here.append(raw); unmatched[raw] += 1
        all_rows.append({"sym": sym, "ts": ts, "bias": rd.get("bias"), "horizon": rd.get("horizon"),
                         "conf": rd.get("confidence"), "align": rd.get("timeframe_alignment"),
                         "summary": str(rd.get("summary") or ""), "unmatched": unmatched_here,
                         "scenario": str(rd.get("scenario") or ""), "key_levels": rd.get("key_levels") or [],
                         "risks": rd.get("risks") or [], "caveats": rd.get("caveats") or []})
        if unmatched_here: flagged.append((sym, ts, unmatched_here))
    # selection for manual audit: 2 per (symbol, segment)
    sel = json.loads(Path(args.selection).read_text(encoding="utf-8")) if args.selection and Path(args.selection).is_file() else None
    aud: List[dict] = []
    if sel:
        by = {(x["symbol"], int(x["ts"])): x for x in sel.get("all_selected", [])}
        cells: Dict[tuple, List[dict]] = {}
        for row in all_rows:
            key = (row["sym"], (by.get((row["sym"], row["ts"])) or {}).get("segment"))
            cells.setdefault(key, []).append(row)
        for key in sorted(cells, key=lambda k: (str(k[0]), int(k[1]) if k[1] is not None else -1)):
            # fixed take 2 per cell (by time order)
            aud += sorted(cells[key], key=lambda x: x["ts"])[:2]
    L = ["# Step3 standalone semantic audit helper（自动提示 + 人工抽查；0 LLM）", "",
         f"> reads={len(reads)}；自动数值 flag：{len(flagged)} 条有 unmatched_number（**只是提示，不是错误判决**：百分比/时间表述/别名可能匹配不到）。", "",
         "## 自动数值可追溯性（仅提示）", ""]
    if flagged:
        for sym, ts, us in flagged[:40]:
            L.append(f"- {sym} ts={ts}: {us}")
        if len(flagged) > 40: L.append(f"- ... 其余 {len(flagged)-40} 条见 JSON")
    else:
        L.append("- 无 unmatched 数字（按本脚本粗匹配口径）")
    L += ["", "## 全部 reads 速览（summary 摘要；人工核对用）", "", "| symbol | ts | bias | horizon | conf | align | summary | unmatched |", "|---|---|---|---|---:|---|---|---|"]
    for row in all_rows:
        s = row["summary"].replace("|", "/").replace("\n", " ")[:220]
        L.append(f"| {row['sym']} | {row['ts']} | {row['bias']} | {row['horizon']} | {row['conf']} | {row['align']} | {s} | {', '.join(row['unmatched']) or '—'} |")
    L += ["", "## 人工抽查样本（24；每 symbol×segment 2 条）", ""]
    for row in aud:
        L += [f"### {row['sym']} ts={row['ts']} | {row['bias']} / {row['horizon']} / conf={row['conf']} / {row['align']}", "",
              f"- scenario: {row['scenario']}", f"- summary: {row['summary']}", "",
              "- key_levels: " + "; ".join(f"{k.get('label')}={k.get('price')}({k.get('role')}; {k.get('source')})" for k in row["key_levels"]),
              f"- risks: {row['risks']}", f"- caveats: {row['caveats']}", f"- unmatched numbers: {row['unmatched'] or '—'}", ""]
    md = "\n".join(L) + "\n"
    Path(args.out).write_text(md, encoding="utf-8")
    print(f"wrote {args.out}; reads={len(reads)} flagged={len(flagged)} audit_rows={len(aud)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
