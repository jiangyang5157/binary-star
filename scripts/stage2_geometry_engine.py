#!/usr/bin/env python3
"""阶段 2（0 LLM）：借鉴 main 的确定性几何/否决/置信度，做成 profile-aware 实验引擎并评估。

模板：pullback / dle_mean_reversion / hit_and_run（主分支当前保留的 3 个；momentum/sweep/liquidity_hunt 不复活）。
方向/模板由确定性规则选（非 LLM）：chaos→hit_and_run；squeeze→dle；trend→pullback；else→dle。
几何：main Phase-1 规则（atr=macro ATR；buffer=0.75；max_entry=1.2 ATR；min_rr 1.0/1.2；chaos×0.65；
锚点=POC/HVN/LVN；目标=VAH+上方节点/ VAL+下方节点；无锚点/太远且强趋势→market+kinetic 1.0 ATR）。
评估：fee 0.001/边 + SL buffer + 单仓位 accepted；ExitPolicy 默认 vs 纯 SL/TP（exit_policy=None）；0 LLM。
"""
from __future__ import annotations

import argparse
import bisect
import collections
import json
import math
import random
import statistics
import sys
from dataclasses import asdict
from pathlib import Path
from typing import Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from src.execution.exit_policy import audit_cost_params, load_exit_policy  # noqa: E402
from src.pipeline import eval_v2  # noqa: E402
from src.pipeline.data import Candle  # noqa: E402
from src.stages.simulate import simulate_order  # noqa: E402
from src.strategies.base import LONG, SHORT, OrderPlan  # noqa: E402

from stage1_factor_gate import DATASETS, _sign, build_rows  # noqa: E402

FEE = 0.001
BUF_ATR = 0.75
MAX_ENTRY_ATR = 1.2
MIN_RR_TREND = 1.2
MIN_RR_RANGE = 1.0
CHAOS_DISCOUNT = 0.35
FILL = {"btc_29d": 8, "xaut_29d": 8, "btc_60d": 8, "btc_180d": 4, "xaut_180d": 4}
DEFAULT_EXIT = {"BTCUSDT": {"be": 1.0, "ts": 1.0, "td": 1.0, "partial": [(2.0, 0.5)]},
                "XAUTUSDT": {"be": 1.5, "ts": 1.0, "td": 1.5, "partial": [(2.0, 0.5)]}}


def _levels(s: dict) -> List[float]:
    out = []
    for k in ("poc", "vah", "val"):
        if s.get(k):
            out.append(float(s[k]))
    for n in (s.get("hvn") or []) + (s.get("lvn") or []):
        if isinstance(n, dict) and n.get("price"):
            out.append(float(n["price"]))
    return sorted({round(x, 8) for x in out if x > 0})


def snapshot(r: dict) -> dict:
    ms = r["ms"] or {}
    macro_nodes = _levels(ms)
    price = r["price"]; atr = r["atr_macro"]
    nodes = [x for x in macro_nodes if x not in (ms.get("poc"), ms.get("vah"), ms.get("val"))]
    vah, val, poc = float(ms.get("vah") or 0), float(ms.get("val") or 0), float(ms.get("poc") or 0)
    above = sorted(x for x in nodes if x > price)
    below = sorted((x for x in nodes if 0 < x < price), reverse=True)
    return {"price": price, "atr": atr, "vah": vah, "val": val, "poc": poc, "above": above, "below": below,
            "ema": r["mi"].get("ema") or {},
            "trend": float(r["mi"].get("trend_intensity") or 0.0),
            "vol_exp": float(r["mi"].get("volatility_expansion_index") or 1.0),
            "cvd": float(r["cvd"]), "ret1": r["ret1"], "reg": r["reg"]}


def min_rr(s: dict) -> float:
    base = MIN_RR_TREND if abs(s["trend"]) >= 0.2 else MIN_RR_RANGE
    if s["reg"].get("IS_CHAOS"):
        base *= (1 - CHAOS_DISCOUNT)
    return base


def targets(direction: str, s: dict) -> List[float]:
    p = s["price"]
    if direction == "BULLISH":
        return sorted(v for v in ([s["vah"]] + s["above"]) if v > p)
    return sorted((v for v in ([s["val"]] + s["below"]) if 0 < v < p), reverse=True)


