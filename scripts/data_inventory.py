#!/usr/bin/env python3
"""Step 1 / Step 2 数据清单：Step1 保存了什么（raw 文件/行数/字节/字段），Step2 转化成了多少数据。

只读：不写数据根/不写 observation（内存构建样本）；输出 Markdown（默认）或 JSON。
  python3 scripts/data_inventory.py --root backtest --out docs/notes/data-inventory.md
"""
from __future__ import annotations
import argparse
import glob
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.pipeline.data import load_system_config  # noqa: E402
from src.pipeline.observation.config import load_observation_config  # noqa: E402
from src.stages import common  # noqa: E402
from src.stages import observation as obs_stage  # noqa: E402
from src.store.history import load_derived, load_klines, window_at  # noqa: E402

DERIVED_KINDS = ("open_interest", "long_short_ratio", "taker_long_short_ratio",
                 "top_long_short_accounts", "funding_rate", "liquidations")


def _iso(ms) -> str:
    import datetime as _dt
    if ms is None:
        return "—"
    return _dt.datetime.fromtimestamp(int(ms) / 1000, _dt.timezone.utc).strftime("%Y-%m-%d %H:%M")


def _size(n: int) -> str:
    n = int(round(float(n)))
    if n >= 1_048_576:
        return f"{n/1_048_576:.2f} MB"
    if n >= 1024:
        return f"{n/1024:.1f} KB"
    return f"{n} B"


def _step1_symbol(symbol: str, root: Path, cfg: dict) -> dict:
    hd = root / symbol / "history"
    tf = (cfg.get("data") or {}).get("timeframes") or {}
    out: Dict[str, Any] = {"symbol": symbol, "history_dir": str(hd.relative_to(root)) if hd.exists() else str(hd),
                          "klines": [], "derived": [], "total_rows": 0, "total_bytes": 0}
    for k in ("micro", "macro"):
        iv = str((tf.get(k) or {}).get("interval", ""))
        p = hd / f"{iv}.jsonl"
        if p.is_file():
            rows = [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]
            ts = [int(r["open_time"]) for r in rows]
            out["klines"].append({"interval": iv, "role": k, "file": str(p.relative_to(root)), "rows": len(rows),
                                  "bytes": p.stat().st_size, "first": _iso(ts[0] if ts else None),
                                  "last": _iso(ts[-1] if ts else None),
                                  "fields": sorted(rows[-1].keys()) if rows else []})
    for kind in DERIVED_KINDS:
        p = hd / "derived" / f"{kind}.jsonl"
        if p.is_file():
            rows = [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]
            ts = [int(r["ts"]) for r in rows]
            out["derived"].append({"kind": kind, "file": str(p.relative_to(root)), "rows": len(rows),
                                   "bytes": p.stat().st_size, "first": _iso(ts[0] if ts else None),
                                   "last": _iso(ts[-1] if ts else None),
                                   "fields": sorted(rows[-1].keys()) if rows else []})
    for item in out["klines"] + out["derived"]:
        out["total_rows"] += int(item["rows"]); out["total_bytes"] += int(item["bytes"])
    mp = root / symbol / "manifest.json"
    out["manifest"] = json.loads(mp.read_text(encoding="utf-8")) if mp.is_file() else None
    return out


def _walk(obj, path="") -> dict:
    """统计叶子值/数值/null/列表元素/bytes（按顶层与 timeframe 组）。"""
    if isinstance(obj, dict):
        return {"dicts": 1, "leaves": 0, "numeric": 0, "nulls": 0, "strings": 0, "bools": 0, "list_items": 0, "bytes": 0,
                **{k: v for k, v in []}}
    return {}


def _count(obj, path="", acc=None) -> dict:
    if acc is None:
        acc = {"leaves": 0, "numeric": 0, "nulls": 0, "strings": 0, "bools": 0, "list_items": 0, "dicts": 0, "lists": 0, "bytes": 0}
    if isinstance(obj, dict):
        acc["dicts"] += 1
        for k, v in obj.items():
            if k.startswith("_"):
                continue
            _count(v, f"{path}.{k}" if path else k, acc)
    elif isinstance(obj, list):
        acc["lists"] += 1
        acc["list_items"] += len(obj)
        for v in obj:
            _count(v, path + "[]", acc)
    else:
        acc["leaves"] += 1
        if obj is None:
            acc["nulls"] += 1
        elif isinstance(obj, bool):
            acc["bools"] += 1
        elif isinstance(obj, (int, float)):
            acc["numeric"] += 1
        else:
            acc["strings"] += 1
    return acc


