"""Stage 7 — patch（进化）：以已有 decision/audit 为基线 → 参数网格 → 样本内选优 → 样本外验证 → 采纳/拒绝。

- 输入：selection = 一组 decision（每个 ts 的最新 decision）+ 已有 audit（基线）
- 候选：策略参数 / exit_policy 覆盖；在**不重调 LLM**的前提下用已有 read+feature+raw 重算
  （候选 action 与其它策略 action 重新仲裁 → 模拟）
- 输出：``patch/<run_id>.json``（selection / baseline / candidates / chosen / test_result /
  accepted / reason / patch / applied）；``--apply`` 且被采纳时写回策略 config
"""
from __future__ import annotations

import argparse
import importlib
import itertools
import json
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.execution.exit_policy import ExitPolicyConfig, load_exit_policy, pending_fill_window
from src.pipeline.arbitrate import arbitrate
from src.pipeline.data import RawMarketData, load_system_config
from src.pipeline.distill import load_distill_config
from src.stages import common
from src.stages.audit import TAKER_FEE, _order_of, latest_decisions
from src.stages.feature import feature_pack_from_artifact
from src.stages.read import market_read_from_artifact
from src.stages.simulate import simulate_order
from src.store import artifacts, keys
from src.store.history import derived_digest_inputs, load_klines, to_candles, window_at
from src.strategies.base import (
    Action, MarketContext, load_strategy_config, order_dict,
)
from src.utils.path_utils import resolve_project_root
from src.utils.run_log import log_event

DEFAULT_GRID = {
    "structural_buffer_atr": [0.75, 1.5, 2.5],
    "target_source": ["macro", "micro"],
}
SUMMARY_KEYS = ("orders", "fills", "closed", "open", "wins", "win_rate", "avg_r", "total_r")
MIN_FILLS = 5            # train 最少成交笔数（不足 → fitness = -inf，不可选）
MIN_FILLS_TEST = 2       # test（样本外）最少成交笔数


def _summary(results: List[dict]) -> dict:
    """results: [{order, result}]（order None = hold）。"""
    orders = [r for r in results if r.get("order") is not None]
    filled = [r for r in orders if (r.get("result") or {}).get("filled")]
    closed = [r for r in filled if (r.get("result") or {}).get("pnl_r") is not None]
    opened = [r for r in filled if (r.get("result") or {}).get("pnl_r") is None]
    pnls = [r["result"]["pnl_r"] for r in closed]
    wins = [p for p in pnls if p > 0]
    return {
        "orders": len(orders), "fills": len(filled), "closed": len(closed), "open": len(opened),
        "wins": len(wins),
        "win_rate": round(len(wins) / len(closed), 3) if closed else None,
        "avg_r": round(sum(pnls) / len(pnls), 4) if pnls else None,
        "total_r": round(sum(pnls), 4) if pnls else None,
    }


def _fitness(summary: dict, min_fills: int) -> float:
    if (summary.get("fills") or 0) < min_fills:
        return float("-inf")
    return float(summary.get("total_r") or 0.0)


def make_exit_policy(base: ExitPolicyConfig, overrides: dict) -> ExitPolicyConfig:
    kwargs = {"breakeven_r": base.breakeven_r, "trail_start_r": base.trail_start_r,
              "trail_distance_r": base.trail_distance_r,
              "partial_tp": list(base.partial_tp)}
    for key in ("breakeven_r", "trail_start_r", "trail_distance_r"):
        if key in overrides:
            kwargs[key] = float(overrides[key])
    if "partial_tp" in overrides:
        kwargs["partial_tp"] = [tuple(x) for x in overrides["partial_tp"]]
    return ExitPolicyConfig(**kwargs)


def make_strategy(name: str, overrides: dict):
    cfg = {**load_strategy_config(name), **overrides}
    module = importlib.import_module(f"src.strategies.{name}.strategy")
    strategy = module.Strategy(cfg)
    strategy.version = keys.H("candidate", name, overrides)
    return strategy


