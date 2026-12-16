#!/usr/bin/env python3
"""阶段 3（小预算 LLM classifier）：仅在 Sniper gate WAKE 事件上调 LLM 分类器（direction/template/thesis，不碰价格），
再由阶段 2 确定性几何/veto 计算订单并模拟评估；对比同事件「确定性规则方向」基线。

事件：阶段 1 的 G9（sparse 因子、top10% confluence、act>=2）在 BTC 180d 与 XAUT 180d 上的 WAKE。
模型：deepseek-flash，temperature 0（同 main classifier），JSON；prompt = classifier_master + brief + snapshot。
"""
from __future__ import annotations

import argparse
import bisect
import collections
import json
import math
import os
import random
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from stage1_factor_gate import DATASETS, SPARSE, _q, _sign, build_rows, factor_signals, gate  # noqa: E402
from stage2_geometry_engine import FILL, choose, geometry, snapshot  # noqa: E402

from src.pipeline import eval_v2  # noqa: E402
from src.pipeline.data import Candle  # noqa: E402
from src.execution.exit_policy import audit_cost_params, load_exit_policy  # noqa: E402
from src.stages.simulate import simulate_order  # noqa: E402
from src.strategies.base import OrderPlan  # noqa: E402

HERE = Path(__file__).resolve().parents[1]
MASTER = (HERE / "config/prompts/classifier_master.md").read_text(encoding="utf-8")
BRIEF = (HERE / "config/prompts/classifier_brief_sniper.md").read_text(encoding="utf-8")
EVENT_DS = {"btc_180d", "xaut_180d"}
FEE = 0.001


def _bars(root: str, sym: str, tf: str) -> List[dict]:
    rows = []
    for line in open(f"{root}/{sym}/history/{tf}.jsonl", encoding="utf-8"):
        b = json.loads(line)
        rows.append({"t": int(b["open_time"]), "o": float(b["open"]), "h": float(b["high"]), "l": float(b["low"]),
                     "c": float(b["close"]), "v": float(b.get("volume") or 0.0)})
    rows.sort(key=lambda x: x["t"]); return rows


def build_snapshot(r: dict, ds: dict, gate_info: dict, mb: List[dict], macb: List[dict]) -> dict:
    reg = r["reg"]; ms = r["ms"] or {}; mic = r["mic"] or {}; mss = mic.get("structure") or {}
    mi = r["mi"]; mii = r["mii"]
    ts = r["ts"]; i = bisect.bisect_right([b["t"] for b in mb], ts) - 1
    j = bisect.bisect_right([b["t"] for b in macb], ts) - 1
    bars_micro = [[b["t"], b["o"], b["h"], b["l"], b["c"], b.get("v", b.get("qv", 0.0))] for b in mb[max(0, i - 7):i + 1]]
    bars_macro = [[b["t"], b["o"], b["h"], b["l"], b["c"], b["v"]] for b in macb[max(0, j - 5):j + 1]]
    d = r["derived"] or {}
    return {
        "symbol": ds["sym"], "ts": ts, "current_price": r["price"],
        "atr_macro": r["atr_macro"], "atr_micro": r["atr_micro"],
        "macro_structure": {"poc": ms.get("poc"), "vah": ms.get("vah"), "val": ms.get("val"),
                            "hvn": [n.get("price") for n in (ms.get("hvn") or []) if isinstance(n, dict)],
                            "lvn": [n.get("price") for n in (ms.get("lvn") or []) if isinstance(n, dict)]},
        "micro_structure": {"poc": mss.get("poc"), "vah": mss.get("vah"), "val": mss.get("val"),
                            "hvn": [n.get("price") for n in (mss.get("hvn") or []) if isinstance(n, dict)],
                            "lvn": [n.get("price") for n in (mss.get("lvn") or []) if isinstance(n, dict)]},
        "indicators": {"ema9": mi.get("ema", {}).get("9"), "ema21": mi.get("ema", {}).get("21"), "ema50": mi.get("ema", {}).get("50"),
                       "rsi14": mii.get("rsi"), "trend_intensity": mi.get("trend_intensity"),
                       "volatility_expansion_index": mi.get("volatility_expansion_index"),
                       "volatility_intensity": mi.get("volatility_intensity"),
                       "cvd_intensity_ratio": mii.get("cvd_intensity_ratio"),
                       "volume_participation_ratio": mi.get("volume_participation_ratio"),
                       "cvd_divergence": mi.get("cvd_divergence"), "squeeze_factor": mi.get("squeeze_factor")},
        "regime_states": {k: True for k, v in reg.items() if v},
        "derived": {"open_interest": (d.get("open_interest") or {}).get("last"),
                    "oi_delta_pct": (d.get("open_interest") or {}).get("delta_pct"),
                    "long_short_ratio": (d.get("long_short_ratio") or {}).get("last"),
                    "funding_rate": (d.get("funding_rate") or {}).get("last")},
        "recent_bars_macro": bars_macro, "recent_bars_micro": bars_micro,
        "gate": gate_info,
    }


