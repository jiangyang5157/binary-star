#!/usr/bin/env python3
"""0-LLM 60/90 天回填数据的 rule-read 评估（只读、0 LLM；不写数据/config；用 shadow 或主数据根的 feature 产物）。

前置：目标数据根已经把 raw/derived 回填到目标区间（如 `scripts/backfill_archive.py`）并且 feature 已构建
（`python3 -m src.stages.feature <SYM> --all --from .. --to ..`；0 LLM）。
本脚本用 **rule_momentum read**（features 合成；P0-3/P0-5）在扩展后的 ts 上重算策略 action → 仲裁 → 成本后模拟，
按 v2 评估层（单仓位 accepted + 3/6 折 + 4 周窗 + bootstrap + 门禁）对比候选；不调用 LLM、不写 read/decision。
用法（shadow 示例）:
    BINARY_STAR_DATA_ROOT=/tmp/bs_shadow python3 scripts/eval_rule_backfill.py \
        --symbol BTCUSDT --from 2026-10-16T08:00:00+00:00 --to 2026-12-15T08:00:00+00:00 \
        --out docs/notes/validation-rule-60d-shadow.md
"""
from __future__ import annotations

import argparse
import datetime as _dt
import random
import sys
from dataclasses import replace
from pathlib import Path
from typing import List

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = Path(__file__).resolve().parent
for p in (str(ROOT), str(SCRIPTS)):
    if p not in sys.path:
        sys.path.insert(0, p)

from src.execution.exit_policy import audit_cost_params, load_exit_policy, pending_fill_window  # noqa: E402
from src.pipeline import eval_v2  # noqa: E402
from src.pipeline.arbitrate import arbitrate  # noqa: E402
from src.pipeline.data import RawMarketData, load_system_config  # noqa: E402
from src.stages import common  # noqa: E402
from src.stages.feature import feature_key_at, feature_pack_from_artifact  # noqa: E402
from src.store import artifacts, keys  # noqa: E402
from src.store.history import derived_digest_inputs, to_candles  # noqa: E402
from src.strategies.base import MarketContext, load_strategy_config  # noqa: E402

from validate_costs import _run_scenario  # noqa: E402
from validate_risk_scan import _restore_strategy  # noqa: E402
from validate_rule_baseline import CachedWindows, _rule_read  # noqa: E402

PRESETS = [
    ("rule:base", "base", None),
    ("rule:loose2", "loose2", None),
    ("rule:r1.5_loose2", "loose2", 1.5),
    ("rule:r1.75_loose2", "loose2", 1.75),
    ("rule:r1.75_loose2_nopartial", "loose2_nopartial", 1.75),
    ("rule:r2.0_loose2", "loose2", 2.0),
    ("rule:r2.0_loose2.5", "loose2.5", 2.0),
    ("rule:r2.0_loose3", "loose3", 2.0),
]


def _exit_policy(base, key):
    if key == "loose2":
        return replace(base, breakeven_r=2.0, trail_start_r=2.0, trail_distance_r=2.0)
    if key == "loose2.5":
        return replace(base, breakeven_r=2.0, trail_start_r=2.5, trail_distance_r=2.5)
    if key == "loose3":
        return replace(base, breakeven_r=3.0, trail_start_r=3.0, trail_distance_r=3.0)
    if key == "loose2_nopartial":
        return replace(base, breakeven_r=2.0, trail_start_r=2.0, trail_distance_r=2.0, partial_tp=[])
    return base


def _boot(pnls: List[float], n: int = 5000, seed: int = 7) -> dict:
    if not pnls:
        return {"n": 0, "mean": None, "lo": None, "hi": None, "p_positive": None}
    rng = random.Random(seed); m = len(pnls); vals = []
    for _ in range(n):
        vals.append(sum(pnls[rng.randrange(m)] for _ in range(m)))
    vals.sort()
    return {"n": m, "mean": round(sum(pnls) / m, 3), "lo": round(vals[int(0.025 * n)], 3),
            "hi": round(vals[int(0.975 * n) - 1], 3), "p_positive": round(sum(1 for x in vals if x > 0) / n, 3)}


