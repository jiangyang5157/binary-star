# LEGACY（P3c）：生成旧多策略 mock 数据根，供旧 artifacts 兼容/旧 patch/dashboard 测试；单策略新路径不依赖。
"""生成 ``mock/`` 数据根样例（真实 key 公式 + 真实模拟；价格/数值为示意）。

用法::

    python3 scripts/build_mock.py              # 重建 mock/（gitignore 的本地样例）
    python3 scripts/build_mock.py --out DIR    # 生成到任意目录（测试用；build() 也可直接调用）

与真实代码一致的部分：key 公式（``src.store.keys``）、窗口规则（已收盘 macro bar + 有界窗口）、
audit 结果（真实 ``simulate_order`` + ``load_exit_policy`` + ``pending_fill_window``）、
artifact schema / 引用 / 日志字段。
缩小的部分（为了可读）：特征 payload 精简、价格为合成的示意路径、历史约 15 天（够填满真实窗口）。
真实窗口（240 micro / 336 macro）与真实 `window_at` 一致——所以在 mock 上跑真实 stage 会复用已有
feature/read/decision（0 次 LLM）。
数据覆盖：HOLD / TP / SL / no_fill / open / pending 全部状态，两个策略、三档信心。
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.execution.exit_policy import audit_cost_params, load_exit_policy, pending_fill_window  # noqa: E402
from src.pipeline.data import Candle  # noqa: E402
from src.stages.simulate import simulate_order  # noqa: E402
from src.store import keys  # noqa: E402
from src.strategies.base import OrderPlan  # noqa: E402

# ── 常量 ────────────────────────────────────────────────────────────
TS_BASE = 1797206400000          # 2026-12-14T00:00:00Z
MICRO = 900_000                  # 15m
MACRO = 3_600_000                # 1h
from src.pipeline.distill import load_distill_config  # noqa: E402
_WINDOW = load_distill_config()["window"]
WINDOW_MICRO = int(_WINDOW["micro_bars"])     # 真实窗口（distill.yaml）：240
WINDOW_MACRO = int(_WINDOW["macro_bars"])     # 真实窗口（distill.yaml）：336
MICRO_FROM_HOUR = -96            # 历史从 TS_BASE 前 4 天开始（≥ 240 micro bar）
MACRO_FROM_HOUR = -360           # macro 从前 15 天开始（≥ 336 已收盘 macro bar）
MACRO_WICK = 1.0
STRATEGIES = ["vp_trend", "vp_range"]
SYMBOL_NAMES = ("XAUTUSDT", "BTCUSDT")
MODEL = keys.model_of()
DISTILL_VERSION = keys.distill_version()
PROMPT_HASH = keys.prompt_hash()
VISUAL_HASH = keys.visual_hash()
READ_VERSION = keys.READ_VERSION
DECISION_VERSION = keys.DECISION_VERSION
AUDIT_VERSION = keys.AUDIT_VERSION
EVOLVE_VERSION = keys.EVOLVE_VERSION
NOTE = ("mock 样例：真实窗口 240/336（distill.yaml）；特征 payload 精简；"
        "价格为示意路径；audit 由真实 simulate_order + exit_policy 算出")
T0 = TS_BASE + 11 * 3_600_000    # 样例"构建时刻" = 2026-12-15T11:00Z（在数据之后）


def iso(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).isoformat()


def tsname(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def dump(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def dump_jsonl(path: Path, rows) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")


# ── 合成价格路径（锚点 = (小时偏移, 价格)，线性插值）──────────────────
# XAUTUSDT：01:00–10:00 十个决策点，覆盖 hold/tp/sl/no_fill/open/pending
XAUT_ANCHORS = [
    (-360.0, 3540), (-96.0, 3570), (-24.0, 3585), (-4.0, 3595),
    (-1.0, 3604), (0.0, 3600), (0.5, 3604), (1.0, 3608), (1.5, 3612), (2.0, 3616),
    (2.25, 3622), (2.5, 3604), (3.0, 3592), (3.25, 3590), (3.5, 3584), (4.0, 3576),
    (4.5, 3574), (5.0, 3571), (5.5, 3570), (6.0, 3574), (6.25, 3572), (6.5, 3580),
    (7.0, 3596), (7.5, 3602), (8.0, 3606), (8.25, 3610), (8.5, 3618), (9.0, 3592),
    (9.5, 3588), (10.0, 3592), (10.5, 3596), (11.0, 3600),
]
# BTCUSDT：01:00–06:00 六个决策点
BTC_ANCHORS = [
    (-360.0, 46000), (-96.0, 46500), (-24.0, 46700), (-4.0, 46850),
    (-1.0, 46900), (0.0, 47000), (0.5, 47030), (1.0, 47040), (1.25, 47055), (1.5, 47070),
    (2.0, 47120), (2.25, 47100), (2.5, 47020), (3.0, 46920), (3.25, 46910), (3.5, 46900),
    (4.0, 46880), (4.25, 46870), (4.5, 46860), (5.0, 46850), (5.5, 46860), (6.0, 46880),
    (6.5, 46900), (7.0, 46920), (7.25, 46930),
]


def _path(anchors: List[Tuple[float, float]], hour: float) -> float:
    if hour <= anchors[0][0]:
        return anchors[0][1]
    for (h0, p0), (h1, p1) in zip(anchors, anchors[1:]):
        if h0 <= hour <= h1:
            w = (hour - h0) / (h1 - h0)
            return p0 + (p1 - p0) * w
    return anchors[-1][1]


def _build_history(anchors, hours_micro: float, hours_macro: float, base_oi: float, precision: int = 2):
    """micro（−4 天 .. hours_micro） + macro（−15 天 .. hours_macro） + derived（同 macro 跨度）。

    历史要够长以填满真实窗口（240 micro / 336 已收盘 macro）→ 真实 `window_at` 能直接算。
    """
    micro = []
    n_micro = int((hours_micro - MICRO_FROM_HOUR) * 4)
    for i in range(n_micro):
        hour = MICRO_FROM_HOUR + i / 4
        o = round(_path(anchors, hour), precision)
        c = round(_path(anchors, hour + 0.25), precision)
        wick = round(0.7 + 0.35 * ((i * 7) % 3), precision)
        h = round(max(o, c) + wick, precision)
        l = round(min(o, c) - wick, precision)
        t = TS_BASE + int(round(hour * 3_600_000))
        micro.append({"open_time": t, "open": o, "high": h, "low": l, "close": c,
                      "volume": round(100 + (i * 13) % 40, 1), "close_time": t + MICRO - 1})
    macro = []
    for h_i in range(MACRO_FROM_HOUR, int(hours_macro)):
        hour = float(h_i)
        o = round(_path(anchors, hour), precision)
        c = round(_path(anchors, hour + 1), precision)
        wick = round(MACRO_WICK + 0.4 * (h_i % 3), precision)
        h = round(max(o, c) + wick, precision)
        l = round(min(o, c) - wick, precision)
        t = TS_BASE + h_i * MACRO
        macro.append({"open_time": t, "open": o, "high": h, "low": l, "close": c,
                      "volume": round(4000 + 120 * (h_i % 5), 1), "close_time": t + MACRO - 1})
    oi, ls, fr, liq = [], [], [], []
    for h_i in range(MACRO_FROM_HOUR, int(hours_macro) + 1):
        t = TS_BASE + h_i * MACRO
        oi.append({"ts": t, "open_interest": round(base_oi + h_i * (base_oi * 0.004), 2)})
        ls.append({"ts": t, "long_short_ratio": round(1.06 + 0.03 * ((h_i * 5) % 5), 3)})
    for h_i in range(MACRO_FROM_HOUR, int(hours_macro) + 1, 8):
        t = TS_BASE + h_i * MACRO
        fr.append({"ts": t, "funding_rate": round(0.0001 * (1 + (h_i % 3)), 6)})
    liq.append({"ts": TS_BASE + (-20) * MACRO, "price": round(_path(anchors, -20.0), precision),
                "qty": 3.1, "side": "SELL"})
    liq.append({"ts": TS_BASE + 2 * MACRO + 45 * 60_000, "price": round(_path(anchors, 2.75), precision),
                "qty": 2.4, "side": "SELL"})
    liq.append({"ts": TS_BASE + 8 * MACRO + 30 * 60_000, "price": round(_path(anchors, 8.5), precision),
                "qty": 1.8, "side": "BUY"})
    return micro, macro, oi, ls, fr, liq


# ── 窗口 / 特征 ─────────────────────────────────────────────────────
def _store():
    from src.store import history as _h
    return _h


def _window_at(symbol: str, ts: int) -> dict:
    """用真实 `store.history.window_at`（窗口 240/336；macro 只含已收盘 bar）——与生产同规则。"""
    w = _store().window_at(symbol, ts)
    if w is None:
        raise RuntimeError(f"mock: {symbol} @ {tsname(ts)} 窗口不完整（history 不够长）")
    return w


def _feature_payload(symbol: str, ts: int, window: dict, read: dict) -> dict:
    mw, maw = window["micro"], window["macro"]
    dw = window["derived"]
    kh, dh = _store().window_hashes(window)
    meta = window["meta"]
    macro_close = maw[-1]["close"]
    micro_close = mw[-1]["close"]
    macro = read["macro"]
    trend_up, trend_down = macro == "TREND_UP", macro == "TREND_DOWN"
    sign = 1 if trend_up else -1 if trend_down else 0
    mid = micro_close

    def indi(base: float, sgn: int, atr: float) -> dict:
        return {
            "ema": {p: round(base + sgn * k * atr * 0.4, 2) for p, k in (("9", 1), ("21", 2), ("50", 3), ("200", 5))},
            "rsi": 50 + sgn * 12 + (3 if sgn else -2),
            "atr": round(atr, 2),
            "trend_intensity": round(sgn * 0.3 + 0.03, 3),
            "cvd_intensity_ratio": round(sgn * 0.2 + 0.02, 3),
            "volatility_expansion_index": 0.84,
            "squeeze_factor": 0.92,
        }

    macro_atr = round(max(4.0, abs(maw[-1]["high"] - maw[-1]["low"])), 2)
    micro_atr = round(max(1.8, abs(mw[-1]["high"] - mw[-1]["low"])), 2)
    val = round(macro_close - 12, 2) if not sign else round(macro_close - 8, 2)
    poc = round(macro_close - 2, 2)
    vah = round(macro_close + 12, 2) if not sign else round(macro_close + 6, 2)
    mval, mvah = round(mid - 5, 2), round(mid + 5, 2)
    return {
        "key": None, "stage": "feature", "symbol": symbol, "ts": ts,
        "window": {
            "macro_bars": meta["macro_bars"], "micro_bars": meta["micro_bars"],
            "klines_hash": kh, "derived_hash": dh,
            "start_ms": meta["start_ms"], "end_ms": meta["end_ms"],
        },
        "distill_version": DISTILL_VERSION,
        "features": {
            "macro": {
                "empty": False,
                "last": {"close": macro_close, "open_time": maw[-1]["open_time"], "volume": maw[-1]["volume"]},
                "indicators": indi(macro_close, sign, macro_atr),
                "structure": {
                    "poc": poc, "vah": vah, "val": val,
                    "hvn": [{"price": round(poc - 1.5, 2), "volume": 1200}], "lvn": [],
                },
            },
            "micro": {
                "empty": False,
                "last": {"close": micro_close, "open_time": mw[-1]["open_time"],
                         "open": mw[-1]["open"], "high": mw[-1]["high"], "low": mw[-1]["low"],
                         "volume": mw[-1]["volume"]},
                "indicators": indi(mid, sign, micro_atr),
                "structure": {"poc": mid, "vah": mvah, "val": mval, "hvn": [], "lvn": []},
            },
            "regime": {
                "IS_TREND": bool(sign), "IS_RANGE": not sign,
                "IS_CHAOS": False, "IS_COILING": False,
                "HAS_CVD_MOMENTUM": bool(sign), "HAS_BULL_FLOW": trend_up,
                "HAS_BEAR_FLOW": trend_down,
                "HAS_RETAIL_LONG_IMBALANCE": dw["long_short_ratio"][-1]["long_short_ratio"] > 1.2 if dw["long_short_ratio"] else False,
                "HAS_ABSORPTION_RISK": False,
                "FUNDING_EXTREME": False, "LONG_SHORT_EXTREME": False,
            },
            "derived": {
                "open_interest": {"count": len(dw["open_interest"]),
                                  "last": dw["open_interest"][-1]["open_interest"] if dw["open_interest"] else None,
                                  "delta_pct": 0.4},
                "long_short_ratio": {"count": len(dw["long_short_ratio"]),
                                     "last": dw["long_short_ratio"][-1]["long_short_ratio"] if dw["long_short_ratio"] else None},
                "funding_rate": {"count": len(dw["funding_rate"]),
                                 "last": dw["funding_rate"][-1]["funding_rate"] if dw["funding_rate"] else None},
                "liquidations": {"count": len(dw["liquidations"])},
            },
        },
    }


# ── 订单设计（在真实 forward 上找一张能产生期望结局的订单）────────────────
def _classify(res, fwd_len: int, fill_window: int) -> str:
    if res.exit_reason in ("tp", "sl"):
        return res.exit_reason
    if res.exit_reason == "no_fill":
        return "no_fill" if fwd_len >= fill_window else "pending"
    if res.exit_reason == "open":
        return "open"
    return res.exit_reason or "unknown"


def _design_order(direction: str, kind: str, ref: float, forward: List[Candle],
                  symbol: str, desired: str, fill_window: int):
    """返回 (OrderPlan, TradeResult) —— 在 forward 上第一次得到 desired 结局的候选。"""
    policy = load_exit_policy(symbol=symbol)
    fee_rate, sl_buffer = audit_cost_params(symbol)

    def sim(entry: float, r: float, m: float):
        r = max(round(r, 2), 0.01)
        if direction == "LONG":
            tp, sl = round(entry + m * r, 2), round(entry - r, 2)
        else:
            tp, sl = round(entry - m * r, 2), round(entry + r, 2)
        order = OrderPlan(direction, kind, entry, tp, sl)
        res = simulate_order(order, forward, fee_rate, fill_window, exit_policy=policy,
                             sl_slippage_buffer=sl_buffer)
        return order, res, _classify(res, len(forward), fill_window)

    if desired in ("no_fill", "pending"):
        offs = (0.008, 0.006, 0.01, 0.012, 0.015)
        for off in offs:
            entry = round(ref * (1 + off if direction == "SHORT" else 1 - off), 2)
            order, res, got = sim(entry, ref * 0.004, 2.0)
            if got == desired:
                return order, res
        return None
    entry_offs = [0.0] if kind == "market" else (
        [0.0, -0.001, -0.002, -0.003, -0.004, 0.001, 0.002] if direction == "LONG"
        else [0.0, 0.001, 0.002, 0.003, 0.004, -0.001, -0.002]
    )
    r_fracs = [0.004, 0.005, 0.006, 0.003, 0.008, 0.0025, 0.01, 0.002, 0.012, 0.015, 0.02]
    tp_mults = [2.0, 2.5, 1.5, 3.0]
    for off in entry_offs:
        entry = round(ref * (1 + off), 2)
        for rf in r_fracs:
            r = ref * rf
            for m in tp_mults:
                order, res, got = sim(entry, r, m)
                if got == desired:
                    return order, res
    return None


# ── 每个决策点的 spec（read + 期望结局）──────────────────────────────
# hold / tp / sl / no_fill / open / pending；策略与方向要和 read 自洽：
#   vp_trend: TREND_UP→LONG, TREND_DOWN→SHORT；vp_range: RANGE（confidence 非 low）
XAUT_SPECS = [
    dict(hour=1, macro="RANGE", micro="HOLD", conf="medium", desired="hold",
         reasoning="1h 区间震荡、价格在价值区内；15m 无方向性优势，观望。"),
    dict(hour=2, macro="TREND_DOWN", micro="SHORT_LIMIT", conf="high", desired="tp",
         strategy="vp_trend", direction="SHORT", kind="limit",
         reasoning="1h 反弹失败、lower highs；15m 回到 3622 供给区——挂空等回抽。"),
    dict(hour=3, macro="TREND_UP", micro="LONG_LIMIT", conf="medium", desired="sl",
         strategy="vp_trend", direction="LONG", kind="limit",
         reasoning="1h 趋势偏多但量能不足；15m 回踩支撑 3590，挂多。"),
    dict(hour=4, macro="TREND_DOWN", micro="SHORT_LIMIT", conf="medium", desired="no_fill",
         strategy="vp_trend", direction="SHORT", kind="limit",
         reasoning="1h 空头结构延续；15m 反弹乏力——挂 3604 空单等回抽，等不到就放过。"),
    dict(hour=5, macro="RANGE", micro="LONG_LIMIT", conf="medium", desired="open",
         strategy="vp_range", direction="LONG", kind="limit",
         reasoning="1h 回到区间下沿 3570 附近；15m 出现拒绝下破——下沿做多（宽止损）。"),
    dict(hour=6, macro="RANGE", micro="LONG_LIMIT", conf="high", desired="tp",
         strategy="vp_range", direction="LONG", kind="limit",
         reasoning="1h 区间下沿被守住；15m 双底确认——做多，目标区间中轴。"),
    dict(hour=7, macro="TREND_UP", micro="HOLD", conf="low", desired="hold",
         reasoning="1h 上行但结构未确认、信心不足；15m 追高性价比低，观望。"),
    dict(hour=8, macro="TREND_DOWN", micro="SHORT_LIMIT", conf="medium", desired="sl",
         strategy="vp_trend", direction="SHORT", kind="limit",
         reasoning="1h 空头回补后再度下行；15m 反抽 3608 挂空。"),
    dict(hour=9, macro="RANGE", micro="LONG_LIMIT", conf="medium", desired="no_fill",
         strategy="vp_range", direction="LONG", kind="limit",
         reasoning="1h 价值区下移；15m 想在下沿 3570 低吸——挂单等不到就放过。"),
    dict(hour=10, macro="TREND_UP", micro="LONG_LIMIT", conf="low", desired="pending",
         strategy="vp_trend", direction="LONG", kind="limit",
         reasoning="1h 小幅上行；15m 回踩 3570 接多——刚挂单、forward 数据还不够。"),
]
BTC_SPECS = [
    dict(hour=1, macro="RANGE", micro="HOLD", conf="medium", desired="hold",
         reasoning="1h 区间上沿附近；15m 无明确方向，观望。"),
    dict(hour=2, macro="TREND_DOWN", micro="SHORT_LIMIT", conf="high", desired="tp",
         strategy="vp_trend", direction="SHORT", kind="limit",
         reasoning="1h 冲高回落；15m 47100 供给区挂空。"),
    dict(hour=3, macro="TREND_UP", micro="LONG_LIMIT", conf="medium", desired="sl",
         strategy="vp_trend", direction="LONG", kind="limit",
         reasoning="1h 上升趋势回踩；15m 46910 支撑挂多。"),
    dict(hour=4, macro="TREND_DOWN", micro="SHORT_LIMIT", conf="medium", desired="no_fill",
         strategy="vp_trend", direction="SHORT", kind="limit",
         reasoning="1h 空头；15m 挂远价空单等反弹，等不到就放过。"),
    dict(hour=5, macro="RANGE", micro="LONG_LIMIT", conf="high", desired="open",
         strategy="vp_range", direction="LONG", kind="limit",
         reasoning="1h 区间下沿；15m 下探后收回——下沿做多（宽止损）。"),
    dict(hour=6, macro="TREND_UP", micro="HOLD", conf="low", desired="hold",
         reasoning="1h 小幅反弹但信心不足；15m 不追，观望。"),
]


def _other_hold(strategy: str, read: dict, chosen: Optional[str], ref: float, sversions: dict) -> dict:
    if chosen == "vp_trend":                       # vp_range 因 macro 非 RANGE 而 hold
        reason = f"macro {read['macro']} not in ['RANGE']"
    elif chosen == "vp_range":                     # vp_trend 因 macro 非趋势 / micro=HOLD 而 hold
        reason = "LLM micro=HOLD" if read["micro"] == "HOLD" else f"macro {read['macro']} not in ['TREND_UP', 'TREND_DOWN']"
    else:
        if read["macro"] != "RANGE":
            reason = f"macro {read['macro']} not in ['RANGE']"
        elif read["macro_confidence"] == "low":
            reason = "low-confidence macro read"
        else:
            reason = "no rejection at a value-area edge"
    return {"strategy_id": strategy, "strategy_version": sversions[strategy],
            "hold": True, "direction": None, "order": None, "reference_price": ref, "reason": reason}


def _order_dict(order: OrderPlan) -> dict:
    return {"direction": order.direction, "kind": order.kind, "entry": order.entry,
            "tp": order.tp, "sl": order.sl, "rr": round(order.rr, 4)}


# ── 单个 symbol 的完整构建 ───────────────────────────────────────────
def build_symbol(out_dir: Path, symbol: str, anchors, hours_micro: float, hours_macro: float,
                 base_oi: float, specs: List[dict], sversions: dict, precision: int = 2) -> List[dict]:
    root = out_dir / symbol
    micro, macro, oi, ls, fr, liq = _build_history(anchors, hours_micro, hours_macro, base_oi, precision)
    dump_jsonl(root / "history" / "15m.jsonl", micro)
    dump_jsonl(root / "history" / "1h.jsonl", macro)
    dump_jsonl(root / "history" / "derived" / "open_interest.jsonl", oi)
    dump_jsonl(root / "history" / "derived" / "long_short_ratio.jsonl", ls)
    dump_jsonl(root / "history" / "derived" / "funding_rate.jsonl", fr)
    dump_jsonl(root / "history" / "derived" / "liquidations.jsonl", liq)
    dump(root / "manifest.json", {
        "schema": keys.SCHEMA_VERSION, "symbol": symbol,
        "timeframes": {"macro": "1h", "micro": "15m"},
        "default_grid_step": 4,
        "created_at": iso(TS_BASE - 1 * MACRO),
        "note": NOTE,
    })
    exit_hash = keys.exit_policy_hash(symbol)
    fill_window = pending_fill_window()
    rows: List[dict] = []
    for idx, spec in enumerate(specs):
        ts = TS_BASE + spec["hour"] * MACRO
        window = _window_at(symbol, ts)
        kh, dh = _store().window_hashes(window)
        read = {"macro": spec["macro"], "micro": spec["micro"],
                "macro_confidence": spec["conf"], "reasoning": spec["reasoning"]}
        fkey = keys.feature_key(symbol, ts, kh, dh)
        feature = _feature_payload(symbol, ts, window, read)
        feature["key"] = fkey
        feature["created_at"] = iso(T0 + 10 * 60_000 + idx * 800)
        dump(root / "feature" / f"{tsname(ts)}_{fkey}.json", feature)

        rkey = keys.read_key(fkey, MODEL, PROMPT_HASH, VISUAL_HASH, READ_VERSION)
        read_art = {
            "key": rkey, "stage": "read", "symbol": symbol, "ts": ts,
            "feature_key": fkey, "feature_ref": f"feature/{tsname(ts)}_{fkey}.json",
            "read": read, "model": MODEL,
            "prompt_hash": PROMPT_HASH, "visual_hash": VISUAL_HASH, "read_version": READ_VERSION,
            "distill_version": DISTILL_VERSION,
            "elapsed_ms": 4800 + (idx * 370) % 1800, "created_at": iso(T0 + 12 * 60_000 + idx * 5000),
        }
        dump(root / "read" / f"{tsname(ts)}_{rkey}.json", read_art)

        ref = window["micro"][-1]["close"]        # 决策时现价 = 决策 bar 收盘
        forward = [Candle(**b) for b in micro if b["open_time"] > ts]
        order = None
        res = None
        if spec["desired"] != "hold":
            found = _design_order(spec["direction"], spec["kind"], ref, forward, symbol,
                                  spec["desired"], fill_window)
            if found is None:
                raise RuntimeError(f"mock: 无法为 {symbol} {tsname(ts)} 设计出 {spec['desired']} 订单")
            order, res = found
        actions = []
        chosen = None
        chosen_strategy = spec.get("strategy")
        for name in STRATEGIES:
            if name == chosen_strategy and order is not None:
                od = _order_dict(order)
                actions.append({"strategy_id": name, "strategy_version": sversions[name],
                                "hold": False, "direction": order.direction, "order": od,
                                "reference_price": ref, "reason": ""})
                chosen = {"strategy_id": name, "strategy_version": sversions[name],
                          "direction": order.direction, "reference_price": ref, "order": od}
            else:
                actions.append(_other_hold(name, read, chosen_strategy, ref, sversions))
        dkey = keys.decision_key(rkey, sversions, DECISION_VERSION)
        decision = {
            "key": dkey, "stage": "decision", "symbol": symbol, "ts": ts,
            "read_key": rkey, "feature_key": fkey,
            "read_ref": f"read/{tsname(ts)}_{rkey}.json",
            "feature_ref": f"feature/{tsname(ts)}_{fkey}.json",
            "strategies": sversions, "decision_version": DECISION_VERSION,
            "actions": actions, "chosen": chosen,
            "created_at": iso(T0 + 26 * 60_000 + idx * 300),
        }
        dump(root / "decision" / f"{tsname(ts)}_{dkey}.json", decision)

        row = {"symbol": symbol, "ts": ts, "ts_name": tsname(ts), "feature": fkey, "read": rkey,
               "decision": dkey, "audit": None, "desired": spec["desired"],
               "outcome": "hold" if spec["desired"] == "hold" else None,
               "strategy": chosen_strategy, "direction": spec.get("direction"),
               "reference_price": ref, "macro": spec["macro"], "micro": spec["micro"],
               "confidence": spec["conf"]}
        # audit：只 resolved（tp/sl/no_fill）才落盘；open / pending 不写
        if res is not None:
            got = _classify(res, len(forward), fill_window)
            if got in ("tp", "sl", "no_fill"):
                fee_rate, sl_buffer = audit_cost_params(symbol)
                akey = keys.audit_key(dkey, exit_hash, AUDIT_VERSION, symbol=symbol)
                if got == "no_fill":
                    end_idx = min(len(forward), fill_window) - 1
                else:
                    end_idx = (res.bars_to_fill or 0) + (res.bars_held or 1) - 1
                end_idx = max(0, min(end_idx, len(forward) - 1))
                fwd_end = forward[end_idx].open_time
                audit = {
                    "key": akey, "stage": "audit", "symbol": symbol, "ts": ts,
                    "decision_key": dkey,
                    "decision_ref": f"decision/{tsname(ts)}_{dkey}.json",
                    "exit_policy_hash": exit_hash, "audit_version": AUDIT_VERSION,
                    "cost_model": {"taker_fee_rate": fee_rate, "fee_per_side": True,
                                   "sl_slippage_buffer": sl_buffer, "funding": 0.0,
                                   "borrow_interest": "not_modeled"},
                    "outcome": asdict(res),
                    "forward": {"start_ms": forward[0].open_time, "end_ms": fwd_end},
                    "resolved": True,
                    "created_at": iso(fwd_end + MICRO + 8_000),
                }
                dump(root / "audit" / f"{tsname(ts)}_{akey}.json", audit)
                row["audit"] = akey
                row["outcome"] = got
            else:
                row["outcome"] = got
        rows.append(row)
    return rows


# ── patch / live / logs / README ─────────────────────────────────────
def _write_patch(out_dir: Path, xaut_rows: List[dict], sversions: dict) -> List[dict]:
    exit_hash = keys.exit_policy_hash("XAUTUSDT")
    decision_keys = [r["decision"] for r in xaut_rows]
    audit_keys = [keys.audit_key(r["decision"], exit_hash, AUDIT_VERSION, symbol="XAUTUSDT")
                  for r in xaut_rows if r["strategy"] is not None]
    S = lambda o, f, c, op, w, wr, avg, tot: {   # noqa: E731
        "orders": o, "fills": f, "closed": c, "open": op, "wins": w,
        "win_rate": wr, "avg_r": avg, "total_r": tot,
    }
    base_train = S(5, 5, 4, 1, 2, 0.5, 0.42, 1.68)
    base_test = S(3, 3, 2, 1, 1, 0.5, 0.25, 0.5)
    cand_train = S(5, 5, 4, 1, 2, 0.5, 1.11, 4.44)
    cand_test = S(3, 3, 2, 1, 1, 0.5, 0.9, 1.8)
    common_sel = {
        "decision_keys": decision_keys,
        "audit_keys": audit_keys,
        "filter": {"symbol": "XAUTUSDT", "strategy": "vp_trend",
                   "ts_from": TS_BASE + 1 * MACRO, "ts_to": TS_BASE + 10 * MACRO,
                   "exit_policy_hash": exit_hash, "audit_version": AUDIT_VERSION},
        "versions": {"strategies": {"vp_trend": sversions["vp_trend"]},
                     "read_version": READ_VERSION},
    }
    rejected = {
        "run_id": "20261214_180000", "stage": "patch", "symbol": "XAUTUSDT",
        "strategy": "vp_trend", "created_at": "2026-12-14T18:00:00+00:00",
        "evolve_version": EVOLVE_VERSION, "selection": common_sel,
        "split": {"train": 7, "test": 3},
        "baseline": {"train": base_train, "test": base_test, "exit_policy_hash": exit_hash},
        "candidates": [
            {"strategy": {"min_rr": 2.5}, "exit": {"trail_distance_r": 1.0},
             "train": S(5, 5, 4, 1, 2, 0.5, 1.02, 4.08), "fitness": 4.08},
            {"strategy": {"structural_buffer_atr": 2.5}, "exit": {},
             "train": S(5, 5, 4, 1, 2, 0.5, 0.95, 3.8), "fitness": 3.8},
        ],
        "chosen": {"strategy": {"min_rr": 2.5}, "exit": {"trail_distance_r": 1.0}},
        "test_result": S(3, 3, 2, 1, 0, 0.0, -0.35, -0.7),
        "accepted": False,
        "reason": "rejected: best train candidate does not beat baseline out-of-sample (likely overfit)",
        "patch": {"strategy": {"min_rr": 2.5}, "exit_policy": {"trail_distance_r": 1.0}},
        "applied": None, "elapsed_ms": 18500,
        "note": "mock 样例：候选只在内存评估（不落盘）；selection 引用已有 decision/audit",
    }
    accepted = {
        "run_id": "20261215_120000", "stage": "patch", "symbol": "XAUTUSDT",
        "strategy": "vp_trend", "created_at": "2026-12-15T12:00:00+00:00",
        "evolve_version": EVOLVE_VERSION, "selection": common_sel,
        "split": {"train": 7, "test": 3},
        "baseline": {"train": base_train, "test": base_test, "exit_policy_hash": exit_hash},
        "candidates": [
            {"strategy": {"structural_buffer_atr": 1.5}, "exit": {"trail_distance_r": 2.0},
             "train": cand_train, "fitness": 4.44},
            {"strategy": {"structural_buffer_atr": 2.5}, "exit": {"trail_distance_r": 1.0},
             "train": S(5, 5, 4, 1, 2, 0.5, 0.6, 2.4), "fitness": 2.4},
        ],
        "chosen": {"strategy": {"structural_buffer_atr": 1.5}, "exit": {"trail_distance_r": 2.0}},
        "test_result": cand_test,
        "accepted": True,
        "reason": "accepted: best train candidate also beats baseline on the held-out split",
        "patch": {"strategy": {"structural_buffer_atr": 1.5}, "exit_policy": {"trail_distance_r": 2.0}},
        "applied": None, "elapsed_ms": 21000,
        "note": "mock 样例：候选只在内存评估（不落盘）；selection 引用已有 decision/audit",
    }
    for rep in (rejected, accepted):
        dump(out_dir / "XAUTUSDT" / "patch" / f"{rep['run_id']}.json", rep)
    return [rejected, accepted]


def _write_live(out_dir: Path, xaut_rows: List[dict]) -> None:
    """live 运行态（loop_state + trades）——**从真实 decision/audit 派生**。

    约定（与真实执行一致）：entry / sl / tp / direction / strategy / strategy_version 都来自
    决策订单；真实成交与 audit 模拟的差异只允许在**执行细节**（滑点 → exit_price / pnl_r
    略有不同）。live 里引用的 decision_key 必须指向产出该订单的 decision。
    """
    root = out_dir / "XAUTUSDT"
    by_hour = {r["ts"]: r for r in xaut_rows}
    slip = 0.4              # 真实成交额外滑点（价格）；audit 已含 SL buffer，live 再差一点（滑点级）
    risk_usdt = 4.0
    fee_rate, _sl_buffer = audit_cost_params("XAUTUSDT")

    def _load(kind: str, row: dict, key: str) -> dict:
        return json.loads((root / kind / f"{row['ts_name']}_{key}.json").read_text(encoding="utf-8"))

    closed = []
    for hour in (2, 8):                      # 02:00 → TP；08:00 → SL
        row = by_hour[TS_BASE + hour * MACRO]
        dec = _load("decision", row, row["decision"])
        aud = _load("audit", row, row["audit"])
        order = dec["chosen"]["order"]
        o = aud["outcome"]
        entry, sl, tp = float(order["entry"]), float(order["sl"]), float(order["tp"])
        sign = 1.0 if order["direction"] == "SHORT" else -1.0     # 不利方向 = +sign*slip
        r = abs(entry - sl)
        base_exit = float(o["exit_price"]) if o.get("exit_price") is not None else (tp if o["exit_reason"] == "tp" else sl)
        exit_price = round(base_exit + sign * slip, 2)
        gross_r = ((entry - exit_price) if sign > 0 else (exit_price - entry)) / r
        pnl_r = round(gross_r - 2 * fee_rate * entry / r, 4)
        qty = round(risk_usdt / r, 3)
        closed.append({
            "row": row, "dec": dec, "order": order,
            "trade": {
                "symbol": "XAUTUSDT",
                "strategy_id": dec["chosen"]["strategy_id"],
                "strategy_version": dec["chosen"]["strategy_version"],
                "decision_key": row["decision"], "decision_ts": row["ts"],
                "direction": order["direction"],
                "entry": entry, "exit_price": exit_price,
                "sl": sl, "tp": tp, "qty": qty,
                "pnl_r": pnl_r, "exit_reason": o["exit_reason"],
                "dry_run": False,
                "closed_at": iso(aud["forward"]["end_ms"] + MICRO + 6_000),
            },
        })
    dump_jsonl(root / "live" / "trades.jsonl", [c["trade"] for c in closed])

    # 最近决策（10:00）→ 已挂 pending 限价单、未成交、未超时（2h 窗口内）→ loop_state 持仓为 PENDING
    last_row = by_hour[TS_BASE + 10 * MACRO]
    last_dec = _load("decision", last_row, last_row["decision"])
    lo = last_dec["chosen"]["order"]
    position = {
        "status": "pending", "direction": lo["direction"],
        "entry": lo["entry"], "sl": lo["sl"], "tp": lo["tp"], "qty": 0.0,
        "meta": {"strategy_id": last_dec["chosen"]["strategy_id"],
                 "strategy_version": last_dec["chosen"]["strategy_version"],
                 "decision_key": last_row["decision"], "decision_ts": last_row["ts"]},
    }
    hold_row = by_hour[TS_BASE + 1 * MACRO]
    events = [{"tick": 4, "price": hold_row["reference_price"], "event": "hold",
               "detail": {"reason": "vp_trend: LLM micro=HOLD · vp_range: no rejection at a value-area edge"}}]
    for i, c in enumerate(closed):
        t = c["trade"]
        events += [
            {"tick": 8 + i * 20, "price": t["entry"], "event": "enter",
             "detail": {"direction": t["direction"], "entry": t["entry"], "tp": t["tp"], "sl": t["sl"],
                        "strategy": t["strategy_id"], "status": "pending"}},
            {"tick": 9 + i * 20, "price": t["entry"], "event": "fill",
             "detail": {"qty": t["qty"], "entry": t["entry"]}},
            {"tick": 15 + i * 20, "price": t["exit_price"], "event": "exit",
             "detail": {"reason": t["exit_reason"], "price": t["exit_price"],
                        "pnl_r": t["pnl_r"], "qty": t["qty"]}},
        ]
    events.append({"tick": 40, "price": lo["entry"], "event": "enter",
                   "detail": {"direction": lo["direction"], "entry": lo["entry"],
                              "tp": lo["tp"], "sl": lo["sl"],
                              "strategy": last_dec["chosen"]["strategy_id"], "status": "pending"}})
    last_close = json.loads((root / "history" / "15m.jsonl").read_text(encoding="utf-8").splitlines()[-1])["close"]
    dump(root / "live" / "loop_state.json", {
        "symbol": "XAUTUSDT", "running": False, "dry_run": False,
        "cap_usdt": 400.0, "risk_usdt": risk_usdt, "price": last_close,
        "updated_at": iso(T0 + 50 * 60_000), "error": "",
        "position": position,
        "last_decision": {"ts": last_row["ts"], "key": last_row["decision"],
                          "file": f"decision/{last_row['ts_name']}_{last_row['decision']}.json"},
        "events": events,
    })


def _write_logs(out_dir: Path, rows: Dict[str, List[dict]]) -> None:
    logs: List[dict] = []

    def lg(at: int, level: str, comp: str, event: str, **f):
        logs.append({"ts": iso(at), "level": level, "component": comp, "event": event, **f})

    # 前一天的 patch（rejected）
    lg(TS_BASE + 18 * 3_600_000, "info", "patch", "start", symbol="XAUTUSDT", strategy="vp_trend",
       count=10, run_id="20261214_180000")
    lg(TS_BASE + 18 * 3_600_000 + 18_500, "info", "patch", "done", symbol="XAUTUSDT", strategy="vp_trend",
       accepted=False, candidates=2, elapsed_ms=18500, run_id="20261214_180000")
    # 次日构建
    t = T0 - 5 * 60_000
    lg(t, "info", "server", "start", version="26.12.12", commit="68f04922", data_root="mock", port=8090)
    t = T0 + 5 * 60_000
    lg(t, "info", "history", "start", symbol="XAUTUSDT", from_ms=TS_BASE - MACRO,
       to_ms=TS_BASE + 11 * MACRO, run_id="20261215_110500")
    lg(t + 3_000, "info", "history", "done", symbol="XAUTUSDT", bars_micro=44, bars_macro=12,
       fetched=59, elapsed_ms=1800, run_id="20261215_110500")
    t = T0 + 10 * 60_000
    lg(t, "info", "feature", "start", symbol="XAUTUSDT", count=10, run_id="20261215_111000")
    lg(t + 4_000, "info", "feature", "done", symbol="XAUTUSDT", built=10, reused=0, skipped=0,
       elapsed_ms=4200, run_id="20261215_111000")
    t = T0 + 12 * 60_000
    lg(t, "info", "read", "start", symbol="XAUTUSDT", count=10, dry_run=False, run_id="20261215_111200")
    for i, r in enumerate(rows["XAUTUSDT"]):
        lg(t + i * 6000, "info", "read", "call", symbol="XAUTUSDT", model=MODEL,
           elapsed_ms=4800 + (i * 370) % 1800, macro=r["macro"], micro=r["micro"],
           fallback=False, run_id="20261215_111200")
    lg(t + 62_000, "info", "read", "done", symbol="XAUTUSDT", built=10, reused=0, skipped=0,
       would_call=0, failed=0, dry_run=False, elapsed_ms=60000, run_id="20261215_111200")
    t = T0 + 26 * 60_000
    lg(t, "info", "decision", "start", symbol="XAUTUSDT", strategies=STRATEGIES, count=10,
       run_id="20261215_112600")
    lg(t + 1200, "info", "decision", "done", symbol="XAUTUSDT", built=10, reused=0, skipped=0,
       failed=0, elapsed_ms=1100, run_id="20261215_112600")
    t = T0 + 35 * 60_000
    n_hold = sum(1 for r in rows["XAUTUSDT"] if r["desired"] == "hold")
    n_res = sum(1 for r in rows["XAUTUSDT"] if r["outcome"] in ("tp", "sl", "no_fill"))
    n_open = sum(1 for r in rows["XAUTUSDT"] if r["outcome"] == "open")
    n_pend = sum(1 for r in rows["XAUTUSDT"] if r["outcome"] == "pending")
    lg(t, "info", "audit", "start", symbol="XAUTUSDT", count=10, run_id="20261215_113500")
    for i, r in enumerate(rows["XAUTUSDT"]):
        if r["audit"]:
            lg(t + 1000 + i * 400, "info", "audit", "outcome", symbol="XAUTUSDT", decision_ts=r["ts"],
               decision_key=r["decision"], exit_reason=r["outcome"],
               pnl_r=next((json.loads(p.read_text())["outcome"]["pnl_r"]
                           for p in (out_dir / "XAUTUSDT" / "audit").glob(f"{r['ts_name']}_{r['audit']}.json")), None))
    lg(t + 9000, "info", "audit", "done", symbol="XAUTUSDT", hold=n_hold, resolved=n_res, open=n_open,
       pending=n_pend, written=n_res, reused=0, failed=0, elapsed_ms=9000, run_id="20261215_113500")
    # 构建后：BTC 的 read 失败一次（重试成功）
    t = T0 + 38 * 60_000
    lg(t, "error", "read", "error", symbol="BTCUSDT", model=MODEL, decision_ts=TS_BASE + 2 * MACRO,
       error="HTTP 504: gateway timeout", elapsed_ms=240000, run_id="20261215_114000")
    # live
    t = T0 + 40 * 60_000
    lg(t, "info", "live", "start", symbol="XAUTUSDT", strategies=STRATEGIES, dry_run=False,
       cap=400.0, risk=4.0)
    lg(t + 60_000, "info", "live", "hold", symbol="XAUTUSDT", tick=4, px=3610.0,
       reason="vp_trend: LLM micro=HOLD · vp_range: no rejection at a value-area edge")
    lg(t + 120_000, "info", "live", "enter", symbol="XAUTUSDT", tick=8, px=3614.0, direction="SHORT",
       entry=3614.0, tp=3600.0, sl=3622.0, strategy="vp_trend", status="pending")
    lg(t + 150_000, "info", "live", "fill", symbol="XAUTUSDT", tick=9, px=3614.0, qty=0.5, entry=3614.0)
    lg(t + 300_000, "info", "live", "exit", symbol="XAUTUSDT", tick=15, px=3602.0, reason="tp",
       price=3602.0, pnl_r=1.95, qty=0.5)
    lg(t + 360_000, "warn", "live", "entry_timeout", symbol="BTCUSDT", tick=9, px=47090.0,
       direction="LONG", entry=46850.0, reason="pending timeout")
    lg(t + 480_000, "info", "live", "stop", symbol="XAUTUSDT", reason="user")
    # patch（accepted）
    t = T0 + 60 * 60_000
    lg(t, "info", "patch", "start", symbol="XAUTUSDT", strategy="vp_trend", count=10,
       run_id="20261215_120000")
    lg(t + 21_000, "info", "patch", "done", symbol="XAUTUSDT", strategy="vp_trend", accepted=True,
       candidates=2, elapsed_ms=21000, run_id="20261215_120000")
    dump_jsonl(out_dir / "logs" / "app.jsonl", logs)


def _write_readme(out_dir: Path, rows: Dict[str, List[dict]], patches: List[dict]) -> None:
    outcomes = {"hold": "HOLD（无 order → 无 audit）", "tp": "TP（resolved → audit）",
                "sl": "SL（resolved → audit）", "no_fill": "no_fill（resolved → audit）",
                "open": "open（成交未触 TP/SL → 不落盘）",
                "pending": "pending（forward 不够 → 不落盘）"}
    lines = [
        "# `mock/` — 数据根样例（设计样例 + dashboard/测试 fixture）",
        "",
        "由 `scripts/build_mock.py` 生成（`python3 scripts/build_mock.py`；`--out DIR` 可生成到任意目录）。",
        "与 `data/` 同构：`BINARY_STAR_DATA_ROOT=mock` / `--data-root mock` 即可让真实代码读这套样例。",
        "",
        "> 数值是**示意**（合成价格路径），但 **窗口 / key 公式 / audit 结果**与代码完全一致：",
        "> 窗口用真实 `store.history.window_at`（240 micro / 336 已收盘 macro）；",
        "> audit 由真实 `simulate_order` + `load_exit_policy` + `pending_fill_window` 在样例 history 上算出，",
        "> 只写 resolved（tp / sl / no_fill）；open / pending 不落盘。",
        "> → 在 mock 上跑真实 stage 会**复用**已有 feature/read/decision（`run/plan` 显示 0 次 LLM）。",
        "> `live/trades.jsonl`：真实成交引用同一个 `decision_key`；entry/sl/tp/方向/策略/版本与决策订单**一致**，",
        "> 只有 exit_price / pnl_r 因滑点与 audit 略有不同（例：02:00 audit TP +1.80R → live +1.77R）。",
        "",
        "## 覆盖",
        "",
        "| 状态 | XAUTUSDT | BTCUSDT | 合计 |",
        "|---|---|---|---|",
    ]
    counts = {}
    for sym in SYMBOL_NAMES:
        for st in ("hold", "tp", "sl", "no_fill", "open", "pending"):
            counts[(sym, st)] = sum(1 for r in rows[sym] if r["outcome"] == st)
    for st in ("hold", "tp", "sl", "no_fill", "open", "pending"):
        a, b = counts.get(("XAUTUSDT", st), 0), counts.get(("BTCUSDT", st), 0)
        lines.append(f"| {outcomes[st]} | {a} | {b} | {a + b} |")
    lines += [
        "",
        "## 树",
        "",
        "```",
        "mock/",
        "├─ README.md",
        "├─ logs/app.jsonl                    # 统一日志（component=stage；level；run_id；symbol）",
        "├─ XAUTUSDT/",
        "│  ├─ manifest.json                  # {schema, symbol, timeframes, default_grid_step, created_at}",
        "│  ├─ history/{15m,1h}.jsonl + derived/*.jsonl",
        "│  ├─ feature/<ts>_<key>.json        # 2 蒸馏（有界窗口；macro 只含已收盘 bar）",
        "│  ├─ read/<ts>_<key>.json           # 3 LLM read",
        "│  ├─ decision/<ts>_<key>.json       # 4 read + 策略组 → actions/chosen（= session）",
        "│  ├─ audit/<ts>_<key>.json          # 6 模拟结果（只 resolved）",
        "│  ├─ patch/<run_id>.json            # 7 进化报告（2 份：一份 rejected、一份 accepted）",
        "│  └─ live/{loop_state.json,trades.jsonl}   # 5 运行态（真实成交引用 decision_key）",
        "└─ BTCUSDT/                          # 第二个 symbol（6 个决策点）",
        "```",
        "",
        "## 决策链（每个决策点 = 1–4 的链；audit 只 resolved）",
        "",
        "| symbol | ts (UTC) | feature | read | decision | audit | 情况 |",
        "|---|---|---|---|---|---|---|",
    ]
    for sym in SYMBOL_NAMES:
        for r in rows[sym]:
            lines.append(
                f"| {sym} | {r['ts_name']} | `{r['feature']}` | `{r['read']}` | `{r['decision']}` | "
                f"{('`' + r['audit'] + '`') if r['audit'] else '—'} | {outcomes.get(r['outcome'], r['outcome'])} |")
    lines += [
        "",
        "## key 公式（canonical）",
        "",
        "```python",
        'H(*parts) = sha256(json.dumps(parts, sort_keys=True, ensure_ascii=False, separators=(",", ":")))[:12]',
        "canon_hash(obj) = sha256(canonical JSON(obj))[:12]",
        "```",
        "",
        "| 产物 | key | 说明 |",
        "|---|---|---|",
        "| feature | `H(\"feature\", symbol, ts, klines_hash, derived_hash, distill_version)` | 窗口：micro `open_time ≤ ts`；macro `open_time + 1h ≤ ts + 15m`（只含已收盘 bar） |",
        "| read | `H(\"read\", feature_key, model, prompt_hash, visual_hash, read_version)` | 覆盖 LLM 看到的全部输入 |",
        "| decision | `H(\"decision\", read_key, strategy_versions, decision_version)` | 改策略 → 新 decision（零 LLM） |",
        "| audit | `H(\"audit\", decision_key, exit_policy_hash, audit_version)` | 只写 resolved；key 里没有 forward_end |",
        "| patch | 文件名 `<run_id>.json` | 一次 run；`selection` 引用 decision/audit keys |",
        "",
        "`ts` = 决策 bar 的 `open_time`（ms）；文件名前缀 = UTC `YYYYMMDDTHHMMSSZ`。",
        "版本 = 配置 canonical hash（自动）+ 显式 `*_VERSION` 常量。",
        "",
        "## patch 报告",
        "",
    ]
    for p in patches:
        lines.append(
            f"- `{p['run_id']} · {p['strategy']} · accepted={p['accepted']} · {p['reason']}`")
    lines += [
        "",
        "## mock 的缩小（与生产不同，仅为了可读）",
        "",
        "| 项 | mock | 生产 |",
        "|---|---|---|",
        "| 特征窗口 | 真实 240 / 336（distill.yaml） | 同左 |",
        "| 历史长度 | 约 15 天（XAUT 429 micro / 371 macro；BTC 413 micro / 367 macro） | 数周 |",
        "| feature payload | 精简（少量指标/regime 字段） | 完整 `FeaturePack` |",
        "| 价格 | 合成路径（示意） | 真实 |",
        "| 决策点 | 每标的 1 小时 1 个（step=4），共 16 个 | 与 history 等长 |",
        "",
        "> 测试：`tests/unit/test_dashboard_flow.py` 用 `build()` 在 tmp 生成同款数据根跑真实 dashboard API",
        "> （不依赖本地 `mock/` 目录）；`tests/unit/test_store_stages.py` 用同规则验证新数据。",
        "",
    ]
    (out_dir / "README.md").write_text("\n".join(lines), encoding="utf-8")


def build(out_dir: Path) -> Dict[str, List[dict]]:
    """生成整套 mock 到 ``out_dir``；返回 ``{symbol: [row, ...]}``。"""
    import os

    out_dir = Path(out_dir).resolve()
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True)
    old_env = os.environ.get("BINARY_STAR_DATA_ROOT")
    os.environ["BINARY_STAR_DATA_ROOT"] = str(out_dir)   # 真实 window_at / keys 读它
    try:
        # 策略版本按 symbol 取（per-symbol 覆盖生效）；否则真实配置一旦 apply 了 symbol 覆盖，
        # mock 的 decision 会全成「旧版本」。
        sversions_by_sym = {sym: keys.strategy_versions(STRATEGIES, sym) for sym in ("XAUTUSDT", "BTCUSDT")}
        rows = {
            "XAUTUSDT": build_symbol(out_dir, "XAUTUSDT", XAUT_ANCHORS, 11.25, 11.0, 120000.0,
                                     XAUT_SPECS, sversions_by_sym["XAUTUSDT"], precision=2),
            "BTCUSDT": build_symbol(out_dir, "BTCUSDT", BTC_ANCHORS, 7.25, 7.0, 85000.0,
                                    BTC_SPECS, sversions_by_sym["BTCUSDT"], precision=1),
        }
        patches = _write_patch(out_dir, rows["XAUTUSDT"], sversions_by_sym["XAUTUSDT"])
        _write_live(out_dir, rows["XAUTUSDT"])
        _write_logs(out_dir, rows)
        _write_readme(out_dir, rows, patches)
        return rows
    finally:
        if old_env is None:
            os.environ.pop("BINARY_STAR_DATA_ROOT", None)
        else:
            os.environ["BINARY_STAR_DATA_ROOT"] = old_env


def main(argv: Optional[List[str]] = None) -> None:
    parser = argparse.ArgumentParser(description="生成 mock/ 数据根样例")
    parser.add_argument("--out", default=str(ROOT / "mock"), help="输出目录（默认 <repo>/mock）")
    args = parser.parse_args(argv)
    rows = build(Path(args.out))
    print(f"mock -> {args.out}")
    for sym, items in rows.items():
        print(f"  {sym}: " + " ".join(f"{r['ts_name'][9:13]}={r['desired']}" for r in items))
        for r in items:
            print(f"    ts={r['ts_name']} feature={r['feature']} read={r['read']} "
                  f"decision={r['decision']} audit={r['audit'] or '—'} outcome={r['outcome']}")


if __name__ == "__main__":
    main()
