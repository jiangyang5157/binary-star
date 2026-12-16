"""数据集视图（dashboard / 报告 / CLI 共用）：decision + read + audit → 行 / 交易 / 汇总。

- 每个 ts 取**最新** decision（按 created_at）；审计取当前 exit_policy/audit_version 的 audit。
- 状态：hold（无 order）| resolved（audit 已写）| open/pending（无 audit）。
- 不重算模拟；需要"open 还是 pending"时按需调用 stages.audit。
"""
from __future__ import annotations

import os
import threading
from typing import Iterable, List, Optional

from src.pipeline.data import load_system_config
from src.store import artifacts, keys
from src.store.paths import audit_dir, decision_dir, read_dir, trades_path

# decision_rows 缓存：每次全量读 decision/read/audit（1409 ts ≈ 4200 个小 JSON ≈ 0.3–0.5s），
# 而 health/gate/SSE/dataset_status/audits/history/patches 都会反复调用 → 首屏/2s SSE 都卡在这。
# 用「目录 mtime+文件数 + exit hash + 路径」做签名：新 decision/read/audit 落盘或 exit 配置变 → 自动失效。
_DECISION_ROWS_CACHE: dict = {}
_DECISION_ROWS_LOCK = threading.Lock()
_DECISION_ROWS_CACHE_MAX = 8


def _dir_sig(path) -> tuple:
    """目录签名 = (最大文件 mtime_ns, 文件数)。用文件 mtime（不只目录 mtime）才能发现**原地覆盖**的改动
    （如测试/手工改旧 decision 的版本字段）；只 scandir 不读内容，成本 ~ms。"""
    try:
        n = 0
        mx = 0
        with os.scandir(path) as it:
            for e in it:
                try:
                    mt = e.stat().st_mtime_ns
                except OSError:
                    continue
                n += 1
                if mt > mx:
                    mx = mt
        return (mx, n)
    except OSError:
        return (0, 0)


def _resolve(symbol: str, cfg: Optional[dict] = None) -> str:
    from src.stages.common import resolve
    return resolve(symbol, cfg)


def decision_rows(symbol: str, cfg: Optional[dict] = None) -> List[dict]:
    """该 symbol 每个 ts 的最新 decision + read + 当前版本的 audit（按 ts 升序）。

    带进程内缓存（见 ``_DECISION_ROWS_CACHE``）：新产物落盘 / exit 配置变 / 换数据根自动失效。
    """
    from src.stages.audit import latest_decisions

    cfg = cfg or load_system_config()
    sym = _resolve(symbol, cfg)
    ep_hash = keys.exit_policy_hash(sym)
    dec_dir, r_dir, a_dir = decision_dir(sym, cfg), read_dir(sym, cfg), audit_dir(sym, cfg)
    cache_key = (str(dec_dir), str(r_dir), str(a_dir), ep_hash)
    sig = (_dir_sig(dec_dir), _dir_sig(r_dir), _dir_sig(a_dir))
    hit = _DECISION_ROWS_CACHE.get(cache_key)
    if hit is not None and hit[0] == sig:
        return list(hit[1])
    with _DECISION_ROWS_LOCK:
        hit = _DECISION_ROWS_CACHE.get(cache_key)
        if hit is None or hit[0] != sig:
            rows = _compute_decision_rows(sym, cfg, ep_hash, latest_decisions)
            _DECISION_ROWS_CACHE[cache_key] = (sig, rows)
            while len(_DECISION_ROWS_CACHE) > _DECISION_ROWS_CACHE_MAX:
                _DECISION_ROWS_CACHE.pop(next(iter(_DECISION_ROWS_CACHE)))
            return list(rows)
        return list(hit[1])


