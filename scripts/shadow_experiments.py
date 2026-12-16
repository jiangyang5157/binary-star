#!/usr/bin/env python3
"""E0 → E3 → E1 → E2：BTC 60d shadow 结构实验（只读、0 LLM；不写 read/decision/audit/config/主数据根）。

- E0 基线拆解：accepted net → gross / fee / SL-buffer / 每笔毛 edge vs 成本；
- E3 派生数据信号诊断：OI 变化 / LS / funding 与后续 4h/8h/24h 收益相关性、分组、以及作为策略过滤的增量；
- E1 结构维度筛选（预注册 ≤10 个：target_source / 入场距离 / min_rr / allow_market / 风险宽度）；
- E2 周期/网格：30m vs 1h vs 4h（现有 30m 特征子集，0 LLM）。
用法:
    BINARY_STAR_DATA_ROOT=/tmp/bs_shadow python3 scripts/shadow_experiments.py \\
        --from 2026-10-16T08:00:00+00:00 --to 2026-12-15T08:00:00+00:00
"""
from __future__ import annotations

import argparse
import datetime as _dt
import math
import os
import random
import statistics
import sys
from dataclasses import replace
from pathlib import Path
from typing import List, Optional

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
from src.utils.path_utils import data_root_rel  # noqa: E402

from validate_costs import _run_scenario  # noqa: E402
from validate_risk_scan import _restore_strategy  # noqa: E402
from validate_rule_baseline import CachedWindows, _rule_read  # noqa: E402

DAY = 86_400_000
H = 3_600_000
FWD = {"4h": 16, "8h": 32, "24h": 96}       # micro bars (15m)


def _boot(pnls: List[float], n: int = 3000, seed: int = 7) -> dict:
    if not pnls:
        return {"n": 0, "lo": None, "hi": None, "p_positive": None}
    rng = random.Random(seed); m = len(pnls); vals = []
    for _ in range(n):
        vals.append(sum(pnls[rng.randrange(m)] for _ in range(m)))
    vals.sort()
    return {"n": m, "lo": round(vals[int(0.025 * n)], 2), "hi": round(vals[int(0.975 * n) - 1], 2),
            "p_positive": round(sum(1 for x in vals if x > 0) / n, 3)}


def _fmt(x, nd=2):
    if x is None:
        return "—"
    return f"{x:+.{nd}f}" if isinstance(x, float) else str(x)


def _exit(base, key):
    if key == "loose2":
        return replace(base, breakeven_r=2.0, trail_start_r=2.0, trail_distance_r=2.0)
    if key == "loose2_nopartial":
        return replace(base, breakeven_r=2.0, trail_start_r=2.0, trail_distance_r=2.0, partial_tp=[])
    return base


def build_contexts(sym: str, cfg: dict, ts_from: int, ts_to: int):
    cw = CachedWindows(sym, cfg)
    names = common.default_strategies(sym)
    ts_grid = common.grid_ts(sym, cfg, 2, ts_from, ts_to)
    ctxs = []
    for ts in ts_grid:
        info = feature_key_at(sym, ts, cfg)
        if info is None:
            continue
        _, _, _, fkey = info
        feat = artifacts.load_artifact("feature", sym, ts, fkey, cfg)
        w = cw.at(ts)
        if feat is None or w is None:
            continue
        raw = RawMarketData(symbol=sym, collected_at=keys.now_iso(),
                            macro=to_candles(w["macro"]), micro=to_candles(w["micro"]),
                            **derived_digest_inputs(w))
        pack = feature_pack_from_artifact(feat)
        ctx = MarketContext(symbol=sym, raw=raw, features=pack, read=_rule_read(pack, "rule_momentum"))
        fwd = to_candles(cw.fwd_bars(ts))
        d = w["derived"]
        oi_rows = d.get("open_interest") or []; ls_rows = d.get("long_short_ratio") or []; fr_rows = d.get("funding_rate") or []
        der = {
            "oi_last": float(oi_rows[-1]["open_interest"]) if oi_rows else None,
            "oi_prev": float(oi_rows[-2]["open_interest"]) if len(oi_rows) >= 2 else None,
            "oi_chg_pct": (float(oi_rows[-1]["open_interest"]) / float(oi_rows[-2]["open_interest"]) - 1.0) * 100.0 if len(oi_rows) >= 2 and float(oi_rows[-2]["open_interest"]) else None,
            "ls": float(ls_rows[-1]["long_short_ratio"]) if ls_rows else None,
            "funding": float(fr_rows[-1]["funding_rate"]) if fr_rows else None,
        }
        ref = float(w["micro"][-1]["close"])
        fwd_rets = {k: (float(fwd[n - 1].close) / ref - 1.0) if len(fwd) >= n else None for k, n in FWD.items()}
        ctxs.append({"ts": ts, "ctx": ctx, "fwd": fwd, "der": der, "macro": ctx.read.macro,
                     "ref": ref, "fwd_rets": fwd_rets})
    return cw, names, ctxs


