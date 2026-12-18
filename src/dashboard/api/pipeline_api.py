"""Dashboard pipeline API — symbols / overview / history / audit-history / run-once.

数据源 = 新架构 store（decision / audit / patch 产物）。只读；`POST /api/run/{symbol}` 触发
一次 dry-run one-off（1→4，不执行下单）。
"""
from __future__ import annotations

import os
import time

from src.store import keys
from typing import Any, Dict, List

from fastapi import APIRouter, HTTPException, Query


router = APIRouter(prefix="/api", tags=["Dashboard"])

# LEGACY 默认（旧 UI/脚本仍可能传 strategies=；新调用应传 strategy= 单值；P2c/P2d 后前端已切单值）
DEFAULT_STRATEGIES = "vp_trend,vp_range"


def _symbols() -> List[str]:
    from src.pipeline.symbol_config import all_symbols
    return all_symbols()


def _symbol_config(symbol: str) -> Dict[str, Any]:
    from src.execution.exit_policy import load_exit_policy
    from src.pipeline.symbol_config import load_symbol_config

    cfg = load_symbol_config(symbol)
    policy = load_exit_policy(symbol=symbol)
    return {
        "precision_qty": cfg.get("precision_qty"),
        "precision_price": cfg.get("precision_price"),
        "min_order_qty": cfg.get("min_order_qty"),
        "sl_slippage_buffer": cfg.get("sl_slippage_buffer"),
        "exit_policy": {
            "breakeven_r": policy.breakeven_r,
            "trail_start_r": policy.trail_start_r,
            "trail_distance_r": policy.trail_distance_r,
            "partial_tp": [list(x) for x in policy.partial_tp],
        },
    }


def _current_config(strategy_name: str, symbol: str) -> Dict[str, Any]:
    """当前生效配置：策略参数 = 全局默认 ⊕ 该 symbol 覆盖（apply 只写 symbol 覆盖）；exit = 该 symbol 合并值。

    ``params`` 生效值；``params_global`` 全局默认；``params_override`` 该 symbol 覆盖键；
    ``param_sources`` 每个参数来源（global / symbol）；``affected_symbols = [symbol]``。
    """
    from src.execution.exit_policy import load_exit_policy
    from src.pipeline.evolution import load_exit_schema, load_param_schema
    from src.pipeline.symbol_config import load_symbol_config
    from src.strategies.base import (
        load_strategy_config, load_symbol_strategy_overrides, strategy_hash,
    )
    from src.store import keys

    global_cfg = load_strategy_config(strategy_name)
    from src.pipeline.overrides import resolve_override
    override = {**load_symbol_strategy_overrides(strategy_name, symbol),
                **resolve_override(strategy_name, symbol, "strategy")}
    eff = load_strategy_config(strategy_name, symbol)
    pschema = load_param_schema(strategy_name)
    params = {k: eff.get(k) for k in pschema if k in eff}
    params_global = {k: global_cfg.get(k) for k in pschema if k in global_cfg}
    params_override = {k: v for k, v in override.items() if k in pschema}
    param_sources = {k: ("symbol" if k in override else "global") for k in params}
    param_docs = {k: str((v or {}).get("doc") or "") for k, v in pschema.items() if (v or {}).get("doc")}
    other = {k: eff.get(k) for k in ("enabled", "allowed_macro") if k in eff}
    policy = load_exit_policy(symbol=symbol, strategy=strategy_name)
    exit_effective = {
        "breakeven_r": policy.breakeven_r,
        "trail_start_r": policy.trail_start_r,
        "trail_distance_r": policy.trail_distance_r,
        "partial_tp": [list(x) for x in policy.partial_tp],
    }
    exit_overrides = dict((load_symbol_config(symbol, strategy_name).get("exit_policy") or {}))
    eschema = load_exit_schema()
    exit_docs = {k: str((v or {}).get("doc") or "") for k, v in eschema.items() if (v or {}).get("doc")}
    return {
        "strategy": strategy_name,
        "strategy_version": strategy_hash(strategy_name, symbol),
        "global_strategy_version": strategy_hash(strategy_name),
        "params": params,
        "params_global": params_global,
        "params_override": params_override,
        "param_sources": param_sources,
        "param_docs": param_docs,
        "other": other,
        "scope": {"strategy": f"symbol:{symbol}", "exit": f"symbol:{symbol}"},
        "exit": {
            "effective": exit_effective,
            "overrides": exit_overrides,
            "exit_policy_hash": keys.exit_policy_hash(symbol, strategy=strategy_name),
            "docs": exit_docs,
        },
        "affected_symbols": [symbol],
    }


