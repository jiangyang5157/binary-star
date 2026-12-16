#!/usr/bin/env python3
"""系统健康/可信度自检（只读、0 LLM、几秒内）：对应 docs/evolution-system.md §4 的周期检查。

检查：数据/decision 覆盖 & stale；audit v2 覆盖与成本模型一致性；当前配置在 v2 评估层下的
accepted/folds/成本/门禁就绪度；patch 报告新旧口径统计；旧 audit 保留情况。
用法:
    BINARY_STAR_DATA_ROOT=backtest python3 scripts/system_healthcheck.py \
        --symbols BTCUSDT,XAUTUSDT --out docs/notes/healthcheck-20261216.md
"""
from __future__ import annotations

import argparse
import datetime as _dt
import os
import sys
from pathlib import Path
from typing import Dict, List

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.execution.exit_policy import audit_cost_params  # noqa: E402
from src.pipeline.data import load_system_config  # noqa: E402
from src.stages import common  # noqa: E402
from src.stages.audit import latest_decisions  # noqa: E402
from src.store import artifacts, keys, query  # noqa: E402
from src.utils.path_utils import data_root_rel  # noqa: E402


def check_symbol(sym: str, cfg: dict) -> dict:
    sym = common.resolve(sym, cfg)
    d = query.dataset_status(sym)
    h = query.selection_health(sym, cfg)
    fee, buf = audit_cost_params(sym)
    decs = latest_decisions(artifacts.list_artifacts("decision", sym, cfg))
    ep = keys.exit_policy_hash(sym)
    # audit 当前版本覆盖 & cost_model 一致性
    orders = resolved = open_ = 0
    cost_bad = 0
    for dec in decs:
        o = (dec.get("chosen") or {}).get("order") or {}
        if not o:
            continue
        orders += 1
        au = artifacts.load_artifact("audit", sym, int(dec["ts"]),
                                     keys.audit_key(dec["key"], ep, keys.AUDIT_VERSION, symbol=sym), cfg)
        if au is None:
            open_ += 1
            continue
        resolved += 1
        cm = au.get("cost_model") or {}
        if (cm.get("taker_fee_rate") != fee) or (cm.get("sl_slippage_buffer") != buf):
            cost_bad += 1
    # 旧 v1/v2 audit 保留计数（legacy audit key 命中）
    legacy_ok = 0
    for dec in decs:
        if not ((dec.get("chosen") or {}).get("order")):
            continue
        if artifacts.has_artifact("audit", sym, int(dec["ts"]),
                                  keys.legacy_audit_key(dec["key"], ep, "1"), cfg):
            legacy_ok += 1
    # 订单集中度（read.macro）
    macro_ct: Dict[str, int] = {}
    for r in h["usable_rows"]:
        if r.get("chosen"):
            m = str(((r.get("read") or {}).get("macro")) or "?")
            macro_ct[m] = macro_ct.get(m, 0) + 1
    return {"symbol": sym, "status": d, "fee": fee, "buf": buf,
            "orders": orders, "resolved": resolved, "open": open_, "cost_bad": cost_bad,
            "legacy_ok": legacy_ok, "health": h, "macro_ct": macro_ct}


def check_patches(symbols: List[str], cfg: dict) -> dict:
    old = new = 0
    for sym in symbols:
        for rep in artifacts.list_patches(sym):
            if rep.get("gates") is not None and (rep.get("selection") or {}).get("filter", {}).get("audit_version") == keys.AUDIT_VERSION:
                new += 1
            else:
                old += 1
    return {"old": old, "new": new}