def call_llm(prompt: str, model: str) -> Tuple[str, Optional[dict], Optional[dict], str]:
    from src.pipeline.data import load_system_config
    from src.pipeline.read import _build_client
    cfg = load_system_config() if not hasattr(call_llm, "_cfg") else call_llm._cfg
    call_llm._cfg = cfg
    client = _build_client(cfg)
    last = ""
    for attempt in range(3):
        try:
            client.begin_session(system_instruction=None, visual_parts=None, model=model)
            try:
                resp = client.generate_content(model=model, contents=[{"role": "user", "text": prompt}],
                                               temperature=0.0, response_json=True)
            finally:
                client.end_session()
            raw = (resp.text or "").strip()
            u = getattr(resp, "usage", None)
            usage = None
            if u is not None:
                usage = {"in": getattr(u, "prompt_token_count", None), "out": getattr(u, "candidates_token_count", None),
                         "total": getattr(u, "total_token_count", None)}
            if raw:
                return raw, usage, None, ""
            last = "empty response"
        except Exception as e:  # noqa: BLE001
            last = str(e)[:200]
            time.sleep(1.5 * (attempt + 1))
    return "", None, None, last


def parse_decision(raw: str) -> Tuple[Optional[dict], Optional[str]]:
    txt = raw.strip()
    if txt.startswith("```"):
        txt = txt.strip("`").replace("json\n", "", 1).strip()
    try:
        d = json.loads(txt)
    except Exception as e:  # noqa: BLE001
        a = txt.find("{"); b = txt.rfind("}")
        if a >= 0 and b > a:
            try:
                d = json.loads(txt[a:b + 1])
            except Exception as e2:  # noqa: BLE001
                return None, f"json: {e2}"
        else:
            return None, f"json: {e}"
    if not isinstance(d, dict):
        return None, "not object"
    return d, None


def norm(d: dict) -> Tuple[Optional[str], Optional[str], str, Optional[str]]:
    dr = str(d.get("direction") or "NEUTRAL").strip().upper()
    tpl = str(d.get("template") or "none").strip().lower()
    thesis = str(d.get("thesis") or "")[:400]
    if dr not in ("BULLISH", "BEARISH", "NEUTRAL"):
        dr = "NEUTRAL"
    if tpl not in ("pullback", "dle_mean_reversion", "hit_and_run", "none"):
        tpl = "none"
    if dr == "NEUTRAL" or tpl == "none":
        return "NEUTRAL", "none", thesis, None
    return dr, tpl, thesis, None


def v5_check(dr: str, tpl: str, reg: dict, cvd: float, q: dict, symbol: str) -> Optional[str]:
    if reg.get("IS_CHAOS") and tpl != "hit_and_run":
        return "chaos_only_hit_and_run"
    if reg.get("IS_SQUEEZING") and tpl != "dle_mean_reversion":
        return "squeeze_only_dle"
    if tpl == "pullback" and not (reg.get("IS_TREND") or reg.get("IS_TREND_STRONG")):
        return "pullback_requires_trend"
    if tpl == "dle_mean_reversion" and reg.get("IS_TREND_STRONG"):
        return "dle_forbidden_trend_strong"
    if q.get("abs_cvd") and abs(cvd) >= q["abs_cvd"] and _sign(cvd) and _sign(cvd) != (1 if dr == "BULLISH" else -1):
        return "flow_opposes"
    return None


