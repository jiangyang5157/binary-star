"""Multi-strategy portfolio（one symbol one order, priority arbitration）.

Phase 1 scope:
- 多个 strategy release 绑定同一 symbol；显式 priority（越小越优先）。
- **同一时刻最多一个 OrderIntent / 一个仓位**；flat 时按 priority 取第一个合法 enter；
  其他候选记 `suppressed_by_priority`；已有持仓/挂单时所有 enter 记 `suppressed_busy`。
- 只有 owner（进入该仓位的 release）拥有该仓位；退出为固定 SL/TP（与 v1 相同，无 trailing/partial）。
- 这是 research/portfolio simulator；live/stage 的 stateful arbitration 仍待接入（阶段 2）。
"""
from __future__ import annotations

import copy
import math
from collections import Counter, defaultdict
from typing import Any, Dict, List, Optional

from src.pipeline.strategy_decision.config import cost_model
from src.store.history import load_klines


def _index(bars: List[dict]) -> Dict[int, int]:
    return {int(b["open_time"]): i for i, b in enumerate(bars)}


def validate_portfolio_rules(portfolio: Optional[dict]) -> dict:
    p = dict(portfolio or {"max_positions": 1, "selection": "priority"})
    if int(p.get("max_positions", 1) or 1) != 1:
        raise ValueError("portfolio.max_positions 目前只支持 1（one symbol one order）")
    if str(p.get("selection") or "priority") != "priority":
        raise ValueError("portfolio.selection 目前只支持 priority")
    if "live_enabled" in p and not isinstance(p["live_enabled"], bool):
        raise ValueError("portfolio.live_enabled 必须是 bool")
    return p


def order_candidates(candidates: List[dict]) -> List[dict]:
    """按 priority 升序排候选；要求 priority 唯一（loader 已校验；仿真再做一次防御）。"""
    prs = [int(c.get("priority", 0)) for c in candidates]
    if len(set(prs)) != len(prs):
        raise ValueError("portfolio candidates 的 priority 必须唯一")
    return sorted(candidates, key=lambda c: int(c.get("priority", 0)))


def _own_cfg(dec_cfgs: Dict[str, dict], release: str) -> dict:
    if release not in dec_cfgs:
        raise ValueError(f"missing dec_cfg for release {release!r}")
    return dec_cfgs[release]


