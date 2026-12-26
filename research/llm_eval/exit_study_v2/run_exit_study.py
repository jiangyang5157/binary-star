#!/usr/bin/env python3
"""Offline MFE & One-Shot Exit Management counterfactual study (zero live impact).

- Strictly READ-ONLY against ``data/live_fut_15m/`` (in-memory observation build with write=False).
- Polite pacing for Gemini Free Tier: 9s sleep between calls + automatic pause during :58..:02
  of each hour so it never collides with running Real Live hourly cycles.
- Fully cached and resumable under ``research/llm_eval/exit_study_v2/cache/``.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import sys
import time
from typing import Any, Optional

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv
load_dotenv()

from src.execution.audit_params import taker_fee_rate  # noqa: E402
from src.pipeline.data import load_system_config  # noqa: E402
from src.pipeline.llm_strategy import client as llm_client  # noqa: E402
from src.pipeline.llm_strategy import runner  # noqa: E402
from src.pipeline.llm_strategy.eval_offline import (  # noqa: E402
    build_historical_forecast_view,
    load_hourly_observations,
)
from src.pipeline.llm_strategy.input import build_llm_strategy_input, make_account_context  # noqa: E402
from src.pipeline.llm_strategy.light_gate import DEFAULT_LIGHT_GATE, filter_gated_cutoffs  # noqa: E402
from src.pipeline.llm_strategy.runner import build_messages, load_prompt_text  # noqa: E402
from src.pipeline.llm_strategy.validation import (  # noqa: E402
    check_live_hard_guard,
    compute_facts,
    size_proposal,
    validate_proposal,
)
from src.stages.observation import build_one, load_observation_config  # noqa: E402
from src.store.history import HistoryCache, load_klines  # noqa: E402

HOUR_MS = 3_600_000
MICRO_MS = 900_000
OUT_DIR = ROOT / "research" / "llm_eval" / "exit_study_v2"
CACHE_DIR = OUT_DIR / "cache"
SYMBOLS = ["BTCUSDT", "ETHUSDT", "SOLUSDT"]


def _iso_ms(s: str) -> int:
    if len(s) == 10:
        s += "T00:00:00+00:00"
    return int(datetime.fromisoformat(s).timestamp() * 1000)


def _fmt_utc(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000.0, tz=timezone.utc).strftime("%Y-%m-%d %H:%M")


def _uniform_sample(items: list[dict], max_n: int) -> list[dict]:
    if max_n <= 0 or len(items) <= max_n:
        return list(items)
    step = len(items) / float(max_n)
    return [items[int(i * step)] for i in range(max_n)]


def _load_or_build_hourly_obs(
    symbol: str, cfg: dict, *, ts_from: int, ts_to: int
) -> list[tuple[int, dict]]:
    stored = load_hourly_observations(symbol, cfg, ts_from=ts_from, ts_to=ts_to)
    if len(stored) >= 500:
        return stored
    obs_cache_path = OUT_DIR / f"{symbol.lower()}_obs_cache.json"
    if obs_cache_path.is_file():
        raw = json.loads(obs_cache_path.read_text(encoding="utf-8"))
        return [(int(x[0]), x[1]) for x in raw]
    # Build purely in-memory (write=False) for symbols without stored historical observations (e.g. SOLUSDT)
    obs_cfg = load_observation_config()
    cache = HistoryCache()
    k1h = load_klines(symbol, "1h", cfg)
    out: list[tuple[int, dict]] = []
    for b in k1h:
        cutoff_ms = int(b["open_time"]) + HOUR_MS
        if cutoff_ms < ts_from or cutoff_ms > ts_to:
            continue
        ts_micro = cutoff_ms - MICRO_MS
        obs, _status = build_one(symbol, ts_micro, cfg, obs_cfg, write=False, cache=cache)
        if isinstance(obs, dict):
            out.append((cutoff_ms, obs))
    out.sort(key=lambda x: x[0])
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    obs_cache_path.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    return out


def _wait_out_hourly_live_window() -> None:
    """Pause during :58..:02 of every hour so we never share a TPM window with Real Live :00."""
    while True:
        now = datetime.now(timezone.utc)
        if now.minute >= 58 or now.minute <= 2:
            # Sleep until :03:05
            secs = (3 - now.minute) * 60 - now.second + 5 if now.minute <= 2 else (63 - now.minute) * 60 - now.second + 5
            secs = max(5, min(secs, 320))
            print(f"[pace] UTC {now.strftime('%H:%M:%S')} in Real Live :00 guard window; pausing {secs}s...", flush=True)
            time.sleep(secs)
        else:
            return


def _call_one_cutoff(symbol: str, cutoff_ms: int, obs: dict, gate: dict, cfg: dict) -> dict:
    lcfg = runner.load_llm_strategy_config()
    provider = str(lcfg.get("provider") or "gemini").strip().lower()
    model = str(lcfg.get("model") or "gemini-flash-lite-latest")
    temperature = float(lcfg.get("temperature") if lcfg.get("temperature") is not None else 1.0)
    max_tokens = int(lcfg.get("max_output_tokens") or 16384)
    thinking = runner.normalize_thinking(lcfg.get("thinking"))
    reasoning_effort = str(lcfg.get("reasoning_effort") or "high")
    timeout_s = float(lcfg.get("timeout_seconds") or 120.0)
    thinking_budget = lcfg.get("thinking_budget")
    thinking_level = lcfg.get("thinking_level")
    retry_503 = float(lcfg.get("retry_503_delay_seconds") or 3.0)

    view = build_historical_forecast_view(symbol, cutoff_ms, cfg, include_forecast=False)
    acct = make_account_context(risk_pct=1.0, cap_usdt=1000.0)
    llm_input = build_llm_strategy_input(
        symbol, view, obs, cfg, include_forecast=False, account_context=acct
    )
    prompt_text = load_prompt_text(lcfg)
    messages = build_messages(prompt_text, llm_input)

    req_params: dict[str, Any] = {
        "provider": provider,
        "model": model,
        "temperature": temperature,
        "max_output_tokens": max_tokens,
        "thinking": thinking,
        "reasoning_effort": reasoning_effort,
        "timeout_seconds": timeout_s,
    }
    if thinking_budget is not None:
        req_params["thinking_budget"] = int(thinking_budget)
    if thinking_level is not None:
        req_params["thinking_level"] = str(thinking_level)
    req_params["retry_503_delay_seconds"] = retry_503

    last_err = None
    for attempt in range(4):
        _wait_out_hourly_live_window()
        try:
            resp = llm_client.call_llm(messages, req_params)
            break
        except llm_client.LLMRateLimitError as exc:
            last_err = str(exc)
            print(f"[429] {symbol} {_fmt_utc(cutoff_ms)} attempt {attempt+1}: backoff 65s", flush=True)
            time.sleep(65.0)
        except Exception as exc:  # noqa: BLE001
            last_err = f"{type(exc).__name__}: {exc}"
            if attempt < 2:
                print(f"[err] {symbol} {_fmt_utc(cutoff_ms)} attempt {attempt+1}: {last_err[:120]}; retry 10s", flush=True)
                time.sleep(10.0)
            else:
                return {
                    "symbol": symbol, "cutoff_ms": cutoff_ms, "status": "error",
                    "error": last_err, "gate": gate,
                }
    else:
        return {
            "symbol": symbol, "cutoff_ms": cutoff_ms, "status": "error",
            "error": f"rate_limited_exhausted: {last_err}", "gate": gate,
        }

    content = str(resp.get("content") or "").strip()
    if content.startswith("```"):
        content = content.strip("`").lstrip("json").strip()
    ref_price = float(llm_input["reference_price"])
    try:
        parsed = json.loads(content)
    except Exception as exc:  # noqa: BLE001
        return {
            "symbol": symbol, "cutoff_ms": cutoff_ms, "status": "invalid",
            "error": f"invalid JSON: {exc}", "raw_content": content[:500],
            "reference_price": ref_price, "gate": gate, "usage": resp.get("usage"),
        }

    val = validate_proposal(parsed, ref_price)
    facts = compute_facts(llm_input, parsed)
    sizing = size_proposal(symbol, llm_input, parsed)
    hg = check_live_hard_guard(llm_input, parsed, facts=facts, sizing=sizing)
    macro_atr = float((((obs.get("timeframes") or {}).get("macro") or {}).get("volatility") or {}).get("atr", {}).get("value") or 0.0)
    return {
        "symbol": symbol,
        "cutoff_ms": cutoff_ms,
        "cutoff_utc": _fmt_utc(cutoff_ms),
        "status": "ok",
        "model": model,
        "reference_price": ref_price,
        "macro_atr": macro_atr,
        "gate": gate,
        "decision": parsed,
        "validation": val,
        "facts": facts,
        "sizing": sizing,
        "hard_guard": hg,
        "usage": resp.get("usage"),
        "latency_ms": resp.get("latency_ms"),
    }


def collect(per_symbol: int, sleep_s: float, dry_run: bool) -> dict[str, list[dict]]:
    cfg = load_system_config()
    ts_from = _iso_ms("2026-10-27")
    ts_to = _iso_ms("2026-12-23")  # leaves >=48h forward bars for resolution
    CACHE_DIR.mkdir(parents=True, exist_ok=True)

    plan: dict[str, list[dict]] = {}
    for sym in SYMBOLS:
        obs_list = _load_or_build_hourly_obs(sym, cfg, ts_from=ts_from, ts_to=ts_to)
        gated, stats = filter_gated_cutoffs(obs_list, DEFAULT_LIGHT_GATE)
        sampled = _uniform_sample(gated, per_symbol)
        plan[sym] = sampled
        cached_n = sum(1 for item in sampled if (CACHE_DIR / sym / f"{item['cutoff_ms']}.json").is_file())
        print(
            f"[scan] {sym}: obs_1h={len(obs_list)} gated={len(gated)} sampled={len(sampled)} "
            f"already_cached={cached_n} to_call={len(sampled)-cached_n}",
            flush=True,
        )

    if dry_run:
        return {}

    results: dict[str, list[dict]] = {s: [] for s in SYMBOLS}
    total_calls = sum(len(v) for v in plan.values())
    done = 0
    api_calls_made = 0

    # Round-robin across symbols so partial runs still have balanced coverage
    max_len = max(len(v) for v in plan.values())
    for i in range(max_len):
        for sym in SYMBOLS:
            items = plan[sym]
            if i >= len(items):
                continue
            item = items[i]
            cutoff_ms = int(item["cutoff_ms"])
            sym_dir = CACHE_DIR / sym
            sym_dir.mkdir(parents=True, exist_ok=True)
            cpath = sym_dir / f"{cutoff_ms}.json"
            done += 1
            if cpath.is_file():
                rec = json.loads(cpath.read_text(encoding="utf-8"))
                if rec.get("status") != "error":
                    results[sym].append(rec)
                    continue
            if api_calls_made > 0:
                time.sleep(sleep_s)
            rec = _call_one_cutoff(sym, cutoff_ms, item["observation"], item["gate"], cfg)
            api_calls_made += 1
            cpath.write_text(json.dumps(rec, ensure_ascii=False, indent=2), encoding="utf-8")
            results[sym].append(rec)
            act = ((rec.get("decision") or {}).get("action")) or rec.get("status")
            hg_ok = (rec.get("hard_guard") or {}).get("allowed")
            print(
                f"[{done}/{total_calls}] {sym} {_fmt_utc(cutoff_ms)} -> {act} "
                f"(hg={hg_ok}, lat={rec.get('latency_ms')}ms)",
                flush=True,
            )

    return results


# ── Counterfactual MFE & One-Shot Exit Management Simulator ──

def _load_cached_records() -> list[dict]:
    recs = []
    for sym in SYMBOLS:
        d = CACHE_DIR / sym
        if not d.is_dir():
            continue
        for p in sorted(d.glob("*.json")):
            r = json.loads(p.read_text(encoding="utf-8"))
            if r.get("status") == "ok":
                recs.append(r)
    return recs


def _find_entry_bar(rec: dict, bars_15m: list[dict], start_idx: int) -> Optional[tuple[int, float]]:
    """Find fill bar index and fill price for LIMIT or MARKET order."""
    dec = rec["decision"]
    action = str(dec.get("action") or "").upper()
    order = dec.get("order") or {}
    side = str(order.get("side") or "").lower()
    cutoff_ms = int(rec["cutoff_ms"])
    if start_idx >= len(bars_15m):
        return None
    if action == "MARKET":
        return start_idx, float(bars_15m[start_idx]["open"])
    if action != "LIMIT":
        return None
    lim = float(order["limit_price"])
    valid_h = float(order.get("valid_for_hours") or 24.0)
    exp_ms = cutoff_ms + int(round(valid_h * HOUR_MS))
    for i in range(start_idx, len(bars_15m)):
        b = bars_15m[i]
        if int(b["open_time"]) >= exp_ms:
            return None
        if side == "long" and float(b["low"]) <= lim:
            return i, min(lim, float(b["open"]))
        if side == "short" and float(b["high"]) >= lim:
            return i, max(lim, float(b["open"]))
    return None


def _simulate_trade_scheme(
    *,
    side: str,
    entry: float,
    sl: float,
    tp: float,
    bars_15m: list[dict],
    fill_idx: int,
    fee_rt: float,
    horizon_bars: int = 288,  # 72h
    # Scheme parameters (None = Baseline Fixed SL/TP)
    trigger_kind: Optional[str] = None,      # "tp_pct" | "r_mult" | None
    trigger_val: float = 0.0,
    confirm_on_close: bool = False,          # False = intrabar (~15s fast tick); True = 15m close
    partial_frac: float = 0.0,               # 0.0 or 0.5
    new_sl_r: float = 0.15,                  # e.g. +0.15R (hard BE) or -0.25R (breathing room)
    runner_mode: str = "keep_tp",            # "keep_tp" | "tp_2x" | "trail_r"
    trail_pullback_r: float = 1.0,
) -> dict:
    """Simulate a single filled trade with conservative SL-first intrabar ordering."""
    is_long = side == "long"
    risk = abs(entry - sl)
    tp_dist = abs(tp - entry)
    fee_r = (fee_rt * entry) / risk if risk > 0 else 0.0

    def px_to_r(px: float) -> float:
        return ((px - entry) if is_long else (entry - px)) / risk

    def r_to_px(r: float) -> float:
        return (entry + r * risk) if is_long else (entry - r * risk)

    # Trigger price
    trig_px = None
    if trigger_kind == "tp_pct":
        trig_px = (entry + trigger_val * tp_dist) if is_long else (entry - trigger_val * tp_dist)
    elif trigger_kind == "r_mult":
        trig_px = r_to_px(trigger_val)

    end_idx = min(len(bars_15m), fill_idx + horizon_bars)
    cur_sl = sl
    cur_tp: Optional[float] = tp
    triggered = False
    trigger_bar_i: Optional[int] = None
    realized_r = 0.0
    rem_weight = 1.0
    peak_r = 0.0
    mfe_r = 0.0
    mae_r = 0.0
    exit_reason = "timeout"
    exit_bar_i = end_idx - 1
    stopped_after_trigger = False
    regret_hit_orig_tp_after_moved_sl = False

    for i in range(fill_idx, end_idx):
        b = bars_15m[i]
        hi = float(b["high"])
        lo = float(b["low"])
        cl = float(b["close"])

        fav_px = hi if is_long else lo
        adv_px = lo if is_long else hi
        bar_fav_r = px_to_r(fav_px)
        bar_adv_r = px_to_r(adv_px)
        mfe_r = max(mfe_r, bar_fav_r)
        mae_r = min(mae_r, bar_adv_r)

        # 1) Conservative SL check FIRST on current bar
        sl_hit = (lo <= cur_sl) if is_long else (hi >= cur_sl)
        if sl_hit:
            exit_px = cur_sl
            realized_r += rem_weight * (px_to_r(exit_px) - fee_r)
            exit_reason = "moved_sl" if triggered else "sl"
            stopped_after_trigger = triggered
            exit_bar_i = i
            rem_weight = 0.0
            break

        # 2) Check TP hit (if cur_tp active and either baseline or already triggered)
        if cur_tp is not None:
            tp_hit = (hi >= cur_tp) if is_long else (lo <= cur_tp)
            # If not yet triggered and trigger_px is strictly closer than cur_tp, trigger happens BEFORE TP!
            if not triggered and trig_px is not None:
                trig_before_tp = (trig_px < cur_tp) if is_long else (trig_px > cur_tp)
            else:
                trig_before_tp = False

            if tp_hit and not trig_before_tp:
                realized_r += rem_weight * (px_to_r(cur_tp) - fee_r)
                exit_reason = "tp_runner" if (triggered and runner_mode == "tp_2x") else "tp"
                exit_bar_i = i
                rem_weight = 0.0
                break

        # 3) Check one-shot trigger
        if not triggered and trig_px is not None:
            check_px = cl if confirm_on_close else fav_px
            trig_hit = (check_px >= trig_px) if is_long else (check_px <= trig_px)
            if trig_hit:
                triggered = True
                trigger_bar_i = i
                exec_trig_px = cl if confirm_on_close else trig_px
                if partial_frac > 0:
                    realized_r += partial_frac * (px_to_r(exec_trig_px) - fee_r)
                    rem_weight = 1.0 - partial_frac
                # Move SL monotonically (only improve SL)
                cand_sl = r_to_px(new_sl_r)
                if (is_long and cand_sl > cur_sl) or ((not is_long) and cand_sl < cur_sl):
                    cur_sl = cand_sl
                # Adjust runner TP
                if runner_mode == "tp_2x":
                    cur_tp = (entry + 2.0 * tp_dist) if is_long else (entry - 2.0 * tp_dist)
                elif runner_mode == "trail_r":
                    cur_tp = None
                    peak_r = max(peak_r, px_to_r(exec_trig_px))
                # If intrabar also reached cur_tp on this same bar (e.g. big breakout candle)
                if cur_tp is not None and not confirm_on_close:
                    tp_hit_now = (hi >= cur_tp) if is_long else (lo <= cur_tp)
                    if tp_hit_now:
                        realized_r += rem_weight * (px_to_r(cur_tp) - fee_r)
                        exit_reason = "tp_runner" if runner_mode == "tp_2x" else "tp"
                        exit_bar_i = i
                        rem_weight = 0.0
                        break

        # 4) Update wide runner trailing SL after bar close (takes effect next bar -> no intrabar lookahead!)
        if triggered and runner_mode == "trail_r" and rem_weight > 0:
            peak_r = max(peak_r, bar_fav_r)
            trail_sl = r_to_px(peak_r - trail_pullback_r)
            if (is_long and trail_sl > cur_sl) or ((not is_long) and trail_sl < cur_sl):
                cur_sl = trail_sl

    if rem_weight > 0:
        last_close = float(bars_15m[exit_bar_i]["close"])
        realized_r += rem_weight * (px_to_r(last_close) - fee_r)
        exit_reason = "timeout"

    # Regret check: if stopped at moved SL, did price reach original TP within remaining horizon?
    if stopped_after_trigger:
        for j in range(exit_bar_i + 1, end_idx):
            bj = bars_15m[j]
            if (is_long and float(bj["high"]) >= tp) or ((not is_long) and float(bj["low"]) <= tp):
                regret_hit_orig_tp_after_moved_sl = True
                break

    return {
        "net_r": round(realized_r, 4),
        "exit_reason": exit_reason,
        "triggered": triggered,
        "stopped_after_trigger": stopped_after_trigger,
        "regret": regret_hit_orig_tp_after_moved_sl,
        "mfe_r": round(mfe_r, 4),
        "mfe_tp_pct": round((mfe_r * risk / tp_dist) if tp_dist > 0 else 0.0, 4),
        "mae_r": round(mae_r, 4),
        "bars_held": max(1, exit_bar_i - fill_idx + 1),
    }


def _calc_post_tp_excursion(side: str, entry: float, sl: float, tp: float, bars_15m: list[dict], fill_idx: int, horizon_bars: int = 288) -> float:
    """Max favorable price reached (as multiple of original TP distance) before hitting entry."""
    is_long = side == "long"
    tp_dist = abs(tp - entry)
    if tp_dist <= 0:
        return 0.0
    max_tp_mult = 0.0
    end_idx = min(len(bars_15m), fill_idx + horizon_bars)
    hit_tp = False
    for i in range(fill_idx, end_idx):
        b = bars_15m[i]
        hi, lo = float(b["high"]), float(b["low"])
        if not hit_tp:
            if (is_long and lo <= sl) or ((not is_long) and hi >= sl):
                break
            if (is_long and hi >= tp) or ((not is_long) and lo <= tp):
                hit_tp = True
                max_tp_mult = max(max_tp_mult, ((hi - entry) if is_long else (entry - lo)) / tp_dist)
        else:
            # After TP hit, measure how far it ran before pulling back to entry
            if (is_long and lo <= entry) or ((not is_long) and hi >= entry):
                break
            max_tp_mult = max(max_tp_mult, ((hi - entry) if is_long else (entry - lo)) / tp_dist)
    return round(max_tp_mult, 3)


def _portfolio_stats(trades: list[dict], base_outcomes: list[dict]) -> dict:
    n = len(trades)
    if n == 0:
        return {"n": 0}
    rs = [t["net_r"] for t in trades]
    net_r = sum(rs)
    eq = 0.0
    peak = 0.0
    max_dd = 0.0
    consec_loss = 0
    max_consec_loss = 0
    wins = 0
    for r in rs:
        eq += r
        peak = max(peak, eq)
        max_dd = max(max_dd, peak - eq)
        if r > 0:
            wins += 1
            consec_loss = 0
        else:
            consec_loss += 1
            max_consec_loss = max(max_consec_loss, consec_loss)

    trig_n = sum(1 for t in trades if t["triggered"])
    stopped_trig = sum(1 for t in trades if t["stopped_after_trigger"])
    regrets = sum(1 for t in trades if t["regret"])
    base_sl_n = sum(1 for b in base_outcomes if b["exit_reason"] == "sl")
    saved_n = sum(
        1 for t, b in zip(trades, base_outcomes)
        if b["exit_reason"] == "sl" and t["net_r"] > 0
    )
    return {
        "n": n,
        "net_r": round(net_r, 2),
        "avg_r": round(net_r / n, 3),
        "win_rate": round(wins / n * 100.0, 1),
        "max_dd_r": round(max_dd, 2),
        "calmar": round(net_r / max_dd, 2) if max_dd > 0 else (99.0 if net_r > 0 else 0.0),
        "max_consec_loss": max_consec_loss,
        "triggered_n": trig_n,
        "stopped_after_trig": stopped_trig,
        "regret_n": regrets,
        "regret_rate_pct": round(regrets / stopped_trig * 100.0, 1) if stopped_trig else 0.0,
        "saved_from_sl_n": saved_n,
        "saved_rate_pct": round(saved_n / base_sl_n * 100.0, 1) if base_sl_n else 0.0,
    }


def analyze() -> dict:
    cfg = load_system_config()
    fee_rt = 2.0 * float(taker_fee_rate())  # 0.0015 (0.15%)
    bars_by_sym = {s: load_klines(s, "15m", cfg) for s in SYMBOLS}
    idx_by_sym = {
        s: {int(b["open_time"]): i for i, b in enumerate(bars)}
        for s, bars in bars_by_sym.items()
    }

    recs = _load_cached_records()
    # Summary of LLM decisions
    summary = {"total_ok": len(recs), "by_symbol": {}, "actions": {}, "hg_allowed": 0, "hg_blocked": 0, "filled": 0}
    filled_trades: list[dict] = []

    for r in sorted(recs, key=lambda x: (int(x["cutoff_ms"]), x["symbol"])):
        sym = r["symbol"]
        dec = r["decision"]
        act = str(dec.get("action") or "HOLD").upper()
        summary["actions"][act] = summary["actions"].get(act, 0) + 1
        sb = summary["by_symbol"].setdefault(sym, {"ok": 0, "HOLD": 0, "LIMIT": 0, "MARKET": 0, "hg_ok": 0, "filled": 0})
        sb["ok"] += 1
        sb[act] = sb.get(act, 0) + 1
        if act not in ("LIMIT", "MARKET"):
            continue
        hg_ok = bool((r.get("hard_guard") or {}).get("allowed"))
        if not hg_ok:
            summary["hg_blocked"] += 1
            continue
        summary["hg_allowed"] += 1
        sb["hg_ok"] += 1

        bars = bars_by_sym[sym]
        cutoff_ms = int(r["cutoff_ms"])
        # First bar starting at or after cutoff_ms
        start_idx = idx_by_sym[sym].get(cutoff_ms)
        if start_idx is None:
            for j, b in enumerate(bars):
                if int(b["open_time"]) >= cutoff_ms:
                    start_idx = j
                    break
        if start_idx is None:
            continue
        fill = _find_entry_bar(r, bars, start_idx)
        if fill is None:
            continue
        fill_idx, fill_px = fill
        order = dec["order"]
        side = str(order["side"]).lower()
        sl = float(order["stop_loss"])
        tp = float(order["take_profit"])
        # Basic sanity check
        if (side == "long" and not (sl < fill_px < tp)) or (side == "short" and not (tp < fill_px < sl)):
            continue
        summary["filled"] += 1
        sb["filled"] += 1
        base = _simulate_trade_scheme(
            side=side, entry=fill_px, sl=sl, tp=tp, bars_15m=bars, fill_idx=fill_idx, fee_rt=fee_rt
        )
        post_tp = _calc_post_tp_excursion(side, fill_px, sl, tp, bars, fill_idx) if base["exit_reason"] == "tp" else 0.0
        filled_trades.append({
            "symbol": sym,
            "cutoff_ms": cutoff_ms,
            "cutoff_utc": r.get("cutoff_utc"),
            "action": act,
            "side": side,
            "entry": fill_px,
            "sl": sl,
            "tp": tp,
            "rr_nominal": round(abs(tp - fill_px) / abs(fill_px - sl), 2),
            "fill_idx": fill_idx,
            "baseline": base,
            "post_tp_mult": post_tp,
        })

    # Part 1: MFE Diagnostic on Baseline
    base_list = [t["baseline"] for t in filled_trades]
    losers = [t for t in filled_trades if t["baseline"]["exit_reason"] == "sl"]
    winners = [t for t in filled_trades if t["baseline"]["exit_reason"] == "tp"]

    def _pct(num: int, den: int) -> float:
        return round(num / den * 100.0, 1) if den else 0.0

    mfe_diag = {
        "n_filled": len(filled_trades),
        "n_tp": len(winners),
        "n_sl": len(losers),
        "n_timeout": len(filled_trades) - len(winners) - len(losers),
        "losers_mfe": {
            "ge_0.5R": f"{sum(1 for t in losers if t['baseline']['mfe_r'] >= 0.5)}/{len(losers)} ({_pct(sum(1 for t in losers if t['baseline']['mfe_r'] >= 0.5), len(losers))}%)",
            "ge_0.75R": f"{sum(1 for t in losers if t['baseline']['mfe_r'] >= 0.75)}/{len(losers)} ({_pct(sum(1 for t in losers if t['baseline']['mfe_r'] >= 0.75), len(losers))}%)",
            "ge_1.0R": f"{sum(1 for t in losers if t['baseline']['mfe_r'] >= 1.0)}/{len(losers)} ({_pct(sum(1 for t in losers if t['baseline']['mfe_r'] >= 1.0), len(losers))}%)",
            "ge_1.25R": f"{sum(1 for t in losers if t['baseline']['mfe_r'] >= 1.25)}/{len(losers)} ({_pct(sum(1 for t in losers if t['baseline']['mfe_r'] >= 1.25), len(losers))}%)",
            "ge_60pct_tp": f"{sum(1 for t in losers if t['baseline']['mfe_tp_pct'] >= 0.60)}/{len(losers)} ({_pct(sum(1 for t in losers if t['baseline']['mfe_tp_pct'] >= 0.60), len(losers))}%)",
            "ge_75pct_tp": f"{sum(1 for t in losers if t['baseline']['mfe_tp_pct'] >= 0.75)}/{len(losers)} ({_pct(sum(1 for t in losers if t['baseline']['mfe_tp_pct'] >= 0.75), len(losers))}%)",
        },
        "winners_post_tp": {
            "reached_1.5x_tp": f"{sum(1 for t in winners if t['post_tp_mult'] >= 1.5)}/{len(winners)} ({_pct(sum(1 for t in winners if t['post_tp_mult'] >= 1.5), len(winners))}%)",
            "reached_2.0x_tp": f"{sum(1 for t in winners if t['post_tp_mult'] >= 2.0)}/{len(winners)} ({_pct(sum(1 for t in winners if t['post_tp_mult'] >= 2.0), len(winners))}%)",
        },
    }

    # Part 2: Controlled Horizontal Comparison Schemes
    schemes = [
        ("0. Baseline (Fixed SL/TP)", dict()),
        ("1. Pure BE @ 75% TP -> SL +0.15R (15s)", dict(trigger_kind="tp_pct", trigger_val=0.75, partial_frac=0.0, new_sl_r=0.15)),
        ("2. Pure BE @ 1.25R -> SL +0.15R (15s)", dict(trigger_kind="r_mult", trigger_val=1.25, partial_frac=0.0, new_sl_r=0.15)),
        ("3. Half-TP @ 65% TP -> SL +0.15R (keep TP)", dict(trigger_kind="tp_pct", trigger_val=0.65, partial_frac=0.5, new_sl_r=0.15)),
        ("4. Half-TP @ 75% TP -> SL +0.15R (keep TP)", dict(trigger_kind="tp_pct", trigger_val=0.75, partial_frac=0.5, new_sl_r=0.15)),
        ("5. Half-TP @ 75% TP -> SL -0.25R breath (keep TP)", dict(trigger_kind="tp_pct", trigger_val=0.75, partial_frac=0.5, new_sl_r=-0.25)),
        ("6. Half-TP @ 75% TP -> SL +0.15R (15m close)", dict(trigger_kind="tp_pct", trigger_val=0.75, confirm_on_close=True, partial_frac=0.5, new_sl_r=0.15)),
        ("7. Half-TP @ 85% TP -> SL +0.15R (keep TP)", dict(trigger_kind="tp_pct", trigger_val=0.85, partial_frac=0.5, new_sl_r=0.15)),
        ("8. Half-TP @ 1.0R -> SL +0.15R (keep TP)", dict(trigger_kind="r_mult", trigger_val=1.0, partial_frac=0.5, new_sl_r=0.15)),
        ("9. Half-TP @ 1.0R -> SL -0.25R breath (keep TP)", dict(trigger_kind="r_mult", trigger_val=1.0, partial_frac=0.5, new_sl_r=-0.25)),
        ("10. Half-TP @ 1.25R -> SL +0.15R (keep TP)", dict(trigger_kind="r_mult", trigger_val=1.25, partial_frac=0.5, new_sl_r=0.15)),
        ("11. Half-TP @ 1.25R -> SL -0.25R breath (keep TP)", dict(trigger_kind="r_mult", trigger_val=1.25, partial_frac=0.5, new_sl_r=-0.25)),
        ("12. Half-TP @ 1.5R -> SL +0.15R (keep TP)", dict(trigger_kind="r_mult", trigger_val=1.5, partial_frac=0.5, new_sl_r=0.15)),
        ("13. Half-TP+Runner(2xTP) @ 75% TP -> SL +0.15R", dict(trigger_kind="tp_pct", trigger_val=0.75, partial_frac=0.5, new_sl_r=0.15, runner_mode="tp_2x")),
        ("14. Half-TP+Runner(2xTP) @ 75% TP -> SL -0.25R", dict(trigger_kind="tp_pct", trigger_val=0.75, partial_frac=0.5, new_sl_r=-0.25, runner_mode="tp_2x")),
        ("15. Half-TP+Runner(2xTP) @ 1.25R -> SL +0.15R", dict(trigger_kind="r_mult", trigger_val=1.25, partial_frac=0.5, new_sl_r=0.15, runner_mode="tp_2x")),
        ("16. Half-TP+Runner(2xTP) @ 1.25R -> SL -0.25R", dict(trigger_kind="r_mult", trigger_val=1.25, partial_frac=0.5, new_sl_r=-0.25, runner_mode="tp_2x")),
        ("17. Half-TP+Trail(1.0R) @ 75% TP -> SL +0.15R", dict(trigger_kind="tp_pct", trigger_val=0.75, partial_frac=0.5, new_sl_r=0.15, runner_mode="trail_r", trail_pullback_r=1.0)),
        ("18. Half-TP+Trail(1.0R) @ 1.25R -> SL -0.25R", dict(trigger_kind="r_mult", trigger_val=1.25, partial_frac=0.5, new_sl_r=-0.25, runner_mode="trail_r", trail_pullback_r=1.0)),
    ]

    mid_ms = _iso_ms("2026-11-25")  # First-30d vs Last-30d split
    scheme_results = []
    for name, kw in schemes:
        outs = [
            _simulate_trade_scheme(
                side=t["side"], entry=t["entry"], sl=t["sl"], tp=t["tp"],
                bars_15m=bars_by_sym[t["symbol"]], fill_idx=t["fill_idx"],
                fee_rt=fee_rt, **kw,
            )
            for t in filled_trades
        ]
        overall = _portfolio_stats(outs, base_list)
        by_sym = {}
        for s in SYMBOLS:
            sub_o = [o for o, t in zip(outs, filled_trades) if t["symbol"] == s]
            sub_b = [b for b, t in zip(base_list, filled_trades) if t["symbol"] == s]
            by_sym[s] = _portfolio_stats(sub_o, sub_b)
        h1_o = [o for o, t in zip(outs, filled_trades) if t["cutoff_ms"] < mid_ms]
        h1_b = [b for b, t in zip(base_list, filled_trades) if t["cutoff_ms"] < mid_ms]
        h2_o = [o for o, t in zip(outs, filled_trades) if t["cutoff_ms"] >= mid_ms]
        h2_b = [b for b, t in zip(base_list, filled_trades) if t["cutoff_ms"] >= mid_ms]
        scheme_results.append({
            "name": name,
            "overall": overall,
            "by_symbol": by_sym,
            "first_30d": _portfolio_stats(h1_o, h1_b),
            "last_30d": _portfolio_stats(h2_o, h2_b),
        })

    # Action split (LIMIT vs MARKET) on Baseline
    by_action = {}
    for act in ("LIMIT", "MARKET"):
        sub_b = [t["baseline"] for t in filled_trades if t["action"] == act]
        by_action[act] = _portfolio_stats(sub_b, sub_b)

    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "fee_rt_pct": round(fee_rt * 100.0, 4),
        "summary": summary,
        "by_action_baseline": by_action,
        "mfe_diag": mfe_diag,
        "schemes": scheme_results,
    }
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    # Render Markdown report
    lines = [
        "# One-Shot Exit Management & MFE Study (60d Same-Source Gemini Flash)",
        "",
        f"- Generated: `{report['generated_at']}` | Fee: `{report['fee_rt_pct']}%` round-trip",
        f"- Total OK LLM runs: **{summary['total_ok']}** | Actions: `{summary['actions']}` | Hard-Guard OK: **{summary['hg_allowed']}** (blocked {summary['hg_blocked']}) | Filled trades: **{summary['filled']}**",
        f"- Per-symbol: `{summary['by_symbol']}`",
        f"- Baseline by action: `LIMIT={by_action.get('LIMIT')}` | `MARKET={by_action.get('MARKET')}`",
        "",
        "## 1. Parameter-Free MFE / Post-TP Diagnostics",
        f"- Baseline outcomes: **TP={mfe_diag['n_tp']}**, **SL={mfe_diag['n_sl']}**, **Timeout={mfe_diag['n_timeout']}** (n={mfe_diag['n_filled']})",
        f"- Losers MFE before hitting SL: `{mfe_diag['losers_mfe']}`",
        f"- Winners post-TP excursion (before pulling back to entry): `{mfe_diag['winners_post_tp']}`",
        "",
        "## 2. Horizontal Comparison Matrix (All Symbols Combined)",
        "",
        "| Scheme | Net R | Avg R | Win% | Max DD R | Calmar | Max Loss Streak | Trig | Regret% | Saved% | BTC R | ETH R | SOL R | H1 R | H2 R |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for sr in scheme_results:
        o = sr["overall"]
        bs = sr["by_symbol"]
        h1 = sr["first_30d"]
        h2 = sr["last_30d"]
        lines.append(
            f"| {sr['name']} | {o.get('net_r',0):+.2f} | {o.get('avg_r',0):+.3f} | {o.get('win_rate',0):.1f}% "
            f"| {o.get('max_dd_r',0):.2f} | {o.get('calmar',0):.2f} | {o.get('max_consec_loss',0)} "
            f"| {o.get('triggered_n',0)} | {o.get('regret_rate_pct',0):.1f}% | {o.get('saved_rate_pct',0):.1f}% "
            f"| {bs['BTCUSDT'].get('net_r',0):+.2f} | {bs['ETHUSDT'].get('net_r',0):+.2f} | {bs['SOLUSDT'].get('net_r',0):+.2f} "
            f"| {h1.get('net_r',0):+.2f} | {h2.get('net_r',0):+.2f} |"
        )
    md = "\n".join(lines) + "\n"
    (OUT_DIR / "report.md").write_text(md, encoding="utf-8")
    print(md, flush=True)
    return report


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-symbol", type=int, default=55)
    ap.add_argument("--sleep", type=float, default=9.0)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--collect", action="store_true")
    ap.add_argument("--analyze", action="store_true")
    args = ap.parse_args(argv)

    if args.dry_run:
        collect(args.per_symbol, args.sleep, dry_run=True)
        return 0
    if args.collect:
        collect(args.per_symbol, args.sleep, dry_run=False)
    if args.analyze or args.collect:
        analyze()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