def patch_config_value(path: Path, key: str, value) -> bool:
    """行级替换 `key: value`，保留行尾注释。"""
    lines = path.read_text(encoding="utf-8").splitlines()
    for i, line in enumerate(lines):
        stripped = line.lstrip()
        if stripped.startswith(key + ":"):
            indent = line[: len(line) - len(stripped)]
            comment = ""
            if "#" in line:
                comment = "  " + line[line.index("#"):]
            lines[i] = f"{indent}{key}: {value}{comment}"
            path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            return True
    return False


def _load_selection(symbol: str, cfg: dict, ts_from: Optional[int], ts_to: Optional[int],
                    decision_keys: Optional[List[str]] = None) -> List[dict]:
    decisions = artifacts.list_artifacts("decision", symbol, cfg)
    if decision_keys:
        want = set(decision_keys)
        decisions = [d for d in decisions if d.get("key") in want]
    else:
        decisions = latest_decisions(decisions)
    if ts_from is not None:
        decisions = [d for d in decisions if int(d.get("ts") or 0) >= ts_from]
    if ts_to is not None:
        decisions = [d for d in decisions if int(d.get("ts") or 0) <= ts_to]
    return decisions


def _ctx_for(decision: dict, cfg: dict, dcfg: dict) -> Optional[dict]:
    """从产物重建 decision 的 ctx（read + feature + 窗口 raw）与 forward。"""
    read_art = artifacts.load_artifact("read", decision["symbol"], decision["ts"],
                                        decision["read_key"], cfg)
    feat_art = artifacts.load_artifact("feature", decision["symbol"], decision["ts"],
                                        decision["feature_key"], cfg)
    window = window_at(decision["symbol"], decision["ts"], cfg)
    if read_art is None or feat_art is None or window is None:
        return None
    raw = RawMarketData(
        symbol=decision["symbol"], collected_at=keys.now_iso(),
        macro=to_candles(window["macro"]), micro=to_candles(window["micro"]),
        **derived_digest_inputs(window),
    )
    return {"raw": raw, "pack": feature_pack_from_artifact(feat_art),
            "read": market_read_from_artifact(read_art)}