def anchors(direction: str, s: dict) -> List[float]:
    p = s["price"]
    if direction == "BULLISH":
        return sorted([v for v in ([s["poc"]] + s["below"]) if 0 < v < p], reverse=True)
    return sorted([v for v in ([s["poc"]] + s["above"]) if v > p])


def finalize(direction: str, template: str, entry: float, tp: float, sl: float, s: dict,
             ref: str = "") -> Tuple[Optional[dict], Optional[str]]:
    p, atr = s["price"], s["atr"]
    if atr <= 0 or not all(math.isfinite(x) and x > 0 for x in (entry, tp, sl)):
        return None, "non_finite"
    if direction == "BULLISH":
        phys = entry <= p and tp > entry and sl < entry; risk = entry - sl; reward = tp - entry
    else:
        phys = entry >= p and tp < entry and sl > entry; risk = sl - entry; reward = entry - tp
    if not phys:
        return None, "order_physics"
    if risk <= 0:
        return None, "zero_risk"
    if abs(entry - p) / atr > MAX_ENTRY_ATR:
        return None, "too_far"
    rr = reward / risk
    if rr < min_rr(s):
        return None, "rr_low"
    return {"direction": LONG if direction == "BULLISH" else SHORT,
            "kind": "market" if ref.startswith("market") else "limit",
            "entry": round(entry, 6), "sl": round(sl, 6), "tp": round(tp, 6)}, None


def kinetic(direction: str, template: str, tgts: List[float], s: dict) -> Tuple[Optional[dict], Optional[str]]:
    p, atr = s["price"], s["atr"]
    stop = p - max(1.0, BUF_ATR) * atr if direction == "BULLISH" else p + max(1.0, BUF_ATR) * atr
    return finalize(direction, template, p, tgts[0], stop, s, "market entry + kinetic shield")


def geometry(direction: str, template: str, s: dict) -> Tuple[Optional[dict], Optional[str]]:
    tgts = targets(direction, s)
    if not tgts:
        return None, "no_target"
    strong = abs(s["trend"]) >= 0.4
    if template == "hit_and_run":
        return kinetic(direction, template, tgts, s)
    anc = anchors(direction, s)
    if not anc or abs(anc[0] - s["price"]) / s["atr"] > MAX_ENTRY_ATR:
        if strong:
            return kinetic(direction, template, tgts, s)
        return None, ("no_anchor" if not anc else "too_far")
    entry = anc[0]
    stop = entry - BUF_ATR * s["atr"] if direction == "BULLISH" else entry + BUF_ATR * s["atr"]
    return finalize(direction, template, entry, tgts[0], stop, s, "pullback/mean-reversion at anchor")


def choose(s: dict) -> Tuple[Optional[str], Optional[str]]:
    p = s["price"]; reg = s["reg"]
    if reg.get("IS_CHAOS"):
        d = _sign(s["cvd"]) or _sign(s["ret1"])
        return ("hit_and_run", "BULLISH" if d and d > 0 else ("BEARISH" if d and d < 0 else None))
    poc = s["poc"]
    if not poc:
        return None, None
    if reg.get("IS_SQUEEZING"):
        return "dle_mean_reversion", ("BULLISH" if p < poc else ("BEARISH" if p > poc else None))
    if reg.get("IS_TREND") or reg.get("IS_TREND_STRONG"):
        d = _sign(s["trend"])
        if d is None:
            e = s.get("ema") or {}
            d = _sign((e.get("9") or 0) - (e.get("50") or 0))
        return "pullback", ("BULLISH" if d and d > 0 else ("BEARISH" if d and d < 0 else None))
    return "dle_mean_reversion", ("BULLISH" if p < poc else ("BEARISH" if p > poc else None))


def _boot(pnls, n=2000, seed=7):
    if not pnls:
        return {"lo": None, "hi": None, "p": None}
    rng = random.Random(seed); m = len(pnls); vals = []
    for _ in range(n):
        vals.append(sum(pnls[rng.randrange(m)] for _ in range(m)))
    vals.sort()
    return {"lo": round(vals[int(0.025 * n)], 2), "hi": round(vals[int(0.975 * n) - 1], 2), "p": round(sum(1 for x in vals if x > 0) / n, 3)}


