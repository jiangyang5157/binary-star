#!/usr/bin/env python3
"""P0-5 复核：用 v2 评估层（单仓位 accepted + 3 折/70-30 + 成本后 net + 门禁）重评当前配置与
P1-0b 预研候选（只读、0 LLM；不写数据/config/patch 报告）。

用法:
    BINARY_STAR_DATA_ROOT=backtest python3 scripts/validate_v2_review.py \
        --symbols BTCUSDT,XAUTUSDT --out docs/notes/validation-p0-5-v2-review.md
"""
from __future__ import annotations

import argparse
import datetime as _dt
import os
import sys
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

from validate_risk_scan import build_presets, _restore_strategy  # noqa: E402
from validate_rule_baseline import CachedWindows  # noqa: E402
from validate_costs import _run_scenario  # noqa: E402


def analyze(sym: str, cfg: dict) -> dict:
    sym = common.resolve(sym, cfg)
    cw = CachedWindows(sym, cfg)
    fill_window = pending_fill_window(cfg)
    policy = load_exit_policy(symbol=sym)
    fee_rate, sl_buffer = audit_cost_params(sym)
    decs = latest_decisions(artifacts.list_artifacts("decision", sym, cfg))
    names = common.default_strategies(sym)
    base_trend = load_strategy_config("vp_trend", sym)
    base_range = load_strategy_config("vp_range", sym)
    contexts = []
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
        rd = market_read_from_artifact(read_art)
        ctx = MarketContext(symbol=sym, raw=raw, features=pack, read=rd)
        contexts.append((ts, ctx, to_candles(cw.fwd_bars(ts))))
    usable_ts = [c[0] for c in contexts]
    out_rows: List[dict] = []
    results: Dict[str, dict] = {}
    base_eval = None
    for name, ov, exit_pol, note in build_presets(sym, policy):
        tcfg = {**base_trend, **ov}
        strats = [_restore_strategy("vp_trend", tcfg, sym)]
        if "vp_range" in names:
            strats.append(_restore_strategy("vp_range", base_range, sym))
        rows = []
        for ts, ctx, fwd in contexts:
            actions = [s.evaluate(ctx) for s in strats]
            chosen = arbitrate(actions)
            if chosen is None or chosen.order is None:
                rows.append({"ts": ts, "order": None, "result": None})
                continue
            r = _run_scenario(chosen.order, fwd, fee_rate, sl_buffer, fill_window, exit_pol)
            rows.append({"ts": ts, "order": {
                "direction": chosen.order.direction, "kind": chosen.order.kind,
                "entry": chosen.order.entry, "sl": chosen.order.sl, "tp": chosen.order.tp},
                "result": r})
        ev = eval_v2.evaluate(rows, usable_ts, fill_window, cw.micro_ms, fee_rate)
        if name == "base":
            base_eval = ev
        gate = eval_v2.gate_check(ev, base_eval) if base_eval is not None else None
        fragile = eval_v2.fragile_reasons(ev, base_eval) if base_eval is not None else []
        results[name] = {"name": name, "note": note, "ov": ov, "eval": ev, "gate": gate,
                         "fragile": fragile}
        out_rows.append({"name": name, "ev": ev, "gate": gate, "fragile": fragile})
    return {"symbol": sym, "usable_ts": len(usable_ts), "results": results}


def _pct(x):
    return "—" if x is None else f"{100 * x:.1f}%"


def _fmt(x, nd=2):
    if x is None:
        return "—"
    return f"{x:+.{nd}f}" if isinstance(x, float) else str(x)


