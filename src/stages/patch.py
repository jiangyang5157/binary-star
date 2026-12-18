"""Stage 7 — patch（进化）：以已有 decision/audit 为基线 → 参数网格 → 样本内选优 → 样本外验证 → 采纳/拒绝。

两种模式（同一个确定性评估器；见 docs/evolution-design.md）：
- ``grid``（默认）：手填参数网格 / exit 网格 → 枚举候选 → 评估；0 LLM、不重调 read；
  **无默认网格**：必须至少填一个参数（策略网格或 exit 网格），空网格会被校验拒绝；
- ``llm``（``--llm-propose``）：1 次文本 LLM 读 **train-only** 证据 → 输出诊断 + 参数网格/候选 →
  校验（白名单/域/规模）→ 交同一个评估器核对（可加 ``--eval-grid`` 对照手填网格）。

统一纪律：
- selection = 范围内每 ts 最新 + **当前版本**（strategies / read / distill / decision_version）+
  窗口/产物可用；跳过旧版本/窗口不足并计数（报告 ``selection``）；
- 时间序 train 70% / test 30%（在可用 decision 上切分）；
- baseline = 当前配置（已存 chosen order + 当前 exit policy 的 audit 或现算）；
- 候选 = 目标策略参数覆盖 + 其它策略已存 action 仲裁 + exit 覆盖模拟；
- fitness = accepted（单仓位）train total_r；fills < min_fills 不可选；验收 = v2 门禁（成本后/多折/fills/breakeven/绝对正期望，见 eval_v2）；
- **只出报告**：``--apply`` 才写回（**per-symbol** 策略参数覆盖 + per-symbol exit 覆盖；都不改 global 默认）；
  UI 走 ``POST /api/patches/{symbol}/{run_id}/apply``（读完报告后确认）。
"""
from __future__ import annotations

import argparse
import importlib
import itertools
import json
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.utils.env_switch import add_switch_args, apply_switch_args
from src.execution.exit_policy import (ExitPolicyConfig, audit_cost_params, load_exit_policy,
                                       pending_fill_window)
from src.pipeline import evolution
from src.pipeline.arbitrate import arbitrate
from src.pipeline.data import RawMarketData, load_system_config
from src.pipeline.distill import load_distill_config
from src.pipeline import eval_v2
from src.pipeline.config_patch import patch_config_value as _patch_config_value
from src.pipeline.symbol_config import load_symbol_config
from src.pipeline.override_patch import patch_override
from src.stages import common
from src.stages.audit import _order_of, latest_decisions
from src.stages.feature import feature_pack_from_artifact
from src.stages.read import market_read_from_artifact
from src.stages.simulate import simulate_order
from src.store import artifacts, keys, query
from src.store.history import derived_digest_inputs, load_klines, to_candles, window_at
from src.strategies.base import (
    Action, MarketContext, load_strategy_config, order_dict, strategy_hash,
)
from src.utils.path_utils import resolve_project_root
from src.utils.run_log import log_event

SUMMARY_KEYS = ("orders", "fills", "closed", "open", "wins", "win_rate", "avg_r", "total_r")
MIN_FILLS = 15           # train accepted 最少成交笔数（v2 默认；不足 → fitness = -inf，不可选）
MIN_FILLS_TEST = 5       # test accepted 最少成交笔数（v2 默认；与门禁一致）
MAX_TOTAL_CANDIDATES = 120   # 手填网格 ≤60 + LLM 网格 ≤60 + LLM 候选 ≤5 的合并上限
FRAGILE_TEST_FILLS = 5       # test 成交 < 5 → 报告标记"样本脆弱"（易翻盘）
FRAGILE_TRAIN_FILLS = 10     # train 成交 < 10 → 同上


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


def patch_config_value(path: Path, key: str, value) -> bool:
    """兼容旧导入（tests/CLI）：转发到 ``src.pipeline.config_patch.patch_config_value``。"""
    return _patch_config_value(path, key, value)


def make_strategy(name: str, overrides: dict, symbol: Optional[str] = None):
    """候选策略 = （全局 ⊕ 该 symbol 覆盖）⊕ 候选 overrides。"""
    cfg = {**load_strategy_config(name, symbol), **overrides}
    module = importlib.import_module(f"src.strategies.{name}.strategy")
    strategy = module.Strategy(cfg)
    strategy.version = keys.H("candidate", name, overrides)
    return strategy


def _order_from_dict(o: dict):
    from src.strategies.base import OrderPlan
    return OrderPlan(direction=o["direction"], kind=o["kind"],
                     entry=float(o["entry"]), tp=float(o["tp"]), sl=float(o["sl"]))


# ── 报告字段兼容（保留旧 mock 报告读取）────────────────────────────────

# ── 选择集 ────────────────────────────────────────────────────────────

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


def _range_dict(ts_from: Optional[int], ts_to: Optional[int]) -> dict:
    return {"from": keys.iso_of(ts_from) if ts_from is not None else None,
            "to": keys.iso_of(ts_to) if ts_to is not None else None,
            "all": ts_from is None and ts_to is None}