def _step2_symbol(symbol: str, ts: int, cfg: dict, obs_cfg: dict) -> Optional[dict]:
    rec = obs_stage.build_observation_artifact(symbol, ts, cfg, obs_cfg, write=False)
    if rec is None:
        return None
    raw = json.dumps(rec, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    total = _count(rec)
    top = {}
    for k, v in rec.items():
        if k.startswith("_"):
            continue
        c = _count(v); c["bytes"] = len(json.dumps(v, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
        top[k] = c
    tf_groups = {}
    for tfname in ("micro", "macro"):
        tf = (rec.get("timeframes") or {}).get(tfname) or {}
        tf_groups[tfname] = {}
        for g, v in tf.items():
            if g.startswith("_"):
                continue
            c = _count(v); c["bytes"] = len(json.dumps(v, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
            tf_groups[tfname][g] = c
    # 数据指标叶子 = 排除 params/version/window/context/quality 的叶子
    data_leaves = total["leaves"] - sum((top.get(k) or {}).get("leaves", 0) for k in ("params", "version", "window", "quality", "context"))
    data_numeric = total["numeric"] - sum((top.get(k) or {}).get("numeric", 0) for k in ("params", "version", "window", "quality", "context"))
    return {"symbol": symbol, "ts": ts, "as_of": rec.get("context", {}).get("as_of"),
            "observation_key": rec.get("key"), "bytes": len(raw), "total": total,
            "data_leaves": data_leaves, "data_numeric": data_numeric, "top": top, "timeframe_groups": tf_groups,
            "quality": {k: rec["quality"].get(k) for k in ("ok", "missing", "warnings")},
            "cross": [(p.get("symbol"), p.get("available")) for p in (rec.get("cross_asset") or {}).get("peers") or []],
            "levels_counts": {k: len(rec["levels"].get(k) or []) for k in ("support", "resistance", "at_price")}}


def _pick_ts(symbol: str, root: Path, cfg: dict) -> Optional[int]:
    sd = root / symbol
    for sub in ("observation", "feature", "read"):
        fs = sorted((sd / sub).glob("*.json")) if (sd / sub).is_dir() else []
        if fs:
            for f in reversed(fs):
                try:
                    r = json.loads(f.read_text(encoding="utf-8"))
                    ts = int(r.get("ts") or 0)
                    if ts and window_at(symbol, ts, cfg) is not None:
                        return ts
                except Exception:  # noqa: BLE001
                    continue
    return None


def _markdown(inv: dict) -> str:
    L = ["# Step 1 / Step 2 数据清单（自动生成）", "",
         f"> 生成：`scripts/data_inventory.py --root {inv['root']}`；只读（Step2 样本在内存构建，不写 observation/不写数据根）。",
         f"> 生成时间：{inv['generated_at']}；profile=`{inv['profile']}`；Step2 observation 版本 `{inv['obs_version']}`。", ""]
    L += ["## 一、Step 1 原始数据（raw）", "",
          "布局：`<root>/<SYMBOL>/history/<interval>.jsonl`（klines）+ `history/derived/<kind>.jsonl` + `manifest.json`。", "",
          "| Symbol | 类别 | 文件 | 行数 | 大小 | 覆盖范围（UTC） | 字段数 |", "|---|---|---|---:|---:|---|---:|"]
    for s in inv["step1"]:
        for k in s["klines"]:
            L.append(f"| {s['symbol']} | klines {k['interval']}（{k['role']}） | `{k['file']}` | {k['rows']:,} | {_size(k['bytes'])} | {k['first']} → {k['last']} | {len(k['fields'])} |")
        for d in s["derived"]:
            L.append(f"| {s['symbol']} | derived `{d['kind']}` | `{d['file']}` | {d['rows']:,} | {_size(d['bytes'])} | {d['first']} → {d['last']} | {len(d['fields'])} |")
    L += ["", "**Step 1 汇总**：", "", "| Symbol | raw 行数 | raw 大小 | 字节/行 | klines 字段 | derived 字段 | 备注 |", "|---|---:|---:|---:|---|---|---|"]
    for s in inv["step1"]:
        kf = sorted({f for k in s["klines"] for f in k["fields"]})
        df = {d["kind"]: d["fields"] for d in s["derived"]}
        note = "liquidations 无公开 API（按缺失）；taker/top LS 为新增项（旧根未采）"
        L.append(f"| {s['symbol']} | {s['total_rows']:,} | {_size(s['total_bytes'])} | {s['total_bytes']/max(1,s['total_rows']):.1f} | {len(kf)} | {', '.join(f'{k}={len(v)}' for k,v in df.items())} | {note} |")
    L += ["", "klines 字段（11）：" + ", ".join(f"`{x}`" for x in sorted({f for s in inv["step1"] for k in s["klines"] for f in k["fields"]})), "",
          "derived 字段：`open_interest`(ts, open_interest)、`long_short_ratio`/`taker_long_short_ratio`/`top_long_short_accounts`(ts, long_short_ratio)、`funding_rate`(ts, funding_rate)；`liquidations` 无文件。", ""]
    L += ["## 二、Step 2 Observation（转化后的观测数据）", "",
          "分组（timeframe-first + 全局）：`timeframes.micro/macro` → `price/trend/momentum/volatility/volume/vp/divergences/patterns/events`；全局 → `context/levels/positioning/cross_asset/regime/quality/version/window/params`。", "",
          "| Symbol | 样本 ts | 大小 | 总叶子值 | 数值 | null | 列表元素 | 数据指标叶子（排除 params/version/window/quality/context） | 数值指标 | key |",
          "|---|---|---:|---:|---:|---:|---:|---:|---:|---|"]
    for o in inv["step2"]:
        L.append(f"| {o['symbol']} | {o['ts']} ({o['as_of']}) | {_size(o['bytes'])} | {o['total']['leaves']:,} | {o['total']['numeric']:,} | {o['total']['nulls']:,} | {o['total']['list_items']:,} | {o['data_leaves']:,} | {o['data_numeric']:,} | `{o['observation_key']}` |")
    L += ["", "**按顶层组（字节 / 叶子）**：", "", "| Symbol | 组 | 字节 | 叶子 | 数值 |", "|---|---|---:|---:|---:|"]
    for o in inv["step2"]:
        for k, c in sorted(o["top"].items(), key=lambda kv: -kv[1]["bytes"]):
            L.append(f"| {o['symbol']} | `{k}` | {_size(c['bytes'])} | {c['leaves']:,} | {c['numeric']:,} |")
    L += ["", "**按 timeframe 子组（叶子 / 数值 / 字节）**：", "", "| Symbol | timeframe | 组 | 叶子 | 数值 | 字节 |", "|---|---|---|---:|---:|---:|"]
    for o in inv["step2"]:
        for tf, groups in o["timeframe_groups"].items():
            for g, c in groups.items():
                L.append(f"| {o['symbol']} | {tf} | `{g}` | {c['leaves']:,} | {c['numeric']:,} | {_size(c['bytes'])} |")
    L += ["", "**结构/列表计数（样本）**：", "", "| Symbol | support/resistance/at_price | zones(micro/macro) | divergences(micro/macro) | patterns(micro/macro) | events(micro/macro) |", "|---|---|---|---|---|---|"]
    for o in inv["step2"]:
        lc = o["levels_counts"]; tf = o["timeframe_groups"]; sc = o.get("structure_counts", {})
        L.append(f"| {o['symbol']} | {lc.get('support')}/{lc.get('resistance')}/{lc.get('at_price')} | {o.get('zones',(0,0))[0]}/{o.get('zones',(0,0))[1]} | {o.get('divs',(0,0))[0]}/{o.get('divs',(0,0))[1]} | {o.get('pats',(0,0))[0]}/{o.get('pats',(0,0))[1]} | {o.get('evs',(0,0))[0]}/{o.get('evs',(0,0))[1]} |")
    L += ["", "## 三、转化比 / 投影", "", "| Symbol | 现有决策点 ts（feature 数） | Step2 样本大小 | Step1 raw 总大小 | Step1 raw/ts | Step2 全量投影 | Step2/raw 总大小 | Step2 指标叶子/ts | Step2 全量指标叶子投影 |", "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for o in inv["step2"]:
        n_ts = o.get("n_ts") or 0; raw_bytes = o.get("raw_bytes") or 0
        proj = o["bytes"] * n_ts
        L.append(f"| {o['symbol']} | {n_ts:,} | {_size(o['bytes'])} | {_size(raw_bytes)} | {_size(raw_bytes/max(1,n_ts))} | {_size(proj)} | {proj/max(1,raw_bytes):.1f}× | {o['data_leaves']:,} | {o['data_leaves']*n_ts:,} |")
    L += ["", "解读：",
          "- Step 1 是**原始事实**：kline 行（每行 11 字段）+ derived 行（每行 2 字段）；每 30m 决策点只对应少量 raw 行，但需要整段窗口（240 15m + 336 1h + derived lookback）才能计算。",
          "- Step 2 是**压缩后的观测**：每个决策点一个 JSON；不是 raw 拷贝，而是把窗口/历史压缩为 trend/momentum/volatility/volume/VP/levels/divergences/positioning/cross-asset/regime 等可读事实；数值叶子远多于 raw 字段，但每 ts 行数固定、与窗口长度无关。",
          "- 投影按现有 feature/read ts 数估算（新根/新网格会有差异）；实际写盘：observation/<ts>_<key>.json；旧根未写 observation（只读样本）。",
          "- 未纳入：liquidations（无公开 API）、orderbook/逐笔（Step1 未采）、图片（不持久化；runtime 由 snapshot generator 生成）。", ""]
    return "\n".join(L) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Step1/Step2 数据清单")
    ap.add_argument("--root", default="backtest")
    ap.add_argument("--symbols", default="", help="逗号分隔（默认根下所有含 history 的 symbol）")
    ap.add_argument("--ts", type=int, default=None, help="Step2 样本 ts（默认取该 symbol 最新有效 feature/read/observation）")
    ap.add_argument("--out", default=None, help="输出 Markdown 文件")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    root = Path(args.root)
    if not root.is_absolute():
        root = (ROOT / root).resolve()
    # 用临时 root 构造 cfg（只影响读取路径；不改变 env）
    cfg = load_system_config()
    cfg = {**cfg, "data": {**cfg["data"], "root": str(root)}}
    obs_cfg = load_observation_config()
    syms = [s.strip().upper() for s in args.symbols.split(",") if s.strip()] or sorted(
        p.name for p in root.iterdir() if p.is_dir() and (p / "history").is_dir())
    step1 = [_step1_symbol(s, root, cfg) for s in syms]
    step2 = []
    for s in syms:
        ts = args.ts if args.ts is not None else _pick_ts(s, root, cfg)
        if ts is None:
            continue
        o = _step2_symbol(s, ts, cfg, obs_cfg)
        if o is None:
            continue
        # feature 数 + raw bytes + 结构计数
        n_ts = len(list((root / s / "feature").glob("*.json"))) if (root / s / "feature").is_dir() else 0
        raw_bytes = next((x["total_bytes"] for x in step1 if x["symbol"] == s), 0)
        o["n_ts"] = n_ts; o["raw_bytes"] = raw_bytes
        rec = obs_stage.build_observation_artifact(s, ts, cfg, obs_cfg, write=False)
        tf = rec["timeframes"]
        o["zones"] = (len(tf["micro"]["vp"].get("zones") or []), len(tf["macro"]["vp"].get("zones") or []))
        o["divs"] = (len(tf["micro"].get("divergences") or []), len(tf["macro"].get("divergences") or []))
        o["pats"] = (len(tf["micro"].get("patterns") or []), len(tf["macro"].get("patterns") or []))
        o["evs"] = (len(tf["micro"].get("events") or []), len(tf["macro"].get("events") or []))
        step2.append(o)
    inv = {"root": str(args.root), "profile": cfg["data"].get("profile"), "obs_version": obs_cfg.get("schema"),
           "generated_at": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "step1": step1, "step2": step2}
    if args.json:
        out = json.dumps(inv, ensure_ascii=False, indent=1)
    else:
        out = _markdown(inv)
    if args.out:
        Path(args.out).write_text(out, encoding="utf-8")
        print(f"written {args.out}")
    else:
        print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
