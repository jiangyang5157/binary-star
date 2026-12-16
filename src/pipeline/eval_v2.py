"""评估 v2（纯函数、无 IO、0 LLM）：单仓位 accepted 过滤 + 多折 + 成本明细 + 门禁。

背景（见 docs/evolution-v2-proposal.md）：
- v1 回测/进化对每个 ts 的订单独立评估，但 live ``loop.py`` 是单仓位状态机（pending/open 时不再接新决策）；
- v1 成本口径（fee 0.0004/边、无 SL buffer）偏乐观；v2 审计已是 fee 0.001/边 + SL buffer；
- v1 验收只看单一 70/30 + total_r，未要求成本后正期望 / 毛 edge / folds / 最小样本。

本模块约定：
- ``rows``: ``[{"ts": int, "order": dict|None, "result": dict|None}, ...]``（``order`` 为 chosen order dict；
  ``result`` 为 audit outcome / TradeResult.__dict__；hold 行可保留，自动忽略）；
- 单仓位：按 ts 升序，上一笔 busy（pending 直到 fill_window 结束 / 成交后直到出场 bar 结束）期间的新订单记为
  skipped_overlap；accepted 才计入 fitness / 验收；
- 成本：``net_r`` = audit/模拟 outcome 的 pnl_r（已含 fee+SL buffer）；``fee_r`` = Σ 2·fee·entry/risk；
  ``gross_r`` = net_r + fee_r（≈ 未扣 taker fee、仍含 SL buffer；fee 也影响 breakeven，故为近似）；
  ``breakeven_fee`` = gross_r / (2·Σentry/risk)（每边费率；gross_r≤0 → None）；
- 门禁（默认阈值见 ``GATE_DEFAULTS``；可按 symbol/用户调整，报告须显式记录）：
  1. test net R > baseline test net R + margin 且 test net R > 0；
  2. **≥2/3 折 net R > 0**（不只看单一 test/某一折）；
  3. accepted closed 总数 ≥ min_fills_total、test accepted closed ≥ min_fills_test；
  4. breakeven_fee ≥ min_breakeven_fee（每边；防成本吃光）；
  5. **accepted 总 net R > 0 且 train accepted net R > 0**（绝对成本后正期望，不只是「比差基线少亏」）；
  6. train/test 不同时反向（train>0 且 test<0 拒绝）；
  另有 fragile 提示（样本小/靠少数大赢/单折集中/单仓位过滤改变正负号）。
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

GATE_DEFAULTS: Dict[str, Any] = {
    "min_fills_total": 15,       # accepted closed 总数（resolved tp/sl）
    "min_fills_test": 5,         # accepted test closed
    "margin": 1.0,               # test net R 需超过 baseline 的量（R）
    "min_breakeven_fee": 0.0008, # 每边；防成本吃光（实际 taker 0.001/边）
    "fold_positive_min": 2,      # 3 折中至少几折 net R > 0
    "train_ratio": 0.7,
    "n_folds": 3,
}


def busy_until(ts: int, outcome: Optional[dict], fill_window: int, micro_ms: int) -> int:
    """live 单仓位下，该订单占用状态机到何时（ms）——与 loop.py 近似对齐。"""
    if not outcome:
        return int(ts) + int(fill_window) * int(micro_ms)   # 无 audit（pending/未决）：按 pending 超时
    reason = outcome.get("exit_reason")
    if reason == "no_fill":
        return int(ts) + int(fill_window) * int(micro_ms)
    fi, bh = outcome.get("bars_to_fill"), outcome.get("bars_held")
    if reason in ("tp", "sl", "open") and fi is not None and bh is not None:
        return int(ts) + int(micro_ms) * (1 + int(fi) + int(bh))
    return int(ts) + int(fill_window) * int(micro_ms)


def filter_single_position(rows: List[dict], fill_window: int, micro_ms: int
                           ) -> Tuple[List[dict], List[dict]]:
    """按 live 单仓位近似过滤重叠订单 → (accepted_rows, skipped_rows)。只处理有 order 的行。"""
    orders = sorted([r for r in rows if r.get("order")], key=lambda r: int(r.get("ts") or 0))
    accepted: List[dict] = []
    skipped: List[dict] = []
    busy = 0
    for r in orders:
        ts = int(r.get("ts") or 0)
        if ts < busy:
            skipped.append(r)
            continue
        accepted.append(r)
        busy = max(busy, busy_until(ts, r.get("result"), fill_window, micro_ms))
    return accepted, skipped


def _pnl_list(rows: List[dict]) -> List[float]:
    out = []
    for r in rows:
        o = r.get("result") or {}
        if o.get("exit_reason") in ("tp", "sl") and o.get("pnl_r") is not None:
            out.append(float(o["pnl_r"]))
    return out


def metrics(rows: List[dict], fee_rate: float = 0.001) -> dict:
    """一组订单行的指标（hold 行忽略）：counts + 成本后 R + 成本结构 + 回撤/连亏。"""
    orders = [r for r in rows if r.get("order")]
    filled = [r for r in orders if (r.get("result") or {}).get("filled")]
    closed = [r for r in filled if (r.get("result") or {}).get("exit_reason") in ("tp", "sl")
              and (r.get("result") or {}).get("pnl_r") is not None]
    opened = [r for r in filled if (r.get("result") or {}).get("exit_reason") == "open"]
    no_fill = [r for r in orders if (r.get("result") or {}).get("exit_reason") == "no_fill"]
    pnls = _pnl_list(closed)
    wins = [p for p in pnls if p > 0]
    # 成本结构（fee 精确按公式；SL buffer 已含在 outcome 的 net 中）
    sum_er = 0.0
    fee_r = 0.0
    risk_pcts: List[float] = []
    for r in closed:
        o = r.get("order") or {}
        try:
            entry, sl = float(o["entry"]), float(o["sl"])
        except Exception:
            continue
        risk = abs(entry - sl)
        if risk > 0 and entry > 0:
            er = entry / risk
            sum_er += er
            fee_r += 2.0 * float(fee_rate) * er
            risk_pcts.append(risk / entry * 100.0)
    total = sum(pnls)
    gross = total + fee_r
    be_fee = (gross / (2.0 * sum_er)) if (gross > 0 and sum_er > 0) else None
    cum = peak = dd = 0.0
    cons = max_cons = 0
    for p in pnls:
        cum += p
        peak = max(peak, cum)
        dd = min(dd, cum - peak)
        if p <= 0:
            cons += 1
            max_cons = max(max_cons, cons)
        else:
            cons = 0
    return {
        "orders": len(orders), "fills": len(filled), "closed": len(closed),
        "open": len(opened), "no_fill": len(no_fill),
        "tp": sum(1 for r in closed if r["result"]["exit_reason"] == "tp"),
        "sl": sum(1 for r in closed if r["result"]["exit_reason"] == "sl"),
        "wins": len(wins), "win_rate": round(len(wins) / len(closed), 4) if closed else None,
        "avg_r": round(total / len(closed), 4) if closed else None,
        "total_r": round(total, 4),
        "gross_r": round(gross, 4),
        "fee_r": round(fee_r, 4),
        "breakeven_fee": round(be_fee, 6) if be_fee is not None else None,
        "avg_risk_pct": round(sum(risk_pcts) / len(risk_pcts), 3) if risk_pcts else None,
        "max_dd_r": round(dd, 4), "max_cons_loss": max_cons,
        # 集中度：去掉最大 1/2 笔后的总 R（用于 fragile「靠少数大赢」）
        "top1_removed_total_r": round(total - max(pnls), 4) if pnls else None,
        "top2_removed_total_r": round(total - sum(sorted(pnls)[-2:]), 4) if len(pnls) >= 2 else None,
    }


def _fold_bounds(usable_ts: List[int], n: int) -> List[Tuple[int, int]]:
    if not usable_ts:
        return [(0, 0)] * n
    t0, t1 = min(usable_ts), max(usable_ts)
    span = max(1, t1 - t0 + 1)
    out = []
    for i in range(n):
        lo = t0 + i * span // n
        hi = t0 + (i + 1) * span // n if i < n - 1 else t1 + 1
        out.append((lo, hi))
    return out


def evaluate(rows: List[dict], usable_ts: List[int], fill_window: int, micro_ms: int,
             fee_rate: float = 0.001, train_ratio: float = 0.7, n_folds: int = 3) -> dict:
    """完整评估：all vs accepted（单仓位）+ 70/30 + n 折 + 成本结构。"""
    ts_sorted = sorted(int(t) for t in usable_ts)
    accepted, skipped = filter_single_position(rows, fill_window, micro_ms)
    all_m = metrics(rows, fee_rate)
    acc_m = metrics(accepted, fee_rate)
    split_ts: Optional[int] = None
    if ts_sorted:
        split_ts = ts_sorted[max(0, int(len(ts_sorted) * train_ratio) - 1)]
    if split_ts is None:
        train_rows, test_rows = [], []
    else:
        train_rows = [r for r in accepted if int(r.get("ts") or 0) <= split_ts]
        test_rows = [r for r in accepted if int(r.get("ts") or 0) > split_ts]
    bounds = _fold_bounds(ts_sorted, n_folds)
    folds = []
    for i, (lo, hi) in enumerate(bounds):
        fr = [r for r in accepted if lo <= int(r.get("ts") or 0) < hi]
        folds.append({"fold": i + 1, "from_ts": lo, "to_ts": hi - 1, **metrics(fr, fee_rate)})
    return {
        "all": all_m,
        "accepted": acc_m,
        "skipped_overlap": len(skipped),
        "split": {"train": metrics(train_rows, fee_rate), "test": metrics(test_rows, fee_rate),
                  "split_ts": split_ts, "train_ratio": train_ratio},
        "folds": folds,
    }


def gate_check(cand_eval: dict, base_eval: dict, *, margin: float = GATE_DEFAULTS["margin"],
               min_fills: int = 0, min_fills_test: int = 0,
               min_fills_total: int = GATE_DEFAULTS["min_fills_total"],
               min_fills_test_gate: int = GATE_DEFAULTS["min_fills_test"],
               min_breakeven_fee: float = GATE_DEFAULTS["min_breakeven_fee"],
               fold_positive_min: int = GATE_DEFAULTS["fold_positive_min"]) -> dict:
    """v2 门禁检查（全部条件通过才 accepted）。``min_fills``/``min_fills_test`` 是旧 UI 门槛，
    与 v2 下限取更严者（``min_fills_total`` / ``min_fills_test``）。"""
    c_test = cand_eval["split"]["test"]
    b_test = base_eval["split"]["test"]
    c_train = cand_eval["split"]["train"]
    c_acc = cand_eval["accepted"]
    folds = [f["total_r"] for f in cand_eval["folds"]]
    pos_folds = sum(1 for x in folds if x > 0)
    need_total = max(int(min_fills_total), int(min_fills or 0))
    need_test = max(int(min_fills_test_gate), int(min_fills_test or 0))
    checks = {
        "test_beats_baseline": round(c_test["total_r"] - b_test["total_r"], 6) > float(margin),
        "test_positive": c_test["total_r"] > 0,
        "folds_positive": pos_folds >= int(fold_positive_min),
        "fills_total": c_acc["closed"] >= need_total,
        "fills_test": c_test["closed"] >= need_test,
        "breakeven_fee": (c_acc["breakeven_fee"] is not None
                          and c_acc["breakeven_fee"] >= float(min_breakeven_fee)),
        "accepted_total_positive": c_acc["total_r"] > 0,
        "train_positive": c_train["total_r"] > 0,
        "train_test_not_opposite": not (c_train["total_r"] > 0 and c_test["total_r"] < 0),
    }
    thresholds = {
        "margin": float(margin), "min_fills_total": need_total, "min_fills_test": need_test,
        "min_breakeven_fee": float(min_breakeven_fee), "fold_positive_min": int(fold_positive_min),
    }
    gross = [
        ("test net", c_test["total_r"], ">", round(b_test["total_r"] + float(margin), 4)),
        ("test net", c_test["total_r"], ">", 0),
        ("positive folds", pos_folds, ">=", int(fold_positive_min)),
        ("accepted closed", c_acc["closed"], ">=", need_total),
        ("test closed", c_test["closed"], ">=", need_test),
        ("breakeven fee/边", c_acc["breakeven_fee"], ">=", float(min_breakeven_fee)),
        ("accepted total net", c_acc["total_r"], ">", 0),
        ("train accepted net", c_train["total_r"], ">", 0),
    ]
    return {"accepted": all(checks.values()), "checks": checks, "thresholds": thresholds,
            "pos_folds": pos_folds, "folds_total_r": folds, "overview": gross}


def fragile_reasons(cand_eval: dict, base_eval: Optional[dict] = None) -> List[str]:
    """样本脆弱/过拟合风险提示（不直接决定 accepted，但报告必须显示）。"""
    out: List[str] = []
    c_test = cand_eval["split"]["test"]
    c_acc = cand_eval["accepted"]
    if (c_test.get("closed") or 0) < 5:
        out.append(f"test fills 少（{c_test.get('closed') or 0} < 5）")
    if (cand_eval["split"]["train"].get("closed") or 0) < 10:
        out.append(f"train fills 少（{cand_eval['split']['train'].get('closed') or 0} < 10）")
    # 靠少数大赢：正收益去掉最大 1–2 笔后转负
    if c_acc.get("total_r", 0) > 0:
        t1 = c_acc.get("top1_removed_total_r")
        t2 = c_acc.get("top2_removed_total_r")
        if (t1 is not None and t1 <= 0) or (t2 is not None and t2 <= 0):
            out.append("收益靠少数大赢（去掉最大 1–2 笔后转负）")
    folds = [f["total_r"] for f in cand_eval["folds"]]
    if folds and min(folds) < -5.0:
        out.append(f"单折亏损集中（最低折 {min(folds):+.2f}R）")
    if base_eval is not None:
        if (cand_eval["all"]["total_r"] > 0) != (c_acc["total_r"] > 0):
            out.append("单仓位过滤改变正负号（all vs accepted）")
        if (c_acc.get("closed") or 0) < 15:
            out.append(f"accepted fills 少（{c_acc.get('closed') or 0} < 15）")
    return out