def exit_policy_info(symbol: str, base_policy: ExitPolicyConfig, strategy: Optional[str] = None) -> dict:
    """该 symbol 生效 exit 值 + 每个键来源（strategy override / instrument+legacy baseline / global）。"""
    from src.pipeline.overrides import resolve_override
    from src.pipeline.symbol_config import instrument_base
    ov = resolve_override(strategy, symbol, "exit_policy") if strategy else {}
    trail_ov = ov.get("trail") if isinstance(ov.get("trail"), dict) else {}
    base = instrument_base(symbol).get("exit_policy") or {}
    trail_base = base.get("trail") if isinstance(base.get("trail"), dict) else {}
    ov_txt = f"strategy override (config/strategies/{strategy}/overrides/{symbol}.yaml)" if strategy else "strategy override"
    base_txt = f"symbol baseline (config/instruments.yaml; legacy fallback config/symbols/{symbol}.yaml)"
    glob_txt = "global default (config/execution.yaml)"

    def _src(key: str, nested: Optional[str] = None) -> str:
        if nested is not None:
            if nested in trail_ov: return ov_txt
            if nested in trail_base: return base_txt
            return glob_txt
        if key in ov: return ov_txt
        if key in base: return base_txt
        return glob_txt

    return {
        "effective": {"breakeven_r": base_policy.breakeven_r,
                      "trail_start_r": base_policy.trail_start_r,
                      "trail_distance_r": base_policy.trail_distance_r,
                      "partial_tp": [list(p) for p in base_policy.partial_tp]},
        "sources": {"breakeven_r": _src("breakeven_r"),
                    "trail_start_r": _src("start_r", nested="start_r"),
                    "trail_distance_r": _src("distance_r", nested="distance_r"),
                    "partial_tp": _src("partial_tp")},
        "hash": keys.exit_policy_hash(symbol, strategy=strategy),
    }


def _combos(grid: dict, exit_grid: dict):
    sk = list(grid)
    ek = list(exit_grid)
    svals = list(itertools.product(*[grid[k] for k in sk])) if sk else [()]
    evals = list(itertools.product(*[exit_grid[k] for k in ek])) if ek else [()]
    for sov in svals:
        so = dict(zip(sk, sov)) if sk else {}
        for eov in evals:
            eo = dict(zip(ek, eov)) if ek else {}
            yield so, eo


# ── 写回（per-symbol 策略覆盖 + per-symbol exit 覆盖；不改 global 默认）──────────

def _same_value(old: Any, new: Any) -> bool:
    if isinstance(old, bool) or isinstance(new, bool):
        return old == new
    if isinstance(old, (int, float)) and isinstance(new, (int, float)):
        return abs(float(old) - float(new)) < 1e-12
    return old == new


def apply_overrides(symbol: str, strategy_name: str, chosen: dict, *,
                    root: Optional[Path] = None, apply_mode: str = "cli") -> dict:
    """把 chosen 的策略覆盖 + exit 覆盖写回**该 strategy × symbol 的 override 文件**（A′）。

    - 目标：``config/strategies/<name>/overrides/<SYMBOL>.yaml`` 的 ``overrides.strategy`` /
      ``overrides.exit_policy``（单文件；仅该 symbol；global 默认不改）；
    - 写前二次校验（schema 白名单/域）；原子写 + .bak；写后回读校验；无实际改动 → ValueError；
    - 返回 applied（old→new + 新 hash + files/backup）。
    """
    root = Path(root) if root else Path(resolve_project_root())
    strat_new = dict(chosen.get("strategy") or {})
    exit_new = dict(chosen.get("exit") or {})
    if not strat_new and not exit_new:
        raise ValueError("候选与当前配置相同（无参数改动），无需写回")
    # 写盘前二次校验（schema 白名单/域；正常报告已校验过，这里防手改/异常 report）
    _s_clean, _s_errs = evolution.clean_overrides(strat_new, evolution.load_param_schema(strategy_name), kind="策略")
    _e_clean, _e_errs = evolution.clean_overrides(exit_new, evolution.load_exit_schema(), kind="exit")
    _errs = list(_s_errs) + list(_e_errs)
    if _errs:
        raise ValueError("写回前校验失败：" + "；".join(_errs))
    strat_new, exit_new = _s_clean, _e_clean
    # 生效旧值（用于报告 old→new；override 里没有的键 old 应是当前生效值，而不是 None）
    from src.execution.exit_policy import load_exit_policy as _lep
    prev_cfg = load_strategy_config(strategy_name, symbol)
    prev_exit = _lep(symbol=symbol, strategy=strategy_name)
    prev_exit_map = {"breakeven_r": prev_exit.breakeven_r, "trail_start_r": prev_exit.trail_start_r,
                     "trail_distance_r": prev_exit.trail_distance_r,
                     "partial_tp": [list(p) for p in prev_exit.partial_tp]}
    # 去掉与当前生效值相同的键；全部相同 → 无需写回
    strat_new = {k: v for k, v in strat_new.items() if prev_cfg.get(k) != v}
    exit_new = {k: v for k, v in exit_new.items() if prev_exit_map.get(k) != v}
    if not strat_new and not exit_new:
        raise ValueError("候选与当前配置相同（无参数改动），无需写回")
    domains = {}
    if strat_new: domains["strategy"] = strat_new
    if exit_new: domains["exit_policy"] = exit_new
    res = patch_override(symbol, strategy_name, domains, root=root, backup=True)
    sym = str(symbol).upper()
    written_strategy: Dict[str, dict] = {}
    written_exit: Dict[str, dict] = {}
    for dom, w in res["written"].items():
        target = written_strategy if dom == "strategy" else (written_exit if dom == "exit_policy" else None)
        if target is None: continue
        for k, v in w.items():
            old_v = prev_cfg.get(k) if dom == "strategy" else prev_exit_map.get(k)
            target[k] = {"old": old_v, "new": v["new"], "scope": f"symbol:{sym}"}
    skipped_strategy = list(res["skipped"].get("strategy") or [])
    skipped_exit = list(res["skipped"].get("exit_policy") or [])
    if not written_strategy and not written_exit:
        raise ValueError("候选与当前配置相同（无参数改动），无需写回")
    files = [res["file"]]
    return {
        "strategy": written_strategy,
        "exit": written_exit,
        "skipped": {"strategy": skipped_strategy, "exit": skipped_exit},
        "files": files,
        "backup": res.get("backup"),
        "new_strategy_version": strategy_hash(strategy_name, symbol) if written_strategy else None,
        "new_exit_policy_hash": keys.exit_policy_hash(symbol, strategy=strategy_name) if written_exit else None,
        "applied_at": keys.now_iso(),
        "apply_mode": apply_mode,
        "scope": {"strategy": f"symbol:{sym}", "exit": f"symbol:{sym}"},
    }


