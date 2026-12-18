"""进化（Evolution）辅助：参数域 schema 校验、证据包、LLM 提议 prompt / 调用 / 解析校验。

设计（v1，见 docs/evolution-design.md）：
- LLM 只出**假设**：``diagnosis`` + 参数网格 ``grid``/``exit_grid``（+ 可选具体 ``candidates``）；
- 本地确定性评估器（``src/stages/patch.py`` 的 patch_selection）用同一份 cached read 核对，
  train 选优 → test 验收 → accepted；LLM 不参与判定、不直接写 config；
- 证据只含 **train** 区间（test 结果不提供给 LLM，防 holdout 泄漏）；
- 白名单/域/规模校验是安全边界：未知 key、域外值、超规模都会被拒绝。
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import yaml

from src.utils.path_utils import resolve_project_root

PROMPT_PATH = "config/prompts/evolution_advice.md"
EXIT_SCHEMA_PATH = "config/exit_policy_schema.yaml"
MAX_GRID_DIMS = 5            # 策略网格最多几个参数维度
MAX_EXIT_DIMS = 3            # exit 网格最多几个维度
MAX_DIM_VALUES = 6           # 每个维度最多几个取值
MAX_GRID_CANDIDATES = 60     # 网格组合数上限（策略 × exit）
MAX_PROPOSAL_CANDIDATES = 5  # LLM 可直接给的具体候选数上限
MAX_ORDER_ROWS = 120         # 证据：train 逐笔订单表上限
MAX_HOLD_ROWS = 80           # 证据：train HOLD 决策表上限
HISTORY_LIMIT = 4            # 证据：最近几次 patch 摘要
ADVICE_TEMPERATURE = 0.2


# ── 基础工具 ──────────────────────────────────────────────────────────

def _repo_path(rel: str) -> Path:
    return Path(resolve_project_root()) / rel


def _read_text(rel: str) -> str:
    p = _repo_path(rel)
    return p.read_text(encoding="utf-8") if p.exists() else ""


def _load_yaml(rel: str) -> dict:
    p = _repo_path(rel)
    if not p.exists():
        return {}
    return yaml.safe_load(p.read_text(encoding="utf-8")) or {}


def ts_label(ts: int) -> str:
    return datetime.fromtimestamp(int(ts) / 1000, tz=timezone.utc).strftime("%m-%d %H:%M")


def _pct(win_rate) -> str:
    return "-" if win_rate is None else f"{round(float(win_rate) * 100)}%"


def _num(v, digits: int = 2) -> str:
    if v is None:
        return "-"
    if isinstance(v, bool):
        return "1" if v else "0"
    if isinstance(v, (int, float)):
        return f"{round(float(v), digits)}"
    return str(v)


# ── schema / 校验 ─────────────────────────────────────────────────────

def load_param_schema(strategy_name: str) -> Dict[str, dict]:
    """策略可调参数白名单（config/strategies/<name>/schema.yaml → params）。"""
    raw = _load_yaml(f"config/strategies/{strategy_name}/schema.yaml")
    return dict(raw.get("params") or {})


def load_exit_schema() -> Dict[str, dict]:
    """exit policy 可调参数白名单（config/exit_policy_schema.yaml → params）。"""
    raw = _load_yaml(EXIT_SCHEMA_PATH)
    return dict(raw.get("params") or {})


def _coerce_value(value: Any, spec: dict) -> Tuple[bool, Any, str]:
    """按 schema 校验/转换单个取值 → (ok, coerced, error)。"""
    t = spec.get("type")
    if t == "bool":
        if isinstance(value, bool):
            return True, value, ""
        return False, None, "需要 true/false"
    if t in ("float", "int"):
        raw = value
        if isinstance(value, str):
            raw = value.strip()
        if isinstance(raw, bool):
            return False, None, "需要数字"
        try:
            f = float(raw)
        except (TypeError, ValueError):
            return False, None, "需要数字"
        if t == "int":
            if isinstance(raw, str) and not re.fullmatch(r"[+-]?\d+", raw):
                return False, None, "需要整数"
            if isinstance(raw, float) and not float(raw).is_integer():
                return False, None, "需要整数"
            f = int(f)
        lo, hi = spec.get("min"), spec.get("max")
        if lo is not None and f < float(lo):
            return False, None, f"低于下限 {lo}"
        if hi is not None and f > float(hi):
            return False, None, f"高于上限 {hi}"
        return True, f, ""
    if t == "enum":
        allowed = [str(x) for x in (spec.get("values") or [])]
        if isinstance(value, str) and value.strip() in allowed:
            return True, value.strip(), ""
        return False, None, f"需要 {'/'.join(allowed)} 之一"
    return False, None, f"未知 schema 类型 {t}"


def clean_grid(raw: Any, schema: Dict[str, dict], *, kind: str = "策略",
               max_dims: int = MAX_GRID_DIMS) -> dict:
    """清洗一个网格 {参数: [取值...]}。

    返回 ``{"grid": clean, "errors": [...], "candidates": int, "ok": bool}``。
    - 未知 key / 域外值 / 非列表 → 记 error（``ok=False``；调用方决定整体拒绝还是保留）；
    - 去重保序；维数/每维取值数上限检查。
    """
    errors: List[str] = []
    clean: Dict[str, list] = {}
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        return {"grid": {}, "errors": [f"{kind}网格必须是 {{参数: [取值...]}} 对象"], "candidates": 0, "ok": False}
    for key, values in raw.items():
        if key not in schema:
            errors.append(f"未知{kind}参数 {key}（可调：{', '.join(schema)}）")
            continue
        if values is None:
            continue
        if not isinstance(values, list):
            errors.append(f"{kind}参数 {key} 的取值必须是列表")
            continue
        vals: List[Any] = []
        for v in values:
            ok, cv, err = _coerce_value(v, schema[key])
            if not ok:
                errors.append(f"{kind}参数 {key} 取值 {v!r} 无效：{err}")
                continue
            if cv not in vals:
                vals.append(cv)
        if not vals:
            errors.append(f"{kind}参数 {key} 没有有效取值")
            continue
        if len(vals) > MAX_DIM_VALUES:
            errors.append(f"{kind}参数 {key} 取值 {len(vals)} 个 > 上限 {MAX_DIM_VALUES}")
            continue
        clean[key] = vals
    if len(clean) > max_dims:
        errors.append(f"{kind}网格维数 {len(clean)} > 上限 {max_dims}")
    prod = 1
    for vals in clean.values():
        prod *= len(vals)
    return {"grid": clean, "errors": errors, "candidates": prod if clean else 1, "ok": not errors}


def clean_overrides(raw: Any, schema: Dict[str, dict], *, kind: str = "策略") -> Tuple[dict, List[str]]:
    """清洗单个候选的 delta 覆盖 {参数: 值} → (clean, errors)。"""
    errors: List[str] = []
    clean: Dict[str, Any] = {}
    if raw is None:
        return {}, []
    if not isinstance(raw, dict):
        return {}, [f"{kind}覆盖必须是对象"]
    for key, value in raw.items():
        if key not in schema:
            errors.append(f"未知{kind}参数 {key}")
            continue
        ok, cv, err = _coerce_value(value, schema[key])
        if not ok:
            errors.append(f"{kind}参数 {key}={value!r} 无效：{err}")
            continue
        clean[key] = cv
    return clean, errors


def validate_manual_grid(strategy_name: str, grid: Any, exit_grid: Any) -> dict:
    """手填网格校验（网格模式 / LLM 模式对照网格）。

    返回 ``{"grid","exit_grid","candidates","errors","ok"}``；调用方 ``ok=False`` 时报错退出。
    """
    s_schema = load_param_schema(strategy_name)
    e_schema = load_exit_schema()
    if not grid and not exit_grid:
        return {"grid": {}, "exit_grid": {}, "candidates": 0, "ok": False,
                "errors": ["网格为空：至少填一个策略参数或 exit 参数（不再有默认网格）"]}
    sg = clean_grid(grid, s_schema, kind="策略", max_dims=MAX_GRID_DIMS)
    eg = clean_grid(exit_grid, e_schema, kind="exit", max_dims=MAX_EXIT_DIMS)
    errors = list(sg["errors"]) + list(eg["errors"])
    total = sg["candidates"] * eg["candidates"]
    if not errors and total > MAX_GRID_CANDIDATES:
        errors.append(f"候选数 {total} > 上限 {MAX_GRID_CANDIDATES}（策略网格 × exit 网格）")
    return {"grid": sg["grid"] if not sg["errors"] else {},
            "exit_grid": eg["grid"] if not eg["errors"] else {},
            "candidates": total if not errors else 0,
            "errors": errors, "ok": not errors}


def validate_proposal(parsed: Any, strategy_name: str) -> dict:
    """校验/清洗 LLM 输出 → 可评估的提议。

    返回 ``{"diagnosis","grid","exit_grid","grid_notes","candidates","rejected","errors","ok"}``。
    - 网格有任一 error / 超候选数上限 → 整组网格被拒（记 rejected），不评估；``candidates`` 仍可用；
    - 具体候选逐个校验：非法 / 空 / 重复 → 丢弃并记 rejected；
    - 两类都为空 → ``ok=False``（"无有效候选/不建议调参"）。
    """
    out: Dict[str, Any] = {"diagnosis": "", "grid": {}, "exit_grid": {}, "grid_notes": "",
                           "candidates": [], "rejected": [], "errors": [], "ok": False}
    if not isinstance(parsed, dict):
        out["errors"].append("LLM 输出不是 JSON 对象")
        return out
    out["diagnosis"] = str(parsed.get("diagnosis") or "").strip()[:2000]
    out["grid_notes"] = str(parsed.get("grid_notes") or "").strip()[:600]
    s_schema = load_param_schema(strategy_name)
    e_schema = load_exit_schema()
    sg = clean_grid(parsed.get("grid"), s_schema, kind="策略", max_dims=MAX_GRID_DIMS)
    eg = clean_grid(parsed.get("exit_grid"), e_schema, kind="exit", max_dims=MAX_EXIT_DIMS)
    grid_errs = list(sg["errors"]) + list(eg["errors"])
    total = sg["candidates"] * eg["candidates"]
    if not grid_errs and total > MAX_GRID_CANDIDATES:
        grid_errs.append(f"候选数 {total} > 上限 {MAX_GRID_CANDIDATES}（整组网格被拒）")
    if grid_errs:
        for err in grid_errs:
            out["rejected"].append({"kind": "grid", "detail": err})
    else:
        out["grid"], out["exit_grid"] = sg["grid"], eg["grid"]

    raw_cands = parsed.get("candidates")
    if raw_cands is None:
        raw_cands = []
    if not isinstance(raw_cands, list):
        out["rejected"].append({"kind": "candidate", "detail": "candidates 必须是数组"})
        raw_cands = []
    if len(raw_cands) > MAX_PROPOSAL_CANDIDATES:
        out["rejected"].append({"kind": "candidate",
                                "detail": f"具体候选 {len(raw_cands)} 个 > 上限 {MAX_PROPOSAL_CANDIDATES}，只取前 {MAX_PROPOSAL_CANDIDATES} 个"})
        raw_cands = raw_cands[:MAX_PROPOSAL_CANDIDATES]
    seen: set = set()
    for i, rc in enumerate(raw_cands):
        if not isinstance(rc, dict):
            out["rejected"].append({"kind": "candidate", "detail": f"候选 #{i + 1} 不是对象"})
            continue
        so, so_errs = clean_overrides(rc.get("strategy"), s_schema, kind="策略")
        eo, eo_errs = clean_overrides(rc.get("exit"), e_schema, kind="exit")
        errs = so_errs + eo_errs
        if errs:
            out["rejected"].append({"kind": "candidate", "detail": f"候选 #{i + 1} 被拒：{'；'.join(errs)}"})
            continue
        if not so and not eo:
            out["rejected"].append({"kind": "candidate", "detail": f"候选 #{i + 1} 为空（无参数改动）"})
            continue
        key = (json.dumps(so, sort_keys=True, ensure_ascii=False), json.dumps(eo, sort_keys=True, ensure_ascii=False))
        if key in seen:
            out["rejected"].append({"kind": "candidate", "detail": f"候选 #{i + 1} 与前面重复"})
            continue
        seen.add(key)
        out["candidates"].append({"strategy": so, "exit": eo,
                                  "rationale": str(rc.get("rationale") or "").strip()[:300]})
    out["ok"] = bool(out["grid"] or out["exit_grid"] or out["candidates"])
    return out


# ── 证据包 ────────────────────────────────────────────────────────────

def _sample_rows(rows: List[dict], cap: int) -> List[dict]:
    """多则均匀采样（保首尾），返回确定性样本。"""
    if len(rows) <= cap:
        return rows
    n = len(rows)
    idx = sorted({round(i * (n - 1) / (cap - 1)) for i in range(cap)})
    return [rows[i] for i in idx]


def _summary_of(rows: List[dict]) -> dict:
    orders = [r for r in rows if r.get("order") is not None]
    fills = [r for r in orders if r.get("filled")]
    closed = [r for r in orders if r.get("pnl_r") is not None]
    pnls = [r["pnl_r"] for r in closed]
    wins = [p for p in pnls if p > 0]
    return {
        "holds": len(rows) - len(orders),
        "decisions": len(rows),
        "orders": len(orders), "fills": len(fills), "closed": len(closed),
        "open": len(fills) - len(closed), "wins": len(wins),
        "win_rate": round(len(wins) / len(closed), 3) if closed else None,
        "avg_r": round(sum(pnls) / len(pnls), 4) if pnls else None,
        "total_r": round(sum(pnls), 4) if pnls else None,
    }


def _agg(rows: List[dict], key: str) -> Dict[str, dict]:
    groups: Dict[str, List[dict]] = {}
    for r in rows:
        groups.setdefault(str(r.get(key) or "-"), []).append(r)
    return {k: _summary_of(v) for k, v in sorted(groups.items())}


def _read_view(read: Any) -> dict:
    """MarketRead 对象或 dict → {macro, micro, conf}。"""
    if isinstance(read, dict):
        return {"macro": read.get("macro"), "micro": read.get("micro"),
                "conf": read.get("micro_confidence") or read.get("macro_confidence") or read.get("confidence")}
    raw = getattr(read, "raw", None) or {}
    return {"macro": getattr(read, "macro", None), "micro": getattr(read, "micro", None),
            "conf": raw.get("micro_confidence") or getattr(read, "macro_confidence", None)}


def _row_of(decision: dict, order: Optional[dict], result: Optional[dict], read: Any, pack: Any) -> dict:
    """把一条 train decision（baseline）压成证据行。"""
    chosen = decision.get("chosen") or {}
    o = order or {}
    res = result or {}
    rv = _read_view(read)
    micro = getattr(pack, "micro", None) or {}
    macro = getattr(pack, "macro", None) or {}
    atr_m = float(((micro.get("indicators") or {}).get("atr")) or 0.0)
    atr_M = float(((macro.get("indicators") or {}).get("atr")) or 0.0)
    ref = chosen.get("reference_price")
    entry = o.get("entry")
    d_micro = round((float(entry) - float(ref)) / atr_m, 2) if (entry is not None and ref is not None and atr_m > 0) else None
    d_macro = round((float(entry) - float(ref)) / atr_M, 2) if (entry is not None and ref is not None and atr_M > 0) else None
    rr = None
    if entry is not None and o.get("sl") is not None and o.get("tp") is not None:
        risk = abs(float(entry) - float(o["sl"]))
        rr = round(abs(float(o["tp"]) - float(entry)) / risk, 2) if risk > 0 else None
    filled = bool(res.get("filled"))
    pnl = res.get("pnl_r")
    if not o:
        exit_reason = None
    elif not filled:
        exit_reason = "no_fill"
    elif pnl is None:
        exit_reason = res.get("exit_reason") or "open"
    else:
        exit_reason = res.get("exit_reason") or "closed"
    return {
        "ts": int(decision.get("ts") or 0),
        "ts_label": ts_label(int(decision.get("ts") or 0)),
        "strategy": chosen.get("strategy_id") or "-",
        "direction": chosen.get("direction") or o.get("direction") or "-",
        "kind": o.get("kind") or "-",
        "entry": entry, "tp": o.get("tp"), "sl": o.get("sl"), "rr": rr,
        "exit": exit_reason, "filled": filled,
        "pnl_r": pnl, "mae_r": res.get("mae_r"), "mfe_r": res.get("mfe_r"),
        "bars_to_fill": res.get("bars_to_fill"), "bars_held": res.get("bars_held"),
        "macro": rv["macro"], "micro": rv["micro"], "conf": rv["conf"],
        "d_micro": d_micro, "d_macro": d_macro, "order": bool(o),
    }


def _hold_row(decision: dict, read: Any) -> dict:
    reasons = []
    for a in decision.get("actions") or []:
        r = (a.get("reason") or "").strip()
        if r:
            reasons.append(f"{a.get('strategy_id')}: {r}")
    rv = _read_view(read)
    return {
        "ts": int(decision.get("ts") or 0),
        "ts_label": ts_label(int(decision.get("ts") or 0)),
        "macro": rv["macro"], "micro": rv["micro"], "conf": rv["conf"],
        "reasons": "; ".join(reasons)[:160],
    }


def build_evidence(symbol: str, strategy_name: str, *, ts_from: Optional[int], ts_to: Optional[int],
                   counts: dict, thresholds: dict, base_train: dict, base_rows: List[dict],
                   history: List[dict], exit_info: dict) -> dict:
    """拼“给 LLM 的证据包”（**只含 train**；test 只有计数、无结果）。"""
    rows = [_row_of(b["decision"], b.get("order"), b.get("result"), b.get("read") or {},
                    b.get("pack")) for b in base_rows if b.get("order") is not None]
    holds = [_hold_row(b["decision"], b.get("read") or {}) for b in base_rows if b.get("order") is None]
    rows = _sample_rows(rows, MAX_ORDER_ROWS)
    holds = _sample_rows(holds, MAX_HOLD_ROWS)
    order_rows = [r for r in rows if r.get("order")]
    nofill = [r for r in order_rows if r.get("exit") == "no_fill"]
    filled = [r for r in order_rows if r.get("filled")]

    def _avg(xs):
        xs = [x for x in xs if x is not None]
        return round(sum(xs) / len(xs), 2) if xs else None

    decisions_all = rows + holds
    hold_reasons: Dict[str, int] = {}
    for h in holds:
        for part in (h.get("reasons") or "").split("; "):
            part = part.strip()
            if part:
                hold_reasons[part] = hold_reasons.get(part, 0) + 1
    top_reasons = dict(sorted(hold_reasons.items(), key=lambda kv: (-kv[1], kv[0]))[:8])
    exit_counts: Dict[str, int] = {}
    for r in order_rows:
        exit_counts[str(r.get("exit") or "-")] = exit_counts.get(str(r.get("exit") or "-"), 0) + 1

    aggregates = {
        "by_direction": _agg(order_rows, "direction"),
        "by_strategy": _agg(order_rows, "strategy"),
        "by_macro": _agg(order_rows, "macro"),
        "by_confidence": _agg(order_rows, "conf"),
        "decisions_by_macro": _agg(decisions_all, "macro"),
        "decisions_by_confidence": _agg(decisions_all, "conf"),
        "by_exit": exit_counts,
        "hold_reasons": top_reasons,
        "no_fill": {
            "count": len(nofill),
            "total_orders": len(order_rows),
            "avg_d_micro_atr": _avg([r.get("d_micro") for r in nofill]),
            "avg_d_macro_atr": _avg([r.get("d_macro") for r in nofill]),
            "filled_avg_d_micro_atr": _avg([r.get("d_micro") for r in filled if r.get("exit") != "no_fill"]),
            "filled_avg_d_macro_atr": _avg([r.get("d_macro") for r in filled if r.get("exit") != "no_fill"]),
        },
    }
    return {
        "symbol": symbol, "strategy": strategy_name,
        "range": {"from": ts_from, "to": ts_to,
                  "all": ts_from is None and ts_to is None},
        "counts": counts, "thresholds": thresholds,
        "baseline_train": base_train, "rows": rows, "holds": holds,
        "aggregates": aggregates, "history": history, "exit_info": exit_info,
        "truncated": {"orders": len([b for b in base_rows if b.get("order") is not None]) > MAX_ORDER_ROWS,
                      "holds": len([b for b in base_rows if b.get("order") is None]) > MAX_HOLD_ROWS},
    }


def format_history(reports: List[dict], limit: int = HISTORY_LIMIT) -> List[dict]:
    """最近几次 patch 报告 → 紧凑摘要（给 LLM 的上下文；**只含 train 表现**）。

    注意：**不得**包含 test 结果 / accepted / applied —— 否则下一轮 LLM 能从历史里
    读到 holdout 表现（多轮即泄漏）。只给：网格/诊断/被拒 + train 的 baseline/chosen 表现。
    """
    out: List[dict] = []
    for rep in list(reports)[:limit]:
        chosen = rep.get("chosen") or {}
        csrc = rep.get("chosen_source") or "grid"
        base_train = (rep.get("baseline") or {}).get("train") or {}
        cands = rep.get("candidates") or []
        chosen_train: dict = {}
        for c in cands:
            if c.get("strategy") == chosen.get("strategy") and c.get("exit") == chosen.get("exit"):
                chosen_train = c.get("train") or {}
                break
        if not chosen_train and cands:
            chosen_train = cands[0].get("train") or {}
        props = rep.get("proposal") or {}
        entry = {
            "run_id": rep.get("run_id"),
            "created_at": rep.get("created_at"),
            "mode": rep.get("mode") or "grid",
            "strategy": rep.get("strategy"),
            "chosen_source": csrc,
            "chosen_strategy": chosen.get("strategy") or {},
            "chosen_exit": chosen.get("exit") or {},
            "candidates": len(cands),
            "baseline_train_total_r": base_train.get("total_r"),
            "baseline_train_fills": base_train.get("fills"),
            "chosen_train_total_r": chosen_train.get("total_r"),
            "chosen_train_fills": chosen_train.get("fills"),
            "chosen_train_orders": chosen_train.get("orders"),
            "grid": rep.get("grid") or {},
            "exit_grid": rep.get("exit_grid") or {},
            "diagnosis": (props.get("diagnosis") or "")[:160],
        }
        out.append(entry)
    return out


def _fmt_agg_table(title: str, agg: Dict[str, dict], *, with_holds: bool = False) -> List[str]:
    if not agg:
        return [f"### {title}", "（无）"]
    if with_holds:
        head = "| 分组 | decisions | orders | fills | closed | wins | win_rate | avg_r | total_r |"
        lines = [f"### {title}", head, "|" + "---|" * 8]
        for k, s in agg.items():
            lines.append(f"| {k} | {s.get('decisions', 0)} | {s.get('orders', 0)} | {s.get('fills', 0)} | "
                         f"{s.get('closed', 0)} | {s.get('wins', 0)} | {_pct(s.get('win_rate'))} | "
                         f"{_num(s.get('avg_r'))} | {_num(s.get('total_r'))} |")
        return lines
    head = "| 分组 | orders | fills | closed | wins | win_rate | avg_r | total_r |"
    lines = [f"### {title}", head, "|" + "---|" * 7]
    for k, s in agg.items():
        lines.append(f"| {k} | {s.get('orders', 0)} | {s.get('fills', 0)} | {s.get('closed', 0)} | "
                     f"{s.get('wins', 0)} | {_pct(s.get('win_rate'))} | {_num(s.get('avg_r'))} | {_num(s.get('total_r'))} |")
    return lines


def format_evidence(ev: dict) -> str:
    """证据包 → prompt 文本（给 LLM 的 train 证据）。"""
    c = ev.get("counts") or {}
    th = ev.get("thresholds") or {}
    rng = ev.get("range") or {}
    if rng.get("all"):
        rng_txt = "全部（到最新）"
    else:
        rng_txt = f"{ts_label(rng['from']) if rng.get('from') else '最早'} → {ts_label(rng['to']) if rng.get('to') else '最新'}"
    ei = ev.get("exit_info") or {}
    lines: List[str] = []
    lines += ["## 样本与范围（你只能看到 train 证据）",
              f"- symbol: {ev.get('symbol')} · 目标策略: {ev.get('strategy')}（策略参数为本 symbol 生效值 = global 默认 ⊕ 该 symbol 覆盖；exit 为该 symbol 的合并值）",
              f"- 范围: {rng_txt} · 切分: 时间序 train 70% / test 30%",
              f"- 该根已有 {c.get('total_latest', 0)} decisions；范围内 {c.get('range_decisions', 0)}；可用 {c.get('usable', 0)}"
              f"（旧版本跳过 {c.get('skipped_stale', 0)}；窗口/产物不足跳过 {c.get('skipped_window', 0)}）",
              f"- **train**: {c.get('train', 0)} decisions（orders {c.get('train_orders', 0)} / HOLD {c.get('train_holds', 0)} / 已结算 {c.get('train_closed', 0)}）",
              f"- test（仅计数，**结果不提供**）: {c.get('test', 0)} decisions（orders {c.get('test_orders', 0)} / 已结算 {c.get('test_closed', 0)}）",
              f"- 门槛（v2）: train accepted 成交 ≥ {th.get('min_fills', 15)}、test accepted 成交 ≥ {th.get('min_fills_test', 5)}；验收还须满足 eval_v2 全部门禁（成本后 net>0、≥2/3 折正、breakeven fee≥0.0008/边、test > 基线+{th.get('margin', 1.0)} 等）；"
              f"train 指标不足门槛的候选不可选；最终候选在 test 验收",
              f"- 基线 exit policy（本 symbol 生效值）: breakeven_r={ei.get('effective', {}).get('breakeven_r')}、"
              f"trail_start_r={ei.get('effective', {}).get('trail_start_r')}、trail_distance_r={ei.get('effective', {}).get('trail_distance_r')}、"
              f"partial_tp={ei.get('effective', {}).get('partial_tp')}；hash={str(ei.get('hash') or '')[:12]}",
              "- exit 来源：" + "；".join(f"{k} ← {v}" for k, v in (ei.get("sources") or {}).items()),
              ""]
    bt = ev.get("baseline_train") or {}
    lines += ["## 基线（当前配置，train）",
              f"- orders {bt.get('orders', 0)} · fills {bt.get('fills', 0)} · closed {bt.get('closed', 0)} · open {bt.get('open', 0)} · "
              f"wins {bt.get('wins', 0)} · win_rate {_pct(bt.get('win_rate'))} · avg_r {_num(bt.get('avg_r'))} · total_r {_num(bt.get('total_r'))}",
              ""]
    ag = ev.get("aggregates") or {}
    lines += ["## 聚合（train，基线口径）"]
    lines += _fmt_agg_table("按方向", ag.get("by_direction") or {})
    lines += _fmt_agg_table("按实际成交策略", ag.get("by_strategy") or {})
    lines += _fmt_agg_table("按 read.macro（仅下单）", ag.get("by_macro") or {})
    lines += _fmt_agg_table("按 read.confidence（仅下单）", ag.get("by_confidence") or {})
    lines += _fmt_agg_table("全部决策按 read.macro（含 HOLD）", ag.get("decisions_by_macro") or {}, with_holds=True)
    lines += _fmt_agg_table("全部决策按 read.confidence（含 HOLD）", ag.get("decisions_by_confidence") or {}, with_holds=True)
    nf = ag.get("no_fill") or {}
    lines += ["### 出场 / no_fill",
              "- 出场分布: " + "、".join(f"{k}={v}" for k, v in (ag.get("by_exit") or {}).items()),
              f"- no_fill {nf.get('count', 0)}/{nf.get('total_orders', 0)} 单；no_fill 单 entry 距决策时价（ATR，正=挂在现价上方）："
              f"micro {_num(nf.get('avg_d_micro_atr'))} / macro {_num(nf.get('avg_d_macro_atr'))}；"
              f"已成交单：micro {_num(nf.get('filled_avg_d_micro_atr'))} / macro {_num(nf.get('filled_avg_d_macro_atr'))}",
              "- HOLD 原因 Top: " + ("、".join(f"{k}×{v}" for k, v in (ag.get("hold_reasons") or {}).items()) or "（无）"),
              ""]
    rows = ev.get("rows") or []
    tr = ev.get("truncated") or {}
    lines += ["## 逐笔订单（train，基线；按时间升序）",
              "列：ts | 策略 | 方向 | kind | entry | tp | sl | rr | exit | pnl_r | mae_r | mfe_r | bars_to_fill | bars_held | macro | micro | conf | d_micro | d_macro",
              "（d_micro/d_macro = (entry − 决策时价)/ATR；no_fill 表示挂单窗口内未成交；mae/mfe 单位 R）"]
    if not rows:
        lines.append("（无订单）")
    else:
        for r in rows:
            lines.append(" | ".join(str(x) for x in [
                r["ts_label"], r["strategy"], r["direction"], r["kind"], _num(r["entry"]), _num(r["tp"]), _num(r["sl"]),
                _num(r["rr"]), r["exit"], _num(r["pnl_r"]), _num(r["mae_r"]), _num(r["mfe_r"]),
                r["bars_to_fill"] if r["bars_to_fill"] is not None else "-",
                r["bars_held"] if r["bars_held"] is not None else "-",
                r["macro"], r["micro"], r["conf"], _num(r["d_micro"]), _num(r["d_macro"]),
            ]))
        if tr.get("orders"):
            lines.append(f"（共 {c.get('train_orders', 0)} 单，均匀采样显示 {len(rows)} 行）")
    lines += ["", "## HOLD 决策（train；用于解释为什么没下单）",
              "列：ts | macro | micro | conf | 原因（各策略）"]
    holds = ev.get("holds") or []
    if not holds:
        lines.append("（无 HOLD）")
    else:
        for h in holds:
            lines.append(" | ".join(str(x) for x in [h["ts_label"], h["macro"], h["micro"], h["conf"], h["reasons"]]))
        if tr.get("holds"):
            lines.append(f"（共 {c.get('train_holds', 0)} 条 HOLD，均匀采样显示 {len(holds)} 行）")
    lines.append("")
    hist = ev.get("history") or []
    lines += ["## 已尝试过的历史（最近几次 patch，含上一次 LLM 提议；参考以免重复）",
              "（历史只给 **train** 表现：baseline/chosen 的 train total_r/fills + 网格 + 诊断；**test 结果与是否采纳不提供**）"]
    if not hist:
        lines.append("（无历史）")
    else:
        for h in hist:
            lines.append(
                f"- {h.get('run_id')} · 模式 {h.get('mode')} · chosen({h.get('chosen_source')}) "
                f"strategy={json.dumps(h.get('chosen_strategy') or {}, ensure_ascii=False)} "
                f"exit={json.dumps(h.get('chosen_exit') or {}, ensure_ascii=False)} · "
                f"candidates={h.get('candidates')} · 基线 train total_r={_num(h.get('baseline_train_total_r'))}"
                f"（fills {h.get('baseline_train_fills')}）→ chosen train total_r={_num(h.get('chosen_train_total_r'))}"
                f"（fills {h.get('chosen_train_fills')}）"
                + (f" · grid={json.dumps(h.get('grid') or {}, ensure_ascii=False)}" if h.get("grid") else "")
                + (f" · 诊断: {h.get('diagnosis')}" if h.get("diagnosis") else ""))
    lines.append("")
    return "\n".join(lines)


# ── prompt 拼装 ────────────────────────────────────────────────────────

def _param_schema_text(schema: Dict[str, dict], current: Dict[str, Any], *, title: str) -> List[str]:
    lines = [f"### {title}"]
    for key, spec in schema.items():
        t = spec.get("type")
        if t == "enum":
            dom = "枚举 " + "/".join(str(x) for x in spec.get("values") or [])
        elif t == "bool":
            dom = "true/false"
        else:
            dom = f"{t} [{spec.get('min')}, {spec.get('max')}]"
        cur = current.get(key, "（当前配置未设置）")
        lines.append(f"- `{key}`（{dom}，当前={cur}）：{spec.get('doc', '')}")
    return lines


def build_prompt(ev: dict, *, strategy_name: str, exit_info: dict,
                 symbol: Optional[str] = None,
                 manual_grid: Optional[dict] = None, manual_exit_grid: Optional[dict] = None,
                 include_grid: bool = False, other_versions: Optional[dict] = None) -> Tuple[str, dict]:
    """拼最终 prompt（模板 + 评估协议 + 源码/配置/参数域 + 证据 + 输出提醒）。

    ``symbol`` 给出时：策略配置展示/对比的是**该 symbol 的生效值**（global 默认 ⊕ profile defaults ⊕ legacy symbols ⊕ strategy override）。
    返回 ``(prompt, meta)``；``meta = {prompt_hash, evidence_hash, prompt_chars}``。
    """
    from src.strategies.base import load_strategy_config

    template = _read_text(PROMPT_PATH)
    s_schema = load_param_schema(strategy_name)
    e_schema = load_exit_schema()
    cur_strategy = load_strategy_config(strategy_name, symbol)
    cfg_raw = yaml.safe_dump(cur_strategy, sort_keys=False, allow_unicode=True, default_flow_style=False).strip()
    th = ev.get("thresholds") or {}
    c = ev.get("counts") or {}
    eff = exit_info.get("effective") or {}
    parts: List[str] = [template.strip(), ""]

    parts += ["# 本次评估协议（程序生成，以此为准）",
              f"- symbol={ev.get('symbol')} · 目标策略={strategy_name}（只调这个策略的参数 + 该 symbol 的 exit 覆盖）",
              f"- 选样: 每 ts 最新且当前版本的 decision；时间序 train 70% / test 30%；本次 train={c.get('train', 0)}、test={c.get('test', 0)}",
              "- 候选评估（单策略）: 复用同一份 cached read+feature 重算目标策略 action → 直接按 exit policy 在 forward 行情模拟（不做跨策略仲裁；旧多策略 artifacts 只读兼容才走 legacy 仲裁）"
              "（手续费 0.001/边、往返 0.002；限价单等成交窗口 2h=8 根 15m）",
              f"- 选优: train accepted（单仓位）上 `fitness = total_r`（成本后已平仓 R 合计）；accepted fills < {th.get('min_fills', 15)} 的候选不可选",
              f"- 验收: 按 eval_v2 门禁（accepted 总 net>0、train net>0、test net > 基线+{th.get('margin', 1.0)} 且 >0、≥2/3 折正、accepted fills 总≥{th.get('min_fills', 15)}/test≥{th.get('min_fills_test', 5)}、breakeven fee≥0.0008/边）全部满足才 ACCEPTED；否则 REJECTED",
              "- 基线 = 当前配置（同一 selection 的已存 chosen order + 当前 exit policy 的 audit 或重算）",
              ""]

    parts += ["# 可调参数白名单 / 域（超出或未知会被拒绝）",
              f"策略参数（本 symbol 生效值 = 全局默认 ⊕ profile defaults ⊕ config/strategies/{strategy_name}/overrides/{ev.get('symbol')}.yaml 覆盖；"
              "采纳只写该 symbol 覆盖、不改 global 默认；`enabled` / `allowed_macro` 不在白名单）："]
    parts += _param_schema_text(s_schema, cur_strategy, title=f"config/strategies/{strategy_name}/schema.yaml")
    parts += ["exit 参数（只影响当前 symbol 的 per-symbol 合并值；`partial_tp` 不在白名单）："]
    parts += _param_schema_text(e_schema, eff, title="config/exit_policy_schema.yaml")
    parts += ["当前生效 exit 值与来源：",
              f"- breakeven_r={eff.get('breakeven_r')}（{exit_info.get('sources', {}).get('breakeven_r')}）",
              f"- trail_start_r={eff.get('trail_start_r')}（{exit_info.get('sources', {}).get('trail_start_r')}）",
              f"- trail_distance_r={eff.get('trail_distance_r')}（{exit_info.get('sources', {}).get('trail_distance_r')}）",
              f"- partial_tp={eff.get('partial_tp')} · exit_policy_hash={str(exit_info.get('hash') or '')[:12]}",
              f"- 采纳写回：exit → config/strategies/{strategy_name}/overrides/{ev.get('symbol')}.yaml 的 overrides.exit_policy；策略参数 → 同文件 overrides.strategy；**都仅影响该 symbol/策略**（global 默认不改）",
              ""]

    parts += ["# 策略与执行逻辑（源码，只读参考）",
              f"## 策略生效配置（当前 global 默认 ⊕ {ev.get('symbol')} 覆盖）", "```yaml", cfg_raw.strip(), "```",
              f"## src/strategies/{strategy_name}/strategy.py", "```python", _read_text(f"src/strategies/{strategy_name}/strategy.py").strip(), "```",
              "## src/stages/simulate.py（限价成交窗口 / SL 优先 / 模拟）", "```python", _read_text("src/stages/simulate.py").strip(), "```",
              "## src/execution/exit_policy.py（breakeven / trailing / partial TP）", "```python", _read_text("src/execution/exit_policy.py").strip(), "```",
              "## config/execution.yaml（全局执行/默认 exit；本 symbol 的覆盖见上）", "```yaml", _read_text("config/execution.yaml").strip(), "```"]
    others = other_versions or {}
    if others:
        parts += ["## LEGACY 多策略 artifacts（只读兼容）：其它策略已存 action 参与 legacy 仲裁；单策略新路径不使用",
                  "```python", _read_text("src/pipeline/arbitrate.py").strip(), "```"]
        for name, ver in sorted(others.items()):
            if name == strategy_name:
                continue
            _oc = yaml.safe_dump(load_strategy_config(name, symbol), sort_keys=False,
                                 allow_unicode=True, default_flow_style=False).strip()
            parts += [f"### {name}（version {ver}；本 symbol 生效配置）", "```yaml", _oc, "```"]
    parts.append("")

    parts += ["# 证据（train-only）", format_evidence(ev)]
    parts += ["# v2 评估口径与约束（请据此提假设；仍只输出 JSON）",
              "- 成本：taker 0.001/边 + SL buffer（不做合约无 funding）；净 R 已含成本；毛 R ≈ 净 R + fee；",
              "- 评估：live 单仓位 accepted（pending/open 时忽略新决策）；70/30 + 3 折；",
              "- 验收门禁（全部满足才 accepted）：accepted 总 net>0、train net>0、test net > 基线+1R、test>0 或 ≥2/3 折正、accepted fills 总≥15/test≥5、盈亏平衡费率≥0.0008/边；",
              "- 当前实证：费用占 0.37–0.77R/笔、BE/trailing 过紧被扫是主要亏损源；请优先提 exit（breakeven_r/trail_start_r/trail_distance_r）与风险宽度/换手（structural_buffer_atr/min_sl_atr/min_rr）假设，避免只微调 min_rr；`partial_tp` 暂不在白名单。"]
    parts += ["# 当前人工网格（供参考；是否纳入本次评估见下方）",
              f"- 策略网格: {json.dumps(manual_grid or {}, ensure_ascii=False)}",
              f"- exit 网格: {json.dumps(manual_exit_grid or {}, ensure_ascii=False)}",
              f"- 本次是否一起评估人工网格: {'是（作为对照）' if include_grid else '否（只评估你的网格/候选）'}",
              ""]
    parts += ["# 输出要求",
              "只输出一个 JSON 对象，字段严格按开头的「输出格式」：diagnosis（必填，中文 2–4 句引用证据数字）、grid（可 {}）、"
              "exit_grid（可省略）、grid_notes、candidates（可选 ≤5）。不要输出 JSON 以外的文字。"]
    prompt = "\n".join(parts)
    meta = {
        "prompt_hash": hashlib.sha256(prompt.encode("utf-8")).hexdigest()[:12],
        "evidence_hash": hashlib.sha256(json.dumps(ev, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")).hexdigest()[:12],
        "prompt_chars": len(prompt),
    }
    return prompt, meta


# ── LLM 调用 / 解析 ────────────────────────────────────────────────────

def parse_proposal_json(text: Any) -> Tuple[Optional[dict], Optional[str]]:
    """把 LLM 文本解析成 JSON 对象 → (obj, error)。容忍 ```json 代码块/前后噪声。"""
    if not isinstance(text, str) or not text.strip():
        return None, "空响应"
    s = text.strip()
    if s.startswith("```"):
        s = re.sub(r"^```[a-zA-Z]*\s*", "", s)
        s = re.sub(r"\s*```\s*$", "", s)
    try:
        obj = json.loads(s)
    except Exception:
        i, j = s.find("{"), s.rfind("}")
        if i == -1 or j <= i:
            return None, "响应不是 JSON"
        try:
            obj = json.loads(s[i:j + 1])
        except Exception as exc:  # noqa: BLE001
            return None, f"JSON 解析失败: {exc}"
    if not isinstance(obj, dict):
        return None, "响应不是 JSON 对象"
    return obj, None


