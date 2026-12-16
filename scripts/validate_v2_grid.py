#!/usr/bin/env python3
"""P0-5 定向网格预研（只读、0 LLM）：在 v2 评估层（单仓位 accepted + 3 折 + 成本 + 门禁）下，
对 BTC 少量 exit/风险宽度组合（LLM read 与 rule_momentum read 两种）做定向探测。

目的：回答「当前 28 天样本里是否存在过 v2 门禁的组合」；不是验收，不以结果写回配置。
用法:
    BINARY_STAR_DATA_ROOT=backtest python3 scripts/validate_v2_grid.py --symbol BTCUSDT \
        --out docs/notes/validation-p0-5-grid.md
"""
from __future__ import annotations

import argparse
import datetime as _dt
import os
import sys
from dataclasses import replace
from pathlib import Path
from typing import Dict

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

EXITS = {
    "base": None,   # 用当前 exit_policy
    "loose2": (2.0, 2.0, 2.0),
    "loose2.5": (2.0, 2.5, 2.5),
    "loose3": (3.0, 3.0, 3.0),
}
RISKS = {
    "base": None,
    "r1.5": 1.5,
    "r1.75": 1.75,
    "r2.0": 2.0,
    "r2.25": 2.25,
}


def _presets():
    """少量定向组合（不是全网格；避免穷举过拟合）。"""
    out = [
        ("base", "base", "base"),
        ("loose2", "loose2", "base"),
        ("r1.5_loose2", "loose2", "r1.5"),
        ("r1.75_loose2", "loose2", "r1.75"),
        ("r2.0_loose2", "loose2", "r2.0"),
        ("r2.25_loose2", "loose2", "r2.25"),
        ("r1.5_loose2.5", "loose2.5", "r1.5"),
        ("r1.75_loose2.5", "loose2.5", "r1.75"),
        ("r2.0_loose2.5", "loose2.5", "r2.0"),
        ("r2.0_loose3", "loose3", "r2.0"),
        ("r1.75_loose2_nopartial", "loose2_nopartial", "r1.75"),
    ]
    return out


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
    # 预载上下文（LLM read 与 rule_momentum read 共用 feature/window/raw）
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
    out: Dict[str, dict] = {}
    for read_name, contexts in reads.items():
        usable_ts = [c[0] for c in contexts]
        base_eval = None
        rows_out = []
        for pname, exit_key, risk_key in _presets():
            tcfg = dict(base_trend)
            if risk_key != "base":
                mult = RISKS[risk_key]
                tcfg["structural_buffer_atr"] = round(buf * mult, 4)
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
                rows.append({"ts": ts, "order": {
                    "direction": chosen.order.direction, "kind": chosen.order.kind,
                    "entry": chosen.order.entry, "sl": chosen.order.sl, "tp": chosen.order.tp},
                    "result": r})
            ev = eval_v2.evaluate(rows, usable_ts, fill_window, cw.micro_ms, fee_rate)
            if pname == "base":
                base_eval = ev
            gate = eval_v2.gate_check(ev, base_eval) if base_eval is not None else None
            fragile = eval_v2.fragile_reasons(ev, base_eval) if base_eval is not None else []
            rows_out.append({"name": pname, "exit": exit_key, "risk": risk_key, "eval": ev,
                             "gate": gate, "fragile": fragile})
        out[read_name] = {"rows": rows_out, "usable_ts": len(usable_ts),
                          "base": base_eval}
    return {"symbol": sym, "reads": out}


def _fmt(x, nd=2):
    if x is None:
        return "—"
    return f"{x:+.{nd}f}" if isinstance(x, float) else str(x)


def render_md(all_res: Dict[str, dict], data_root: str, out_path) -> str:
    now = _dt.datetime.now(_dt.timezone.utc)
    L = ["# P0-5 定向网格预研（v2 口径：单仓位 accepted + 3 折 + 成本 + 门禁；只读、0 LLM）", "",
         f"> 生成：{now.isoformat(timespec='seconds')} · data_root=`{data_root}` · 脚本：`scripts/validate_v2_grid.py`（只读；不写 config/数据/patch 报告）。",
         "> 固定策略逻辑与 exit policy（除候选覆盖）；LLM read = 当前已存 read；rule_momentum = P0-3 的 features 简单规则 read（0 LLM，无图表）。",
         "> 门禁见 `src/pipeline/eval_v2.py`（accepted 总 net>0、train net>0、test>baseline+1R 且 test>0、≥2/3 折 net>0、fills、breakeven fee≥0.0008/边）。**探索性、28 天单样本、多个组合被看过 → 任何 PASS 只能作为「需更多数据验证」候选，不是验收/写回依据。**", ""]
    for sym, r in all_res.items():
        for read_name, rd in r["reads"].items():
            L.append(f"## {sym} · read={read_name}（usable ts={rd['usable_ts']}）")
            L.append("")
            L.append("| 组合 | exit | risk | all closed/net | accepted closed/net | test accepted | folds (accepted) | be fee/边 | fills 总/test | 门禁 | fragile |")
            L.append("|---|---|---|---:|---:|---:|---|---:|---|---|---|")
            for x in rd["rows"]:
                ev = x["eval"]; g = x["gate"]; m = ev["accepted"]; t = ev["split"]["test"]
                gt = "—" if g is None else ("✅ PASS" if g["accepted"] else "❌ " + ",".join(k for k, v in g["checks"].items() if not v))
                fr = "；".join(x["fragile"]) if x["fragile"] else "—"
                L.append(f"| {x['name']} | {x['exit']} | {x['risk']} | {ev['all']['closed']} / {_fmt(ev['all']['total_r'])} | {m['closed']} / {_fmt(m['total_r'])} | {_fmt(t['total_r'])} | {[round(f['total_r'],2) for f in ev['folds']]} | {m['breakeven_fee']} | {m['closed']}/{t['closed']} | {gt} | {fr} |")
            L.append("")
    L += ["## 结论（人工解读）",
          "- 若没有任何组合 PASS：按 kill gate，当前 28 天样本下暂停参数进化；下一步应补 60–90 天多 regime 数据（需 LLM 预算，先问）或改策略逻辑/特征/周期/数据。",
          "- 若有组合 PASS：只能说明「在这 28 天 + 单仓位近似下过门禁」；仍需更多数据/多折 OOS 复核，不可直接写回/上线。",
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
    ap = argparse.ArgumentParser(description="P0-5 targeted grid pre-research (read-only, 0 LLM)")
    ap.add_argument("--symbol", default="BTCUSDT")
    ap.add_argument("--out", default=None)
    args = ap.parse_args(argv)
    cfg = load_system_config()
    data_root = os.environ.get("BINARY_STAR_DATA_ROOT") or data_root_rel()
    r = analyze(args.symbol, cfg)
    for read_name, rd in r["reads"].items():
        print(f"== {args.symbol} read={read_name}")
        for x in rd["rows"]:
            g = x["gate"]; ev = x["eval"]
            gt = "BASE" if g is None else ("PASS" if g["accepted"] else "FAIL:" + ",".join(k for k, v in g["checks"].items() if not v))
            print(f"   {x['name']:28s} all={ev['all']['total_r']:+7.2f} acc={ev['accepted']['total_r']:+7.2f} test={ev['split']['test']['total_r']:+7.2f} folds={[round(f['total_r'],2) for f in ev['folds']]} be={ev['accepted']['breakeven_fee']} fills={ev['accepted']['closed']}/{ev['split']['test']['closed']} | {gt}")
    md = render_md({args.symbol: r}, data_root, args.out)
    if not args.out:
        print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