def apply_patch_report(symbol: str, run_id: str, cfg: Optional[dict] = None, *,
                       apply_mode: str = "ui", root: Optional[Path] = None) -> dict:
    """把一份 **accepted 且未写回** 的 patch 报告写回配置（UI「应用采纳」/ 脚本）。

    安全检查：报告必须 accepted、未 applied；当前策略版本 & exit policy hash 必须与报告评估时一致
    （否则配置已变，需重跑进化）；写回后回填报告的 ``applied`` 并重写 patch 文件。
    """
    cfg = cfg or load_system_config()
    symbol = common.resolve(symbol, cfg)
    rep = artifacts.load_patch(symbol, run_id, cfg)
    if rep is None:
        raise LookupError(f"patch 报告不存在: {run_id}")
    if not rep.get("accepted"):
        raise ValueError("该报告为 REJECTED（未采纳），不可写回")
    if rep.get("applied"):
        raise ValueError("该报告已写回配置")
    sel = rep.get("selection") or {}
    rec_audit_ver = (sel.get("filter") or {}).get("audit_version")
    if rec_audit_ver != keys.AUDIT_VERSION:
        raise ValueError(
            f"报告为旧评估口径（audit_version={rec_audit_ver!r}，当前={keys.AUDIT_VERSION!r}），"
            "请按新口径重新运行进化后再应用")
    from src.pipeline import profile as _profile
    _ap = _profile.active_profile(cfg)
    if not _ap["legacy"]:
        raise ValueError(
            f"apply 写回目前只在 15m_1h（legacy）profile 开放：{_ap['id']} 的策略/exit 覆盖尚未 profile 化；"
            "避免改到共享 config/strategies 与 config/execution")
    # 用 key-era profile 身份比较（15m_1h 的 key_profile="" 与旧报告兼容；新 profile 用其 id）
    rec_profile = (sel.get("filter") or {}).get("profile") or ""
    cur_profile = _ap["key_profile"]
    if rec_profile != cur_profile:
        raise ValueError(
            f"报告属于 profile={rec_profile or '15m_1h'!r}，当前 profile={_ap['id']!r}；请切换到对应数据根后再应用")
    rec_strat = (sel.get("versions") or {}).get("strategies") or {}
    rec_exit = (sel.get("filter") or {}).get("exit_policy_hash") or (rep.get("baseline") or {}).get("exit_policy_hash")
    strategy_name = rep.get("strategy") or "vp_trend"
    if rec_strat.get(strategy_name) and rec_strat[strategy_name] != strategy_hash(strategy_name, symbol):
        raise ValueError("配置自评估后已变化（策略版本不一致），请重新运行进化后再应用")
    if rec_exit and rec_exit != keys.exit_policy_hash(symbol, strategy=strategy_name):
        raise ValueError("配置自评估后已变化（exit policy hash 不一致），请重新运行进化后再应用")
    patch_obj = rep.get("patch") or {}
    chosen = rep.get("chosen") or {}
    merged = {"strategy": patch_obj.get("strategy") or chosen.get("strategy") or {},
              "exit": patch_obj.get("exit_policy") or chosen.get("exit") or {}}
    applied = apply_overrides(symbol, strategy_name, merged, root=root, apply_mode=apply_mode)
    rep["applied"] = applied
    artifacts.write_patch(symbol, run_id, rep, cfg)
    return applied


# ── 主流程 ────────────────────────────────────────────────────────────

