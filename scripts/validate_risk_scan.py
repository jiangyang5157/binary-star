#!/usr/bin/env python3
"""探索性 P1-0b：风险宽度 / min_rr × exit 扫描（只读、0 LLM；不改配置/不写数据）。

问题（承接 P0-1/P0-2/P0-3）：
- fee_R = 2·fee·entry/risk；当前 avg risk 仅 0.32–0.68% 价格 → 0.1%/边 ≈ 0.37–0.77R/笔；
- P0-2：BTC moved 止损 75/102，SL 后 24h 回 TP 66.7% → 保护性/追踪止损过紧；
- P1-0a：放宽/关闭 BE/trail 明显改善 BTC 净 R（−48.95 → −27.11R；单仓位近似 −22.19 → −0.83R）。
本脚本：固定当前 LLM read，仅改**策略风险参数**（structural_buffer_atr / min_sl_atr / min_rr）与 **exit policy**，
用当前订单生成逻辑重算 → 仲裁 → 成本后重放；比较 gross/net、单仓位近似、train/test、fee/risk 结构。
探索性预研（28 天单样本；不构成验收）。
"""
from __future__ import annotations

import argparse
import bisect
import datetime as _dt
import os
import sys
from dataclasses import replace
from pathlib import Path
from typing import Dict, List, Optional

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = Path(__file__).resolve().parent
for p in (str(ROOT), str(SCRIPTS)):
    if p not in sys.path:
        sys.path.insert(0, p)

from src.execution.exit_policy import load_exit_policy, pending_fill_window  # noqa: E402
from src.pipeline.arbitrate import arbitrate  # noqa: E402
from src.pipeline.data import RawMarketData, load_system_config  # noqa: E402
from src.pipeline.symbol_config import load_symbol_config  # noqa: E402
from src.stages import common  # noqa: E402
from src.stages.audit import latest_decisions  # noqa: E402
from src.stages.feature import feature_pack_from_artifact  # noqa: E402
from src.stages.read import market_read_from_artifact  # noqa: E402
from src.store import artifacts, keys  # noqa: E402
from src.store.history import derived_digest_inputs, load_klines, to_candles  # noqa: E402
from src.strategies.base import MarketContext, load_strategy_config, load_strategies  # noqa: E402
from src.store.history import window_at  # noqa: E402
from src.utils.path_utils import data_root_rel  # noqa: E402

from validate_costs import FEE_LIVE, _run_scenario  # noqa: E402


def _restore_strategy(name: str, cfg: dict, symbol: str):
    """按 override 后的 cfg 构造策略（不走文件；等价 load_strategy 的类实例化）。"""
    import importlib
    mod = importlib.import_module(f"src.strategies.{name}.strategy")
    cls = getattr(mod, "Strategy")
    st = cls(cfg)
    st.version = "scan"
    return st


def build_presets(sym: str, base_exit):
    tcfg = load_strategy_config("vp_trend", sym)
    buf = float(tcfg.get("structural_buffer_atr") or 1.25)
    min_rr = float(tcfg.get("min_rr") or 1.0)
    loose = replace(base_exit, breakeven_r=2.0, trail_start_r=2.0, trail_distance_r=2.0)
    def trend_ov(buf_mult=None, min_sl=None, min_rr_v=None, extras=None):
        ov = {}
        if buf_mult is not None:
            ov["structural_buffer_atr"] = round(buf * buf_mult, 4)
        if min_sl is not None:
            ov["min_sl_atr"] = min_sl
        if min_rr_v is not None:
            ov["min_rr"] = min_rr_v
        if extras:
            ov.update(extras)
        return ov
    return [
        # name, trend overrides, exit policy, 说明
        ("base", {}, base_exit, "当前生效配置（应复现 P0-1 live R）"),
        ("loose_exit_2_2_2", {}, loose, "只放宽 exit：BE 2.0 / trail.start 2.0 / trail.dist 2.0"),
        ("risk1.5x", trend_ov(1.5, 1.0), base_exit, "trend 止损缓冲×1.5、min_sl_atr 1.0"),
        ("risk2.0x", trend_ov(2.0, 1.0), base_exit, "trend 止损缓冲×2.0、min_sl_atr 1.0"),
        ("risk1.5x_minrr1.5", trend_ov(1.5, 1.0, max(min_rr, 1.5)), base_exit, "×1.5 + min_rr≥1.5"),
        ("risk2.0x_minrr2.0", trend_ov(2.0, 1.0, max(min_rr, 2.0)), base_exit, "×2.0 + min_rr≥2.0"),
        ("risk1.5x_loose_exit", trend_ov(1.5, 1.0), loose, "×1.5 + 放宽 exit"),
        ("risk2.0x_loose_exit", trend_ov(2.0, 1.0), loose, "×2.0 + 放宽 exit"),
        ("risk2.0x_minrr2_loose_exit", trend_ov(2.0, 1.0, max(min_rr, 2.0)), loose, "×2.0 + min_rr≥2 + 放宽 exit"),
    ]