def _compute_decision_rows(sym: str, cfg: dict, ep_hash: str, latest_decisions) -> List[dict]:
    decs = latest_decisions(artifacts.list_artifacts("decision", sym, cfg))
    rows: List[dict] = []
    for d in decs:
        ts = int(d.get("ts") or 0)
        read_art = artifacts.load_artifact("read", sym, ts, d.get("read_key") or "", cfg) or {}
        read = read_art.get("read") or {}
        chosen = d.get("chosen") or {}
        order = chosen.get("order") or {}
        akey = keys.audit_key(d.get("key") or "", ep_hash, keys.AUDIT_VERSION, symbol=sym)
        audit = artifacts.load_artifact("audit", sym, ts, akey, cfg) or {}
        outcome = audit.get("outcome") or {}
        if not order:
            status = "hold"
        elif audit:
            status = "resolved"
        else:
            status = "open"
        kind = "hold" if not order else (str(outcome.get("exit_reason") or "resolved") if audit else "open")
        read_meta = {
            "model": read_art.get("model"),
            "prompt_hash": read_art.get("prompt_hash"),
            "visual_hash": read_art.get("visual_hash"),
            "read_version": read_art.get("read_version"),
            "profile": read_art.get("profile") or "",
            "profile_hash": read_art.get("profile_hash") or "",
            "distill_version": read_art.get("distill_version"),
        }
        rows.append({
            "key": d.get("key"), "ts": ts, "symbol": sym,
            "observed_at": keys.iso_of(ts),
            "read": read, "read_key": d.get("read_key"), "read_meta": read_meta,
            "feature_key": d.get("feature_key"),
            "strategies": d.get("strategies") or {},
            "decision_version": d.get("decision_version"),
            "actions": d.get("actions") or [],
            "chosen": chosen or None,
            "direction": order.get("direction"),
            "entry": order.get("entry"), "tp": order.get("tp"), "sl": order.get("sl"),
            "rr": order.get("rr"),
            "strategy": chosen.get("strategy_id"),
            "reference_price": chosen.get("reference_price"),
            "audit_key": akey, "audit": audit or None,
            "result": outcome or None,
            "status": status,
            "kind": kind,          # hold | tp | sl | no_fill | open（统一状态）
            "exit_reason": (outcome or {}).get("exit_reason"),
            "pnl_r": (outcome or {}).get("pnl_r"),
        })
    return rows


def _current_versions(cfg: Optional[dict] = None, symbol: Optional[str] = None) -> dict:
    cfg = cfg or load_system_config()
    from src.stages.common import default_strategies

    from src.pipeline import profile as _profile
    prof = _profile.active_profile(cfg)
    if prof["read_mode"] == "rule_momentum":
        rd = {"model": "rule_momentum", "prompt_hash": "", "visual_hash": "",
              "read_version": keys.RULE_READ_VERSION,
              "profile": prof["key_profile"], "profile_hash": prof["profile_hash"]}
    else:
        rd = {"model": keys.model_of(cfg), "prompt_hash": keys.prompt_hash(),
              "visual_hash": keys.visual_hash(), "read_version": keys.READ_VERSION,
              "profile": prof["key_profile"], "profile_hash": prof["profile_hash"]}
    return {
        "strategies": keys.strategy_versions(default_strategies(symbol), symbol),
        "read": rd,
        "distill_version": keys.distill_version(),
    }


def current_versions(cfg: Optional[dict] = None, symbol: Optional[str] = None) -> dict:
    """当前版本集合（策略 versions（全局 ⊕ 该 symbol 覆盖）/ read 版本 / distill / decision）。"""
    cur = _current_versions(cfg, symbol)
    cur["decision_version"] = keys.DECISION_VERSION
    return cur


def _stale_of_strategies(strategies: dict, cur: dict) -> bool:
    return bool(strategies) and strategies != cur["strategies"]


def _stale_of_read(read_meta: dict, cur: dict) -> bool:
    r = cur["read"]
    if any(read_meta.get(k) != r[k] for k in ("model", "prompt_hash", "visual_hash", "read_version")):
        return True
    cp = r.get("profile") or ""
    rp = read_meta.get("profile") or ""
    if cp or rp:
        if cp != rp or (read_meta.get("profile_hash") or "") != (r.get("profile_hash") or ""):
            return True
    return False


def _stale_of_distill(read_meta: dict, cur: dict) -> bool:
    dv = read_meta.get("distill_version")
    return bool(dv) and dv != cur["distill_version"]