def analyze(sym: str, cfg: dict, ts_from: int, ts_to: int, step: int = 2) -> dict:
    sym = common.resolve(sym, cfg)
    cw = CachedWindows(sym, cfg)
    fill_window = pending_fill_window(cfg)
    base_policy = load_exit_policy(symbol=sym)
    fee_rate, sl_buffer = audit_cost_params(sym)
    names = common.default_strategies(sym)
    base_trend = load_strategy_config("vp_trend", sym)
    base_range = load_strategy_config("vp_range", sym)
    buf = float(base_trend.get("structural_buffer_atr") or 1.25)
    ts_grid = common.grid_ts(sym, cfg, step, ts_from, ts_to)
    contexts = []
    for ts in ts_grid:
        info = feature_key_at(sym, ts, cfg)
        if info is None:
            continue
        _, _, _, fkey = info
        feat = artifacts.load_artifact("feature", sym, ts, fkey, cfg)
        if feat is None:
            continue
        w = cw.at(ts)
        if w is None:
            continue
        raw = RawMarketData(symbol=sym, collected_at=keys.now_iso(),
                            macro=to_candles(w["macro"]), micro=to_candles(w["micro"]),
                            **derived_digest_inputs(w))
        pack = feature_pack_from_artifact(feat)
        ctx = MarketContext(symbol=sym, raw=raw, features=pack, read=_rule_read(pack, "rule_momentum"))
        contexts.append((ts, ctx, to_candles(cw.fwd_bars(ts))))
    usable_ts = [c[0] for c in contexts]
    base_ev = None
    out = []
    for name, exit_key, risk_mult in PRESETS:
        tcfg = dict(base_trend)
        if risk_mult is not None:
            tcfg["structural_buffer_atr"] = round(buf * risk_mult, 4)
            tcfg["min_sl_atr"] = 1.0
        strats = [_restore_strategy("vp_trend", tcfg, sym)]
        if "vp_range" in names:
            strats.append(_restore_strategy("vp_range", base_range, sym))
        pol = _exit_policy(base_policy, exit_key)
        rows = []
        for ts, ctx, fwd in contexts:
            chosen = arbitrate([s.evaluate(ctx) for s in strats])
            if chosen is None or chosen.order is None:
                rows.append({"ts": ts, "order": None, "result": None}); continue
            r = _run_scenario(chosen.order, fwd, fee_rate, sl_buffer, fill_window, pol)
            rows.append({"ts": ts, "order": {"direction": chosen.order.direction, "kind": chosen.order.kind,
                                             "entry": chosen.order.entry, "sl": chosen.order.sl,
                                             "tp": chosen.order.tp}, "result": r})
        ev3 = eval_v2.evaluate(rows, usable_ts, fill_window, cw.micro_ms, fee_rate, n_folds=3)
        ev6 = eval_v2.evaluate(rows, usable_ts, fill_window, cw.micro_ms, fee_rate, n_folds=6)
        ev4 = eval_v2.evaluate(rows, usable_ts, fill_window, cw.micro_ms, fee_rate, n_folds=4)
        if name.endswith(":base"):
            base_ev = ev3
        gate = eval_v2.gate_check(ev3, base_ev)
        fragile = eval_v2.fragile_reasons(ev3, base_ev)
        acc, _sk = eval_v2.filter_single_position(rows, fill_window, cw.micro_ms)
        pnls = [float(r["result"]["pnl_r"]) for r in acc
                if (r.get("result") or {}).get("exit_reason") in ("tp", "sl") and r["result"].get("pnl_r") is not None]
        out.append({"name": name, "ev3": ev3, "ev4": ev4, "ev6": ev6, "gate": gate, "fragile": fragile, "boot": _boot(pnls)})
    return {"symbol": sym, "from": keys.iso_of(ts_from), "to": keys.iso_of(ts_to),
            "usable_ts": len(usable_ts), "cands": out}


def _fmt(x, nd=2):
    if x is None:
        return "—"
    return f"{x:+.{nd}f}" if isinstance(x, float) else str(x)