def simulate_portfolio(symbol: str, decisions_by_release: Dict[str, List[dict]], cfg: dict,
                       dec_cfgs: Dict[str, dict], portfolio: Optional[dict] = None) -> dict:
    """事件驱动、单仓位、按 priority 仲裁的 portfolio 模拟器（research）。

    decisions_by_release[release] = [{"ts": int, "branch": str, "decision": {...}}, ...]
    - 只支持 order_type=market、read_mode=none、exit_overlay=none（阶段 1）。
    - 同一 ts 多个 enter → priority 最小者 selected；其他 suppressed_by_priority。
    - 仓位存在（从 fill bar 到 exit bar，含 exit bar 的 ts）时 → 所有 enter 计 suppressed_busy。
    - 退出：固定 SL/TP，SL first，gap-through open∓slip（与 `eval_strategy_decision._simulate_symbol` 相同）。
    - 不做 trailing/partial；不改变单策略结果（单 release 时等价）。
    """
    portfolio = validate_portfolio_rules(portfolio)
    if not decisions_by_release:
        raise ValueError("portfolio 没有策略")
    releases = list(decisions_by_release.keys())
    if len(set(releases)) != len(releases):
        raise ValueError("portfolio release 重复")
    priorities = {}
    for rel in releases:
        dc = _own_cfg(dec_cfgs, rel)
        if str(dc.get("read_mode") or "none") != "none":
            raise ValueError(f"{symbol}: portfolio phase1 只支持 read_mode=none ({rel})")
        if str((dc.get("exit_overlay") or {}).get("mode") or "none") != "none":
            raise ValueError(f"{symbol}: portfolio phase1 只支持 exit_overlay=none ({rel})")
        priorities[rel] = int(dc.get("priority", 0))

    micro_iv = str((cfg["data"]["timeframes"]["micro"] or {}).get("interval", "15m"))
    bars = load_klines(symbol, micro_iv, cfg)
    idx = _index(bars)
    cost = cost_model(symbol)
    fee_rate = float(cost["taker_fee_rate"]); slip = float(cost["sl_slippage_buffer"])

    # 按 ts 合并所有策略的 decisions；同一 (ts, release) 只取一条
    by_ts: Dict[int, Dict[str, dict]] = defaultdict(dict)
    for rel in releases:
        for d in decisions_by_release[rel]:
            by_ts[int(d["ts"])][rel] = d

    counts = {rel: {"enter_signals": 0, "selected": 0, "suppressed_by_priority": 0,
                    "suppressed_busy": 0, "timeout": 0} for rel in releases}
    trades: List[dict] = []
    selected_events: List[dict] = []
    suppressed_events: List[dict] = []
    open_end = 0
    busy_until_idx = -1

    for ts in sorted(by_ts):
        start = idx.get(int(ts))
        if start is None:
            continue
        row = by_ts[ts]
        # count raw enter candidates
        enter_rels = []
        for rel in releases:
            d = row.get(rel)
            if d is None:
                continue
            if (d.get("decision") or {}).get("action") == "enter":
                enter_rels.append(rel)
                counts[rel]["enter_signals"] += 1
        if not enter_rels:
            continue
        if start <= busy_until_idx:
            for rel in sorted(enter_rels, key=lambda r: (priorities[r], releases.index(r))):
                counts[rel]["suppressed_busy"] += 1
                suppressed_events.append({"ts": int(ts), "release": rel, "reason": "busy"})
            continue

        cands = []
        for rel in enter_rels:
            dc = _own_cfg(dec_cfgs, rel)
            oi = (row[rel]["decision"].get("order_intent") or {})
            if str(oi.get("order_type") or "market").lower() != "market":
                continue
            cands.append({"release": rel, "priority": priorities[rel], "decision": row[rel]["decision"]})
        if not cands:
            continue
        cands = order_candidates(cands)
        chosen = cands[0]
        rel = chosen["release"]; dec = chosen["decision"]; oi = dec.get("order_intent") or {}
        counts[rel]["selected"] += 1
        selected_events.append({"ts": int(ts), "release": rel, "priority": priorities[rel],
                                "suppressed_by_priority": [c["release"] for c in cands[1:]]})
        for c in cands[1:]:
            counts[c["release"]]["suppressed_by_priority"] += 1
            suppressed_events.append({"ts": int(ts), "release": c["release"], "reason": "priority", "winner": rel})

        side = str(dec.get("side") or "")
        entry_ref = float(oi.get("entry") or 0.0)
        sl = float(oi.get("stop_loss") or 0.0); tp = float(oi.get("take_profit") or 0.0)
        # market fill at next micro bar open
        if start + 1 >= len(bars):
            counts[rel]["timeout"] += 1
            busy_until_idx = len(bars) - 1
            continue
        fill_i = start + 1
        entry = float(bars[fill_i]["open"])
        risk_unit = abs(entry - sl) + slip
        exit_price = None; exit_reason = None; closed_i = None; exit_stop = None
        for j in range(fill_i, len(bars)):
            b = bars[j]
            if side == "long":
                gap_stop = float(b["open"]) <= sl
                hit_sl = gap_stop or float(b["low"]) <= sl
                hit_tp = float(b["high"]) >= tp
                if hit_sl:
                    exit_price = (float(b["open"]) - slip) if gap_stop else (sl - slip)
                    exit_reason = "sl"; exit_stop = sl; closed_i = j; break
                if hit_tp:
                    exit_price = tp; exit_reason = "tp"; exit_stop = sl; closed_i = j; break
            else:
                gap_stop = float(b["open"]) >= sl
                hit_sl = gap_stop or float(b["high"]) >= sl
                hit_tp = float(b["low"]) <= tp
                if hit_sl:
                    exit_price = (float(b["open"]) + slip) if gap_stop else (sl + slip)
                    exit_reason = "sl"; exit_stop = sl; closed_i = j; break
                if hit_tp:
                    exit_price = tp; exit_reason = "tp"; exit_stop = sl; closed_i = j; break
        if exit_price is None:
            open_end += 1
            busy_until_idx = len(bars) - 1
            continue
        busy_until_idx = closed_i
        fee = 2.0 * fee_rate * entry
        gross = (exit_price - entry) if side == "long" else (entry - exit_price)
        net = gross - fee
        r = net / risk_unit
        trades.append({"ts": int(ts), "branch": str(dec.get("branch") or rel), "side": side,
                       "order_type": "market", "entry": entry, "exit": exit_price,
                       "sl": sl, "tp": tp, "exit_stop": exit_stop, "exit_reason": exit_reason,
                       "gross": gross, "fee": fee, "net": net, "r": r, "risk_unit": risk_unit,
                       "bars_held": closed_i - fill_i + 1, "fill_wait_bars": fill_i - start,
                       "fill_ts": int(bars[fill_i]["open_time"]), "exit_ts": int(bars[closed_i]["open_time"]),
                       "owner_release": rel, "owner_strategy_id": str(dec.get("strategy_id") or ""),
                       "owner_priority": priorities[rel],
                       "selected_release": rel, "suppressed_enter_releases": [c["release"] for c in cands[1:]]})

    return {"symbol": symbol, "trades": trades, "open_end": open_end,
            "counts": counts, "selected_events": selected_events, "suppressed_events": suppressed_events,
            "releases": releases, "priorities": priorities, "portfolio": portfolio}