def patch_selection(symbol: str, cfg: Optional[dict] = None, strategy_name: str = "vp_trend",
                    ts_from: Optional[int] = None, ts_to: Optional[int] = None,
                    decision_keys: Optional[List[str]] = None, grid: Optional[dict] = None,
                    exit_grid: Optional[dict] = None, train_ratio: float = 0.7,
                    min_fills: int = MIN_FILLS, min_fills_test: int = MIN_FILLS_TEST,
                    margin: float = 1.0,
                    apply: bool = False, client: Any = None, log: bool = True,
                    run_id: Optional[str] = None,
                    llm_propose: bool = False, include_grid: bool = False,
                    advice_client: Any = None, apply_mode: str = "cli",
                    apply_root: Optional[Path] = None) -> dict:
    """评估一次进化：网格模式或 LLM 提议模式 → 报告（不写回，除非 ``apply=True``）。"""
    cfg = cfg or load_system_config()
    from src.pipeline import profile as _profile
    _prof = _profile.active_profile(cfg)
    if not _prof["legacy"]:
        raise ValueError(
            f"进化写回目前只在 15m_1h（legacy）profile 开放：{_prof['id']} 的策略/exit 覆盖尚未 profile 化，"
            "写回会改共享 config/strategies 与 config/execution；请先在 15m_1h 上进化，或直接做评估实验")
    dcfg = load_distill_config()
    symbol = common.resolve(symbol, cfg)
    t0 = time.monotonic()
    run_id = run_id or time.strftime("%Y%m%d_%H%M%S", time.gmtime())
    mode = "llm" if llm_propose else "grid"
    grid = {} if grid is None else grid
    exit_grid = {} if exit_grid is None else exit_grid

    decisions = _load_selection(symbol, cfg, ts_from, ts_to, decision_keys)
    if not decisions:
        raise ValueError("selection 为空：范围内没有 decision（先跑 计算/decision，或扩大 From/To）")
    if log:
        log_event("patch", "start", symbol=symbol, strategy=strategy_name, mode=mode,
                  count=len(decisions), run_id=run_id)

    # ── 手填网格校验（网格模式 / LLM 模式勾选对照时；无默认网格）──
    manual: Optional[dict] = None
    if not llm_propose:
        manual = evolution.validate_manual_grid(strategy_name, grid, exit_grid)
        if not manual["ok"]:
            raise ValueError("网格校验失败：" + "；".join(manual["errors"]))
    elif include_grid:
        if not (grid or exit_grid):
            raise ValueError("已勾选「同时评估当前网格（对照）」但网格为空：请填写网格，或取消勾选"
                             "（CLI：去掉 --eval-grid，或补 --grid/--exit-grid）")
        manual = evolution.validate_manual_grid(strategy_name, grid, exit_grid)
        if not manual["ok"]:
            raise ValueError("网格校验失败：" + "；".join(manual["errors"]))

    # ── 选择集：当前版本过滤（策略版本 = global ⊕ 该 symbol 覆盖）+ 窗口/产物检查 ──
    from src.pipeline import profile as _profile
    cur = query.current_versions(cfg, symbol)
    if strategy_name not in (cur.get("strategies") or {}):
        raise ValueError(f"策略 {strategy_name} 在该 symbol 已被禁用（enabled: false）或不存在，无法进化")
    micro_iv = cfg["data"]["timeframes"]["micro"]["interval"]
    micro_ms = common.micro_ms_of(cfg)
    base_policy = load_exit_policy(symbol=symbol, strategy=strategy_name)
    fill_window = pending_fill_window(cfg)
    fee_rate, sl_buffer = audit_cost_params(symbol, strategy=strategy_name)      # v2 成本口径（fee 每边 + SL buffer）
    skipped_stale = skipped_window = 0
    ctxs: Dict[int, dict] = {}
    usable: List[dict] = []
    for d in decisions:
        ts = int(d["ts"])
        read_art = artifacts.load_artifact("read", symbol, ts, d.get("read_key") or "", cfg)
        if read_art is None:
            skipped_window += 1
            continue
        read_meta = {"model": read_art.get("model"), "prompt_hash": read_art.get("prompt_hash"),
                     "visual_hash": read_art.get("visual_hash"),
                     "read_version": read_art.get("read_version"),
                     "profile": read_art.get("profile") or "",
                     "profile_hash": read_art.get("profile_hash") or "",
                     "distill_version": read_art.get("distill_version")}
        if query.stale_reasons(d.get("strategies") or {}, read_meta,
                               d.get("decision_version"), cur=cur):
            skipped_stale += 1
            continue
        ctx = _ctx_for(d, cfg, dcfg)
        if ctx is None:
            skipped_window += 1
            continue
        fwd = to_candles(load_klines(symbol, micro_iv, cfg, start_ms=ts + micro_ms))
        # P3c：单策略 decision（有 strategy/mode=single 或仅 1 个 action）不构造 others/不参与跨策略仲裁；
        # 旧多策略 artifacts（只读兼容）仍走 legacy others + arbitrate。
        is_single = bool(d.get("strategy") or d.get("mode") == "single") or len(d.get("actions") or []) <= 1
        others = [] if is_single else [a for a in (d.get("actions") or []) if a.get("strategy_id") != strategy_name]
        ctxs[ts] = {"ctx": ctx, "forward": fwd, "others": others, "decision": d, "single": is_single}
        usable.append(d)
    if not usable:
        raise ValueError(
            f"范围内没有可用 decision（范围 {len(decisions)} 条：旧版本跳过 {skipped_stale}、窗口/产物不足跳过 {skipped_window}）"
            "→ 先全量 计算 + 审计 再进化")
    split_n = max(1, int(len(usable) * train_ratio))
    train_d, test_d = usable[:split_n], usable[split_n:]
    train_ts = [int(d["ts"]) for d in train_d]
    test_ts = [int(d["ts"]) for d in test_d]
    total_latest = len(latest_decisions(artifacts.list_artifacts("decision", symbol, cfg)))

    def _eval(ts_list: List[int], strategy_overrides: dict, exit_overrides: dict,
              baseline: bool = False, collect: bool = False):
        """candidate 策略 action + 其它策略 action → 仲裁 → 模拟；baseline 用已有 chosen+audit。"""
        results = []
        for ts in ts_list:
            item = ctxs[ts]
            if baseline:
                d = item["decision"]
                order = _order_of(d)
                if order is None:
                    results.append({"ts": ts, "order": None, "result": None})
                    continue
                # 基线：已有 audit（当前 exit policy + 成本口径）或按同口径重算
                audit = artifacts.load_artifact("audit", symbol, ts,
                                                keys.audit_key(d["key"], None, keys.AUDIT_VERSION, symbol=symbol, strategy=strategy_name), cfg)
                if audit is not None:
                    results.append({"ts": ts, "order": order_dict(order), "result": audit.get("outcome")})
                else:
                    r = simulate_order(order, item["forward"], fee_rate, fill_window,
                                       exit_policy=base_policy, sl_slippage_buffer=sl_buffer)
                    results.append({"ts": ts, "order": order_dict(order), "result": r.__dict__})
                continue
            strategy = make_strategy(strategy_name, strategy_overrides, symbol)
            action = strategy.evaluate(MarketContext(
                symbol=symbol, raw=item["ctx"]["raw"], features=item["ctx"]["pack"],
                read=item["ctx"]["read"]))
            action.strategy_version = strategy.version
            if item.get("single"):
                # P3c：单策略路径不做跨策略仲裁（arbitrate/others 仅 legacy 多策略 artifacts 使用）
                chosen_a = action if action.order is not None else None
            else:
                other_actions = [
                    Action(strategy_id=a["strategy_id"], direction=a.get("direction"),
                           order=(_order_from_dict(a["order"]) if a.get("order") else None),
                           reference_price=a.get("reference_price"),
                           strategy_version=a.get("strategy_version", ""),
                           meta={"reason": a.get("reason", "")})
                    for a in item["others"]
                ]
                chosen_a = arbitrate([action] + other_actions)
            if chosen_a is None or chosen_a.order is None:
                results.append({"ts": ts, "order": None, "result": None})
                continue
            pol = make_exit_policy(base_policy, exit_overrides)
            r = simulate_order(chosen_a.order, item["forward"], fee_rate, fill_window,
                               exit_policy=pol, sl_slippage_buffer=sl_buffer)
            results.append({"ts": ts, "order": order_dict(chosen_a.order), "result": r.__dict__})
        summary = _summary(results)
        # v2：单仓位 accepted 指标（all 保留在旧 keys；accepted 供 fitness/门禁）
        ev = eval_v2.evaluate(results, sorted(ts_list), fill_window, micro_ms, fee_rate,
                              train_ratio=train_ratio)
        summary["accepted"] = ev["accepted"]
        summary["overlap_skipped"] = ev["skipped_overlap"]
        return (summary, results) if collect else summary

    base_train, base_train_rows = _eval(train_ts, {}, {}, baseline=True, collect=True)
    base_test = _eval(test_ts, {}, {}, baseline=True)
    usable_ts_all = [int(d["ts"]) for d in usable]
    _, base_rows_all = _eval(usable_ts_all, {}, {}, baseline=True, collect=True)
    base_eval = eval_v2.evaluate(base_rows_all, usable_ts_all, fill_window, micro_ms, fee_rate,
                                 train_ratio=train_ratio)
    base_rows = [{"decision": ctxs[r["ts"]]["decision"], "order": r["order"], "result": r["result"],
                  "read": ctxs[r["ts"]]["ctx"]["read"], "pack": ctxs[r["ts"]]["ctx"]["pack"]}
                 for r in base_train_rows]

    # ── LLM 提议（1 次文本 LLM；train-only 证据；输出过白名单校验）──
    proposal: Optional[dict] = None
    prompt_meta: dict = {}
    if llm_propose:
        exit_info = exit_policy_info(symbol, base_policy, strategy_name)
        counts = {
            "total_latest": total_latest, "range_decisions": len(decisions), "usable": len(usable),
            "skipped_stale": skipped_stale, "skipped_window": skipped_window,
            "train": len(train_ts), "test": len(test_ts),
            "train_orders": base_train["orders"], "test_orders": base_test["orders"],
            "train_closed": base_train["closed"], "test_closed": base_test["closed"],
            "train_holds": len(train_ts) - base_train["orders"],
            "test_holds": len(test_ts) - base_test["orders"],
        }
        thresholds = {"min_fills": min_fills, "min_fills_test": min_fills_test,
                      "margin": margin, "train_ratio": train_ratio}
        ev = evolution.build_evidence(
            symbol, strategy_name, ts_from=ts_from, ts_to=ts_to, counts=counts,
            thresholds=thresholds, base_train=base_train, base_rows=base_rows,
            history=evolution.format_history(artifacts.list_patches(symbol, cfg)),
            exit_info=exit_info)
        prompt, prompt_meta = evolution.build_prompt(
            ev, strategy_name=strategy_name, exit_info=exit_info, symbol=symbol,
            manual_grid=(manual["grid"] if manual and include_grid else {}),
            manual_exit_grid=(manual["exit_grid"] if manual and include_grid else {}),
            include_grid=bool(include_grid),
            other_versions=(cur.get("strategies") or {}))
        adv = evolution.propose(prompt, cfg, client=advice_client)
        if adv.get("parsed") is None:
            raise ValueError(f"LLM 提议失败：{adv.get('parse_error') or '未知错误'}（可改用网格模式）")
        val = evolution.validate_proposal(adv["parsed"], strategy_name)
        artifacts.write_advice(symbol, run_id, {
            "run_id": run_id, "symbol": symbol, "strategy": strategy_name, "mode": "llm",
            "created_at": keys.now_iso(), "model": adv["model"], "attempts": adv["attempts"],
            "params": adv.get("params"),
            "prompt_hash": prompt_meta["prompt_hash"], "evidence_hash": prompt_meta["evidence_hash"],
            "prompt_chars": prompt_meta["prompt_chars"], "elapsed_ms": adv["elapsed_ms"],
            "exit_policy_hash": exit_info["hash"], "thresholds": thresholds,
            "selection": {"used": len(usable), "range_decisions": len(decisions),
                          "skipped_stale": skipped_stale, "skipped_window": skipped_window,
                          "train": len(train_ts), "test": len(test_ts),
                          "decision_keys": [d["key"] for d in usable]},
            "prompt_text": prompt, "raw_response": adv["raw"], "parsed": adv["parsed"],
            "validated": val,
        }, cfg)
        proposal = {"diagnosis": val["diagnosis"], "grid": val["grid"], "exit_grid": val["exit_grid"],
                    "grid_notes": val["grid_notes"], "candidates": val["candidates"],
                    "rejected": list(val["rejected"]), "model": adv["model"],
                    "prompt_hash": prompt_meta["prompt_hash"],
                    "evidence_hash": prompt_meta["evidence_hash"],
                    "params": adv.get("params"),
                    "advice_ref": f"advice/{run_id}.json", "elapsed_ms": adv["elapsed_ms"]}

    # ── 候选集合（手填网格 / LLM 网格 / LLM 具体候选；去重 + 上限）──
    cand_defs: List[dict] = []

    def _add_defs(g: dict, eg: dict, source: str, *, skip_empty: bool = False) -> None:
        if skip_empty and not g and not eg:
            return
        for so, eo in _combos(g or {}, eg or {}):
            cand_defs.append({"strategy": so, "exit": eo, "source": source, "rationale": ""})

    if not llm_propose:
        _add_defs(manual["grid"], manual["exit_grid"], "grid")
    else:
        if include_grid and manual:
            _add_defs(manual["grid"], manual["exit_grid"], "grid")
        # 空网格 = "不建议调参" → 不产生候选（不把 {} 当成一个候选）
        _add_defs(proposal["grid"], proposal["exit_grid"], "llm_grid", skip_empty=True)
        for c in proposal["candidates"]:
            cand_defs.append({"strategy": c["strategy"], "exit": c["exit"],
                              "source": "llm_candidate", "rationale": c.get("rationale") or ""})
    seen: set = set()
    uniq: List[dict] = []
    for cdef in cand_defs:
        k = (json.dumps(cdef["strategy"], sort_keys=True, ensure_ascii=False),
             json.dumps(cdef["exit"], sort_keys=True, ensure_ascii=False))
        if k in seen:
            if proposal is not None and cdef["source"] != "grid":
                proposal["rejected"].append({
                    "kind": "candidate",
                    "detail": f"与已有候选重复，已跳过：{json.dumps(cdef['strategy'], ensure_ascii=False)} "
                              f"{json.dumps(cdef['exit'], ensure_ascii=False)}"})
            continue
        seen.add(k)
        uniq.append(cdef)
    if len(uniq) > MAX_TOTAL_CANDIDATES:
        dropped = len(uniq) - MAX_TOTAL_CANDIDATES
        uniq = uniq[:MAX_TOTAL_CANDIDATES]
        if proposal is not None:
            proposal["rejected"].append({"kind": "candidate",
                                         "detail": f"候选总数超上限 {MAX_TOTAL_CANDIDATES}，已截断 {dropped} 个"})

    candidates: List[dict] = []
    for cdef in uniq:
        tr = _eval(train_ts, cdef["strategy"], cdef["exit"])
        tr_acc = tr.get("accepted") or tr
        item = {"source": cdef["source"], "strategy": cdef["strategy"], "exit": cdef["exit"],
                "train": tr, "train_accepted": tr_acc,
                "overlap_skipped": tr.get("overlap_skipped", 0),
                "fitness": _fitness(tr_acc, min_fills)}
        if cdef.get("rationale"):
            item["rationale"] = cdef["rationale"]
        candidates.append(item)
    candidates.sort(key=lambda c: c["fitness"], reverse=True)

    def _ser(c: dict) -> dict:      # fitness 可能是 -inf（fills 不够）→ JSON 里用 null（浏览器可解析）
        out = dict(c)
        out["fitness"] = None if c["fitness"] == float("-inf") else round(float(c["fitness"]), 4)
        return out

    no_proposal = mode == "llm" and not candidates
    chosen = None if no_proposal else (candidates[0] if candidates else None)
    test_res = _eval(test_ts, chosen["strategy"], chosen["exit"]) if chosen is not None else None
    chosen_eval = None
    gate = None
    fragile_reasons: List[str] = []
    if chosen is not None:
        _, chosen_rows_all = _eval(usable_ts_all, chosen["strategy"], chosen["exit"], collect=True)
        chosen_eval = eval_v2.evaluate(chosen_rows_all, usable_ts_all, fill_window, micro_ms, fee_rate,
                                       train_ratio=train_ratio)
        gate = eval_v2.gate_check(chosen_eval, base_eval, margin=margin,
                                  min_fills=min_fills, min_fills_test=min_fills_test)
        fragile_reasons = eval_v2.fragile_reasons(chosen_eval, base_eval)
    accepted = bool(chosen is not None and gate is not None and gate["accepted"])
    if no_proposal:
        detail = "；".join(r.get("detail") or "" for r in ((proposal or {}).get("rejected") or []))[:400]
        reason = "no valid candidates: " + (detail or "LLM 未给出可评估的候选（可能认为样本不足/不建议调参）")
    elif accepted:
        reason = "accepted: v2 gates passed (cost net R, single-position accepted, folds/fills/breakeven)"
    elif chosen is not None and gate is not None:
        failed = [k for k, v in gate["checks"].items() if not v]
        reason = "rejected: v2 gates failed: " + ", ".join(failed)
    else:
        reason = "rejected: no valid candidate"
    fragile = bool((test_res is not None and (
        (test_res.get("fills") or 0) < FRAGILE_TEST_FILLS
        or (base_train.get("fills") or 0) < FRAGILE_TRAIN_FILLS)) or fragile_reasons)

    range_obj = _range_dict(ts_from, ts_to)
    exit_hash = keys.exit_policy_hash(symbol, strategy=strategy_name)
    report: Dict[str, Any] = {
        "run_id": run_id, "stage": "patch", "symbol": symbol, "strategy": strategy_name,
        "created_at": keys.now_iso(), "evolve_version": keys.EVOLVE_VERSION,
        "mode": mode,
        "grid_source": "llm" if llm_propose else "manual",
        "grid": (proposal["grid"] if llm_propose else manual["grid"]) if (proposal or manual) else {},
        "exit_grid": (proposal["exit_grid"] if llm_propose else manual["exit_grid"]) if (proposal or manual) else {},
        "include_grid": bool(include_grid),
        "selection": {
            "decision_keys": [d["key"] for d in usable],
            "audit_keys": [keys.audit_key(d["key"], exit_hash, keys.AUDIT_VERSION, symbol=symbol)
                           for d in usable if d.get("chosen")],
            "filter": {"symbol": symbol, "strategy": strategy_name,
                       "ts_from": ts_from, "ts_to": ts_to,
                       "exit_policy_hash": exit_hash,
                       "audit_version": keys.AUDIT_VERSION,
                       "audit_params_hash": keys.audit_params_hash(symbol),
                       "profile": _profile.active_profile(cfg)["key_profile"],
                       "profile_hash": _profile.active_profile(cfg)["profile_hash"],
                       "pending_timeout_minutes": _profile.active_profile(cfg)["pending_timeout_minutes"],
                       "fill_window": fill_window,
                       "cost_model": {"taker_fee_rate": fee_rate, "fee_per_side": True,
                                      "sl_slippage_buffer": sl_buffer, "funding": 0.0}}, 
            "versions": {"strategies": cur["strategies"],
                         "read_version": keys.READ_VERSION,
                         "distill_version": cur["distill_version"],
                         "decision_version": cur["decision_version"]},
            "used": len(usable), "range_decisions": len(decisions),
            "total_decisions": total_latest,
            "skipped_stale": skipped_stale, "skipped_window": skipped_window,
            "train": len(train_ts), "test": len(test_ts),
            "train_orders": base_train["orders"], "test_orders": base_test["orders"],
            "train_fills": base_train["fills"], "test_fills": base_test["fills"],
            "train_closed": base_train["closed"], "test_closed": base_test["closed"],
            "range": range_obj,
            "min_fills": min_fills, "min_fills_test": min_fills_test, "margin": margin,
            "exit_policy_hash": exit_hash,
            # v2：baseline 单仓位 accepted（用于快速预览/对照）
            "accepted_orders": base_eval["accepted"]["orders"],
            "accepted_closed": base_eval["accepted"]["closed"],
            "accepted_net_r": base_eval["accepted"]["total_r"],
            "accepted_breakeven_fee": base_eval["accepted"]["breakeven_fee"],
            "skipped_overlap": base_eval["skipped_overlap"],
        },
        "thresholds": {"min_fills": min_fills, "min_fills_test": min_fills_test,
                       "margin": margin, "train_ratio": train_ratio},
        "gate_thresholds": (gate["thresholds"] if gate else dict(eval_v2.GATE_DEFAULTS)),
        "split": {"train": len(train_ts), "test": len(test_ts)},
        "baseline": {"train": base_train, "test": base_test, "exit_policy_hash": exit_hash,
                     "accepted": base_eval["accepted"], "folds": base_eval["folds"],
                     "skipped_overlap": base_eval["skipped_overlap"]},
        "candidates": [_ser(c) for c in candidates],
        "candidate_count": len(candidates),
        "chosen": ({"strategy": chosen["strategy"], "exit": chosen["exit"]} if chosen else None),
        "chosen_source": (chosen["source"] if chosen else None),
        "test_result": test_res,
        "test_result_accepted": (chosen_eval["split"]["test"] if chosen_eval else None),
        "chosen_eval": chosen_eval,
        "folds": (chosen_eval["folds"] if chosen_eval else None),
        "gates": gate,
        "fragile_reasons": fragile_reasons,
        "accepted": accepted,
        "fragile": fragile,
        "reason": reason,
        "patch": ({"strategy": chosen["strategy"], "exit_policy": chosen["exit"]}
                  if chosen else {"strategy": {}, "exit_policy": {}}),
        "applied": None,
        "elapsed_ms": int((time.monotonic() - t0) * 1000),
    }
    if include_grid and manual:
        report["manual_grid"] = manual["grid"]
        report["manual_exit_grid"] = manual["exit_grid"]
    if proposal is not None:
        report["proposal"] = proposal
    if apply and accepted and chosen is not None:
        try:
            report["applied"] = apply_overrides(symbol, strategy_name, chosen,
                                                root=apply_root, apply_mode=apply_mode)
        except Exception as exc:  # noqa: BLE001 - 报告先保留，写回失败原因带回
            report["apply_error"] = str(exc)
    artifacts.write_patch(symbol, run_id, report, cfg)
    if log:
        log_event("patch", "done", symbol=symbol, strategy=strategy_name, mode=mode,
                  accepted=accepted, candidates=len(candidates),
                  skipped_stale=skipped_stale, skipped_window=skipped_window,
                  elapsed_ms=report["elapsed_ms"], run_id=run_id)
    return report


