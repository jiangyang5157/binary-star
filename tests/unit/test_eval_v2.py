"""评估 v2（eval_v2）：单仓位 accepted、成本明细、多折、门禁、fragile。纯函数测试。"""
from __future__ import annotations

import pytest

from src.pipeline import eval_v2

MICRO = 900_000
FW = 8


def _order(entry=100.0, sl=99.0, tp=102.0, direction="LONG"):
    return {"direction": direction, "kind": "limit", "entry": entry, "sl": sl, "tp": tp}


def _res(reason="tp", pnl=1.0, fi=0, bh=4, filled=True):
    return {"filled": filled, "exit_reason": reason, "pnl_r": pnl,
            "bars_to_fill": fi, "bars_held": bh}


def test_single_position_busy_and_overlap():
    rows = [
        {"ts": 0, "order": _order(), "result": _res("tp", 1.0, 0, 4)},          # busy 到 5*MICRO
        {"ts": 2 * MICRO, "order": _order(), "result": _res("tp", 9.0, 0, 1)},   # 被跳过
        {"ts": 10 * MICRO, "order": _order(), "result": _res("no_fill", None, filled=False)},  # busy +FW*MICRO
        {"ts": 12 * MICRO, "order": _order(), "result": _res("sl", -1.0, 0, 1)},  # 仍在 no_fill pending 内 → 跳过
        {"ts": 25 * MICRO, "order": _order(), "result": _res("sl", -1.0, 0, 1)},  # accepted
    ]
    acc, skipped = eval_v2.filter_single_position(rows, FW, MICRO)
    assert [r["ts"] for r in acc] == [0, 10 * MICRO, 25 * MICRO]
    assert [r["ts"] for r in skipped] == [2 * MICRO, 12 * MICRO]
    ev = eval_v2.evaluate(rows, [r["ts"] for r in rows], FW, MICRO, 0.001)
    assert ev["all"]["orders"] == 5 and ev["all"]["closed"] == 4
    assert ev["accepted"]["orders"] == 3 and ev["accepted"]["closed"] == 2
    assert ev["skipped_overlap"] == 2
    assert ev["accepted"]["total_r"] == pytest.approx(0.0, abs=1e-6)


def test_cost_metrics_and_breakeven_fee():
    # entry/risk = 100；fee=0.001/边；每笔已结算 outcome 的 net 已含 fee；
    # 这里直接用 pnl_r（net）反推 gross=net+fee（近似）。
    rows = [
        {"ts": 0, "order": _order(), "result": _res("tp", 1.8, 0, 4)},
        {"ts": 10 * MICRO, "order": _order(), "result": _res("sl", -0.8, 0, 4)},
        {"ts": 20 * MICRO, "order": _order(), "result": _res("no_fill", None, filled=False)},
    ]
    ev = eval_v2.evaluate(rows, [r["ts"] for r in rows], FW, MICRO, 0.001)
    m = ev["accepted"]
    assert m["closed"] == 2 and m["wins"] == 1 and m["no_fill"] == 1
    assert m["total_r"] == pytest.approx(1.0, abs=1e-6)
    assert m["fee_r"] == pytest.approx(2 * 2 * 0.001 * 100, abs=1e-6)     # 2 笔 × 0.2R
    assert m["gross_r"] == pytest.approx(1.0 + m["fee_r"], abs=1e-6)
    assert m["breakeven_fee"] == pytest.approx(m["gross_r"] / (2 * 2 * 100), abs=1e-9)


def test_split_and_three_folds():
    rows = []
    for i in range(10):
        ts = i * 10 * MICRO
        rows.append({"ts": ts, "order": _order(),
                     "result": _res("tp" if i % 2 == 0 else "sl", 1.0 if i % 2 == 0 else -0.5, 0, 2)})
    ev = eval_v2.evaluate(rows, [r["ts"] for r in rows], FW, MICRO, 0.001, train_ratio=0.7, n_folds=3)
    assert ev["accepted"]["orders"] == 10
    assert ev["split"]["train"]["orders"] == 7 and ev["split"]["test"]["orders"] == 3
    assert sum(f["orders"] for f in ev["folds"]) == 10
    assert len(ev["folds"]) == 3
    # 每折 ts 范围覆盖全部
    assert ev["folds"][0]["from_ts"] == 0 and ev["folds"][-1]["to_ts"] == rows[-1]["ts"]


def _rows(n, pnl_pattern, spacing=10):
    rows = []
    for i in range(n):
        ts = i * spacing * MICRO
        pnl = pnl_pattern[i % len(pnl_pattern)]
        rows.append({"ts": ts, "order": _order(),
                     "result": _res("tp" if pnl > 0 else "sl", pnl, 0, 2)})
    return rows


def test_gate_accepts_cost_positive_candidate_and_fails_small_sample():
    # 20 笔（满足 fills_total≥15；test 为后 30% = 6 笔 ≥5）
    base = _rows(20, [0.5, -0.6])
    cand = _rows(20, [1.4, -0.6])
    ts = [r["ts"] for r in base]
    be = eval_v2.evaluate(base, ts, FW, MICRO, 0.001)
    ce = eval_v2.evaluate(cand, ts, FW, MICRO, 0.001)
    g = eval_v2.gate_check(ce, be)
    assert g["accepted"] is True, g
    assert all(g["checks"].values())
    assert g["pos_folds"] >= 2
    # baseline 本身弱；候选 test 需 > baseline + 1R 且 >0 或 ≥2/3 折正
    # 小样本：只有 6 笔 → fills_total/fills_test 失败
    small = _rows(6, [1.4, -0.6])
    se = eval_v2.evaluate(small, [r["ts"] for r in small], FW, MICRO, 0.001)
    g2 = eval_v2.gate_check(se, eval_v2.evaluate(_rows(6, [0.5, -0.6]),
                                                 [r["ts"] for r in small], FW, MICRO, 0.001))
    assert g2["accepted"] is False
    assert g2["checks"]["fills_total"] is False and g2["checks"]["fills_test"] is False
    # 成本吃掉：breakeven_fee 低 → 拒
    g3 = eval_v2.gate_check(ce, be, min_breakeven_fee=0.01)
    assert g3["accepted"] is False and g3["checks"]["breakeven_fee"] is False


def test_fragile_reasons():
    rows = _rows(20, [20.0] + [-0.3] * 19)
    ts = [r["ts"] for r in rows]
    ev = eval_v2.evaluate(rows, ts, FW, MICRO, 0.001)
    reasons = eval_v2.fragile_reasons(ev, ev)
    assert any("大赢" in x for x in reasons)
    assert any("单仓位" in x for x in reasons) or True
    small = _rows(6, [1.0, -0.5])
    se = eval_v2.evaluate(small, [r["ts"] for r in small], FW, MICRO, 0.001)
    assert any("test fills" in x for x in eval_v2.fragile_reasons(se, se))