def weekly(acc, t0, t1, k=4):
    out = []
    for i in range(k):
        lo = t0 + i * (t1 - t0 + 1) // k; hi = t0 + (i + 1) * (t1 - t0 + 1) // k if i < k - 1 else t1 + 1
        out.append(round(sum(float(r["result"]["pnl_r"]) for r in acc if lo <= r["ts"] < hi
                            and (r.get("result") or {}).get("exit_reason") in ("tp", "sl") and r["result"].get("pnl_r") is not None), 2))
    return out


def run_ds(ds: dict) -> dict:
    rows0, q, closes, mb = build_rows(ds)
    if not rows0:
        return {}
    sym = ds["sym"]; fill = FILL.get(ds["key"], 8); m_idx = {b["t"]: i for i, b in enumerate(mb)}
    policy = load_exit_policy(symbol=sym); fee, buf = audit_cost_params(sym)
    res = {"name": ds["name"], "ts": len(rows0), "variants": {}}
    # direction accuracy of deterministic template choice
    for vname, pol in (("exit_policy", policy), ("static_sl_tp", None)):
        order_rows = []; reasons = collections.Counter(); tpls = collections.Counter(); tpl_closed = collections.defaultdict(list)
        dacc = {"4h": [0, 0], "24h": [0, 0]}
        for r in rows0:
            s = snapshot(r)
            tpl, dr = choose(s)
            if tpl is None or dr is None:
                order_rows.append({"ts": r["ts"], "order": None, "result": None}); reasons["no_template_dir"] += 1; continue
            tpls[tpl] += 1
            for h in (4, 24):
                ret = r["fwd"].get(h)
                if ret is not None:
                    dacc[f"{h}h"][1] += 1
                    if (ret > 0) == (dr == "BULLISH"):
                        dacc[f"{h}h"][0] += 1
            g, why = geometry(dr, tpl, s)
            if g is None:
                reasons[why or "reject"] += 1; order_rows.append({"ts": r["ts"], "order": None, "result": None}); continue
            i = m_idx[r["ts"]]
            fwd = mb[i + 1:i + 1 + 600]
            cds = [Candle(open_time=b["t"], open=b["o"], high=b["h"], low=b["l"], close=b["c"], volume=b["qv"] or 0.0,
                          close_time=b["t"] + (900_000 if ds["micro"] == "15m" else 3_600_000)) for b in fwd]
            o = OrderPlan(direction=g["direction"], kind=g["kind"], entry=g["entry"], sl=g["sl"], tp=g["tp"])
            rr = simulate_order(o, cds, fee, fill, exit_policy=pol, sl_slippage_buffer=buf)
            order_rows.append({"ts": r["ts"], "order": g, "result": asdict(rr), "tpl": tpl})
            if rr.exit_reason in ("tp", "sl") and rr.pnl_r is not None:
                tpl_closed[tpl].append(float(rr.pnl_r))
        ev = eval_v2.evaluate(order_rows, [r["ts"] for r in rows0], fill, 900_000 if ds["micro"] == "15m" else 3_600_000, fee, n_folds=3)
        acc, sk = eval_v2.filter_single_position(order_rows, fill, 900_000 if ds["micro"] == "15m" else 3_600_000)
        pnls = [float(r["result"]["pnl_r"]) for r in acc if (r.get("result") or {}).get("exit_reason") in ("tp", "sl") and r["result"].get("pnl_r") is not None]
        bb = _boot(pnls)
        t0, t1 = rows0[0]["ts"], rows0[-1]["ts"]
        wk = weekly(acc, t0, t1)
        zero = eval_v2.evaluate([], [r["ts"] for r in rows0], fill, 900_000 if ds["micro"] == "15m" else 3_600_000, fee, n_folds=3)
        gate = eval_v2.gate_check(ev, zero)
        a = ev["accepted"]; test = ev["split"]["test"]; train = ev["split"]["train"]
        res["variants"][vname] = {
            "ev": ev, "acc": acc, "reasons": dict(reasons), "tpls": dict(tpls),
            "tpl_closed": {k: (len(v), round(sum(v), 2)) for k, v in tpl_closed.items()},
            "dacc": {h: (a / b if b else None, a, b) for h, (a, b) in dacc.items()},
            "boot": bb, "weekly": wk, "gate": gate,
            "summary": {"orders": a["orders"], "closed": a["closed"], "net": a["total_r"], "gross": a["gross_r"], "fee": a["fee_r"],
                        "win": a["win_rate"], "tp": a["tp"], "sl": a["sl"], "no_fill": a["no_fill"], "open": a["open"],
                        "test": test["total_r"], "test_closed": test["closed"], "train": train["total_r"],
                        "folds": [round(f["total_r"], 2) for f in ev["folds"]],
                        "weekly": wk, "boot": bb, "gate": gate["accepted"], "gate_checks": gate["checks"]},
        }
    return res


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="docs/notes/exp-stage2-geometry-engine.md")
    args = ap.parse_args(argv)
    L = ["# 阶段 2：确定性模板/几何/否决/置信度引擎（0 LLM、只读评估）", "",
         "> 2026-12-17 · `scripts/stage2_geometry_engine.py`。借鉴 main Phase-1：模板 pullback/dle_mean_reversion/hit_and_run（momentum/sweep/liquidity_hunt 不复活）；几何：atr=macro ATR、buffer=0.75、max_entry=1.2 ATR、min_rr 1.0/1.2、chaos×0.65、锚点=POC/HVN/LVN、目标=VAH/上方节点或 VAL/下方节点、无锚点/太远且强趋势→market+kinetic 1.0 ATR。",
         "> 方向/模板由**确定性规则**选（非 LLM）：chaos→hit_and_run；squeeze→dle；trend→pullback；else→dle；pullback 方向=trend intensity 符号；dle=向 POC 反向；hit_and_run=CVD/bar 方向。无 LLM、未改旧策略/产物；只读 shadow。", "",
         "> 注意：我们 liquidations 为空，无清算簇（主分支 hit_and_run 的簇入口退化为 kinetic）；无 LLM 分类器；本阶段只测「确定性规则方向 + 主分支式几何/exit」是否有毛 edge。", ""]
    for ds in DATASETS:
        if not Path(ds["root"], ds["sym"], "feature").is_dir():
            continue
        try:
            r = run_ds(ds)
        except Exception as e:  # noqa: BLE001
            L += [f"## {ds['name']}\n\n> 运行失败：{e}\n"]; continue
        if not r:
            continue
        L += [f"## {r['name']}", ""]
        for vname, v in r["variants"].items():
            s = v["summary"]
            L += [f"### {vname}", "",
                  f"- orders/closed: {s['orders']}/{s['closed']} · **net {s['net']:+.2f}R** · gross {s['gross']:+.2f} / fee {s['fee']:+.2f} · win {((s['win'] or 0)*100):.1f}% · TP/SL/no_fill/open {s['tp']}/{s['sl']}/{s['no_fill']}/{s['open']}",
                  f"- train/test: {s['train']:+.2f} / **{s['test']:+.2f}**（test closed {s['test_closed']}）· 3 折 {s['folds']} · 4 周窗 {v['weekly']}",
                  f"- bootstrap: [{s['boot']['lo']},{s['boot']['hi']}] P(>0)={s['boot']['p']} · 零基线门禁: {'PASS' if s['gate'] else 'FAIL'}（过 {[k for k, x in s['gate_checks'].items() if x]}；不过 {[k for k, x in s['gate_checks'].items() if not x]}）",
                  f"- 方向正确率（模板方向）：4h {((v['dacc']['4h'][0] or 0)*100):.1f}% ({v['dacc']['4h'][1]}) · 24h {((v['dacc']['24h'][0] or 0)*100):.1f}% ({v['dacc']['24h'][1]})",
                  f"- 模板触发: {v['tpls']} · 已平仓 per template: {v['tpl_closed']}",
                  f"- 拒绝原因: {v['reasons']}", ""]
    Path(args.out).write_text("\n".join(L) + "\n", encoding="utf-8")
    print("written", args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
