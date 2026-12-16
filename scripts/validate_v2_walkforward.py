#!/usr/bin/env python3
"""P0-5 稳健性复核（只读、0 LLM）：对 v2 定向网格里「最接近过门禁」的 BTC 候选做
walk-forward / 周窗口 / bootstrap 检查，判断是稳健方向还是单段幸运。

候选：
- LLM read：base、loose_exit_2_2_2、r1.75_loose2、r1.75_loose2_nopartial
- rule_momentum read：base、r2.0_loose2（仅差 fills）、r2.0_loose2.5、r2.0_loose3

用法:
    BINARY_STAR_DATA_ROOT=backtest python3 scripts/validate_v2_walkforward.py \
        --symbol BTCUSDT --out docs/notes/validation-p0-5-walkforward.md
"""
from __future__ import annotations

import argparse
import datetime as _dt
import os
import random
import sys
from dataclasses import replace
from pathlib import Path
from typing import Dict, List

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
from src.stages.audit import latest_decisions  # noqa: E402
from src.stages.feature import feature_pack_from_artifact  # noqa: E402
from src.stages.read import market_read_from_artifact  # noqa: E402
from src.store import artifacts, keys  # noqa: E402
from src.store.history import derived_digest_inputs, to_candles  # noqa: E402
from src.strategies.base import MarketContext, load_strategy_config  # noqa: E402
from src.utils.path_utils import data_root_rel  # noqa: E402

from validate_costs import _run_scenario  # noqa: E402
from validate_risk_scan import _restore_strategy  # noqa: E402
from validate_rule_baseline import CachedWindows, _rule_read  # noqa: E402