def analyze_symbol(sym: str, cfg: dict) -> dict:
    sym = common.resolve(sym, cfg)
    micro_iv = cfg["data"]["timeframes"]["micro"]["interval"]
    micro_ms = common.micro_ms_of(cfg)
    bars = load_klines(sym, micro_iv, cfg)
    bar_ts = [int(b["open_time"]) for b in bars]
    policy = load_exit_policy(symbol=sym)
    fill_window = pending_fill_window(cfg)
    sl_buffer = float(load_symbol_config(sym).get("sl_slippage_buffer", 0.0) or 0.0)
    ep_hash = keys.exit_policy_hash(sym)
    decs = latest_decisions(artifacts.list_artifacts("decision", sym, cfg))
    names = common.default_strategies(sym)
    # 预载每个 ts 的 context（feature/read/raw；当前 LLM read 固定不变）
    contexts = []
    for d in decs:
        ts = int(d["ts"])
        feat = artifacts.load_artifact("feature", sym, ts, d.get("feature_key") or "", cfg)
        read_art = artifacts.load_artifact("read", sym, ts, d.get("read_key") or "", cfg)
        w = window_at(sym, ts, cfg)
        if feat is None or read_art is None or w is None:
            continue
        raw = RawMarketData(symbol=sym, collected_at=keys.now_iso(),
                            macro=to_candles(w["macro"]), micro=to_candles(w["micro"]),
                            **derived_digest_inputs(w))
        pack = feature_pack_from_artifact(feat)
        rd = market_read_from_artifact(read_art)
        ctx = MarketContext(symbol=sym, raw=raw, features=pack, read=rd)
        fwd = to_candles(bars[bisect.bisect_left(bar_ts, ts + micro_ms):])
        contexts.append((ts, ctx, fwd))
    dec_ts = [c[0] for c in contexts]
    split_ts = dec_ts[max(0, int(len(dec_ts) * 0.7) - 1)] if dec_ts else 0
    base_trend = load_strategy_config("vp_trend", sym)
    base_range = load_strategy_config("vp_range", sym)
    rows = []
    for name, ov, exit_pol, note in build_presets(sym, policy):
        tcfg = {**base_trend, **ov}
        strats = [_restore_strategy("vp_trend", tcfg, sym)]
        if "vp_range" in names:
            strats.append(_restore_strategy("vp_range", base_range, sym))
        orders = []
        sum_er = 0.0
        risk_pcts = []
        for ts, ctx, fwd in contexts:
            actions = [s.evaluate(ctx) for s in strats]
            chosen = arbitrate(actions)
            if chosen is None or chosen.order is None:
                continue
            order = chosen.order
            risk = abs(order.entry - order.sl)
            rl = _run_scenario(order, fwd, FEE_LIVE, sl_buffer, fill_window, exit_pol)
            r0 = _run_scenario(order, fwd, 0.0, 0.0, fill_window, exit_pol)
            rb = _run_scenario(order, fwd, 0.0, sl_buffer, fill_window, exit_pol)
            reason = rl.get("exit_reason")
            if reason == "no_fill":
                busy = ts + fill_window * micro_ms
            elif reason in ("tp", "sl") and rl.get("bars_to_fill") is not None and rl.get("bars_held") is not None:
                busy = ts + micro_ms * (1 + int(rl["bars_to_fill"]) + int(rl["bars_held"]))
            else:
                busy = ts + micro_ms
            if reason in ("tp", "sl") and order.entry > 0:
                sum_er += order.entry / risk if risk > 0 else 0.0
                risk_pcts.append(risk / order.entry * 100.0)
            orders.append({"ts": ts, "reason": reason, "net": rl.get("pnl_r"), "gross": r0.get("pnl_r"),
                           "gross_buf": rb.get("pnl_r"), "busy": busy, "strategy": chosen.strategy_id,
                           "risk_pct": (risk / order.entry * 100.0) if order.entry else None})
        acc, skipped, busy = [], [], 0
        for o in sorted(orders, key=lambda x: x["ts"]):
            if o["ts"] < busy:
                skipped.append(o)
            else:
                acc.append(o); busy = max(busy, o["busy"])
        cl = [o for o in orders if o["reason"] in ("tp", "sl") and o["net"] is not None]
        acc_cl = [o for o in acc if o["reason"] in ("tp", "sl") and o["net"] is not None]
        test_cl = [o for o in cl if o["ts"] > split_ts]
        train_cl = [o for o in cl if o["ts"] <= split_ts]
        def s(rows, k="net"):
            return round(sum(float(o[k]) for o in rows if o.get(k) is not None), 3) if rows else 0.0
        gbuf = s(cl, "gross_buf")
        be_fee = round(gbuf / (2 * sum_er), 5) if (gbuf > 0 and sum_er > 0) else None
        strat_mix = {}
        for o in cl:
            d = strat_mix.setdefault(o.get("strategy") or "?", {"closed": 0, "net_r": 0.0, "risk": []})
            d["closed"] += 1
            d["net_r"] += float(o["net"] or 0)
            if o.get("risk_pct") is not None:
                d["risk"].append(o["risk_pct"])
        strat_mix = {k: {"closed": v["closed"], "net_r": round(v["net_r"], 2),
                         "avg_risk_pct": round(sum(v["risk"]) / len(v["risk"]), 2) if v["risk"] else None}
                     for k, v in strat_mix.items()}
        rows.append({
            "name": name, "note": note, "ov": ov, "strategy_mix": strat_mix,
            "orders": len(orders), "closed": len(cl),
            "tp": sum(1 for o in cl if o["reason"] == "tp"), "sl": sum(1 for o in cl if o["reason"] == "sl"),
            "no_fill": sum(1 for o in orders if o["reason"] == "no_fill"),
            "wins": sum(1 for o in cl if (o["net"] or 0) > 0),
            "gross_r": s(cl, "gross"), "net_r": s(cl, "net"),
            "train_r": s(train_cl, "net"), "test_r": s(test_cl, "net"),
            "avg_net": round(s(cl, "net") / len(cl), 3) if cl else None,
            "acc": len(acc), "acc_net_r": s(acc_cl, "net"),
            "avg_risk_pct": round(sum(risk_pcts) / len(risk_pcts), 2) if risk_pcts else None,
            "avg_fee_r": round(2 * FEE_LIVE * sum_er / len(cl), 3) if cl else None,
            "be_fee": be_fee,
        })
    return {"symbol": sym, "rows": rows, "base_exit": {"be": policy.breakeven_r, "st": policy.trail_start_r,
                                                        "dist": policy.trail_distance_r}}


