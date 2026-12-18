#!/usr/bin/env python3
"""一次性离线 eval：已有 observation_read + Step1 raw 未来 bars（0 LLM；只读；不接 workflow/CI）。

用法：
  DATA_ROOT=/tmp/step3_eval_root python3 scripts/eval_observation_read.py --out docs/notes/step3-read-offline-eval.md

评估口径（预注册）：
- 基准：Observation.timeframes.micro.price.close（决策 micro bar 的收盘）；base_time = ts + micro_interval。
- primary：horizon=micro → 之后 4 个 micro bar；horizon=macro|both → 之后 4 个 macro bar。
- secondary（同样预注册）：同单位 8 个 bar（看 4 vs 8 窗口敏感性）。
- diagnostics：之后 1 个 micro bar、1 个 macro bar（所有 directional read）。
- forward bar = 从 base_time 起首根 interval bar 起，第 N 根的 close（open_time >= base_time）。
- hit：bias=bullish & ret>0，或 bias=bearish & ret<0；neutral / horizon=none 不计入方向命中（单独计 neutral 占比）。
- baseline：同一批 directional 样本的 always-long 命中率、多数方向命中率。
- grounding pass：validate_read_payload + validate_read_grounding。
- 小样本/探索性，不写 edge 结论。仅读；不调用 LLM。
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import Dict, List, Optional

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.pipeline.data import load_system_config  # noqa: E402
from src.pipeline.observation.config import load_observation_config  # noqa: E402
from src.pipeline.observation_read import validate_read_grounding, validate_read_payload  # noqa: E402
from src.stages import observation as obs_stage  # noqa: E402
from src.store import artifacts  # noqa: E402
from src.store.history import interval_ms, load_klines  # noqa: E402
from src.store.paths import data_root_for  # noqa: E402


def _ret_after(micro: List[dict], macro: List[dict], ts: int, base_close: float, base_time: int,
               unit: str, n_bars: int, micro_ms: int, macro_ms: int) -> Optional[float]:
    bars = micro if unit == "micro" else macro
    iv = micro_ms if unit == "micro" else macro_ms
    start = next((i for i, b in enumerate(bars) if int(b["open_time"]) >= base_time), None)
    if start is None:
        return None
    idx = start + n_bars - 1
    if idx >= len(bars):
        return None
    b = bars[idx]
    # 该 bar 必须真正走完 n_bars 根（防缺口/不完整窗口）：目标 open 至少 base_time 起 N 根
    if int(b["open_time"]) < base_time + (n_bars - 1) * iv:
        return None
    return float(b["close"]) / base_close - 1.0 if base_close else None


def _window_stats(rows: List[dict], ret: List[Optional[float]], label: str) -> dict:
    pairs = [(r, x) for r, x in zip(rows, ret) if x is not None]
    d = [(r, x) for r, x in pairs if r.get("bias") in ("bullish", "bearish")]
    n = len(d)
    hits = sum(1 for r, x in d if (r["bias"] == "bullish" and x > 0) or (r["bias"] == "bearish" and x < 0))
    up = sum(1 for _, x in d if x > 0)
    return {"label": label, "n_directional": n, "n_available": len(pairs),
            "hits": hits, "hit_rate": (hits / n if n else None),
            "always_long_rate": (up / n if n else None),
            "majority_rate": (max(up, n - up) / n if n else None),
            "long_n": sum(1 for r, _ in d if r["bias"] == "bullish"),
            "short_n": sum(1 for r, _ in d if r["bias"] == "bearish"),
            "neutral_n": sum(1 for r, _ in d if r["bias"] == "neutral"),
            "neutral_share": (sum(1 for r, _ in d if r["bias"] == "neutral") / len(pairs) if pairs else None),
            "ret_mean": (sum(x for _, x in d) / n if n else None)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="离线 eval observation_read（0 LLM；只用已有 read + Step1 raw 未来 bars）")
    ap.add_argument("--root", default=None, help="数据根（默认当前 DATA_ROOT / cfg.data.root）")
    ap.add_argument("--symbols", default="", help="逗号分隔（默认：有 observation_read 的 symbol）")
    ap.add_argument("--out", default=None, help="输出 Markdown 路径（不写则打印）")
    ap.add_argument("--primary-bars", type=int, default=4)
    ap.add_argument("--secondary-bars", type=int, default=8)
    args = ap.parse_args(argv)
    if args.root:
        os.environ["DATA_ROOT"] = str(Path(args.root).resolve())
    cfg = load_system_config()
    obs_cfg = load_observation_config()
    root = data_root_for(cfg)
    if not root.is_absolute():
        root = ROOT / root
    symbols = [s.strip().upper() for s in args.symbols.split(",") if s.strip()]
    if not symbols:
        symbols = sorted(p.name for p in root.iterdir() if p.is_dir() and (p / "observation_read").is_dir())
    micro_iv = str((cfg["data"]["timeframes"]["micro"] or {}).get("interval", "15m"))
    macro_iv = str((cfg["data"]["timeframes"]["macro"] or {}).get("interval", "1h"))
    micro_ms, macro_ms = interval_ms(micro_iv), interval_ms(macro_iv)

    all_rows: List[dict] = []
    grounding = {"total": 0, "schema_pass": 0, "grounding_pass": 0, "errors": []}
    cost = {"attempts": 0, "retry_reads": 0, "usage_in": 0, "usage_out": 0, "usage_total": 0}
    for sym in symbols:
        recs = artifacts.list_artifacts("observation_read", sym, cfg)
        bars_micro = load_klines(sym, micro_iv, cfg)
        bars_macro = load_klines(sym, macro_iv, cfg)
        for rec in recs:
            grounding["total"] += 1
            ts = int(rec.get("ts") or 0)
            rd = rec.get("read") or {}
            llm = rec.get("llm") or {}
            cost["attempts"] += int(llm.get("attempts") or 0)
            if int(llm.get("attempts") or 0) > 1:
                cost["retry_reads"] += 1
            u = llm.get("usage_total") or llm.get("usage") or {}
            cost["usage_in"] += int(u.get("in") or 0); cost["usage_out"] += int(u.get("out") or 0); cost["usage_total"] += int(u.get("total") or 0)
            # observation: 读已有；缺失时内存构建（0 LLM）
            obs = artifacts.load_artifact("observation", sym, ts, str(rec.get("observation_key") or ""), cfg)
            if obs is None:
                obs = obs_stage.build_observation_artifact(sym, ts, cfg, obs_cfg, write=False)
            schema_ok = ground_ok = False
            try:
                validate_read_payload(rd); schema_ok = True
            except Exception as e:  # noqa: BLE001
                grounding["errors"].append({"symbol": sym, "ts": ts, "stage": "schema", "error": str(e)[:300]})
            if schema_ok and obs is not None:
                try:
                    validate_read_grounding(rd, obs); ground_ok = True
                except Exception as e:  # noqa: BLE001
                    grounding["errors"].append({"symbol": sym, "ts": ts, "stage": "grounding", "error": str(e)[:300]})
            grounding["schema_pass"] += int(schema_ok); grounding["grounding_pass"] += int(ground_ok)
            if not (schema_ok and ground_ok) or obs is None:
                continue
            try:
                base_close = float(obs["timeframes"]["micro"]["price"]["close"])
            except Exception:  # noqa: BLE001
                continue
            base_time = ts + micro_ms
            horizon = str(rd.get("horizon") or "none")
            bias = str(rd.get("bias") or "neutral")
            fl = (obs.get("regime") or {}).get("flags") or {}
            if fl.get("macro_trend_up"): regime = "trend_up"
            elif fl.get("macro_trend_down"): regime = "trend_down"
            elif fl.get("macro_trend_range"): regime = "range"
            else: regime = "other"
            row = {"symbol": sym, "ts": ts, "bias": bias, "horizon": horizon,
                   "confidence": float(rd.get("confidence") or 0.5), "alignment": rd.get("timeframe_alignment"),
                   "macro_regime": regime, "macro_trending": bool(fl.get("macro_trending"))}
            # primary/secondary: 按 read 的 horizon 选单位
            unit = "micro" if horizon == "micro" else ("macro" if horizon in ("macro", "both") else None)
            if unit:
                pn, sn = args.primary_bars, args.secondary_bars
                row["primary_ret"] = _ret_after(bars_micro, bars_macro, ts, base_close, base_time, unit, pn, micro_ms, macro_ms)
                row["secondary_ret"] = _ret_after(bars_micro, bars_macro, ts, base_close, base_time, unit, sn, micro_ms, macro_ms)
                row["unit"] = unit
            # diagnostics: 1 micro / 1 macro（所有 directional read 都算，用于观察）
            row["diag_1micro_ret"] = _ret_after(bars_micro, bars_macro, ts, base_close, base_time, "micro", 1, micro_ms, macro_ms)
            row["diag_1macro_ret"] = _ret_after(bars_micro, bars_macro, ts, base_close, base_time, "macro", 1, micro_ms, macro_ms)
            all_rows.append(row)

    # stats by horizon for primary/secondary
    by_h: Dict[str, dict] = {}
    for h in ("micro", "macro", "both"):
        rows = [r for r in all_rows if r.get("horizon") == h and r.get("unit")]
        by_h[h] = {"primary": _window_stats(rows, [r.get("primary_ret") for r in rows], f"{args.primary_bars}×{h if h != 'both' else 'macro'} bars"),
                   "secondary": _window_stats(rows, [r.get("secondary_ret") for r in rows], f"{args.secondary_bars}×{h if h != 'both' else 'macro'} bars")}
    diag1m = _window_stats(all_rows, [r.get("diag_1micro_ret") for r in all_rows], "1 micro bar")
    diag1M = _window_stats(all_rows, [r.get("diag_1macro_ret") for r in all_rows], "1 macro bar")
    # confidence buckets (primary only; directional)
    buckets = [(0.0, 0.5), (0.5, 0.6), (0.6, 0.7), (0.7, 0.8), (0.8, 1.0)]
    bt: Dict[str, dict] = {}
    prim = [r for r in all_rows if r.get("unit") and r.get("bias") in ("bullish", "bearish") and r.get("primary_ret") is not None]
    for lo, hi in buckets:
        rs = [r for r in prim if lo <= float(r["confidence"]) < hi]
        hits = sum(1 for r in rs if (r["bias"] == "bullish" and r["primary_ret"] > 0) or (r["bias"] == "bearish" and r["primary_ret"] < 0))
        bt[f"[{lo:.1f},{hi:.1f})"] = {"n": len(rs), "hits": hits, "hit_rate": (hits / len(rs) if rs else None)}

    # render markdown
    L: List[str] = ["# Step3 observation_read 离线 eval（一次性；0 LLM；不接 workflow/CI）", "",
                    f"> 数据根：`{root}`；symbols={symbols}；micro={micro_iv} / macro={macro_iv}；"
                    f"primary={args.primary_bars} bars / secondary={args.secondary_bars} bars（预注册；n 很小，仅看趋势，不是 edge 结论）。", "",
                    "## 口径", "",
                    "- 基准价 = Observation `timeframes.micro.price.close`（决策 micro bar 收盘）；base_time = ts + micro interval。",
                    "- primary：`horizon=micro` → 之后 4 个 micro bar；`horizon=macro|both` → 之后 4 个 macro bar；secondary 为同单位 8 bars；diagnostics = 1 micro / 1 macro bar（所有 directional read）。",
                    "- forward 目标 = 从 base_time 起首根 interval bar 开始第 N 根 bar 的 close；缺数据不计。",
                    "- 命中：bullish & ret>0 或 bearish & ret<0；neutral / horizon=none 不计；基准为同批 directional 的 always-long / 多数方向命中率。",
                    "- 不调用 LLM；只读已有 observation_read + Observation + Step1 raw 未来 bars（post-hoc label；不进入 prompt）。", "",
                    "## 1. Grounding / 可靠性", "",
                    f"- read 总数：**{grounding['total']}**；schema pass：**{grounding['schema_pass']}**；grounding pass：**{grounding['grounding_pass']}**（pass rate {grounding['grounding_pass']/max(1,grounding['total']):.1%}）",
                    f"- attempts 合计：{cost['attempts']}；含重试 read：{cost['retry_reads']}；usage 合计：in={cost['usage_in']} / out={cost['usage_out']} / total={cost['usage_total']} tokens", ""]
    if grounding["errors"]:
        L += ["- 失败项（前 10）：", ""] + [f"  - {e['symbol']} ts={e['ts']} [{e['stage']}] {e['error']}" for e in grounding["errors"][:10]] + [""]
    else:
        L += ["- 无 grounding/schema 失败。", ""]
    L += ["## 2. 方向命中（primary / secondary，按 read.horizon）", "", "| horizon | window | n directional | hits | hit rate | always-long | majority | neutral share |", "|---|---|---:|---:|---:|---:|---:|---:|"]
    for h in ("micro", "macro", "both"):
        for w in ("primary", "secondary"):
            s = by_h[h][w]
            def pct(x): return "—" if x is None else f"{x:.1%}"
            L.append(f"| {h} | {s['label']} | {s['n_directional']} | {s['hits']} | {pct(s['hit_rate'])} | {pct(s['always_long_rate'])} | {pct(s['majority_rate'])} | {pct(s['neutral_share'])} |")
    L += ["", "### Diagnostics（所有 directional reads 汇总）", "", "| window | n directional | hits | hit rate | always-long | majority |", "|---|---:|---:|---:|---:|---:|"]
    for s in (diag1m, diag1M):
        def pct(x): return "—" if x is None else f"{x:.1%}"
        L.append(f"| {s['label']} | {s['n_directional']} | {s['hits']} | {pct(s['hit_rate'])} | {pct(s['always_long_rate'])} | {pct(s['majority_rate'])} |")
    L += ["", "## 3. 置信度分桶（primary；directional only）", "", "| confidence bucket | n | hits | hit rate |", "|---|---:|---:|---:|"]
    for k, v in bt.items():
        L.append("| " + k + " | " + str(v["n"]) + " | " + str(v["hits"]) + " | " + ("—" if v["hit_rate"] is None else f"{v['hit_rate']:.1%}") + " |")
    # per-symbol & per-regime breakdown (primary, directional only)
    for dim, title in (("symbol", "per-symbol"), ("macro_regime", "per-macro-regime")):
        L += ["", f"### {title}（primary；directional only）", "", "| " + dim + " | n directional | hits | hit rate | always-long | majority |", "|---|---:|---:|---:|---:|---:|"]
        vals = sorted({r.get(dim) for r in prim})
        for v in vals:
            rs = [r for r in prim if r.get(dim) == v]
            hits = sum(1 for r in rs if (r["bias"] == "bullish" and r["primary_ret"] > 0) or (r["bias"] == "bearish" and r["primary_ret"] < 0))
            up = sum(1 for r in rs if r["primary_ret"] > 0)
            n = len(rs)
            L.append(f"| {v} | {n} | {hits} | " + (f"{hits/n:.1%} | {up/n:.1%} | {max(up,n-up)/n:.1%} |" if n else "— | — | — |"))
    L += ["", "## 4. 限制（必须读）", "",
          "- n 很小（尤其分桶后），只做趋势观察；不能据此宣称准确率/edge；",
          "- 方向命中 ≠ 交易收益（费用/滑点/入场/止损/仓位未计入）；最终价值看 Step4 `read_mode=required` vs `none` A/B；",
          "- forward 窗口为预注册口径；4 vs 8 bars 都列，避免事后挑窗口；horizon 为 macro/both 时用 macro bars（与 micro 窗口不可直接比较）；",
          "- grounding pass 只验证路径/价格一致，不保证 summary 的语义/事实正确性（需人工/下游 A/B）；",
          "- 旧参考根只有 15m_1h 数据与有限未来窗口；新根重拉后可扩大 N/更长窗口；脚本不接 workflow/CI。", ""]
    md = "\n".join(L) + "\n"
    if args.out:
        Path(args.out).write_text(md, encoding="utf-8")
        print(f"written {args.out}")
    else:
        print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