# (name, read, exit_key, risk_mult)
CANDS = [
    ("llm:base", "llm", "base", None),
    ("llm:loose2", "llm", "loose2", None),
    ("llm:r1.75_loose2", "llm", "loose2", 1.75),
    ("llm:r1.75_loose2_nopartial", "llm", "loose2_nopartial", 1.75),
    ("rule:base", "rule_momentum", "base", None),
    ("rule:r2.0_loose2", "rule_momentum", "loose2", 2.0),
    ("rule:r2.0_loose2.5", "rule_momentum", "loose2.5", 2.0),
    ("rule:r2.0_loose3", "rule_momentum", "loose3", 2.0),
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
    rng = random.Random(seed)
    m = len(pnls)
    means = []
    for _ in range(n):
        s = sum(pnls[rng.randrange(m)] for _ in range(m))
        means.append(s)
    means.sort()
    return {"n": m, "mean": round(sum(pnls) / m, 3),
            "lo": round(means[int(0.025 * n)], 3), "hi": round(means[int(0.975 * n) - 1], 3),
            "p_positive": round(sum(1 for x in means if x > 0) / n, 3)}


def analyze(sym: str, cfg: dict) -> dict:
    sym = common.resolve(sym, cfg)
    cw = CachedWindows(sym, cfg)
    fill_window = pending_fill_window(cfg)
    base_policy = load_exit_policy(symbol=sym)
    fee_rate, sl_buffer = audit_cost_params(sym)
    decs = latest_decisions(artifacts.list_artifacts("decision", sym, cfg))
    names = common.default_strategies(sym)
    base_trend = load_strategy_config("vp_trend", sym)
    base_range = load_strategy_config("vp_range", sym)
    buf = float(base_trend.get("structural_buffer_atr") or 1.25)
    reads: Dict[str, list] = {"llm": [], "rule_momentum": []}
    for d in decs:
        ts = int(d["ts"])
        feat = artifacts.load_artifact("feature", sym, ts, d.get("feature_key") or "", cfg)
        read_art = artifacts.load_artifact("read", sym, ts, d.get("read_key") or "", cfg)
        w = cw.at(ts)
        if feat is None or read_art is None or w is None:
            continue
        raw = RawMarketData(symbol=sym, collected_at=keys.now_iso(),
                            macro=to_candles(w["macro"]), micro=to_candles(w["micro"]),
                            **derived_digest_inputs(w))
        pack = feature_pack_from_artifact(feat)
        fwd = to_candles(cw.fwd_bars(ts))
        reads["llm"].append((ts, MarketContext(symbol=sym, raw=raw, features=pack,
                                               read=market_read_from_artifact(read_art)), fwd))
        reads["rule_momentum"].append((ts, MarketContext(symbol=sym, raw=raw, features=pack,
                                                         read=_rule_read(pack, "rule_momentum")), fwd))
    out: List[dict] = []
    base_ev: Dict[str, dict] = {}
    for name, read_name, exit_key, risk_mult in CANDS:
        contexts = reads[read_name]
        usable_ts = [c[0] for c in contexts]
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
                rows.append({"ts": ts, "order": None, "result": None})
                continue
            r = _run_scenario(chosen.order, fwd, fee_rate, sl_buffer, fill_window, pol)
            rows.append({"ts": ts, "order": {"direction": chosen.order.direction, "kind": chosen.order.kind,
                                             "entry": chosen.order.entry, "sl": chosen.order.sl,
                                             "tp": chosen.order.tp}, "result": r})
        ev3 = eval_v2.evaluate(rows, usable_ts, fill_window, cw.micro_ms, fee_rate, n_folds=3)
        ev4 = eval_v2.evaluate(rows, usable_ts, fill_window, cw.micro_ms, fee_rate, n_folds=4)
        ev6 = eval_v2.evaluate(rows, usable_ts, fill_window, cw.micro_ms, fee_rate, n_folds=6)
        if ":base" in name:
            base_ev[read_name] = ev3
        gate = eval_v2.gate_check(ev3, base_ev[read_name])
        fragile = eval_v2.fragile_reasons(ev3, base_ev[read_name])
        acc_rows, _sk = eval_v2.filter_single_position(rows, fill_window, cw.micro_ms)
        pnls = [float(r["result"]["pnl_r"]) for r in acc_rows
                if (r.get("result") or {}).get("exit_reason") in ("tp", "sl")
                and r["result"].get("pnl_r") is not None]
        out.append({"name": name, "read": read_name, "exit": exit_key, "risk": risk_mult,
                    "ev3": ev3, "ev4": ev4, "ev6": ev6, "gate": gate, "fragile": fragile,
                    "boot": _boot(pnls)})
    return {"symbol": sym, "cands": out}


def _fmt(x, nd=2):
    if x is None:
        return "—"
    return f"{x:+.{nd}f}" if isinstance(x, float) else str(x)


def render_md(res: Dict[str, dict], data_root: str, out_path) -> str:
    now = _dt.datetime.now(_dt.timezone.utc)
    L = ["# P0-5 稳健性复核：近门禁候选的 walk-forward / 周窗口 / bootstrap（只读、0 LLM）", "",
         f"> 生成：{now.isoformat(timespec='seconds')} · data_root=`{data_root}` · 脚本：`scripts/validate_v2_walkforward.py`（只读；不写 config/数据/patch 报告）。",
         "> 候选来自 P0-5 定向网格里最接近门禁者；同一批 28 天数据切 **4 个等长时间窗口（≈7 天/窗）** 与 **6 折**；accepted = 全局单仓位过滤后按 ts 归入窗口/折；bootstrap 5000 次重采样 accepted 已结算 PnL 的 95% CI 与 P(net>0)。",
         "> **注意**：窗口/折仅用于看稳定性，不替代独立 OOS；28 天数据被多次使用，任何 PASS 仍需 60–90 天新数据确认。", ""]
    for sym, r in res.items():
        L.append(f"## {sym}")
        L.append("")
        L.append("| 候选 | accepted net / test | 3 折 folds | 6 折 net | 4 周窗 net（W1..W4） | 正窗数/4 | bootstrap 95% CI · P(net>0) | 门禁 |")
        L.append("|---|---:|---|---:|---|---:|---|---|")
        for c in r["cands"]:
            e3, e4, e6, g = c["ev3"], c["ev4"], c["ev6"], c["gate"]
            f3 = [round(f["total_r"], 2) for f in e3["folds"]]
            f6 = [round(f["total_r"], 2) for f in e6["folds"]]
            w4 = [round(f["total_r"], 2) for f in e4["folds"]]
            posw = sum(1 for x in w4 if x > 0)
            b = c["boot"]
            boot_txt = f"[{_fmt(b['lo'])}, {_fmt(b['hi'])}] · {b['p_positive']}" if b["n"] else "—"
            gt = "—" if ":base" in c["name"] else ("✅" if g["accepted"] else "❌ " + ",".join(k for k, v in g["checks"].items() if not v))
            L.append(f"| {c['name']} | {_fmt(e3['accepted']['total_r'])} / {_fmt(e3['split']['test']['total_r'])} | {f3} | {f6} | {w4} | {posw}/4 | {boot_txt} | {gt} |")
        L.append("")
        L.append("**解读**：若一个候选只在 1 个周窗/1 折为正、其余为负或零，且 bootstrap CI 跨 0、P(net>0) 不高 → 属于「单段幸运/不稳健」，不能据此批准数据重读或上线；若多数窗/折为正且 CI 下界 > 0 → 才值得进入 60–90 天数据验证。")
        L.append("")
    L += ["## 结论（人工解读）",
          "- 看 `4 周窗 net` 与 `6 折 net`：多数窗/折为正、bootstrap CI 下界 > 0 才算稳健方向；否则确认 kill gate。",
          "- 本脚本只读；0 LLM；未改任何配置/数据/patch 报告。", ""]
    md = "\n".join(L) + "\n"
    if out_path:
        p = Path(out_path)
        if not p.is_absolute(): p = ROOT / p
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(md, encoding="utf-8")
        print(f"[written] {p}")
    return md


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="P0-5 walk-forward robustness check (read-only, 0 LLM)")
    ap.add_argument("--symbol", default="BTCUSDT")
    ap.add_argument("--out", default=None)
    args = ap.parse_args(argv)
    cfg = load_system_config()
    data_root = os.environ.get("BINARY_STAR_DATA_ROOT") or data_root_rel()
    r = analyze(args.symbol, cfg)
    for c in r["cands"]:
        e3, e4, e6 = c["ev3"], c["ev4"], c["ev6"]
        print(f"== {c['name']:28s} acc={e3['accepted']['total_r']:+6.2f} test={e3['split']['test']['total_r']:+6.2f} 3f={[round(f['total_r'],2) for f in e3['folds']]} 4w={[round(f['total_r'],2) for f in e4['folds']]} 6f={[round(f['total_r'],2) for f in e6['folds']]} boot=({c['boot']['lo']},{c['boot']['hi']}) p={c['boot']['p_positive']} gate={'BASE' if ':base' in c['name'] else ('PASS' if c['gate']['accepted'] else 'FAIL')}")
    md = render_md({args.symbol: r}, data_root, args.out)
    if not args.out:
        print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