def dataset_status(symbol: str, cfg: Optional[dict] = None) -> dict:
    """数据集新鲜度：当前版本 vs 现有 decision 使用的版本（用于页面提示"该重跑了"）。"""
    cfg = cfg or load_system_config()
    sym = _resolve(symbol, cfg)
    rows = decision_rows(sym, cfg)
    cur = _current_versions(cfg, sym)
    stale_strategy = stale_read = stale_distill = 0
    stale_ts: List[int] = []
    for r in rows:
        meta = r.get("read_meta") or {}
        row_stale = False
        if _stale_of_strategies(r.get("strategies") or {}, cur):
            stale_strategy += 1
            row_stale = True
        if _stale_of_read(meta, cur):
            stale_read += 1
            row_stale = True
        if _stale_of_distill(meta, cur):
            stale_distill += 1
            row_stale = True
        if row_stale:
            stale_ts.append(int(r["ts"]))
    stale_range = None
    if stale_ts:
        f_ts, t_ts = min(stale_ts), max(stale_ts)
        stale_range = {"from": keys.iso_of(f_ts), "to": keys.iso_of(t_ts),
                       "from_ts": f_ts, "to_ts": t_ts, "count": len(stale_ts)}
    from collections import Counter

    from src.store.history import load_klines

    orders = [r for r in rows if r.get("chosen")]
    resolved = [r for r in orders if r.get("audit")]
    latest_ts = rows[-1]["ts"] if rows else None
    tf = (cfg.get("data") or {}).get("timeframes") or {}
    micro_iv = str((tf.get("micro") or {}).get("interval", "15m"))
    macro_iv = str((tf.get("macro") or {}).get("interval", "1h"))
    micro_bars = load_klines(sym, micro_iv, cfg)
    macro_bars = load_klines(sym, macro_iv, cfg)
    kinds = Counter(r.get("kind") or "hold" for r in rows)
    return {
        "symbol": sym,
        "decisions": len(rows),
        "latest_ts": keys.iso_of(latest_ts) if latest_ts else None,
        "current": cur,
        "stale": {"strategy": stale_strategy, "read": stale_read, "distill": stale_distill},
        # 旧版本 decision 的 ts 范围（给 Decisions/Performance 横幅：可以直接点「刷新这 N 个」带范围跳 Run 页）
        "stale_range": stale_range,
        "up_to_date": stale_strategy == 0 and stale_read == 0 and stale_distill == 0,
        "audit": {"orders": len(orders), "resolved": len(resolved),
                  "open": max(0, len(orders) - len(resolved))},
        "kinds": {k: kinds.get(k, 0) for k in ("hold", "tp", "sl", "no_fill", "open")},
        "history": {
            "start": keys.iso_of(int(micro_bars[0]["open_time"])) if micro_bars else None,
            "end": keys.iso_of(int(micro_bars[-1]["open_time"])) if micro_bars else None,
            "micro_bars": len(micro_bars), "macro_bars": len(macro_bars),
        },
    }


def stale_reasons(strategies: Optional[dict], read_meta: Optional[dict],
                  decision_version: Optional[str] = None,
                  cur: Optional[dict] = None) -> List[str]:
    """decision 是否旧版本 → 旧版本原因列表（空 = 当前版本）。"""
    cur = cur or current_versions()
    reasons: List[str] = []
    if _stale_of_strategies(strategies or {}, cur):
        reasons.append("strategies")
    if _stale_of_read(read_meta or {}, cur):
        reasons.append("read")
    if _stale_of_distill(read_meta or {}, cur):
        reasons.append("distill")
    if decision_version and str(decision_version) != str(cur.get("decision_version")):
        reasons.append("decision")
    return reasons


def window_readiness(symbol: str, cfg: Optional[dict] = None):
    """返回 ``ready(ts) -> bool``：快速判断 ``window_at(ts)`` 是否可构建（同口径，bisect）。

    用于进化选择集预览（避免逐个 ts 重建窗口）；与 ``window_at`` 的一致性由测试保证。
    """
    from bisect import bisect_right

    from src.stages import common
    from src.store.history import load_derived, load_klines, window_bars

    cfg = cfg or load_system_config()
    sym = _resolve(symbol, cfg)
    tf = (cfg.get("data") or {}).get("timeframes") or {}
    micro_iv = str((tf.get("micro") or {}).get("interval", "15m"))
    macro_iv = str((tf.get("macro") or {}).get("interval", "1h"))
    micro_ms = common.micro_ms_of(cfg)
    macro_ms = common.macro_ms_of(cfg)
    w_micro, w_macro = window_bars(cfg)
    micro_ts = [int(b["open_time"]) for b in load_klines(sym, micro_iv, cfg)]
    macro_ts = [int(b["open_time"]) for b in load_klines(sym, macro_iv, cfg)]
    derived_first: dict = {}
    for kind in ("open_interest", "long_short_ratio", "funding_rate"):
        rows = load_derived(sym, kind, cfg)
        if rows:
            derived_first[kind] = min(int(r.get("ts") or 0) for r in rows)

    def ready(ts: int) -> bool:
        ts = int(ts)
        if bisect_right(micro_ts, ts) < w_micro:
            return False
        if bisect_right(macro_ts, ts + micro_ms - macro_ms) < w_macro:
            return False
        for first in derived_first.values():
            if first > ts:
                return False
        return True

    return ready