def patch_selection(symbol: str, cfg: Optional[dict] = None, strategy_name: str = "vp_trend",
                    ts_from: Optional[int] = None, ts_to: Optional[int] = None,
                    decision_keys: Optional[List[str]] = None, grid: Optional[dict] = None,
                    exit_grid: Optional[dict] = None, train_ratio: float = 0.7,
                    min_fills: int = MIN_FILLS, min_fills_test: int = MIN_FILLS_TEST,
                    margin: float = 1.0,
                    apply: bool = False, client: Any = None, log: bool = True,
                    run_id: Optional[str] = None) -> dict:
    cfg = cfg or load_system_config()
    dcfg = load_distill_config()
    symbol = common.resolve(symbol, cfg)
    t0 = time.monotonic()
    run_id = run_id or time.strftime("%Y%m%d_%H%M%S", time.gmtime())
    decisions = _load_selection(symbol, cfg, ts_from, ts_to, decision_keys)
    if not decisions:
        return {"run_id": run_id, "symbol": symbol, "strategy": strategy_name,
                "error": "no decisions in selection", "accepted": False}
    split = max(1, int(len(decisions) * train_ratio))
    train_d, test_d = decisions[:split], decisions[split:]
    if log:
        log_event("patch", "start", symbol=symbol, strategy=strategy_name,
                  count=len(decisions), run_id=run_id)

    # ── 预加载每个 decision 的 ctx / forward / 其它策略 actions ──
    micro_iv = cfg["data"]["timeframes"]["micro"]["interval"]
    micro_ms = common.micro_ms_of(cfg)
    base_policy = load_exit_policy(symbol=symbol)
    fill_window = pending_fill_window(cfg)
    ctxs: Dict[int, dict] = {}
    for d in decisions:
        ts = int(d["ts"])
        ctx = _ctx_for(d, cfg, dcfg)
        if ctx is None:
            continue
        fwd = to_candles(load_klines(symbol, micro_iv, cfg, start_ms=ts + micro_ms))
        others = [a for a in (d.get("actions") or []) if a.get("strategy_id") != strategy_name]
        ctxs[ts] = {"ctx": ctx, "forward": fwd, "others": others, "decision": d}
    train_ts = [int(d["ts"]) for d in train_d if int(d["ts"]) in ctxs]
    test_ts = [int(d["ts"]) for d in test_d if int(d["ts"]) in ctxs]

    def _eval(ts_list: List[int], strategy_overrides: dict, exit_overrides: dict,
              baseline: bool = False) -> dict:
        """candidate 策略 action + 其它策略 action → 仲裁 → 模拟；baseline 用已有 chosen+audit。"""
        results = []
        for ts in ts_list:
            item = ctxs[ts]
            if baseline:
                d = item["decision"]
                order = _order_of(d)
                if order is None:
                    results.append({"order": None, "result": None})
                    continue
                # 基线：已有 audit（当前 exit policy）或重算
                audit = artifacts.load_artifact(
                    "audit", symbol, ts, keys.audit_key(d["key"]), cfg)
                if audit is not None:
                    results.append({"order": order_dict(order), "result": audit.get("outcome")})
                else:
                    r = simulate_order(order, item["forward"], TAKER_FEE, fill_window,
                                       exit_policy=base_policy)
                    results.append({"order": order_dict(order), "result": r.__dict__})
                continue
            strategy = make_strategy(strategy_name, strategy_overrides)
            action = strategy.evaluate(MarketContext(
                symbol=symbol, raw=item["ctx"]["raw"], features=item["ctx"]["pack"],
                read=item["ctx"]["read"]))
            action.strategy_version = strategy.version
            other_actions = [
                Action(strategy_id=a["strategy_id"], direction=a.get("direction"),
                       order=(_order_from_dict(a["order"]) if a.get("order") else None),
                       reference_price=a.get("reference_price"),
                       strategy_version=a.get("strategy_version", ""),
                       meta={"reason": a.get("reason", "")})
                for a in item["others"]
            ]
            chosen = arbitrate([action] + other_actions)
            if chosen is None or chosen.order is None:
                results.append({"order": None, "result": None})
                continue
            pol = make_exit_policy(base_policy, exit_overrides)
            r = simulate_order(chosen.order, item["forward"], TAKER_FEE, fill_window, exit_policy=pol)
            results.append({"order": order_dict(chosen.order), "result": r.__dict__})
        return _summary(results)

    base_train = _eval(train_ts, {}, {}, baseline=True)
    base_test = _eval(test_ts, {}, {}, baseline=True)

    grid = grid if grid is not None else {}
    exit_grid = exit_grid if exit_grid is not None else {}
    sk = list(grid)
    ek = list(exit_grid)
    svals = list(itertools.product(*[grid[k] for k in sk])) if sk else [()]
    evals = list(itertools.product(*[exit_grid[k] for k in ek])) if ek else [()]
    candidates: List[dict] = []
    for sov in svals:
        so = dict(zip(sk, sov)) if sk else {}
        for eov in evals:
            eo = dict(zip(ek, eov)) if ek else {}
            tr = _eval(train_ts, so, eo)
            candidates.append({"strategy": so, "exit": eo, "train": tr,
                               "fitness": _fitness(tr, min_fills)})
    candidates.sort(key=lambda c: c["fitness"], reverse=True)

    def _ser(c: dict) -> dict:      # fitness 可能是 -inf（fills 不够）→ JSON 里用 null（浏览器可解析）
        out = dict(c)
        out["fitness"] = None if c["fitness"] == float("-inf") else round(float(c["fitness"]), 4)
        return out

    chosen = candidates[0] if candidates else {"strategy": {}, "exit": {}, "train": base_train, "fitness": 0.0}
    test_res = _eval(test_ts, chosen["strategy"], chosen["exit"])
    accepted = _fitness(test_res, min_fills_test) > _fitness(base_test, min_fills_test) + margin
    reason = ("accepted: best train candidate also beats baseline on the held-out split"
              if accepted else
              "rejected: best train candidate does not beat baseline out-of-sample (likely overfit)")
    report: Dict[str, Any] = {
        "run_id": run_id, "stage": "patch", "symbol": symbol, "strategy": strategy_name,
        "created_at": keys.now_iso(), "evolve_version": keys.EVOLVE_VERSION,
        "selection": {
            "decision_keys": [d["key"] for d in decisions],
            "audit_keys": [keys.audit_key(d["key"]) for d in decisions if d.get("chosen")],
            "filter": {"symbol": symbol, "strategy": strategy_name,
                       "ts_from": ts_from, "ts_to": ts_to,
                       "exit_policy_hash": keys.exit_policy_hash(symbol),
                       "audit_version": keys.AUDIT_VERSION},
            "versions": {"strategies": keys.strategy_versions([strategy_name]),
                         "read_version": keys.READ_VERSION},
        },
        "split": {"train": len(train_ts), "test": len(test_ts)},
        "baseline": {"train": base_train, "test": base_test,
                     "exit_policy_hash": keys.exit_policy_hash(symbol)},
        "candidates": [_ser(c) for c in candidates[:20]],
        "chosen": {"strategy": chosen["strategy"], "exit": chosen["exit"]},
        "test_result": test_res,
        "accepted": accepted,
        "reason": reason,
        "patch": {"strategy": chosen["strategy"], "exit_policy": chosen["exit"]},
        "applied": None,
        "elapsed_ms": int((time.monotonic() - t0) * 1000),
    }
    if apply and accepted and chosen["strategy"]:
        config_path = Path(resolve_project_root()) / "config" / "strategies" / strategy_name / "config.yaml"
        for k, v in chosen["strategy"].items():
            patch_config_value(config_path, k, v)
        from src.strategies.base import strategy_hash
        report["applied"] = {"overrides": chosen["strategy"],
                             "new_strategy_version": strategy_hash(strategy_name),
                             "at": keys.now_iso()}
    artifacts.write_patch(symbol, run_id, report, cfg)
    if log:
        log_event("patch", "done", symbol=symbol, strategy=strategy_name,
                  accepted=accepted, candidates=len(candidates),
                  elapsed_ms=report["elapsed_ms"], run_id=run_id)
    return report