def run_preset(ctxs, base_trend, base_range, sym, names, fill_window, fee, buf, base_policy,
               overrides: Optional[dict] = None, risk_mult: Optional[float] = None,
               exit_key: str = "base", rows_in: Optional[List[dict]] = None,
               filter_fn=None):
    """跑一个结构配置；返回 rows（与 eval_v2 兼容）与模拟结果。"""
    tcfg = dict(base_trend)
    if risk_mult is not None:
        tcfg["structural_buffer_atr"] = round(float(base_trend.get("structural_buffer_atr") or 1.25) * risk_mult, 4)
        tcfg["min_sl_atr"] = 1.0
    if overrides:
        tcfg.update(overrides)
    if rows_in is not None:
        return rows_in, None
    strats = [_restore_strategy("vp_trend", tcfg, sym)]
    if "vp_range" in names:
        strats.append(_restore_strategy("vp_range", base_range, sym))
    pol = _exit(base_policy, exit_key)
    rows = []
    for c in ctxs:
        ts, ctx, fwd = c["ts"], c["ctx"], c["fwd"]
        if filter_fn is not None and not filter_fn(c):
            rows.append({"ts": ts, "order": None, "result": None})
            continue
        chosen = arbitrate([s.evaluate(ctx) for s in strats])
        if chosen is None or chosen.order is None:
            rows.append({"ts": ts, "order": None, "result": None})
            continue
        r = _run_scenario(chosen.order, fwd, fee, buf, fill_window, pol)
        rows.append({"ts": ts, "order": {"direction": chosen.order.direction, "kind": chosen.order.kind,
                                         "entry": chosen.order.entry, "sl": chosen.order.sl,
                                         "tp": chosen.order.tp}, "result": r})
    return rows, pol


def eval_full(rows, usable_ts, fill_window, micro_ms, fee):
    e3 = eval_v2.evaluate(rows, usable_ts, fill_window, micro_ms, fee, n_folds=3)
    e4 = eval_v2.evaluate(rows, usable_ts, fill_window, micro_ms, fee, n_folds=4)
    e6 = eval_v2.evaluate(rows, usable_ts, fill_window, micro_ms, fee, n_folds=6)
    acc, _sk = eval_v2.filter_single_position(rows, fill_window, micro_ms)
    pnls = [float(r["result"]["pnl_r"]) for r in acc
            if (r.get("result") or {}).get("exit_reason") in ("tp", "sl") and r["result"].get("pnl_r") is not None]
    return e3, e4, e6, _boot(pnls), pnls


def _corr(xs, ys):
    pairs = [(x, y) for x, y in zip(xs, ys) if x is not None and y is not None]
    if len(pairs) < 5:
        return None
    xs2 = [p[0] for p in pairs]; ys2 = [p[1] for p in pairs]
    mx = sum(xs2) / len(xs2); my = sum(ys2) / len(ys2)
    num = sum((x - mx) * (y - my) for x, y in pairs)
    dx = math.sqrt(sum((x - mx) ** 2 for x in xs2)); dy = math.sqrt(sum((y - my) ** 2 for y in ys2))
    return round(num / (dx * dy), 4) if dx > 0 and dy > 0 else None