def existing_decision_range(symbol: str, cfg: Optional[dict] = None) -> dict:
    """该根现有（各版本）最新 decisions 的 ts 范围 → 用于「刷新已有范围」。

    返回 ``{count, from, to, from_ts, to_ts, span_days}``（ISO 为 UTC；无 decision 时 count=0）。
    注意：这是「已有 decision 的范围」，不是 raw 能支持的全量范围（全量可能包含从未读过的 ts）。
    """
    cfg = cfg or load_system_config()
    sym = _resolve(symbol, cfg)
    rows = decision_rows(sym, cfg)
    if not rows:
        return {"count": 0, "from": None, "to": None, "from_ts": None, "to_ts": None, "span_days": 0.0}
    from_ts = min(int(r["ts"]) for r in rows)
    to_ts = max(int(r["ts"]) for r in rows)
    return {
        "count": len(rows),
        "from_ts": from_ts, "to_ts": to_ts,
        "from": keys.iso_of(from_ts), "to": keys.iso_of(to_ts),
        "span_days": round((to_ts - from_ts) / 86_400_000.0, 2),
    }


def selection_health(symbol: str, cfg: Optional[dict] = None,
                     ts_from: Optional[int] = None, ts_to: Optional[int] = None) -> dict:
    """进化选择集预览（与 patch 评估同口径）：当前版本 + 窗口/产物可用 → 跳过计数 → 70/30 切分。

    返回 ``{total, range_decisions, skipped_stale, skipped_window, rows(usable), split, ...}``。
    """
    cfg = cfg or load_system_config()
    sym = _resolve(symbol, cfg)
    cur = current_versions(cfg, sym)
    all_rows = decision_rows(sym, cfg)
    rows = all_rows
    if ts_from is not None:
        rows = [r for r in rows if int(r["ts"]) >= ts_from]
    if ts_to is not None:
        rows = [r for r in rows if int(r["ts"]) <= ts_to]
    ready = window_readiness(sym, cfg)
    usable: List[dict] = []
    skipped_stale = skipped_window = 0
    for r in rows:
        if stale_reasons(r.get("strategies"), r.get("read_meta"), r.get("decision_version"), cur=cur):
            skipped_stale += 1
            continue
        ts = int(r["ts"])
        if (not ready(ts)
                or not artifacts.has_artifact("read", sym, ts, r.get("read_key") or "", cfg)
                or not artifacts.has_artifact("feature", sym, ts, r.get("feature_key") or "", cfg)):
            skipped_window += 1
            continue
        usable.append(r)
    split_n = max(1, int(len(usable) * 0.7)) if usable else 0
    train, test = usable[:split_n], usable[split_n:]

    def _closed(xs: List[dict]) -> int:
        return sum(1 for r in xs if r.get("chosen") and r.get("audit") and r.get("pnl_r") is not None)

    # 各策略 baseline 统计（当前版本 + 本区间；用于决定进化哪个策略 / 忽略样本不足的）
    #   orders = 该策略 action 带 order 的决策数；chosen_orders = 仲裁后被选中的数；
    #   fills = 被选中且成交（tp/sl/open）；closed = 已结算（tp/sl）；胜-负/胜率/avg R/total R 基于 closed。
    names = list((cur.get("strategies") or {}).keys())

    def _strategy_stats(xs: List[dict]) -> dict:
        out: dict = {n: {"orders": 0, "chosen_orders": 0, "fills": 0, "closed": 0,
                         "wins": 0, "win_rate": None, "avg_r": None, "total_r": None}
                     for n in names}
        pnls: dict = {n: 0.0 for n in names}
        for r in xs:
            for a in (r.get("actions") or []):
                sid = a.get("strategy_id")
                if sid in out and a.get("order"):
                    out[sid]["orders"] += 1
            sid = r.get("strategy")
            if sid in out and r.get("chosen"):
                st = out[sid]
                st["chosen_orders"] += 1
                kind = r.get("kind")
                if kind in ("tp", "sl", "open"):
                    st["fills"] += 1
                if kind in ("tp", "sl") and r.get("pnl_r") is not None:
                    pnl = float(r["pnl_r"])
                    st["closed"] += 1
                    pnls[sid] += pnl
                    if pnl > 0:
                        st["wins"] += 1
        for n, st in out.items():
            if st["closed"]:
                st["win_rate"] = round(st["wins"] / st["closed"], 3)
                st["avg_r"] = round(pnls[n] / st["closed"], 4)
                st["total_r"] = round(pnls[n], 4)
        return out

    _all = _strategy_stats(usable)
    _tr = _strategy_stats(train)
    _te = _strategy_stats(test)
    by_strategy = {n: {**_all[n], "train": _tr[n], "test": _te[n]} for n in names}

    orders = [r for r in usable if r.get("chosen")]
    resolved = [r for r in orders if r.get("audit")]
    closed = [r for r in resolved if r.get("pnl_r") is not None]
    # v2：单仓位 accepted + 多折 + 成本明细（与 patch 评估同函数；失败不阻塞预览）
    try:
        from src.execution.exit_policy import audit_cost_params, pending_fill_window
        from src.pipeline import eval_v2
        from src.stages import common as _stage_common

        _fee, _buf = audit_cost_params(sym)
        _ev = eval_v2.evaluate(
            [{"ts": int(r["ts"]), "order": (r.get("chosen") or {}).get("order"), "result": r.get("result")}
             for r in usable],
            [int(r["ts"]) for r in usable],
            pending_fill_window(cfg), _stage_common.micro_ms_of(cfg), _fee,
        )
        _v2 = {
            "overlap_skipped": _ev["skipped_overlap"],
            "accepted": _ev["accepted"],
            "accepted_folds": _ev["folds"],
            "accepted_split": _ev["split"],
            "cost_model": {"taker_fee_rate": _fee, "fee_per_side": True,
                           "sl_slippage_buffer": _buf, "funding": 0.0},
            "gate_thresholds": eval_v2.GATE_DEFAULTS,
        }
    except Exception:  # noqa: BLE001 - 预览降级（旧数据/字段缺失）
        _v2 = {}
    return {
        "total": len(all_rows),
        "range_decisions": len(rows),
        "usable_rows": usable,
        "skipped_stale": skipped_stale,
        "skipped_window": skipped_window,
        "range": {"from": ts_from, "to": ts_to,
                  "all": ts_from is None and ts_to is None},
        "split": {"train": len(train), "test": len(test),
                  "train_closed": _closed(train), "test_closed": _closed(test)},
        "orders": len(orders), "audits": len(resolved),
        "closed": len(closed), "orders_unresolved": len(orders) - len(resolved),
        "by_strategy": by_strategy,
        "exit_policy_hash": keys.exit_policy_hash(sym),
        "versions": {"strategies": cur["strategies"], "read": cur["read"],
                     "distill_version": cur["distill_version"],
                     "decision_version": cur["decision_version"]},
        **_v2,
    }