def render_md(results: Dict[str, dict], data_root: str, out_path: Optional[str]) -> str:
    now = _dt.datetime.now(_dt.timezone.utc)
    L = ["# P1-0b 探索：风险宽度 / min_rr × exit 扫描（只读预研，0 LLM）", "",
         f"> 生成：{now.isoformat(timespec='seconds')} · data_root=`{data_root}` · 脚本：`scripts/validate_risk_scan.py`（只读；不改 config/数据/audit）。",
         "> 固定当前 LLM read；改 vp_trend 的 `structural_buffer_atr`（倍数）/ `min_sl_atr` / `min_rr` 与 exit policy；重算策略 action → 仲裁 → 成本后重放（fee 0.001/边 + SL buffer；不做合约无 funding）。",
         "> net R=主口径；gross=零费率无 buffer 同 exit；acc=live 单仓位近似；avg fee_R=2·fee·entry/risk 均值；be_fee=盈亏平衡每边费率（gross_buf/(2Σentry/risk)，若 >0）。探索性（28 天单样本，未多折），不构成验收。", ""]
    for sym, r in results.items():
        e = r["base_exit"]
        L.append(f"## {sym}（当前 exit：BE {e['be']} / trail.start {e['st']} / dist {e['dist']}）")
        L.append("")
        L.append("| 方案 | orders | closed | TP/SL | 胜率 | gross R | **net R** | train/test net | acc 单仓位 net | avg risk% | avg fee_R | 盈亏平衡 fee/边 | closed 按策略 (net R / risk%) |")
        L.append("|---|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---|")
        for x in r["rows"]:
            wr = f"{100.0*x['wins']/x['closed']:.1f}%" if x["closed"] else "—"
            be = f"{x['be_fee']*100:.3f}%" if x.get("be_fee") is not None else "—"
            mix = "；".join(f"{k}: {v['closed']}单 {v['net_r']:+.2f}R {v['avg_risk_pct']}%" for k, v in x.get("strategy_mix", {}).items()) or "—"
            L.append(f"| {x['name']} | {x['orders']} | {x['closed']} | {x['tp']}/{x['sl']} | {wr} | {x['gross_r']:+.2f} | **{x['net_r']:+.2f}** | {x['train_r']:+.2f} / {x['test_r']:+.2f} | {x['acc_net_r']:+.2f}（{x['acc']} 单） | {x['avg_risk_pct'] if x['avg_risk_pct'] is not None else '—'} | {x['avg_fee_r'] if x['avg_fee_r'] is not None else '—'} | {be} | {mix} |")
        L.append("")
        L.append("说明：")
        for x in r["rows"]:
            ov = x["ov"]
            L.append(f"- `{x['name']}`：{x['note']}" + (f"；overrides={ov}" if ov else ""))
        L.append("")
    L += ["## 结论（人工解读；自动数字见上表）",
          "- 若 `risk×1.5/2.0` 把 avg risk% 拉高、avg fee_R 降低，同时 gross R 不塌 → 成本结构改善，值得进 v2 搜索空间（需配合多折/更多数据验证）。",
          "- 若 `loose_exit` + 风险宽度组合仍 `net R` 深负 → 入场/毛 edge 不足是主因，调参无法解决，应转向策略/特征/周期/数据或停。",
          "- 若某个组合只在 train 好、test 差或只在单仓位近似下接近 0 → 不要据此上线；仅作为 v2 搜索方向 + kill gate 依据。",
          "- 本脚本只读，未改任何配置/数据/audit。", ""]
    md = "\n".join(L) + "\n"
    if out_path:
        p = Path(out_path)
        if not p.is_absolute(): p = ROOT / p
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(md, encoding="utf-8")
        print(f"[written] {p}")
    return md


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Exploratory risk-width × exit scan (read-only, 0 LLM)")
    ap.add_argument("--symbols", default="BTCUSDT,XAUTUSDT")
    ap.add_argument("--out", default=None)
    args = ap.parse_args(argv)
    cfg = load_system_config()
    data_root = os.environ.get("BINARY_STAR_DATA_ROOT") or data_root_rel()
    results = {}
    for sym in [s.strip().upper() for s in args.symbols.split(",") if s.strip()]:
        r = analyze_symbol(sym, cfg)
        results[sym] = r
        print(f"== {sym} base exit be={r['base_exit']['be']} st={r['base_exit']['st']} dist={r['base_exit']['dist']}")
        for x in r["rows"]:
            print(f"   {x['name']:30s} orders={x['orders']:3d} closed={x['closed']:3d} gross={x['gross_r']:+7.2f} net={x['net_r']:+7.2f} train={x['train_r']:+7.2f} test={x['test_r']:+7.2f} acc={x['acc_net_r']:+7.2f} risk%={x['avg_risk_pct']} feeR={x['avg_fee_r']} be={x['be_fee']}")
    md = render_md(results, data_root, args.out)
    if not args.out: print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
