#!/usr/bin/env python3
"""Step4 research data audit（0 LLM）：新根 observation 覆盖/字段可用性/regime 分布/quality/用于新策略的字段。"""
from __future__ import annotations

import argparse
import datetime
import glob
import json
import os
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.pipeline.data import load_system_config  # noqa: E402
from src.store.paths import data_root_for  # noqa: E402

SPLIT_TS = 1792108800000


def _get(o: Any, path: str):
    x = o
    for k in path.split("."):
        if isinstance(x, dict):
            x = x.get(k)
        elif isinstance(x, list):
            try: x = x[int(k)]
            except Exception: return None
        else:
            return None
        if x is None: return None
    return x


FIELDS = [
    "timeframes.micro.price.close", "timeframes.micro.volatility.atr.value",
    "timeframes.micro.trend.alignment", "timeframes.micro.trend.adx.value",
    "timeframes.micro.trend.ema.8.value", "timeframes.micro.trend.ema.21.value",
    "timeframes.micro.trend.ema.55.value", "timeframes.micro.trend.ema.200.value",
    "timeframes.micro.trend.crosses.8x21.state", "timeframes.micro.trend.crosses.21x55.state",
    "timeframes.micro.trend.crosses.55x200.state",
    "timeframes.micro.volatility.bollinger.bandwidth_percentile",
    "timeframes.micro.volatility.squeeze.state", "timeframes.micro.volatility.state",
    "timeframes.micro.volatility.donchian.broke_upper", "timeframes.micro.volatility.donchian.broke_lower",
    "timeframes.micro.volatility.donchian.upper", "timeframes.micro.volatility.donchian.lower",
    "timeframes.macro.trend.alignment", "timeframes.macro.volatility.atr.value",
    "regime.flags.macro_trending", "regime.flags.macro_trend_range",
    "regime.flags.macro_trend_up", "regime.flags.macro_trend_down",
]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Step4 research data audit")
    ap.add_argument("--root", default="data/live_fut_15m")
    ap.add_argument("--symbols", default="BTCUSDT,XAUTUSDT")
    ap.add_argument("--out", default="research/step4/reports/step4-data-audit.md")
    ap.add_argument("--json-out", default="")
    args = ap.parse_args(argv)
    os.environ.setdefault("DATA_ROOT", str(Path(args.root).resolve()))
    cfg = load_system_config(); root = Path(data_root_for(cfg)); root = root if root.is_absolute() else ROOT / root
    symbols = [s.strip().upper() for s in args.symbols.split(",") if s.strip()]
    out: Dict[str, Any] = {"symbols": {}, "split_ts": SPLIT_TS, "fields": FIELDS}
    L = ["# Step4 research data audit（新根 observations；0 LLM）", "",
         f"> root=`{root}`; symbols={symbols}; dev ts<{SPLIT_TS}; fields counted only if non-null on observation.", ""]
    for sym in symbols:
        files = sorted(glob.glob(str(root / sym / "observation" / "*.json")))
        miss = Counter(); total = 0; ts_list = []; regimes = Counter(); vstates = Counter(); sqstates = Counter()
        quality = Counter(); months = Counter(); dev = val = 0; n_break = 0
        for f in files:
            try: o = json.load(open(f, encoding="utf-8"))
            except Exception: miss["__bad_json__"] += 1; continue
            total += 1; ts = int(o["ts"]); ts_list.append(ts)
            if ts < SPLIT_TS: dev += 1
            else: val += 1
            months[datetime.datetime.fromtimestamp(ts / 1000, datetime.timezone.utc).strftime("%Y-%m")] += 1
            for p in FIELDS:
                if _get(o, p) is None: miss[p] += 1
            fl = _get(o, "regime.flags") or {}
            reg = "trend_up" if fl.get("macro_trend_up") else "trend_down" if fl.get("macro_trend_down") else "range" if fl.get("macro_trend_range") else "other"
            regimes[reg] += 1
            vstates[str(_get(o, "timeframes.micro.volatility.state"))] += 1
            sqstates[str(_get(o, "timeframes.micro.volatility.squeeze.state"))] += 1
            if _get(o, "timeframes.micro.volatility.donchian.broke_upper") or _get(o, "timeframes.micro.volatility.donchian.broke_lower"): n_break += 1
            for w in ((o.get("quality") or {}).get("warnings") or []):
                quality[str(w)[:80]] += 1
        out["symbols"][sym] = {"n": total, "bad_json": miss.get("__bad_json__", 0), "ts_min": min(ts_list) if ts_list else None,
                                "ts_max": max(ts_list) if ts_list else None, "dev": dev, "val": val,
                                "months": dict(sorted(months.items())), "regimes": dict(regimes),
                                "vol_states": dict(vstates), "squeeze_states": dict(sqstates),
                                "donchian_breakouts": n_break,
                                "missing": {p: miss.get(p, 0) for p in FIELDS if miss.get(p, 0)},
                                "quality": dict(quality.most_common(10))}
        L += [f"## {sym}", "", f"- n={total}；bad_json={miss.get('__bad_json__', 0)}；ts={out['symbols'][sym]['ts_min']}..{out['symbols'][sym]['ts_max']}；dev={dev} / val={val}",
              f"- months: {dict(sorted(months.items()))}", f"- regimes: {dict(regimes)}", f"- vol_states: {dict(vstates)}；squeeze_states: {dict(sqstates)}；donchian_breakouts={n_break}",
              f"- quality warnings: {dict(quality.most_common(5))}", "- missing fields:", ""]
        for p in FIELDS:
            if miss.get(p, 0):
                L.append(f"  - `{p}`: missing {miss[p]}/{total}")
        if not any(miss.get(p, 0) for p in FIELDS):
            L.append("  - 无（所有字段在全部 observations 非空）")
        L.append("")
    L += ["## 使用提示", "",
          "- 字段可用性全量；但 `taker/top LS` 只有近 ~29.4d（不在上表字段；quality 中有 optional derived warning 时旧段没有）→ 不要作为全期过滤条件。",
          "- `donchian.broke_upper/broke_lower` 只在当前 bar 上，无历史序列；squeeze 用当前 `bandwidth_percentile`/`squeeze.state` 近似（非 prior-bar squeeze）。",
          "- regime 分布/分 split 是过拟合风险的检查：任何在 dev 上挑出的候选都要看 val 与两个 symbol。"]
    md = "\n".join(L) + "\n"
    Path(args.out).write_text(md, encoding="utf-8")
    if args.json_out: Path(args.json_out).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"written {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