def decision_detail(key: str, cfg: Optional[dict] = None) -> Optional[dict]:
    """按 decision key 找详情（跨 symbol）：read + actions + chosen + audit + 实盘成交 + 溯源版本。"""
    cfg = cfg or load_system_config()
    from src.pipeline.symbol_config import all_symbols
    from src.store.history import interval_ms
    from src.store.io import read_jsonl

    micro_iv = ((cfg.get("data") or {}).get("timeframes") or {}).get("micro", {}).get("interval", "15m")
    micro_ms = interval_ms(micro_iv)
    for raw_sym in all_symbols():
        sym = _resolve(raw_sym, cfg)
        cur = _current_versions(cfg, sym)     # 策略版本按 symbol（global ⊕ symbol override）
        for d in artifacts.list_artifacts("decision", sym, cfg):
            if d.get("key") != key:
                continue
            ts = int(d.get("ts") or 0)
            read_art = artifacts.load_artifact("read", sym, ts, d.get("read_key") or "", cfg) or {}
            akey = keys.audit_key(d.get("key") or "", keys.exit_policy_hash(sym), keys.AUDIT_VERSION, symbol=sym)
            audit = artifacts.load_artifact("audit", sym, ts, akey, cfg) or {}
            order = dict(((d.get("chosen") or {}).get("order")) or {})
            if order:
                entry, sl, tp = order.get("entry"), order.get("sl"), order.get("tp")
                if order.get("rr") is None and entry is not None and sl is not None and tp is not None:
                    risk = abs(float(entry) - float(sl))
                    order["rr"] = round(abs(float(tp) - float(entry)) / risk, 4) if risk > 0 else None
            read_meta = {
                "model": read_art.get("model"),
                "prompt_hash": read_art.get("prompt_hash"),
                "visual_hash": read_art.get("visual_hash"),
                "read_version": read_art.get("read_version"),
                "distill_version": read_art.get("distill_version"),
            }
            live = [t for t in read_jsonl(trades_path(sym, cfg)) if t.get("decision_key") == key]
            live.sort(key=lambda t: str(t.get("closed_at") or ""))
            has_order = bool(d.get("chosen"))
            kind = "hold" if not has_order else (str((audit.get("outcome") or {}).get("exit_reason") or "resolved") if audit else "open")
            return {
                "_run_id": key, "_symbol": sym,
                "source": "grid",
                "generated_at": keys.iso_of(ts),
                "ts": ts,
                "decided_at": keys.iso_of(ts + micro_ms),      # 决策 bar 收盘 = 决策时刻
                "reference_price": (d.get("chosen") or {}).get("reference_price"),
                "read": read_art.get("read") or {},
                "read_key": d.get("read_key"),
                "read_meta": read_meta,
                "feature_key": d.get("feature_key"),
                "strategies": d.get("strategies") or {},
                "actions": d.get("actions") or [],
                "chosen": {
                    "strategy_id": (d.get("chosen") or {}).get("strategy_id"),
                    "strategy_version": (d.get("chosen") or {}).get("strategy_version"),
                    "direction": order.get("direction"),
                    "order": order,
                    "result": (audit.get("outcome") or None),
                } if has_order else None,
                "audit_key": akey,
                "audit": audit or None,
                "status": ("hold" if not has_order else ("resolved" if audit else "open")),
                "kind": kind,
                "versions": {
                    "current": cur,
                    "stale": {"strategy": _stale_of_strategies(d.get("strategies") or {}, cur),
                              "read": _stale_of_read(read_meta, cur),
                              "distill": _stale_of_distill(read_meta, cur)},
                },
                "live_trades": live,
            }
    return None