def _patch_config_match(rep: Dict[str, Any], strategy_name: str, cur_version: str,
                        cur_exit_hash: str) -> Dict[str, Any]:
    """报告评估时的配置 vs 当前配置（策略版本 / exit hash）→ 能否写回、写回后是否被手改。"""
    sel = rep.get("selection") or {}
    rec_s = ((sel.get("versions") or {}).get("strategies") or {}).get(strategy_name)
    rec_e = sel.get("exit_policy_hash") or (sel.get("filter") or {}).get("exit_policy_hash")
    strat_match = None if not rec_s else (rec_s == cur_version)
    exit_match = None if not rec_e else (rec_e == cur_exit_hash)
    if strat_match is None and exit_match is None:
        ok = None
    else:
        ok = bool((strat_match is not False) and (exit_match is not False))
    applied = rep.get("applied") or {}
    drift = None
    if applied:
        drift = False
        ns = applied.get("new_strategy_version")
        ne = applied.get("new_exit_policy_hash")
        if ns and ns != cur_version:
            drift = True
        if ne and ne != cur_exit_hash:
            drift = True
    return {
        "ok": ok,
        "strategy_match": strat_match, "exit_match": exit_match,
        "recorded_strategy_version": rec_s, "current_strategy_version": cur_version,
        "recorded_exit_hash": rec_e, "current_exit_hash": cur_exit_hash,
        "applied_drift": drift,
    }


def _next_steps_after_apply(symbol: str, strategy_name: str, applied: Dict[str, Any]) -> List[dict]:
    """写回后建议步骤：策略/exit 都是 **per-symbol** 覆盖 → 只影响当前 symbol。

    策略变 → 当前 symbol 刷新（计算+审计）；仅 exit 变 → 只审计。
    """
    if applied.get("strategy"):
        return [{"symbol": symbol, "action": "refresh_full",
                 "label": "全量 计算（read 复用；只有未读 ts 会调 LLM）→ 审计"}]
    if applied.get("exit"):
        return [{"symbol": symbol, "action": "audit",
                 "label": "审计（0 LLM；decision 不需要重算）"}]
    return []


@router.get("/symbols")
def symbols() -> Dict[str, Any]:
    return {"symbols": _symbols()}


@router.get("/overview/{symbol}")
def overview(symbol: str) -> Dict[str, Any]:
    from src.store import artifacts, query

    symbol = symbol.upper()
    if symbol not in _symbols():
        raise HTTPException(status_code=404, detail=f"unknown symbol {symbol}")
    rows = query.decision_rows(symbol)
    latest = rows[-1] if rows else None
    audits = artifacts.list_artifacts("audit", symbol)
    patches = artifacts.list_patches(symbol)
    return {
        "symbol": symbol,
        "decision": latest,
        "audit": audits[-1] if audits else None,
        "patches": patches[:5],
        "config": _symbol_config(symbol),
    }


def _avg_read_seconds() -> float:
    """该数据根里 read/call 的实测平均耗时（秒）；没有记录 → 9s 保守值。"""
    from src.utils.run_log import read_logs

    ms = []
    try:
        for r in read_logs(limit=2000):
            if r.get("component") == "read" and r.get("event") == "call":
                el = r.get("elapsed_ms")
                if isinstance(el, (int, float)) and el > 0:
                    ms.append(float(el))
    except Exception:  # noqa: BLE001
        pass
    return round(sum(ms) / len(ms) / 1000.0, 2) if ms else 9.0