def render_md(all_res: Dict[str, dict], data_root: str, out_path) -> str:
    now = _dt.datetime.now(_dt.timezone.utc)
    L = ["# P0-5 v2 评估复核：当前配置 & P1-0b 候选（只读、0 LLM）", "",
         f"> 生成：{now.isoformat(timespec='seconds')} · data_root=`{data_root}` · 脚本：`scripts/validate_v2_review.py`（只读；不写 patch/config/数据）。",
         "> 评估层 v2（与 `src/pipeline/eval_v2.py` / `patch.py` 同口径）：单仓位 accepted（live loop 近似）；audit 成本口径 fee 0.001/边 + SL buffer；净 R 已含成本；gross R = net + fee_r（≈ 未扣 taker fee、仍含 SL buffer；fee 也影响 breakeven，故近似）；breakeven fee/边 = gross/(2Σentry/risk)；70/30 + 3 折；门禁（全部满足）：test net > baseline test + 1R 且 test net > 0；≥2/3 折 net>0；accepted closed 总≥15/test≥5；breakeven fee ≥0.0008/边；accepted 总 net>0 且 train net>0；train/test 不同时反向。",
         "> 注：baseline = 当前生效配置（`base` 重放；与 v2 audit 总 R 对照见下表）。候选 = 与 P1-0b 相同的 presets（固定当前 LLM read，只改 vp_trend buffer/min_sl_atr/min_rr 与 exit）。**仍为 28 天单样本探索；不构成验收/上线**。", ""]
    for sym, r in all_res.items():
        res = r["results"]
        b = res["base"]
        be = b["eval"]
        L.append(f"## {sym}（usable ts={r['usable_ts']}）")
        L.append("")
        L.append(f"**当前配置 baseline（`base` 重放）**：all closed={be['all']['closed']} net={_fmt(be['all']['total_r'])}R；**accepted** orders={be['accepted']['orders']} closed={be['accepted']['closed']}（skipped overlap {be['skipped_overlap']} 单）net **{_fmt(be['accepted']['total_r'])}R**；gross {_fmt(be['accepted']['gross_r'])}R / fee {be['accepted']['fee_r']}R / breakeven {be['accepted']['breakeven_fee']}；folds={[round(f['total_r'],2) for f in be['folds']]}。")
        L.append("")
        L.append("| 候选 | all closed/net | accepted closed/net | test accepted net | folds (accepted) | breakeven fee/边 | accepted fills 总/test | 门禁 | fragile |")
        L.append("|---|---:|---:|---:|---|---:|---|---|---|")
        for name, x in res.items():
            ev = x["eval"]; g = x["gate"]; m = ev["accepted"]; t = ev["split"]["test"]
            gate_txt = "—（baseline）" if g is None else ("✅ PASS" if g["accepted"] else "❌ " + ",".join(k for k, v in g["checks"].items() if not v))
            fr = "；".join(x["fragile"]) if x["fragile"] else "—"
            L.append(f"| {name} | {ev['all']['closed']} / {_fmt(ev['all']['total_r'])} | {m['closed']} / {_fmt(m['total_r'])} | {_fmt(t['total_r'])} | {[round(f['total_r'],2) for f in ev['folds']]} | {m['breakeven_fee']} | {m['closed']}/{t['closed']} | {gate_txt} | {fr} |")
        L.append("")
        L.append("候选说明：")
        for name, x in res.items():
            if x["ov"]:
                L.append(f"- `{name}`：{x['note']}（overrides={x['ov']}）")
            else:
                L.append(f"- `{name}`：{x['note']}")
        L.append("")
    L += ["## 结论（人工解读）",
          "- 先看 `base`：accepted（单仓位）比 all 少约一半订单/费用，但仍为负 → 当前配置在 v2 口径下不过门禁（test net、breakeven fee、folds 等不达标）。",
          "- 看 `risk2.0x_loose_exit` 等候选：若 `门禁=✅ PASS`，也只是**28 天单样本通过**；按 kill/验证流程下一步应补 60–90 天多 regime 数据（需 LLM 预算，先问）或至少更细 walk-forward 后再谈 dry-run；**不能直接写回/上线**。",
          "- 若所有候选都失败：按 kill gate 暂停参数进化，转策略逻辑/特征/周期/数据（或停）。",
          "- 本脚本只读，未改 config/数据/patch 报告；0 LLM。", ""]
    md = "\n".join(L) + "\n"
    if out_path:
        p = Path(out_path)
        if not p.is_absolute(): p = ROOT / p
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(md, encoding="utf-8")
        print(f"[written] {p}")
    return md


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="P0-5 v2 evaluation review (read-only, 0 LLM)")
    ap.add_argument("--symbols", default="BTCUSDT,XAUTUSDT")
    ap.add_argument("--out", default=None)
    args = ap.parse_args(argv)
    cfg = load_system_config()
    data_root = os.environ.get("BINARY_STAR_DATA_ROOT") or data_root_rel()
    all_res: Dict[str, dict] = {}
    for sym in [s.strip().upper() for s in args.symbols.split(",") if s.strip()]:
        r = analyze(sym, cfg)
        all_res[sym] = r
        print(f"== {sym}: base accepted net={r['results']['base']['eval']['accepted']['total_r']:+.2f}R / all={r['results']['base']['eval']['all']['total_r']:+.2f}R")
        for name, x in r["results"].items():
            g = x["gate"]
            gt = "BASE" if g is None else ("PASS" if g["accepted"] else "FAIL:" + ",".join(k for k, v in g["checks"].items() if not v))
            print(f"   {name:30s} all={x['eval']['all']['total_r']:+7.2f} acc={x['eval']['accepted']['total_r']:+7.2f} test={x['eval']['split']['test']['total_r']:+7.2f} folds={[round(f['total_r'],2) for f in x['eval']['folds']]} be={x['eval']['accepted']['breakeven_fee']} fills={x['eval']['accepted']['closed']}/{x['eval']['split']['test']['closed']} | {gt}")
    md = render_md(all_res, data_root, args.out)
    if not args.out:
        print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