def render_md(res: dict, data_root: str, out_path) -> str:
    now = _dt.datetime.now(_dt.timezone.utc)
    L = ["# 系统健康/可信度自检", "",
         f"> 生成：{now.isoformat(timespec='seconds')} · data_root=`{data_root}` · 脚本：`scripts/system_healthcheck.py`（只读、0 LLM）。",
         "> 对应 `docs/evolution-system.md` §4：数据/审计覆盖、成本模型、当前配置在 v2 评估层的就绪度、报告新旧口径。", ""]
    warns: List[str] = []
    for sym, r in res["symbols"].items():
        st = r["status"]; h = r["health"]; acc = h.get("accepted") or {}
        fold = [round(f["total_r"], 2) for f in (h.get("accepted_folds") or [])]
        L.append(f"## {sym}")
        L.append("")
        L.append(f"- 数据：decisions={st.get('decisions')} · latest={st.get('latest_ts')} · up_to_date={st.get('up_to_date')} · stale={st.get('stale')}")
        L.append(f"- 审计 v{keys.AUDIT_VERSION}：orders={r['orders']} · resolved={r['resolved']} · open={r['open']} · cost_model 不一致={r['cost_bad']}（fee={r['fee']}/边, SL buffer={r['buf']}）· 旧 v1 audit 保留命中={r['legacy_ok']}")
        L.append(f"- v2 评估（当前配置 accepted）：orders={acc.get('orders')} · closed={acc.get('closed')} · net **{acc.get('total_r')}R** · test={((h.get('accepted_split') or {}).get('test') or {}).get('total_r')}R · folds={fold} · skipped_overlap={h.get('overlap_skipped')} · breakeven fee/边={acc.get('breakeven_fee')}")
        L.append(f"- 订单 read.macro 分布：{r['macro_ct']}")
        L.append("")
        if not st.get("up_to_date"):
            warns.append(f"{sym}: 数据未 up_to_date（stale={st.get('stale')}）→ 先刷新/审计")
        if r["open"] > 0:
            warns.append(f"{sym}: {r['open']} 个 order 无 v2 audit → 先跑审计（0 LLM）")
        if r["cost_bad"] > 0:
            warns.append(f"{sym}: {r['cost_bad']} 个 audit 的 cost_model 与当前不一致 → 重算 audit")
        if h.get("accepted") is None:
            warns.append(f"{sym}: v2 评估未生成（检查 selection_health）")
        else:
            # 当前配置是否达到「可上线/可接受」指标（不是候选门禁，只是就绪度）
            ready = []
            if (acc.get("closed") or 0) < 15: ready.append(f"accepted fills {acc.get('closed')} <15")
            if ((h.get("accepted_split") or {}).get("test") or {}).get("closed", 0) < 5: ready.append("test fills <5")
            if (acc.get("total_r") or 0) <= 0: ready.append("accepted net ≤0")
            if acc.get("breakeven_fee") is None or acc["breakeven_fee"] < 0.0008: ready.append("breakeven fee <0.0008/边")
            if sum(1 for x in fold if x > 0) < 2: ready.append("folds 正 <2/3")
            if ready:
                warns.append(f"{sym}: 当前配置 v2 不达标 → " + "；".join(ready) + "（不要实盘；进化需先过门禁/更多数据）")
    p = res["patches"]
    L.append("## 报告 / 口径")
    L.append("")
    L.append(f"- patch 报告：旧口径 {p['old']} 条（不可 apply）· 当前口径（audit v{keys.AUDIT_VERSION}）{p['new']} 条")
    L.append("")
    L.append("## 结论")
    L.append("")
    if warns:
        L.append("**WARN（需处理/知情）**：")
        for w in warns:
            L.append(f"- {w}")
    else:
        L.append("**PASS**：数据/审计/成本模型/当前配置就绪度无告警。")
    L.append("")
    L.append("**方向/策略状态（2026-12-17 审计结论）**：方向不可预测（LLM/rule/动量/反转/简单 VP 均无稳健 edge；read 1–8h≈50%、24–48h 低于 base；VP read/ XAUT VP breakout OOS 失败；LLM-as-strategy v1 净 −24.98R、no_fill 70%）→ **暂停方向交易、参数/exit/进化调参、LLM 支出**；不要实盘。")
    L.append("**建议**：保留数据/特征/审计/评估框架与历史产物；若重启研究，需新假设（非方向性波动/regime、相对价值、新数据源等）+ 预注册 + OOS + 预算上限。详见 docs/notes/long-term-memory.md 与 docs/evolution-system.md。")
    L.append("")
    md = "\n".join(L) + "\n"
    if out_path:
        pp = Path(out_path)
        if not pp.is_absolute(): pp = ROOT / pp
        pp.parent.mkdir(parents=True, exist_ok=True)
        pp.write_text(md, encoding="utf-8")
        print(f"[written] {pp}")
    return md


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="System health / confidence check (read-only, 0 LLM)")
    ap.add_argument("--symbols", default="BTCUSDT,XAUTUSDT")
    ap.add_argument("--out", default=None)
    args = ap.parse_args(argv)
    cfg = load_system_config()
    data_root = os.environ.get("BINARY_STAR_DATA_ROOT") or data_root_rel()
    syms = [s.strip().upper() for s in args.symbols.split(",") if s.strip()]
    out = {"symbols": {s: check_symbol(s, cfg) for s in syms},
           "patches": check_patches(syms, cfg)}
    md = render_md(out, data_root, args.out)
    if not args.out:
        print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
