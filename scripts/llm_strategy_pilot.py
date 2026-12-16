#!/usr/bin/env python3
"""LLM-as-strategy 薄 pilot（shadow，实验性，不写主根/不改策略/不实盘）。

master prompt + strategy prompt + 蒸馏快照 → LLM 输出 action/entry/sl/tp/reasoning
→ 确定性 validator → simulate_order（现有 fee/SL buffer/ExitPolicy）→ eval_v2 评估。
只读数据；结果写 JSONL（/tmp）与报告；0 生产副作用。需要 DEEPSEEK_API_KEY（.env）。
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import glob
import json
import math
import os
import statistics
import sys
import threading
import time
from dataclasses import asdict
from pathlib import Path
from typing import Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from dotenv import load_dotenv

load_dotenv()

from src.execution.exit_policy import audit_cost_params, load_exit_policy  # noqa: E402
from src.pipeline import profile  # noqa: E402
from src.pipeline.data import load_system_config  # noqa: E402
from src.pipeline.read import _build_client  # noqa: E402
from src.stages import common  # noqa: E402
from src.stages.simulate import simulate_order  # noqa: E402
from src.store import keys  # noqa: E402
from src.pipeline.data import Candle  # noqa: E402
from src.strategies.base import LONG, SHORT, OrderPlan  # noqa: E402

FEE = 0.001
FILL_WINDOW = 4          # 4h 决策：pending 4 根 1h = 4h（profile 1h_4h）
MICRO_MS = 3_600_000
BUF_BTC = 10.0
ACTIONS = {"HOLD", "LONG_LIMIT", "SHORT_LIMIT", "LONG_MARKET", "SHORT_MARKET"}


def _latest(pattern: str) -> Dict[int, dict]:
    out: Dict[int, dict] = {}
    for f in glob.glob(pattern):
        try:
            d = json.load(open(f, encoding="utf-8"))
        except Exception:
            continue
        ts = int(d.get("ts") or 0)
        if ts and (ts not in out or str(d.get("created_at") or "") > str(out[ts].get("created_at") or "")):
            out[ts] = d
    return out


def _bars(path: str) -> List[dict]:
    rows = []
    for line in open(path, encoding="utf-8"):
        b = json.loads(line)
        rows.append({"t": int(b["open_time"]), "o": float(b["open"]), "h": float(b["high"]),
                     "l": float(b["low"]), "c": float(b["close"]), "v": float(b["volume"]),
                     "close_time": int(b.get("close_time") or int(b["open_time"]) + 1)})
    rows.sort(key=lambda x: x["t"])
    return rows


def _levels(fi: dict) -> List[float]:
    out = []
    for side in ("macro", "micro"):
        s = ((fi.get(side) or {}).get("structure") or {})
        for k in ("poc", "vah", "val"):
            if s.get(k):
                out.append(float(s[k]))
        for n in (s.get("hvn") or []) + (s.get("lvn") or []):
            if isinstance(n, dict) and n.get("price"):
                out.append(float(n["price"]))
    return sorted({round(x, 8) for x in out if x > 0})


def build_snapshot(ts: int, feat: dict, mb: List[dict], mab: List[dict], sym: str) -> dict:
    fi = feat.get("features") or {}
    mic = fi.get("micro") or {}; mac = fi.get("macro") or {}
    import bisect
    m_ts = [b["t"] for b in mb]; ma_ts = [b["t"] for b in mab]
    i = bisect.bisect_right(m_ts, ts) - 1
    j = bisect.bisect_right(ma_ts, ts + MICRO_MS - 4 * MICRO_MS - 1)
    price = float((mic.get("last") or {}).get("close") or (mb[i]["c"] if i >= 0 else 0))
    snap = {
        "symbol": sym, "decision_ts": keys.iso_of(ts), "timeframes": {"micro": "1h", "macro": "4h"},
        "current_price": price,
        "macro": {"structure": mac.get("structure"), "indicators": mac.get("indicators"),
                  "regime": fi.get("regime")},
        "micro": {"structure": mic.get("structure"), "indicators": mic.get("indicators")},
        "derived": fi.get("derived"),
        "recent_micro_1h_bars": mb[max(0, i - 15):i + 1],
        "recent_macro_4h_bars": mab[max(0, j - 7):j + 1],
        "fee_per_side": FEE,
    }
    return snap


def build_prompt(master: str, strategy: str, snap: dict) -> str:
    return (master.rstrip() + "\n\n" + strategy.rstrip() +
            "\n\n# MARKET SNAPSHOT (JSON)\n" + json.dumps(snap, ensure_ascii=False, separators=(",", ":")) +
            "\n\nReturn the JSON object only.")


def _num(x) -> Optional[float]:
    try:
        v = float(x)
        return v if math.isfinite(v) and v > 0 else None
    except Exception:
        return None


def validate(dec: dict, snap: dict) -> Tuple[Optional[dict], Optional[str], dict]:
    """返回 (order_dict | None, reject_reason | None, info)。HOLD → (None, None, info)。"""
    action = str((dec or {}).get("action") or "").upper()
    price = float(snap["current_price"])
    fi_mic = (snap.get("micro") or {}).get("indicators") or {}
    fi_mac = (snap.get("macro") or {}).get("indicators") or {}
    atr = float(fi_mic.get("atr") or 0.0)
    levels = _levels({k: {"structure": snap[k]["structure"]} for k in ("macro", "micro")})
    info = {"action": action, "price": price, "micro_atr": round(atr, 6)}
    if action not in ACTIONS:
        return None, "bad_action", info
    if action == "HOLD":
        return None, None, info
    entry, sl, tp = _num(dec.get("entry")), _num(dec.get("sl")), _num(dec.get("tp"))
    if not (entry and sl and tp):
        return None, "missing_levels", info
    is_long = action.startswith("LONG")
    is_market = action.endswith("MARKET")
    if atr <= 0:
        return None, "no_atr", info
    if is_market:
        entry = price
    else:
        if is_long and entry > price:
            return None, "long_limit_above_price", info
        if (not is_long) and entry < price:
            return None, "short_limit_below_price", info
    dist_atr = abs(entry - price) / atr
    info.update({"entry": round(entry, 4), "dist_atr": round(dist_atr, 2)})
    if is_market:
        if dist_atr > 0.05:
            pass  # entry forced to price
    else:
        if dist_atr < 0.03 or dist_atr > 3.0:
            return None, "entry_distance", info
        nearmin = min((abs(entry - lv) for lv in levels), default=9e9)
        info["near_level_atr"] = round(nearmin / atr, 2)
        if nearmin > 0.6 * atr:
            return None, "entry_not_at_vp_level", info
    risk = abs(entry - sl)
    risk_pct = risk / entry
    rr = abs(tp - entry) / risk if risk > 0 else 0.0
    info.update({"risk_pct": round(risk_pct * 100, 3), "risk_atr": round(risk / atr, 2), "rr": round(rr, 2),
                 "fee_r": round(2 * FEE * entry / risk, 3) if risk > 0 else None})
    if is_long and not (sl < entry < tp):
        return None, "long_levels_order", info
    if (not is_long) and not (tp < entry < sl):
        return None, "short_levels_order", info
    if not (0.006 <= risk_pct <= 0.08):
        return None, "risk_pct_bounds", info
    if not (0.4 <= risk / atr <= 5.0):
        return None, "risk_atr_bounds", info
    if not (1.2 <= rr <= 20.0):
        return None, "rr_bounds", info
    # price sanity
    for v in (entry, sl, tp):
        if not (0.5 * price <= v <= 2.0 * price):
            return None, "price_sanity", info
    order = {"direction": LONG if is_long else SHORT, "kind": "market" if is_market else "limit",
             "entry": round(entry, 6), "sl": round(sl, 6), "tp": round(tp, 6)}
    return order, None, info


def parse_decision(text: str) -> dict:
    t = (text or "").strip()
    if t.startswith("```"):
        t = t.strip("`").strip()
        if t.lower().startswith("json"):
            t = t[4:].strip()
    try:
        return json.loads(t)
    except Exception:
        a = t.find("{"); b = t.rfind("}")
        if a >= 0 and b > a:
            return json.loads(t[a:b + 1])
        raise


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="/tmp/bs_1h_4h_legacy")
    ap.add_argument("--symbol", default="BTCUSDT")
    ap.add_argument("--profile", default="1h_4h")
    ap.add_argument("--master", default="config/prompts/strategy_master.md")
    ap.add_argument("--strategy", default="config/prompts/strategy_vp_structure.md")
    ap.add_argument("--out", default="/tmp/llm_strategy_pilot/results.jsonl")
    ap.add_argument("--summary", default="/tmp/llm_strategy_pilot/summary.json")
    ap.add_argument("--report", default="docs/notes/exp-llm-strategy-pilot.md")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--limit", type=int, default=0, help="只跑前 N 个 ts（smoke）")
    ap.add_argument("--every", type=int, default=1, help="每 N 个 4h ts 取一个（降成本/时间；如 every=2 → 8h 网格）")
    ap.add_argument("--max-calls", type=int, default=1200)
    ap.add_argument("--temperature", type=float, default=0.2)
    ap.add_argument("--dry", action="store_true", help="只构建 prompt，不调 LLM")
    args = ap.parse_args(argv)
    os.environ["BINARY_STAR_PROFILE"] = args.profile
    os.environ["BINARY_STAR_DATA_ROOT"] = args.root
    profile._CACHE.clear()
    cfg = load_system_config()
    sym = args.symbol
    model = str((cfg.get("llm") or {}).get("model") or "deepseek-flash")
    master = Path(args.master).read_text(encoding="utf-8")
    strategy = Path(args.strategy).read_text(encoding="utf-8")
    phash = keys.canon_hash({"master": master, "strategy": strategy})
    feats = _latest(f"{args.root}/{sym}/feature/*.json")
    mb = _bars(f"{args.root}/{sym}/history/1h.jsonl")
    mab = _bars(f"{args.root}/{sym}/history/4h.jsonl")
    ts_list = sorted(feats)
    if args.every and args.every > 1:
        ts_list = ts_list[::args.every]
    if args.limit:
        ts_list = ts_list[:args.limit]
    # skip done (resume)
    done = set()
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    if Path(args.out).exists():
        for line in open(args.out, encoding="utf-8"):
            try:
                d = json.loads(line); done.add(int(d["ts"]))
            except Exception:
                continue
    todo = [t for t in ts_list if t not in done]
    print(f"prompt_hash={phash} model={model} ts_total={len(ts_list)} todo={len(todo)} workers={args.workers}", flush=True)
    snaps = {ts: build_snapshot(ts, feats[ts], mb, mab, sym) for ts in todo}
    prompts = {ts: build_prompt(master, strategy, snaps[ts]) for ts in todo}
    if args.dry:
        print(json.dumps(snaps[todo[0]], ensure_ascii=False)[:1500]); print("prompt chars:", len(prompts[todo[0]])); return 0
    lock = threading.Lock()
    stats = {"calls": 0, "ok": 0, "api_fail": 0, "parse_fail": 0, "tokens_in": 0, "tokens_out": 0,
             "elapsed_s": 0.0, "prompt_chars": [len(p) for p in prompts.values()] if prompts else []}
    tls = threading.local()
    t0 = time.monotonic()

    def _client():
        if not hasattr(tls, "client"):
            tls.client = _build_client(cfg)
        return tls.client

    def one(ts: int) -> dict:
        prompt = prompts[ts]
        raw = ""; err = None; usage = None; elapsed = 0.0
        for attempt in range(2):
            t1 = time.monotonic()
            try:
                c = _client()
                c.begin_session(system_instruction=None, visual_parts=None, model=model)
                try:
                    resp = c.generate_content(model=model, contents=[{"role": "user", "text": prompt}],
                                              temperature=args.temperature, response_json=True)
                finally:
                    c.end_session()
                raw = resp.text if hasattr(resp, "text") else str(resp)
                if not (raw or "").strip():
                    raise RuntimeError("empty response content (possibly truncated by max tokens)")
                u = getattr(resp, "usage", None)
                if u is not None:
                    usage = {"in": getattr(u, "prompt_token_count", None) or getattr(u, "input_tokens", None) or getattr(u, "prompt_tokens", None),
                             "out": getattr(u, "candidates_token_count", None) or getattr(u, "output_tokens", None) or getattr(u, "completion_tokens", None),
                             "total": getattr(u, "total_token_count", None)}
                err = None
                break
            except Exception as e:  # noqa: BLE001
                err = str(e)[:300]; time.sleep(1.5 * (attempt + 1))
            finally:
                elapsed += time.monotonic() - t1
        # forward returns for direction-accuracy evaluation (from 1h closes at ts + 4h/24h)
        import bisect as _bi
        _mts = [b["t"] for b in mb]
        _i = _bi.bisect_right(_mts, ts) - 1
        def _fret(h: int):
            if _i < 0 or _i + h >= len(mb):
                return None
            return round(mb[_i + h]["c"] / mb[_i]["c"] - 1.0, 6)
        rec = {"ts": ts, "elapsed_s": round(elapsed, 2), "error": err, "raw": raw, "usage": usage,
               "prompt_hash": phash, "model": model, "prompt_chars": len(prompt),
               "fwd_4h": _fret(4), "fwd_24h": _fret(24)}
        if err:
            return rec
        try:
            dec = parse_decision(raw)
        except Exception as e:  # noqa: BLE001
            rec["parse_error"] = str(e)[:200]
            return rec
        order, reason, info = validate(dec, snaps[ts])
        rec.update({"decision": dec, "validation": info, "reject": reason, "order": order})
        # simulate
        if order is not None:
            import bisect
            m_ts = [b["t"] for b in mb]
            i = bisect.bisect_right(m_ts, ts) - 1
            fwd = mb[i + 1:i + 1 + 600]
            policy = load_exit_policy(symbol=sym)
            fee, buf = audit_cost_params(sym)
            o = OrderPlan(direction=order["direction"], kind=order["kind"], entry=order["entry"],
                          sl=order["sl"], tp=order["tp"])
            cds = [Candle(open_time=b["t"], open=b["o"], high=b["h"], low=b["l"], close=b["c"],
                          volume=b["v"], close_time=b["close_time"]) for b in fwd]
            try:
                res = asdict(simulate_order(o, cds, fee, FILL_WINDOW,
                                            exit_policy=policy, sl_slippage_buffer=buf))
                rec["result"] = res
                rec["order_plan"] = order
            except Exception as e:  # noqa: BLE001
                rec["sim_error"] = str(e)[:200]
        return rec

    with cf.ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = {}
        for ts in todo:
            if len(futs) >= args.max_calls:
                break
            futs[ex.submit(one, ts)] = ts
        for fut in cf.as_completed(futs):
            try:
                rec = fut.result()
            except Exception as e:  # noqa: BLE001
                rec = {"ts": futs[fut], "error": f"worker:{e}"}
            with lock:
                with open(args.out, "a", encoding="utf-8") as f:
                    f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                stats["calls"] += 1
                if rec.get("error"):
                    stats["api_fail"] += 1
                elif rec.get("parse_error"):
                    stats["parse_fail"] += 1
                else:
                    stats["ok"] += 1
                u = rec.get("usage") or {}
                stats["tokens_in"] += int(u.get("in") or 0); stats["tokens_out"] += int(u.get("out") or 0)
                if stats["calls"] % 50 == 0:
                    print(f"progress {stats['calls']}/{len(todo)} ok={stats['ok']} api_fail={stats['api_fail']} parse_fail={stats['parse_fail']} elapsed={time.monotonic()-t0:.0f}s", flush=True)
    stats["elapsed_s"] = round(time.monotonic() - t0, 1)
    stats["prompt_hash"] = phash; stats["model"] = model
    if stats["prompt_chars"]:
        stats["prompt_chars_avg"] = round(statistics.mean(stats["prompt_chars"]), 0)
        stats["prompt_chars_max"] = max(stats["prompt_chars"])
    Path(args.summary).write_text(json.dumps(stats, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(stats, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