def _order_from_dict(o: dict):
    from src.strategies.base import OrderPlan
    return OrderPlan(direction=o["direction"], kind=o["kind"],
                     entry=float(o["entry"]), tp=float(o["tp"]), sl=float(o["sl"]))


def main(argv: Optional[List[str]] = None) -> None:
    parser = argparse.ArgumentParser(description="Stage 7: patch（进化 → 验证 → 采纳/拒绝）")
    parser.add_argument("symbol", help="如 XAUT / BTC")
    parser.add_argument("--strategy", default="vp_trend")
    parser.add_argument("--from", dest="ts_from", default=None)
    parser.add_argument("--to", dest="ts_to", default=None)
    parser.add_argument("--all", action="store_true", help="全选（否则按 --from/--to）")
    parser.add_argument("--grid", default=None, help="JSON 策略参数网格")
    parser.add_argument("--exit-grid", default=None, help="JSON exit 网格")
    parser.add_argument("--apply", action="store_true", help="被采纳时写回策略 config")
    args = parser.parse_args(argv)
    cfg = load_system_config()
    symbol = common.resolve(args.symbol, cfg)
    grid = json.loads(args.grid) if args.grid else ({} if args.exit_grid else DEFAULT_GRID)
    exit_grid = json.loads(args.exit_grid) if args.exit_grid else None
    ts_from = common.parse_ts(args.ts_from, cfg) if args.ts_from else None
    ts_to = common.parse_ts(args.ts_to, cfg) if args.ts_to else None
    rep = patch_selection(symbol, cfg, args.strategy, ts_from, ts_to,
                          grid=grid, exit_grid=exit_grid, apply=args.apply)
    print(f"strategy={rep['strategy']} split={rep.get('split')} accepted={rep.get('accepted')}")
    print(f"  baseline test: {rep.get('baseline', {}).get('test')}")
    print(f"  chosen      : {rep.get('chosen')}")
    print(f"  test_result : {rep.get('test_result')}")
    print(f"  reason      : {rep.get('reason')}")
    print(f"  patch       : {rep.get('patch')}")


if __name__ == "__main__":
    main()