def trades_rows(symbols: Iterable[str], cfg: Optional[dict] = None,
                strategy: Optional[str] = None, source: str = "backtest",
                include_hold: bool = False) -> List[dict]:
    """逐笔交易（有 chosen 的 decision；resolved 带结果，open 无结果）。

    ``include_hold=True`` 时也返回 HOLD 决策（无 order；``tp_sl_result="HOLD"``）——
    供 Decision quality 图表画"全部决策"。
    """
    cfg = cfg or load_system_config()
    out: List[dict] = []
    for raw_sym in symbols:
        sym = _resolve(raw_sym, cfg)
        if source == "live":
            out.extend(live_trade_rows([sym], cfg, strategy))
            continue
        for r in decision_rows(sym, cfg):
            if not r.get("chosen"):
                if not include_hold:
                    continue
                if strategy and (r.get("strategy") or "") != strategy:
                    continue
                out.append({
                    "time": r["observed_at"], "symbol": sym, "strategy_id": None,
                    "key": r.get("key"), "rr": None, "opinion": "NEUTRAL",
                    "confidence": (r.get("read") or {}).get("macro_confidence"),
                    "is_filled": None, "tp_sl_result": "HOLD", "pnl_pct": None,
                    "bars_held": None, "status": "hold", "exit_reason": None,
                    "audit": None, "order": None,
                })
                continue
            if strategy and r.get("strategy") != strategy:
                continue
            res = r.get("result") or {}
            reason = str(res.get("exit_reason") or "").upper()
            if r["status"] == "resolved":
                tp_sl = ("TP_HIT" if reason == "TP" else "SL_HIT" if reason == "SL"
                         else "NO_FILL" if reason == "NO_FILL" else "NEITHER")
                is_filled = bool(res.get("filled"))
            else:
                tp_sl = "OPEN"
                is_filled = None
            out.append({
                "time": r["observed_at"], "symbol": sym,
                "strategy_id": r.get("strategy"), "key": r.get("key"),
                "rr": r.get("rr"),
                "opinion": "BULLISH" if r.get("direction") == "LONG" else "BEARISH",
                "confidence": (r.get("read") or {}).get("macro_confidence"),
                "is_filled": is_filled, "tp_sl_result": tp_sl,
                "pnl_pct": res.get("pnl_r"), "bars_held": res.get("bars_held"),
                "status": r["status"], "exit_reason": res.get("exit_reason"),
                "audit": r.get("audit") or None, "order": (r.get("chosen") or {}).get("order"),
            })
    out.sort(key=lambda x: x["time"])
    return out