def _spearman(xs, ys):
    pairs = [(x, y) for x, y in zip(xs, ys) if x is not None and y is not None]
    if len(pairs) < 5:
        return None
    def rank(v):
        order = sorted(range(len(v)), key=lambda i: v[i])
        r = [0.0] * len(v)
        for k, i in enumerate(order):
            r[i] = k + 1
        return r
    return _corr(rank([p[0] for p in pairs]), rank([p[1] for p in pairs]))


def _bucket(rows, key, ret_key, sign_only=False):
    vals = [(r["der"][key], r["fwd_rets"][ret_key]) for r in rows if r["der"].get(key) is not None and r["fwd_rets"].get(ret_key) is not None]
    if not vals:
        return []
    if sign_only:
        groups = {"<0": [v for v in vals if v[0] < 0], ">=0": [v for v in vals if v[0] >= 0]}
    else:
        xs = sorted(v[0] for v in vals)
        qs = [xs[int(len(xs) * q)] for q in (0.25, 0.5, 0.75)]
        names = ["Q1(low)", "Q2", "Q3", "Q4(high)"]
        groups = {names[0]: [], names[1]: [], names[2]: [], names[3]: []}
        for x, y in vals:
            i = 0 if x <= qs[0] else (1 if x <= qs[1] else (2 if x <= qs[2] else 3))
            groups[names[i]].append((x, y))
    out = []
    for k, vs in groups.items():
        ys = [v[1] for v in vs]
        if not ys:
            out.append((k, len(ys), None, None, None)); continue
        out.append((k, len(ys), round(statistics.mean(ys) * 100, 3), round(sum(1 for y in ys if y > 0) / len(ys) * 100, 1), round(statistics.median(ys) * 100, 3)))
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="E0/E3/E1/E2 on 60d shadow (read-only, 0 LLM)")
    ap.add_argument("--symbol", default="BTCUSDT")
    ap.add_argument("--from", dest="ts_from", default="2026-10-16T08:00:00+00:00")
    ap.add_argument("--to", dest="ts_to", default="2026-12-15T08:00:00+00:00")
    ap.add_argument("--out-dir", default="docs/notes")
    args = ap.parse_args(argv)
    cfg = load_system_config()
    sym = common.resolve(args.symbol, cfg)
    ts_from = common.parse_ts(args.ts_from, cfg); ts_to = common.parse_ts(args.ts_to, cfg)
    cw, names, ctxs = build_contexts(sym, cfg, ts_from, ts_to)
    usable_ts = [c["ts"] for c in ctxs]
    fill_window = pending_fill_window(cfg); fee, buf = audit_cost_params(sym)
    base_policy = load_exit_policy(symbol=sym)
    base_trend = load_strategy_config("vp_trend", sym); base_range = load_strategy_config("vp_range", sym)
    now = _dt.datetime.now(_dt.timezone.utc)
    print(f"contexts={len(ctxs)} ts {keys.iso_of(ts_from)}..{keys.iso_of(ts_to)}")

    # ── E0：base + 候选的 gross / fee / buffer 拆解 ──
    base_rows, _pol = run_preset(ctxs, base_trend, base_range, sym, names, fill_window, fee, buf, base_policy)
    e3b, e4b, e6b, bootb, pnls_b = eval_full(base_rows, usable_ts, fill_window, cw.micro_ms, fee)
    # E0 场景重算（base）：live / zero-fee+buf / zero-fee no buf；同 exit policy
    acc_b, _ = eval_v2.filter_single_position(base_rows, fill_window, cw.micro_ms)
    acc_ts = {r["ts"] for r in acc_b}
    scen = {"live": 0.0, "zfb": 0.0, "zfn": 0.0}; closed_n = 0; sum_er = 0.0; rp = []
    for c in ctxs:
        if c["ts"] not in acc_ts:
            continue
        # 取 base chosen order：重新仲裁
        pass
    # 直接按 base_rows 重算：根据 order + reaction；用原始 ctx 中 chosen order 已在 base_rows，但重放需 forward；重新跑一次带场景
    strats_b = [_restore_strategy("vp_trend", base_trend, sym), _restore_strategy("vp_range", base_range, sym)]
    for c in ctxs:
        chosen = arbitrate([s.evaluate(c["ctx"]) for s in strats_b])
        if chosen is None or chosen.order is None:
            continue
        ts = c["ts"]
        # 是否 accepted：用 base_rows 中该 ts 的 order/result 判断（同一逻辑）
        row = next((r for r in base_rows if r["ts"] == ts), None)
        if row is None or row.get("order") is None:
            continue
        # 看该单是否 accepted（在 accepted 集合中）
        if ts not in acc_ts:
            continue
        r1 = _run_scenario(chosen.order, c["fwd"], fee, buf, fill_window, base_policy)
        r2 = _run_scenario(chosen.order, c["fwd"], 0.0, buf, fill_window, base_policy)
        r3 = _run_scenario(chosen.order, c["fwd"], 0.0, 0.0, fill_window, base_policy)
        if r1.get("exit_reason") in ("tp", "sl") and r1.get("pnl_r") is not None:
            scen["live"] += float(r1["pnl_r"]); scen["zfb"] += float(r2["pnl_r"]); scen["zfn"] += float(r3["pnl_r"])
            closed_n += 1
            risk = abs(chosen.order.entry - chosen.order.sl)
            if risk > 0:
                sum_er += chosen.order.entry / risk; rp.append(risk / chosen.order.entry * 100)
    e0 = {"closed": closed_n, "live": round(scen["live"], 2), "zero_fee_buf": round(scen["zfb"], 2),
          "gross_zero": round(scen["zfn"], 2), "fee_cost": round(scen["live"] - scen["zfb"], 2),
          "buffer_cost": round(scen["zfb"] - scen["zfn"], 2), "sum_er": round(sum_er, 1),
          "avg_risk_pct": round(statistics.mean(rp), 2) if rp else None,
          "fee_per_trade": round((scen["live"] - scen["zfb"]) / closed_n, 3) if closed_n else None,
          "gross_per_trade": round(scen["zfn"] / closed_n, 3) if closed_n else None,
          "be_fee": round(scen["zfb"] / (2 * sum_er), 6) if (scen["zfb"] > 0 and sum_er > 0) else None}
    e0_md = ["# E0 基线拆解（BTC 60d shadow，rule-read，0 LLM）", "",
             f"> 生成：{now.isoformat(timespec='seconds')} · data_root=`{os.environ.get('BINARY_STAR_DATA_ROOT') or data_root_rel()}` · 区间 {keys.iso_of(ts_from)}..{keys.iso_of(ts_to)} · ts={len(ctxs)}",
             "> accepted = live 单仓位过滤后的已结算单；live = fee 0.001/边 + SL buffer；zero_fee_buf = 0 费率但保留 SL buffer；gross_zero = 零费率零 buffer；fee_cost=live−zfb（近似，fee 也影响 breakeven）；buffer_cost=zfb−zfn。", "",
             "| 指标 | 值 |", "|---|---:|",
             f"| accepted closed | {e0['closed']} |", f"| accepted net（live）| **{e0['live']:+.2f}R** |",
             f"| zero-fee + SL buffer | {e0['zero_fee_buf']:+.2f}R |", f"| gross（零费率零 buffer）| {e0['gross_zero']:+.2f}R |",
             f"| fee 成本 | {e0['fee_cost']:+.2f}R（{e0['fee_per_trade']:+.3f}R/笔）|",
             f"| SL buffer 成本 | {e0['buffer_cost']:+.2f}R |",
             f"| 每笔 gross edge | {e0['gross_per_trade']:+.3f}R/笔 |", f"| avg risk% | {e0['avg_risk_pct']}% |",
             f"| Σ(entry/risk) | {e0['sum_er']} |", f"| 盈亏平衡 fee/边 | {e0['be_fee']} |", "",
             "**解读**：若每笔 gross edge 远小于 fee/笔（≈0.4–0.6R），且 zero-fee+SL buffer 仍为负 → 结构/入场没有毛 edge，微调参数无解；必须提高毛 edge 或降低单笔成本（风险宽度/换手/周期/入场质量）。", ""]
    (Path(args.out_dir) / "exp-e0-baseline.md").write_text("\n".join(e0_md) + "\n", encoding="utf-8")
    print("E0 done:", e0)

    # ── E3：派生数据信号诊断 + 过滤增量 ──
    e3 = ["# E3 派生数据信号诊断（BTC 60d shadow，0 LLM）", "",
          f"> 生成：{now.isoformat(timespec='seconds')} · ts={len(ctxs)}；forward 收益从该 ts 的 micro 收盘起算（4h/8h/24h）；OI 变化 = 最近两个小时 OI；LS=global 多空账户比；funding=最近费率。", ""]
    for rk in ("4h", "8h", "24h"):
        e3.append(f"## forward {rk}")
        e3.append("")
        e3.append("| 特征 | Pearson | Spearman | 样本 |")
        e3.append("|---|---:|---:|---:|")
        for key in ("oi_chg_pct", "ls", "funding"):
            xs = [r["der"].get(key) for r in ctxs]; ys = [r["fwd_rets"].get(rk) for r in ctxs]
            n = sum(1 for x, y in zip(xs, ys) if x is not None and y is not None)
            e3.append(f"| {key} | {_corr(xs, ys)} | {_spearman(xs, ys)} | {n} |")
        e3.append("")
    for key in ("oi_chg_pct", "ls", "funding"):
        e3.append(f"## 分组：{key}（forward 24h，单位 %）")
        e3.append("")
        e3.append("| 分组 | n | 平均收益% | 正比例% | 中位% |")
        e3.append("|---|---:|---:|---:|---:|")
        for k, n, mean, pos, med in _bucket(ctxs, key, "24h", sign_only=(key == "funding")):
            e3.append(f"| {k} | {n} | {_fmt(mean)} | {pos if pos is not None else '—'} | {_fmt(med)} |")
        e3.append("")
    # 过滤增量：base 订单按派生条件过滤
    der_by_ts = {c["ts"]: c["der"] for c in ctxs}
    ls_all = [c["der"]["ls"] for c in ctxs if c["der"].get("ls") is not None]; ls_med = statistics.median(ls_all) if ls_all else 0
    filters = [
        ("all（不过滤）", lambda d: True),
        ("OI chg < 0", lambda d: d.get("oi_chg_pct") is not None and d["oi_chg_pct"] < 0),
        ("OI chg >= 0", lambda d: d.get("oi_chg_pct") is not None and d["oi_chg_pct"] >= 0),
        ("LS < median", lambda d: d.get("ls") is not None and d["ls"] < ls_med),
        ("LS >= median", lambda d: d.get("ls") is not None and d["ls"] >= ls_med),
        ("funding < 0", lambda d: d.get("funding") is not None and d["funding"] < 0),
        ("funding >= 0", lambda d: d.get("funding") is not None and d["funding"] >= 0),
    ]
    e3 += ["## 作为过滤器的增量（base 订单按派生条件过滤；0 LLM；LS 中位=" + f"{ls_med:.4f}）", "",
           "| 过滤 | accepted closed | accepted net | test | 4 周窗 | 6 折 | gate |", "|---|---:|---:|---:|---|---|---|"]
    base_e = e3b
    for fname, fn in filters:
        rows = []
        for r in base_rows:
            city = None
            if r.get("order") is not None:
                city = der_by_ts.get(int(r["ts"]))
            if r.get("order") is None or (city is not None and fn(city)):
                rows.append(r)
            else:
                rows.append({"ts": r["ts"], "order": None, "result": None})
        ev, ev4, ev6, bb, _ = eval_full(rows, usable_ts, fill_window, cw.micro_ms, fee)
        g = eval_v2.gate_check(ev, base_e)
        gt = "PASS" if g["accepted"] else "FAIL:" + ",".join(k for k, v in g["checks"].items() if not v)
        e3.append(f"| {fname} | {ev['accepted']['closed']} | {_fmt(ev['accepted']['total_r'])} | {_fmt(ev['split']['test']['total_r'])} | {[round(f['total_r'],2) for f in ev4['folds']]} | {[round(f['total_r'],2) for f in ev6['folds']]} | {gt} |")
    e3.append("")
    e3 += ["**解读**：相关性接近 0 / 分组无单调差异 → OI/LS/funding 在 60d 30m 上无可用的简单方向信号；若过滤后仍不过门禁 → 不值得把派生数据作为简单过滤器；若有明显信号 → 设计特征/策略（E4）。", ""]
    (Path(args.out_dir) / "exp-e3-derived-signal.md").write_text("\n".join(e3) + "\n", encoding="utf-8")
    print("E3 done")

    # ── E1：结构维度筛选（预注册，≤10） ──
    presets = [
        ("base", {}, None, "base", "当前生效配置（BTC）"),
        ("target_macro", {"target_source": "macro"}, None, "base", "TP 改为 macro 大目标（高 RR/低胜率）"),
        ("max_entry_1.0", {"max_entry_distance_atr": 1.0}, None, "base", "限价单必须离现价 ≤1 ATR（更严格回踩）"),
        ("max_entry_1.5", {"max_entry_distance_atr": 1.5}, None, "base", "≤1.5 ATR"),
        ("min_rr_1.5", {"min_rr": 1.5}, None, "base", "RR 门槛 1.5"),
        ("min_rr_2.0", {"min_rr": 2.0}, None, "base", "RR 门槛 2.0"),
        ("no_market", {"allow_market": False}, None, "base", "禁止市价追单（只挂限价）"),
        ("risk1.75x", {}, 1.75, "base", "trend buffer×1.75 + min_sl_atr 1.0（降 fee_R）"),
        ("target_macro_risk1.75x", {"target_source": "macro"}, 1.75, "base", "macro 目标 + 风险×1.75"),
        ("target_macro_loose2", {"target_source": "macro"}, None, "loose2", "macro 目标 + 放宽 exit（BE2/trail2/2）"),
    ]
    e1 = ["# E1 结构维度筛选（BTC 60d shadow，rule-read，0 LLM）", "",
          f"> 生成：{now.isoformat(timespec='seconds')} · ts={len(ctxs)} · 预注册 {len(presets)} 个结构候选（不是全网格）；成本 fee 0.001/边 + SL buffer；accepted 单仓位；门禁=v2。", "",
          "| 候选 | 说明 | accepted closed/net | test | 3 折 | 4 周窗 | 6 折 | be fee/边 | gate | bootstrap CI·P(>0) |", "|---|---|---:|---:|---|---|---|---:|---|---|"]
    e1_results = {}
    for name, ov, risk, ex, note in presets:
        rows, _ = run_preset(ctxs, base_trend, base_range, sym, names, fill_window, fee, buf, base_policy,
                             overrides=ov, risk_mult=risk, exit_key=ex)
        ev, ev4, ev6, bb, _ = eval_full(rows, usable_ts, fill_window, cw.micro_ms, fee)
        g = eval_v2.gate_check(ev, base_e) if name != "base" else None
        gt = "—" if g is None else ("✅ PASS" if g["accepted"] else "❌ " + ",".join(k for k, v in g["checks"].items() if not v))
        e1_results[name] = {"rows": rows, "ev": ev, "ev4": ev4, "ev6": ev6, "gate": g, "note": note, "ov": ov, "risk": risk, "ex": ex}
        e1.append(f"| {name} | {note} | {ev['accepted']['closed']} / {_fmt(ev['accepted']['total_r'])} | {_fmt(ev['split']['test']['total_r'])} | {[round(f['total_r'],2) for f in ev['folds']]} | {[round(f['total_r'],2) for f in ev4['folds']]} | {[round(f['total_r'],2) for f in ev6['folds']]} | {ev['accepted']['breakeven_fee']} | {gt} | [{_fmt(bb['lo'])},{_fmt(bb['hi'])}]·{bb['p_positive']} |")
    e1 += ["", "**解读**：看是否有候选在 60d 上 test>0、≥2/3 折/周窗正、accepted 总/train 正、breakeven≥0.0008、bootstrap 下界>0；只有满足才值得进入独立验证（XAUT 90d/新天）；否则结构维度也不解决。", ""]
    (Path(args.out_dir) / "exp-e1-structural.md").write_text("\n".join(e1) + "\n", encoding="utf-8")
    print("E1 done")

    # ── E2：周期/网格（1h / 4h 子集；base 与 E1 最佳候选） ──
    def sub_grid(step_ms):
        return [c for c in ctxs if c["ts"] % step_ms == 0]
    # 选 E1 里 accepted net 最高的非 base 候选作为代表（即使不过门禁）
    best_name = max((k for k in e1_results if k != "base"), key=lambda k: e1_results[k]["ev"]["accepted"]["total_r"])
    best = e1_results[best_name]
    e2 = ["# E2 周期/网格实验（BTC 60d shadow，rule-read，0 LLM）", "",
          f"> 生成：{now.isoformat(timespec='seconds')} · 30m 全 ts={len(ctxs)}；1h/4h = 现有 30m 特征子集（对齐 ts；同一 rule-read/策略/成本；不重读、不重建特征）。代表候选（E1 accepted net 最高）：`{best_name}`。", "",
          "| 网格 | 候选 | accepted closed/net | test | 3 折 | 4 周窗 | 6 折 | be fee/边 | gate | bootstrap |", "|---|---|---:|---:|---|---|---|---:|---|---|"]
    for label, step_ms in (("30m", 30 * 60_000), ("1h", H), ("4h", 4 * H)):
        sub = sub_grid(step_ms); ut = [c["ts"] for c in sub]
        base_sub_rows, _ = run_preset(sub, base_trend, base_range, sym, names, fill_window, fee, buf, base_policy)
        bev, bev4, bev6, bbb, _ = eval_full(base_sub_rows, ut, fill_window, cw.micro_ms, fee)
        for cname, (ov, risk, ex, rows_src) in (("base", ({}, None, "base", None)), (best_name, (best["ov"], best["risk"], best["ex"], None))):
            rows, _ = run_preset(sub, base_trend, base_range, sym, names, fill_window, fee, buf, base_policy,
                                 overrides=ov, risk_mult=risk, exit_key=ex)
            ev, ev4, ev6, bb, _ = eval_full(rows, ut, fill_window, cw.micro_ms, fee)
            g = eval_v2.gate_check(ev, bev) if cname != "base" else None
            gt = "—" if g is None else ("✅ PASS" if g["accepted"] else "❌ " + ",".join(k for k, v in g["checks"].items() if not v))
            e2.append(f"| {label} | {cname} | {ev['accepted']['closed']} / {_fmt(ev['accepted']['total_r'])} | {_fmt(ev['split']['test']['total_r'])} | {[round(f['total_r'],2) for f in ev['folds']]} | {[round(f['total_r'],2) for f in ev4['folds']]} | {[round(f['total_r'],2) for f in ev6['folds']]} | {ev['accepted']['breakeven_fee']} | {gt} | [{_fmt(bb['lo'])},{_fmt(bb['hi'])}]·{bb['p_positive']} |")
    e2 += ["", "**解读**：若 1h/4h 相对各自 30m 的亏损显著缩小（费用/噪声拖累下降）且毛 edge 转正 → 周期是方向；若每笔仍负、总 R 只随交易数缩放 → 周期不解决；4h 样本少（~360 ts），结论仅参考。", ""]
    (Path(args.out_dir) / "exp-e2-cycle.md").write_text("\n".join(e2) + "\n", encoding="utf-8")
    print("E2 done; best E1:", best_name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