# ── CLI ───────────────────────────────────────────────────────────────

def _print_report(rep: dict) -> None:
    print(f"mode={rep.get('mode')} strategy={rep.get('strategy')} split={rep.get('split')} "
          f"accepted={rep.get('accepted')} candidates={rep.get('candidate_count')}")
    sel = rep.get("selection") or {}
    print(f"  selection: used={sel.get('used')} range={sel.get('range_decisions')} "
          f"skipped_stale={sel.get('skipped_stale')} skipped_window={sel.get('skipped_window')}")
    print(f"  baseline test: {rep.get('baseline', {}).get('test')}")
    print(f"  chosen      : {rep.get('chosen')}")
    print(f"  test_result : {rep.get('test_result')}")
    print(f"  reason      : {rep.get('reason')}")
    print(f"  patch       : {rep.get('patch')}")
    prop = rep.get("proposal")
    if prop:
        print(f"  diagnosis   : {prop.get('diagnosis')}")
        if prop.get("grid_notes"):
            print(f"  grid_notes  : {prop.get('grid_notes')}")
        print(f"  proposed    : grid={json.dumps(prop.get('grid'), ensure_ascii=False)} "
              f"exit_grid={json.dumps(prop.get('exit_grid'), ensure_ascii=False)} "
              f"candidates={len(prop.get('candidates') or [])} rejected={len(prop.get('rejected') or [])}")
        if prop.get("rejected"):
            for r in prop["rejected"][:5]:
                print(f"    rejected[{r.get('kind')}]: {r.get('detail')}")
    if rep.get("applied"):
        print(f"  applied     : {json.dumps(rep['applied'], ensure_ascii=False)}")
    if rep.get("apply_error"):
        print(f"  apply_error : {rep['apply_error']}")