@router.get("/backtest/plan/{symbol}")
def backtest_plan(symbol: str, days: float = Query(1.0), ts_from: str = Query(""),
                  ts_to: str = Query(""), step: int = Query(0), strategies: str = Query(""),
                  strategy: str = Query(""),
                  all_: bool = Query(False, alias="all"),
                  from_: str = Query("", alias="from"), to_: str = Query("", alias="to")) -> Dict[str, Any]:
    """回测窗口预检（0 写入 / 0 LLM）：合法决策点、新建/复用 feature·read·decision、
    预计 LLM 次数与耗时、raw 预热范围与预检错误/警告。

    窗口：``all=1`` → 全量；``ts_from`` → 从该 ts 起（对齐到网格）；否则 ``最近 days 天``；
    ``ts_to`` 默认 = 最后一根已收盘的网格 bar；``step`` 默认 = 该 symbol manifest 的步长。
    兼容别名 ``from`` / ``to``（同 ``ts_from`` / ``ts_to``；前端统一发 ``ts_from/ts_to``）。
    """
    ts_from = (ts_from or from_ or "").strip()
    ts_to = (ts_to or to_ or "").strip()
    from src.pipeline.data import load_system_config
    from src.stages import common
    from src.stages.feature import feature_key_at
    from src.stages.read import read_key_for
    from src.store import artifacts, keys, manifest
    from src.store.history import interval_ms, load_klines
    from src.utils.path_utils import data_root_rel

    symbol = symbol.upper()
    if symbol not in _symbols():
        raise HTTPException(status_code=404, detail=f"unknown symbol {symbol}")
    cfg = load_system_config()
    tf = cfg["data"]["timeframes"]
    micro_iv = str(tf["micro"]["interval"])
    macro_iv = str(tf["macro"]["interval"])
    micro_ms = common.micro_ms_of(cfg)
    macro_ms = interval_ms(macro_iv)
    from src.store.history import window_bars
    from src.pipeline import profile as _profile

    w_micro, w_macro = window_bars(cfg)
    prof = _profile.active_profile(cfg)
    manifest_step = manifest.grid_step(symbol, cfg)
    step = int(step or manifest_step)
    if step < 1:
        step = 1
    grid = step * micro_ms
    now = int(time.time() * 1000)
    last = ((now - micro_ms) // grid) * grid          # 最后一根已收盘的网格 bar
    to = last
    if (ts_to or "").strip():
        to = (common.parse_ts(ts_to.strip(), cfg) // grid) * grid
        if to + micro_ms > now:
            to -= grid
    all_mode = bool(all_)
    if all_mode:
        from_ms = None
    elif (ts_from or "").strip():
        t = common.parse_ts(ts_from.strip(), cfg)
        from_ms = ((t + grid - 1) // grid) * grid       # 对齐向上
    else:
        n_days = max(0.25, float(days or 1.0))
        n_slots = max(1, int(round(n_days * 24 * 60 / (step * prof["micro_minutes"]))))
        from_ms = to - (n_slots - 1) * grid
    ts_list = common.grid_ts(symbol, cfg, step, from_ms, to)
    requested = ((to - from_ms) // grid + 1) if (from_ms is not None and to >= from_ms) else None

    if strategy:
        names = [common.resolve_strategy(symbol, strategy)]
    else:
        names = common.parse_strategies(strategies or common.default_strategies(symbol))
    sv = keys.strategy_versions(names, symbol)
    valid: List[int] = []
    feat_new = read_new = read_reuse = dec_new = dec_reuse = 0
    for ts in ts_list:
        info = feature_key_at(symbol, ts, cfg)
        if info is None:
            continue
        valid.append(ts)
        fkey = info[3]
        if artifacts.load_artifact("feature", symbol, ts, fkey, cfg) is None:
            feat_new += 1
        rkey = read_key_for(fkey, cfg)["key"]
        if artifacts.load_artifact("read", symbol, ts, rkey, cfg) is None:
            read_new += 1
        else:
            read_reuse += 1
        dkey = keys.decision_key(rkey, sv)
        if artifacts.load_artifact("decision", symbol, ts, dkey, cfg) is None:
            dec_new += 1
        else:
            dec_reuse += 1

    micro_bars = load_klines(symbol, micro_iv, cfg)
    macro_bars = load_klines(symbol, macro_iv, cfg)
    warmup = max(w_micro * micro_ms, w_macro * macro_ms)
    anchor = from_ms if from_ms is not None else (min(valid) if valid else to)
    need_from = ((anchor - warmup - 3600_000) // grid) * grid
    skipped = (requested - len(valid)) if requested is not None else 0
    covers = bool(valid) and (requested is None or len(valid) >= requested)

    decs = artifacts.list_artifacts("decision", symbol, cfg)
    from src.store import query as _query
    existing_range = _query.existing_decision_range(symbol, cfg)
    existing_decisions = len(decs)
    existing_orders = sum(1 for d in decs if d.get("chosen"))
    existing_audits = len(artifacts.list_artifacts("audit", symbol, cfg))

    target = len(valid)
    if existing_decisions >= 10 and existing_orders:
        frac = existing_orders / existing_decisions
        o_min = max(0, int(round(target * frac * 0.7)))
        o_max = int(round(target * frac * 1.3))
    else:
        o_min, o_max = int(round(target * 0.3)), int(round(target * 0.6))

    is_rule = prof["read_mode"] == "rule_momentum"
    avg_s = 0.0 if is_rule else _avg_read_seconds()
    provider = str((cfg.get("llm") or {}).get("provider", "deepseek")).lower()
    env_key = "DEEPSEEK_API_KEY"
    errors: List[str] = []
    warnings: List[str] = []
    key_ok = True
    if not is_rule:
        if provider != "deepseek":
            key_ok = False
            errors.append(f"不支持的 LLM provider: {provider}（仅支持 deepseek）")
        else:
            key_ok = bool(os.getenv(env_key))
            if not key_ok:
                errors.append(f"缺少 {env_key}（.env 或环境变量）→ read 会失败")
    micro_end = int(micro_bars[-1]["open_time"]) if micro_bars else None
    tail_gap = micro_end is None or micro_end < to          # raw 末尾还没到窗口末尾
    if not valid and tail_gap:
        warnings.append(
            f"窗口内没有合法决策点：raw 只到 {keys.iso_of(micro_end) if micro_end else '—'}"
            f"（窗口到 {keys.iso_of(to)}）→ 先拉 raw；macro 预热需 {int(warmup / 86_400_000)} 天")
    elif not valid:
        warnings.append("窗口内没有合法决策点：raw 起点太晚（macro 需 14 天预热）→ 先拉 raw")
    elif skipped and tail_gap:
        warnings.append(
            f"raw 只到 {keys.iso_of(micro_end)}（窗口到 {keys.iso_of(to)}）：{skipped} 个 ts 会被跳过"
            f" → 先拉 raw，或把 To 设为 {keys.iso_of(micro_end)}")
    elif skipped:
        warnings.append(f"{skipped} 个 ts 因窗口未满被跳过（raw 起点需 ≤ {keys.iso_of(need_from)}）")
    if existing_decisions and step != manifest_step:
        warnings.append(
            f"该根已有 {existing_decisions} 个决策（{manifest_step * prof['micro_minutes']}m 网格）；改用 {step * prof['micro_minutes']}m 会混入不同采样率")

    return {
        "symbol": symbol,
        "root": data_root_rel(),
        "window": {
            "from": keys.iso_of(from_ms) if from_ms is not None else None,
            "to": keys.iso_of(to), "days": None if (all_mode or (ts_from or "").strip()) else float(days or 1.0),
            "all": all_mode, "step": step, "step_minutes": step * prof["micro_minutes"],
            "manifest_step": manifest_step,
            "profile": prof["id"], "micro_interval": prof["micro"], "macro_interval": prof["macro"],
            "decision_interval_minutes": prof["decision_interval_minutes"] if not prof["legacy"] else step * prof["micro_minutes"],
        },
        "grid": {
            "n": len(valid), "requested": requested, "skipped": skipped,
            "from": keys.iso_of(valid[0]) if valid else None,
            "to": keys.iso_of(valid[-1]) if valid else None,
        },
        "history": {
            "start": keys.iso_of(int(micro_bars[0]["open_time"])) if micro_bars else None,
            "end": keys.iso_of(int(micro_bars[-1]["open_time"])) if micro_bars else None,
            "micro_bars": len(micro_bars), "macro_bars": len(macro_bars),
            "covers": covers, "need_from": keys.iso_of(need_from),
            "warmup_days": round(max(prof["window_hours"]["micro"], prof["window_hours"]["macro"]) / 24.0, 2),
        },
        "fetch": {"from": keys.iso_of(need_from), "to": keys.iso_of(to)},
        "counts": {
            "feature_new": feat_new, "read_new": read_new, "read_reuse": read_reuse,
            "decision_new": dec_new, "decision_reuse": dec_reuse,
        },
        "read_mode": prof["read_mode"],
        "estimate": {
            "llm_calls": 0 if is_rule else read_new, "avg_seconds": avg_s,
            "llm_minutes": 0.0 if is_rule else round(read_new * avg_s / 60.0, 1),
            "orders_min": o_min, "orders_max": o_max,
        },
        "existing": {"decisions": existing_decisions, "orders": existing_orders,
                     "audits": existing_audits},
        "existing_range": existing_range,
        "preflight": {"ok": key_ok, "llm_key_ok": key_ok, "errors": errors, "warnings": warnings},
        "strategies": names,
    }


@router.get("/dataset/status/{symbol}")
def dataset_status(symbol: str) -> Dict[str, Any]:
    """数据集新鲜度：当前版本 vs 现有 decision 用的版本（页面顶部提示"该重跑了"）。"""
    from src.store import query

    symbol = symbol.upper()
    if symbol not in _symbols():
        raise HTTPException(status_code=404, detail=f"unknown symbol {symbol}")
    return query.dataset_status(symbol)


@router.get("/history/{symbol}")
def history(symbol: str, limit: int = Query(default=30, ge=1, le=200)) -> Dict[str, Any]:
    """最近 N 个决策（按 ts 倒序）。"""
    from src.store import query

    symbol = symbol.upper()
    rows = query.decision_rows(symbol)[::-1][:limit]
    out: List[Dict[str, Any]] = []
    for r in rows:
        chosen = r.get("chosen") or {}
        order = chosen.get("order") or {}
        read = r.get("read") or {}
        out.append({
            "run_id": r.get("key"),
            "key": r.get("key"),
            "ts": r.get("ts"),
            "generated_at": r.get("observed_at"),
            "macro": read.get("macro"),
            "micro": read.get("micro"),
            "confidence": read.get("macro_confidence"),
            "status": r.get("status"),
            "kind": r.get("kind"),
            "pnl_r": r.get("pnl_r"),
            "chosen": None if not chosen else {
                "strategy": chosen.get("strategy_id"),
                "direction": chosen.get("direction"),
                "kind": order.get("kind"),
                "entry": order.get("entry"),
                "tp": order.get("tp"),
                "sl": order.get("sl"),
                "rr": order.get("rr"),
            },
        })
    return {"symbol": symbol, "runs": out}


@router.get("/audit-history/{symbol}")
def audits_history(symbol: str, limit: int = Query(default=10, ge=1, le=200)) -> Dict[str, Any]:
    """最近 N 条已定结果（audit 产物，按 ts 倒序）。"""
    from src.store import artifacts

    symbol = symbol.upper()
    audits = artifacts.list_artifacts("audit", symbol)[::-1][:limit]
    decs = {d.get("key"): d for d in artifacts.list_artifacts("decision", symbol)}
    rows: List[Dict[str, Any]] = []
    for a in audits:
        o = a.get("outcome") or {}
        d = decs.get(a.get("decision_key")) or {}
        ch = d.get("chosen") or {}
        order = ch.get("order") or {}
        rows.append({
            "run_id": str(a.get("decision_key") or a.get("key") or ""),
            "key": a.get("key"),
            "decision_key": a.get("decision_key"),
            "ts": a.get("ts"),
            "generated_at": a.get("created_at"),
            "strategy_id": ch.get("strategy_id"),
            "direction": ch.get("direction"),
            "rr": order.get("rr"),
            "entry": order.get("entry"),
            "exit_price": o.get("exit_price"),
            "exit_reason": o.get("exit_reason"),
            "pnl_r": o.get("pnl_r"),
            "filled": o.get("filled"),
            "bars_held": o.get("bars_held"),
        })
    return {"symbol": symbol, "audits": rows}


@router.get("/run/plan/{symbol}")
def run_plan(symbol: str, ts: str = Query(default="now"),
             strategies: str = Query(default=DEFAULT_STRATEGIES),
             strategy: str = Query("")) -> Dict[str, Any]:
    """预检（本地、不拉网络）：这次 one-off 会复用/新建什么、会调几次 LLM。"""
    from src.pipeline.data import load_system_config
    from src.stages import common
    from src.stages.run import run_plan as _plan
    from src.utils.symbol_utils import resolve_symbol

    cfg = load_system_config()
    symbol = resolve_symbol(symbol, (cfg.get("data") or {}).get("quote_currency"))
    if strategy:
        try:
            names = [common.resolve_strategy(symbol, strategy)]
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
    else:
        names = [n.strip() for n in strategies.split(",") if n.strip()]
    try:
        t = common.parse_ts(ts.strip() if ts else "now", cfg)
    except Exception:
        raise HTTPException(status_code=400, detail=f"invalid ts: {ts}")
    return _plan(symbol, t, names, cfg)


@router.get("/patches/{symbol}")
def patches(symbol: str, limit: int = Query(default=20, ge=1, le=100),
            ts_from: str = Query(""), ts_to: str = Query(""),
            strategy: str = Query("")) -> Dict[str, Any]:
    """进化（patch）历史 + 当前 selection 预览（与真正跑进化时同口径）。

    selection = 范围内每 ts 最新 decision → 当前版本过滤（strategies/read/distill/decision_version）
    → 窗口/产物可用 → 先过滤后按时间序 70/30 切分；跳过计数、门槛、当前 exit hash 一并返回。
    ``ts_from/ts_to`` 只影响 selection；patch 历史始终返回全部（新旧报告都兼容）。
    """
    from src.pipeline.data import load_system_config
    from src.pipeline.evolution import (
        MAX_DIM_VALUES, MAX_GRID_CANDIDATES, MAX_GRID_DIMS,
    )
    from src.stages import common
    from src.stages.patch import MIN_FILLS, MIN_FILLS_TEST
    from src.store import artifacts, query

    symbol = symbol.upper()
    if symbol not in _symbols():
        raise HTTPException(status_code=404, detail=f"unknown symbol {symbol}")
    cfg = load_system_config()
    tf = (ts_from or "").strip()
    tt = (ts_to or "").strip()
    try:
        t_from = common.parse_ts(tf, cfg) if tf else None
        t_to = common.parse_ts(tt, cfg) if tt else None
    except Exception:
        raise HTTPException(status_code=400, detail="invalid ts_from/ts_to")
    h = query.selection_health(symbol, cfg, t_from, t_to)
    usable_n = len(h["usable_rows"])
    items = artifacts.list_patches(symbol)
    strategy_name = (strategy or "").strip()
    if not strategy_name:
        try:
            defaults = common.default_strategies(symbol)
        except Exception:  # noqa: BLE001
            defaults = []
        strategy_name = "vp_trend" if "vp_trend" in defaults else (defaults[0] if defaults else "vp_trend")
    cur = _current_config(strategy_name, symbol)
    cur_ver = cur["strategy_version"]
    cur_exit = keys.exit_policy_hash(symbol, strategy=strategy_name)
    items = [{**it, "config_match": _patch_config_match(it, strategy_name, cur_ver, cur_exit)}
             for it in items]
    return {
        "symbol": symbol,
        "selection": {
            "decisions": usable_n,
            "orders": h["orders"], "audits": h["audits"], "closed": h["closed"],
            "orders_unresolved": h["orders_unresolved"],
            "by_strategy": h.get("by_strategy") or {},
            "total_decisions": h["total"],
            "range_decisions": h["range_decisions"],
            "skipped_stale": h["skipped_stale"], "skipped_window": h["skipped_window"],
            "range": {"from": tf or None, "to": tt or None, "all": not (tf or tt)},
            "split": h["split"],
            "min_fills": MIN_FILLS, "min_fills_test": MIN_FILLS_TEST, "margin": 1.0,
            "exit_policy_hash": h["exit_policy_hash"],
            "versions": h["versions"],
            "existing_range": query.existing_decision_range(symbol, cfg),
            # v2：单仓位 accepted + 多折 + 成本（与 patch 评估同口径）
            "overlap_skipped": h.get("overlap_skipped"),
            "accepted": h.get("accepted"),
            "accepted_folds": h.get("accepted_folds"),
            "accepted_split": h.get("accepted_split"),
            "cost_model": h.get("cost_model"),
            "gate_thresholds": h.get("gate_thresholds"),
            "profile": h.get("profile"),
        },
        "current_config": cur,
        "affected_symbols": cur["affected_symbols"],
        "thresholds": {"min_fills": MIN_FILLS, "min_fills_test": MIN_FILLS_TEST, "margin": 1.0},
        "grid_limits": {"max_dims": MAX_GRID_DIMS, "max_dim_values": MAX_DIM_VALUES,
                        "max_candidates": MAX_GRID_CANDIDATES},
        "patches": items[:limit],
    }


@router.post("/patches/{symbol}/{run_id}/apply")
def apply_patch(symbol: str, run_id: str) -> Dict[str, Any]:
    """把 accepted 且未写回的 patch 报告写回配置（策略 config 全局 + per-symbol exit 覆盖）。

    写回前校验：报告 accepted、未已写回、当前配置（策略版本 / exit hash）与报告评估时一致；
    mock 数据根为样例，不支持写回；写回后报告 ``applied`` 回填。
    错误：404 报告不存在；409 rejected / 已写回 / 配置已变 / 无参数改动；400 mock 根。
    """
    from src.stages import patch as patch_stage
    from src.store.paths import data_root_for

    symbol = symbol.upper()
    if symbol not in _symbols():
        raise HTTPException(status_code=404, detail=f"unknown symbol {symbol}")
    if str(data_root_for().name).lower() == "mock":
        raise HTTPException(status_code=400, detail="mock 数据根为样例，不支持写回配置（请用真实数据根）")
    try:
        applied = patch_stage.apply_patch_report(symbol, run_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    # 写回后建议步骤（按影响面：策略=全局 → 各 symbol 刷新；exit=仅本 symbol → 只审计）
    from src.pipeline.data import load_system_config
    from src.store import artifacts, query

    cfg = load_system_config()
    rep = artifacts.load_patch(symbol, run_id, cfg) or {}
    strategy_name = rep.get("strategy") or "vp_trend"
    app = dict(rep.get("applied") or applied)
    app["affected_symbols"] = [symbol]
    app["next_steps"] = _next_steps_after_apply(symbol, strategy_name, app)
    app["existing_range"] = query.existing_decision_range(symbol, cfg)
    if rep:
        rep["applied"] = app
        artifacts.write_patch(symbol, run_id, rep, cfg)
    return {"ok": True, "run_id": run_id, "applied": app}


@router.post("/run/{symbol}")
def run_once(symbol: str, strategies: str = Query(default=DEFAULT_STRATEGIES),
             ts: str = Query(default="now"), strategy: str = Query("")) -> Dict[str, Any]:
    """跑一次 one-off（1→4；dry-run 不下单），返回链路产物 + 复用/LLM 情况。"""
    from src.pipeline.data import load_system_config
    from src.stages import common
    from src.stages.run import run_one
    from src.store import keys
    from src.utils.symbol_utils import resolve_symbol

    cfg = load_system_config()
    symbol = resolve_symbol(symbol, (cfg.get("data") or {}).get("quote_currency"))
    if strategy:
        try:
            names = [common.resolve_strategy(symbol, strategy)]
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
    else:
        names = [n.strip() for n in strategies.split(",") if n.strip()]
    try:
        t = common.parse_ts(ts.strip() if ts else "now", cfg)
    except Exception:
        raise HTTPException(status_code=400, detail=f"invalid ts: {ts}")
    try:
        result = run_one(symbol, t, names, cfg, ensure=True, single=bool(strategy))
    except Exception as exc:  # pragma: no cover - surfaced to the UI
        raise HTTPException(status_code=500, detail=f"pipeline failed: {exc}")
    dkey = result.get("decision_key")
    t_num = int(result.get("ts") or t)
    return {
        "run_id": dkey, "ts": t_num, "ts_iso": keys.iso_of(t_num), "symbol": symbol,
        "strategies": names, **({"strategy": names[0], "mode": "single"} if strategy else {}),
        "feature_key": result.get("feature_key"), "read_key": result.get("read_key"),
        "decision_key": dkey,
        "reused": result.get("reused") or {}, "llm_called": bool(result.get("llm_called")),
        "would_call_llm": result.get("would_call_llm"),
        "read": result.get("read"), "actions": result.get("actions") or [],
        "chosen": result.get("chosen"), "error": result.get("error"),
        "decision": {"key": dkey, "ts": t_num, "read": result.get("read"),
                     "actions": result.get("actions") or [], "chosen": result.get("chosen")},
    }