def propose(prompt: str, sys_cfg: dict, client: Any = None, retries: int = 1) -> dict:
    """调 1 次文本 LLM（JSON 模式）；采样参数取 ``system.yaml → llm.advice``（默认 0.2 / 2048 / thinking off）。

    解析失败时最多重试 ``retries`` 次。返回 ``{raw, parsed, parse_error, model, attempts, elapsed_ms, params}``；
    ``parsed is None`` 表示失败。提议不按 key 复用、不进任何 hash（只记录在 advice 原始记录里）。
    """
    from src.infrastructure.ai_client import AIResponse
    from src.pipeline.read import _build_client

    llm_cfg = sys_cfg.get("llm") or {}
    advice = llm_cfg.get("advice") or {}
    model = llm_cfg.get("model", "deepseek-flash")
    temperature = float(advice.get("temperature", ADVICE_TEMPERATURE))
    max_tokens = advice.get("max_output_tokens")
    max_tokens = int(max_tokens) if max_tokens else None
    thinking = bool(advice.get("thinking", False))
    params = {"temperature": temperature, "max_output_tokens": max_tokens, "thinking": thinking}
    client = client or _build_client(sys_cfg)
    t0 = time.monotonic()
    raw = ""
    last_err: Optional[str] = None
    attempts = 0
    for _ in range(int(retries) + 1):
        attempts += 1
        try:
            client.begin_session(system_instruction=None, visual_parts=None, model=model)
            resp = client.generate_content(
                model=model,
                contents=[{"role": "user", "text": prompt}],
                temperature=temperature,
                response_json=True,
                max_output_tokens=max_tokens,
                reasoning_effort=("high" if thinking else None),
            )
            raw = resp.text if isinstance(resp, AIResponse) else str(resp)
        except Exception as exc:  # noqa: BLE001 - 向上返回失败原因
            raw = ""
            last_err = f"LLM 调用失败: {exc}"
            continue
        finally:
            try:
                client.end_session()
            except Exception:  # noqa: BLE001
                pass
        parsed, perr = parse_proposal_json(raw)
        if parsed is not None:
            return {"raw": raw, "parsed": parsed, "parse_error": None, "model": model,
                    "attempts": attempts, "elapsed_ms": int((time.monotonic() - t0) * 1000),
                    "params": params}
        last_err = perr
    return {"raw": raw, "parsed": None, "parse_error": last_err, "model": model,
            "attempts": attempts, "elapsed_ms": int((time.monotonic() - t0) * 1000),
            "params": params}