def live_trade_rows(symbols: Iterable[str], cfg: Optional[dict] = None,
                    strategy: Optional[str] = None) -> List[dict]:
    """live 真实成交（live/trades.jsonl）。"""
    from src.store.io import read_jsonl

    out: List[dict] = []
    for raw_sym in symbols:
        sym = _resolve(raw_sym, cfg)
        for r in read_jsonl(trades_path(sym, cfg)):
            if strategy and r.get("strategy_id") != strategy:
                continue
            reason = str(r.get("exit_reason") or "").upper()
            tp_sl = "TP_HIT" if reason == "TP" else "SL_HIT" if reason == "SL" else "NO_FILL" if reason == "NO_FILL" else "NEITHER"
            out.append({
                "time": r.get("closed_at"), "symbol": sym,
                "strategy_id": r.get("strategy_id"), "key": r.get("decision_key"),
                "rr": (r.get("order") or {}).get("rr") if isinstance(r.get("order"), dict) else None,
                "opinion": "BULLISH" if r.get("direction") == "LONG" else "BEARISH",
                "confidence": None, "is_filled": True, "tp_sl_result": tp_sl,
                "pnl_pct": r.get("pnl_r"), "bars_held": r.get("bars_held"),
                "status": "resolved", "exit_reason": r.get("exit_reason"),
                "dry_run": bool(r.get("dry_run")),
                "decision_ts": r.get("decision_ts"), "entry": r.get("entry"),
                "sl": r.get("sl"), "tp": r.get("tp"), "qty": r.get("qty"),
                "exit_price": r.get("exit_price"), "closed_at": r.get("closed_at"),
            })
    out.sort(key=lambda x: str(x.get("time") or ""))
    return out


CONF_SCORE = {"high": 1.0, "medium": 0.5, "low": 0.0}


def confidence_stats(symbols: Iterable[str], cfg: Optional[dict] = None) -> dict:
    """按 read.macro_confidence 分桶：decisions / orders / resolved / closed / wins / losses / win_rate / avg_r / total_r。

    HOLD 只计入 decisions；已结算才计入 closed/win_rate/avg_r/total_r（no_fill 计入 resolved 但不计入 closed）。
    """
    cfg = cfg or load_system_config()
    tiers = ("high", "medium", "low", "unknown")
    raw: dict = {}
    for raw_sym in symbols:
        sym = _resolve(raw_sym, cfg)
        for r in decision_rows(sym, cfg):
            conf = str((r.get("read") or {}).get("macro_confidence") or "unknown").lower()
            if conf not in tiers:
                conf = "unknown"
            b = raw.setdefault(conf, {"decisions": 0, "orders": 0, "resolved": 0,
                                      "closed": 0, "wins": 0, "losses": 0, "total_r": 0.0})
            b["decisions"] += 1
            if not r.get("chosen"):
                continue
            b["orders"] += 1
            res = r.get("result") or {}
            if r.get("status") != "resolved":
                continue
            b["resolved"] += 1
            pnl = res.get("pnl_r")
            if pnl is None:
                continue
            b["closed"] += 1
            b["total_r"] += float(pnl)
            reason = str(res.get("exit_reason") or "").upper()
            if reason == "TP":
                b["wins"] += 1
            elif reason == "SL":
                b["losses"] += 1
    out: dict = {}
    for tier in tiers:
        b = raw.get(tier)
        if not b:
            continue
        b["win_rate"] = round(b["wins"] / b["closed"] * 100, 1) if b["closed"] else None
        b["avg_r"] = round(b["total_r"] / b["closed"], 3) if b["closed"] else None
        b["total_r"] = round(b["total_r"], 3)
        out[tier] = b
    return out