def main(argv: Optional[List[str]] = None) -> None:
    parser = argparse.ArgumentParser(description="Stage 7: patch（进化 → 验证 → 采纳/拒绝；可选 LLM 提议）")
    parser.add_argument("symbol", help="如 XAUT / BTC")
    parser.add_argument("--strategy", default="vp_trend")
    parser.add_argument("--from", dest="ts_from", default=None)
    parser.add_argument("--to", dest="ts_to", default=None)
    parser.add_argument("--all", action="store_true", help="全选（否则按 --from/--to）")
    parser.add_argument("--grid", default=None,
                        help="JSON 策略参数网格（网格模式必须给 --grid 或 --exit-grid 至少一个；无默认网格）")
    parser.add_argument("--exit-grid", default=None,
                        help="JSON exit 网格（可与 --grid 二选一，或同时给）")
    parser.add_argument("--llm-propose", action="store_true",
                        help="LLM 复盘提议模式：1 次文本 LLM 读 train 证据 → 诊断+网格 → 本地评估（不重读 read）")
    parser.add_argument("--eval-grid", action="store_true",
                        help="LLM 模式下同时评估 --grid/--exit-grid（对照；需非空网格）")
    parser.add_argument("--min-fills", type=int, default=MIN_FILLS, help=f"train 最少成交笔数（默认 {MIN_FILLS}）")
    parser.add_argument("--min-fills-test", type=int, default=MIN_FILLS_TEST,
                        help=f"test 最少成交笔数（默认 {MIN_FILLS_TEST}）")
    parser.add_argument("--apply", action="store_true",
                        help="被采纳时立即写回（策略 config 全局 + per-symbol exit 覆盖）；默认只出报告")
    add_switch_args(parser)
    args = parser.parse_args(argv)
    try:
        apply_switch_args(args)
    except Exception as e:  # noqa: BLE001
        parser.error(f"timeframe/data-root 无效: {e}")
    cfg = load_system_config()
    symbol = common.resolve(args.symbol, cfg)
    grid_raw = json.loads(args.grid) if args.grid else None
    exit_raw = json.loads(args.exit_grid) if args.exit_grid else None
    if args.llm_propose:
        include_grid = bool(args.eval_grid)
        grid = grid_raw or {}
        exit_grid = exit_raw or {}
    else:
        include_grid = False
        grid = grid_raw or {}
        exit_grid = exit_raw or {}
    ts_from = common.parse_ts(args.ts_from, cfg) if args.ts_from else None
    ts_to = common.parse_ts(args.ts_to, cfg) if args.ts_to else None
    try:
        rep = patch_selection(symbol, cfg, args.strategy, ts_from, ts_to,
                              grid=grid, exit_grid=exit_grid,
                              min_fills=max(1, int(args.min_fills)),
                              min_fills_test=max(1, int(args.min_fills_test)),
                              apply=args.apply,
                              llm_propose=args.llm_propose, include_grid=include_grid)
    except ValueError as exc:
        print(f"ERROR: {exc}")
        raise SystemExit(2)
    _print_report(rep)
    if rep.get("apply_error"):
        raise SystemExit(2)


if __name__ == "__main__":
    main()