def sim_for(order: dict, r: dict, mb: List[dict], fill: int, fee: float, buf: float, policy) -> dict:
    i = bisect.bisect_right([b["t"] for b in mb], r["ts"]) - 1
    fwd = mb[i + 1:i + 1 + 600]
    tf_ms = 3_600_000
    cds = [Candle(open_time=b["t"], open=b["o"], high=b["h"], low=b["l"], close=b["c"], volume=b.get("v", b.get("qv", 0.0)), close_time=b["t"] + tf_ms) for b in fwd]
    o = OrderPlan(direction=order["direction"], kind=order["kind"], entry=order["entry"], sl=order["sl"], tp=order["tp"])
    return asdict(simulate_order(o, cds, fee, fill, exit_policy=policy, sl_slippage_buffer=buf))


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
        out.append(round(sum(float(r["result"]["pnl_r"]) for r in acc if lo <= r["ts"] < hi and (r.get("result") or {}).get("exit_reason") in ("tp", "sl") and r["result"].get("pnl_r") is not None), 2))
    return out


def eval_rows(order_rows, tss, fill, fee):
    ev = eval_v2.evaluate(order_rows, tss, fill, 3_600_000, fee, n_folds=3)
    acc, _ = eval_v2.filter_single_position(order_rows, fill, 3_600_000)
    pnls = [float(r["result"]["pnl_r"]) for r in acc if (r.get("result") or {}).get("exit_reason") in ("tp", "sl") and r["result"].get("pnl_r") is not None]
    zero = eval_v2.evaluate([], tss, fill, 3_600_000, fee, n_folds=3)
    gate = eval_v2.gate_check(ev, zero)
    t0, t1 = min(tss), max(tss)
    a = ev["accepted"]; test = ev["split"]["test"]
    return {"orders": a["orders"], "closed": a["closed"], "net": a["total_r"], "gross": a["gross_r"], "fee": a["fee_r"],
            "tp": a["tp"], "sl": a["sl"], "no_fill": a["no_fill"], "open": a["open"], "win": a["win_rate"],
            "test": test["total_r"], "test_closed": test["closed"], "folds": [round(f["total_r"], 2) for f in ev["folds"]],
            "weekly": weekly(acc, t0, t1), "boot": _boot(pnls), "gate": gate["accepted"],
            "gate_checks": gate["checks"], "acc": acc}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="/tmp/stage3_classifier/results.jsonl")
    ap.add_argument("--report", default="docs/notes/exp-stage3-llm-classifier.md")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--max-calls", type=int, default=230)
    ap.add_argument("--model", default="deepseek-flash")
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args(argv)
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    done = set()
    if os.path.exists(args.out):
        for line in open(args.out, encoding="utf-8"):
            try:
                d = json.loads(line); done.add((d["dataset"], d["ts"]))
            except Exception:
                pass
    work = []
    ctx = {}
    for ds in DATASETS:
        if ds["key"] not in EVENT_DS:
            continue
        rows, q, closes, mb = build_rows(ds)
        sigs = [factor_signals(r, q) for r in rows]
        wakes = gate(rows, sigs, min_active_nt=2, min_active_tr=2, factor_set=SPARSE, conf_quantile=0.90)
        wmap = {w["ts"]: w for w in wakes}
        macb = _bars(ds["root"], ds["sym"], ds["macro"])
        ctx[ds["key"]] = {"rows": rows, "q": q, "mb": mb, "macb": macb, "wakes": wakes}
        for r in rows:
            w = wmap.get(r["ts"])
            if not w or (ds["key"], r["ts"]) in done:
                continue
            snap = build_snapshot(r, ds, {"confluence": round(w["conf"], 4), "active_count": w["n"], "sources": w["src"], "regime": w["regime"]}, mb, macb)
            prompt = MASTER.strip() + "\n\n" + BRIEF.strip() + "\n\n# MARKET SNAPSHOT\n" + json.dumps(snap, ensure_ascii=False, separators=(",", ":")) + "\n\nReturn RAW JSON only."
            work.append((ds["key"], r["ts"], prompt))
    if args.limit:
        work = work[:args.limit]
    print(f"events todo={len(work)} total_wakes={sum(len(v['wakes']) for v in ctx.values())} already_done={len(done)}", flush=True)
    import hashlib
    ph = hashlib.sha256((MASTER + "\n" + BRIEF).encode()).hexdigest()[:12]
    fout = open(args.out, "a", encoding="utf-8")
    lock = __import__("threading").Lock()
    t_start = time.time(); n_ok = 0; n_api = 0

    def one(item):
        key, ts, prompt = item
        t0 = time.time(); raw, usage, _, err = call_llm(prompt, args.model); el = round(time.time() - t0, 2)
        dec, perr = (parse_decision(raw) if raw else (None, "no_raw"))
        if raw and dec is None:
            pass
        rec = {"dataset": key, "ts": ts, "raw": raw, "usage": usage, "error": err, "parse_error": perr,
               "elapsed_s": el, "prompt_hash": ph, "model": args.model, "prompt_chars": len(prompt)}
        if dec is not None:
            dr, tpl, thesis, _ = norm(dec)
            rec["decision"] = {"direction": dr, "template": tpl, "thesis": thesis}
        return rec

    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = [ex.submit(one, it) for it in work]
        n = 0
        for fu in as_completed(futs):
            rec = fu.result(); n += 1
            with lock:
                fout.write(json.dumps(rec, ensure_ascii=False) + "\n"); fout.flush()
                if rec.get("error") or rec.get("parse_error"):
                    n_api += 1
                else:
                    n_ok += 1
                if n % 25 == 0 or n == len(futs):
                    print(f"progress {n}/{len(futs)} ok={n_ok} fail={n_api} elapsed={time.time()-t_start:.0f}s", flush=True)
    fout.close()
    print(f"calls done ok={n_ok} fail={n_api} elapsed={time.time()-t_start:.0f}s", flush=True)

    # ── evaluate all records (incl. resumed) ──
    recs = [json.loads(l) for l in open(args.out, encoding="utf-8") if l.strip()]
    by_ds = collections.defaultdict(dict)
    for rec in recs:
        by_ds[rec["dataset"]][rec["ts"]] = rec
    L = ["# 阶段 3：小预算 LLM Classifier（Sniper gate WAKE 才调；direction/template/thesis，不碰价格）+ 确定性几何", "",
         f"> 2026-12-17 · `scripts/stage3_llm_classifier.py`· model `{args.model}`· prompt_hash `{ph}` · prompt = `config/prompts/classifier_master.md` + `classifier_brief_sniper.md` + snapshot；temp 0；JSON；不调 prompt。",
         "> 事件 = 阶段 1 G9 gate（sparse 因子、top10% confluence、act>=2）在 BTC 180d & XAUT 180d 的 WAKE；几何 = 阶段 2 引擎（pullback/dle/hit_and_run；Shield/anchor/buffer/max_entry/RR-first/kinetic）；V3 flow/V5 energy 否决；0.1%/边 + buffer + ExitPolicy + 单仓位。", ""]
    for key in ("btc_180d", "xaut_180d"):
        c = ctx.get(key)
        if not c:
            continue
        rows_by_ts = {r["ts"]: r for r in c["rows"]}; mb = c["mb"]; q = c["q"]
        ds = next(x for x in DATASETS if x["key"] == key); sym = ds["sym"]; fill = FILL.get(key, 4)
        policy = load_exit_policy(symbol=sym); fee, buf = audit_cost_params(sym)
        evs = [r["ts"] for r in c["rows"] if r["ts"] in by_ds.get(key, {}) and r["ts"] in {w["ts"] for w in c["wakes"]}]
        evs.sort()
        llm_rows = []; det_rows = []; decisions = collections.Counter(); reasons = collections.Counter(); tpls = collections.Counter(); dacc = {"4h": [0, 0], "24h": [0, 0]}
        for ts in evs:
            r = rows_by_ts[ts]; rec = by_ds[key][ts]; dec = rec.get("decision")
            if not dec:
                llm_rows.append({"ts": ts, "order": None, "result": None}); reasons["no_decision"] += 1
            else:
                dr, tpl = dec["direction"], dec["template"]; decisions[f"{dr}/{tpl}"] += 1
                if dr == "NEUTRAL" or tpl == "none":
                    llm_rows.append({"ts": ts, "order": None, "result": None}); reasons["neutral"] += 1
                else:
                    if tpl not in ("pullback", "dle_mean_reversion", "hit_and_run"):
                        reasons["bad_template"] += 1; llm_rows.append({"ts": ts, "order": None, "result": None})
                    else:
                        vr = v5_check(dr, tpl, r["reg"], r["cvd"], q, sym)
                        if vr:
                            reasons[vr] += 1; llm_rows.append({"ts": ts, "order": None, "result": None})
                        else:
                            s = snapshot(r); g, why = geometry(dr, tpl, s)
                            if g is None:
                                reasons[why or "geometry_reject"] += 1; llm_rows.append({"ts": ts, "order": None, "result": None})
                            else:
                                res = sim_for(g, r, mb, fill, fee, buf, policy)
                                llm_rows.append({"ts": ts, "order": g, "result": res}); tpls[tpl] += 1
                                for h in (4, 24):
                                    ret = r["fwd"].get(h)
                                    if ret is not None:
                                        dacc[f"{h}h"][1] += 1
                                        if (ret > 0) == (dr == "BULLISH"): dacc[f"{h}h"][0] += 1
            # deterministic baseline on same event
            s = snapshot(r); dtpl, ddr = choose(s)
            if dtpl and ddr:
                g2, why2 = geometry(ddr, dtpl, s)
                if g2 is not None:
                    res2 = sim_for(g2, r, mb, fill, fee, buf, policy)
                    det_rows.append({"ts": ts, "order": g2, "result": res2})
                else:
                    det_rows.append({"ts": ts, "order": None, "result": None})
            else:
                det_rows.append({"ts": ts, "order": None, "result": None})
        ev_l = eval_rows(llm_rows, evs, fill, fee); ev_d = eval_rows(det_rows, evs, fill, fee)
        u = [rec.get("usage") or {} for rec in by_ds.get(key, {}).values() if rec.get("usage")]
        tin = sum(int(x.get("in") or 0) for x in u); tout = sum(int(x.get("out") or 0) for x in u)
        L += [f"## {ds['name']}", "",
              f"- 事件={len(evs)} · 调用={len(by_ds.get(key, {}))} · tokens in/out={tin}/{tout} · LLM 决策分布={dict(decisions)} · 有效下单模板={dict(tpls)} · 拒绝/跳过={dict(reasons)}",
              f"- LLM 方向正确率：4h {dacc['4h'][0]}/{dacc['4h'][1]}（{100*dacc['4h'][0]/max(1,dacc['4h'][1]):.1f}%）· 24h {dacc['24h'][0]}/{dacc['24h'][1]}（{100*dacc['24h'][0]/max(1,dacc['24h'][1]):.1f}%）",
              f"- **LLM 分类器 + 确定性几何**：orders/closed {ev_l['orders']}/{ev_l['closed']} · net **{ev_l['net']:+.2f}R**（gross {ev_l['gross']:+.2f} / fee {ev_l['fee']:+.2f}）· TP/SL/no_fill {ev_l['tp']}/{ev_l['sl']}/{ev_l['no_fill']} · win {((ev_l['win'] or 0)*100):.1f}% · test {ev_l['test']:+.2f} · 3 折 {ev_l['folds']} · 4 周 {ev_l['weekly']} · bootstrap {ev_l['boot']} · 门禁 {'PASS' if ev_l['gate'] else 'FAIL'}",
              f"- **同事件确定性规则方向 + 同几何（基线）**：orders/closed {ev_d['orders']}/{ev_d['closed']} · net **{ev_d['net']:+.2f}R**（gross {ev_d['gross']:+.2f} / fee {ev_d['fee']:+.2f}）· TP/SL/no_fill {ev_d['tp']}/{ev_d['sl']}/{ev_d['no_fill']} · test {ev_d['test']:+.2f} · 4 周 {ev_d['weekly']} · 门禁 {'PASS' if ev_d['gate'] else 'FAIL'}", ""]
    Path(args.report).write_text("\n".join(L) + "\n", encoding="utf-8")
    print("report", args.report, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