def performance_from(trades: List[dict], strategies: List[str], source: str = "backtest") -> dict:
    """KPI / equity（R 计）——与旧 Performance 页面口径一致。"""
    if not trades:
        return {
            "net_pnl_pct": 0.0, "win_rate": 0.0, "max_drawdown_pct": 0.0,
            "calmar_ratio": 0.0, "total_sessions": 0, "total_audited": 0,
            "total_filled": 0, "total_wins": 0, "total_losses": 0,
            "avg_confidence": 0.0, "equity_curve": [], "strategies": strategies,
            "by_strategy": {}, "by_confidence": {},
            "unit": "R", "source": source,
        }
    filled = [t for t in trades if t["is_filled"] and t["pnl_pct"] is not None]
    wins = [t for t in filled if t["tp_sl_result"] == "TP_HIT"]
    losses = [t for t in filled if t["tp_sl_result"] == "SL_HIT"]
    win_rate = (len(wins) / len(filled) * 100) if filled else 0.0
    eq = peak = max_dd = 0.0
    curve = []
    for t in trades:
        if t["is_filled"] and t["pnl_pct"] is not None:
            eq += float(t["pnl_pct"])
        peak = max(peak, eq)
        max_dd = max(max_dd, peak - eq)
        curve.append({"time": t["time"], "cumulative_pnl_pct": round(eq, 3)})
    net = round(eq, 3)
    max_dd = round(max_dd, 3)
    # per-strategy 分解
    by_strategy: dict = {}
    for name in sorted({str(t.get("strategy_id") or "—") for t in trades}):
        rows = [t for t in trades if str(t.get("strategy_id") or "—") == name]
        f = [t for t in rows if t["is_filled"] and t["pnl_pct"] is not None]
        pnls = [float(t["pnl_pct"]) for t in f]
        w = [t for t in f if t["tp_sl_result"] == "TP_HIT"]
        l = [t for t in f if t["tp_sl_result"] == "SL_HIT"]
        by_strategy[name] = {
            "orders": len(rows), "fills": len(f), "wins": len(w), "losses": len(l),
            "win_rate": round(len(w) / len(f) * 100, 1) if f else 0.0,
            "avg_r": round(sum(pnls) / len(pnls), 3) if pnls else None,
            "total_r": round(sum(pnls), 3) if pnls else 0.0,
        }
    # 平均信心：high=1.0 / medium=0.5 / low=0.0（0–1；无 confidence 的 trade 不计）
    cscores = [CONF_SCORE[str(t.get("confidence") or "").lower()] for t in trades
               if str(t.get("confidence") or "").lower() in CONF_SCORE]
    avg_conf = round(sum(cscores) / len(cscores), 3) if cscores else 0.0
    return {
        "net_pnl_pct": net,
        "win_rate": round(win_rate, 1),
        "max_drawdown_pct": max_dd,
        "calmar_ratio": round(net / max_dd, 2) if max_dd > 0 else 0.0,
        "total_sessions": len(trades),
        "total_audited": len(trades),
        "total_filled": len(filled),
        "total_wins": len(wins),
        "total_losses": len(losses),
        "avg_confidence": avg_conf,
        "equity_curve": curve,
        "strategies": strategies,
        "by_strategy": by_strategy,
        "by_confidence": {},
        "unit": "R",
        "source": source,
    }


def audit_pending(symbol: str, cfg: Optional[dict] = None) -> int:
    """有多少"有 order 且结果已定（resolved）但还没写 audit"的最新 decision。"""
    from src.stages.audit import audit_decision, latest_decisions

    cfg = cfg or load_system_config()
    sym = _resolve(symbol, cfg)
    ep_hash = keys.exit_policy_hash(sym)
    n = 0
    for d in latest_decisions(artifacts.list_artifacts("decision", sym, cfg)):
        if not d.get("chosen"):
            continue
        akey = keys.audit_key(d.get("key") or "", ep_hash, keys.AUDIT_VERSION, symbol=sym)
        if artifacts.has_artifact("audit", sym, int(d["ts"]), akey, cfg):
            continue
        # 不落盘、不 fetch：只看本地已有 forward 是否能定结果
        try:
            res = audit_decision(sym, d, cfg, client=None, ensure=False, log=False)
            if res.get("status") == "resolved" and not artifacts.has_artifact("audit", sym, int(d["ts"]), akey, cfg):
                n += 1
        except Exception:  # noqa: BLE001
            continue
    return n


def live_state(symbol: str, cfg: Optional[dict] = None) -> dict:
    """live 运行态（live/loop_state.json）。"""
    from src.store.io import read_json
    from src.store.paths import loop_state_path

    cfg = cfg or load_system_config()
    return read_json(loop_state_path(_resolve(symbol, cfg), cfg), default={}) or {}