def render(res: dict, out_path) -> str:
    now = _dt.datetime.now(_dt.timezone.utc)
    L = ["# rule-read × 回填数据评估（0 LLM；只读 shadow/数据根）", "",
         f"> 生成：{now.isoformat(timespec='seconds')} · symbol={res['symbol']} · 区间 {res['from']} .. {res['to']} · usable ts={res['usable_ts']}",
         "> 数据：Binance Vision 归档回填 raw/derived + feature 构建（0 LLM）；read = `rule_momentum`（features 合成，0 LLM）；策略/exit 按候选覆盖；成本口径 fee 0.001/边 + SL buffer；v2 评估（单仓位 accepted + 3/6 折 + 周窗 + bootstrap + 门禁）。",
         "> **探索性**：只回填/评估，未写入主数据根、未写 read/decision/audit、未调用 LLM；任何 PASS 仍需确认/更严格 OOS。", ""]
    L += ["| 候选 | accepted net | test | 3 折 | 4 周窗 | 6 折 | accepted fills 总/test | be fee/边 | 门禁 | bootstrap CI · P(>0) | fragile |", "|---|---:|---:|---|---|---|---:|---:|---|---|---|"]
    for c in res["cands"]:
        e3, e4, e6, g, b = c["ev3"], c["ev4"], c["ev6"], c["gate"], c["boot"]
        f3 = [round(f["total_r"], 2) for f in e3["folds"]]; f4 = [round(f["total_r"], 2) for f in e4["folds"]]; f6 = [round(f["total_r"], 2) for f in e6["folds"]]
        gt = "—" if c["name"].endswith(":base") else ("✅ PASS" if g["accepted"] else "❌ " + ",".join(k for k, v in g["checks"].items() if not v))
        bt = f"[{_fmt(b['lo'])}, {_fmt(b['hi'])}] · {b['p_positive']}" if b["n"] else "—"
        fr = "；".join(c["fragile"]) if c["fragile"] else "—"
        L.append(f"| {c['name']} | {_fmt(e3['accepted']['total_r'])} | {_fmt(e3['split']['test']['total_r'])} | {f3} | {f4} | {f6} | {e3['accepted']['closed']}/{e3['split']['test']['closed']} | {e3['accepted']['breakeven_fee']} | {gt} | {bt} | {fr} |")
    L += ["", "## 结论", "- 看 accepted net / test / 4 周窗 / 6 折 / bootstrap：若扩展样本后仍无稳健正期望 → 参数/exit 仍非解，需回到策略逻辑/特征/周期/数据源；", "- 若某候选在 60d 上稳健过门禁 → 仍须独立 OOS/更长样本 + dry-run 才谈上线。", ""]
    md = "\n".join(L) + "\n"
    if out_path:
        p = Path(out_path)
        if not p.is_absolute(): p = ROOT / p
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(md, encoding="utf-8")
        print(f"[written] {p}")
    return md


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="0-LLM rule-read evaluation on backfilled data (read-only)")
    ap.add_argument("--symbol", default="BTCUSDT")
    ap.add_argument("--from", dest="ts_from", required=True)
    ap.add_argument("--to", dest="ts_to", required=True)
    ap.add_argument("--step", type=int, default=2, help="网格步长（micro bars；backtest=2=30m）")
    ap.add_argument("--out", default=None)
    args = ap.parse_args(argv)
    cfg = load_system_config()
    ts_from = common.parse_ts(args.ts_from, cfg); ts_to = common.parse_ts(args.ts_to, cfg)
    r = analyze(args.symbol, cfg, ts_from, ts_to, args.step)
    for c in r["cands"]:
        e3, e4, e6, g, b = c["ev3"], c["ev4"], c["ev6"], c["gate"], c["boot"]
        gt = "BASE" if c["name"].endswith(":base") else ("PASS" if g["accepted"] else "FAIL:" + ",".join(k for k, v in g["checks"].items() if not v))
        print(f"== {c['name']:28s} acc={e3['accepted']['total_r']:+7.2f} test={e3['split']['test']['total_r']:+7.2f} 4w={[round(f['total_r'],2) for f in e4['folds']]} 6f={[round(f['total_r'],2) for f in e6['folds']]} fills={e3['accepted']['closed']}/{e3['split']['test']['closed']} be={e3['accepted']['breakeven_fee']} bootP={b['p_positive']} | {gt}")
    md = render(r, args.out)
    if not args.out: print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
