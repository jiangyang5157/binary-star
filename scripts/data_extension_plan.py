#!/usr/bin/env python3
"""数据扩展计划估算（只读、0 LLM）：把「补 60–90 天数据」拆成可决策的数字与阻塞点。

回答：当前 29.3 天 → 60/90 天需要多少新 ts、新 read（LLM 预算/耗时）、现有派生数据（OI/LS 30 天限制）
是否支持、各方案（前向累积 / 回填+放宽旧 ts 派生 / 历史 OI/LS 源 / rule-read）代价与风险。
用法:
    BINARY_STAR_DATA_ROOT=backtest python3 scripts/data_extension_plan.py \
        --symbols BTCUSDT,XAUTUSDT --days 60,90 --out docs/notes/plan-data-extension.md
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

from src.store import artifacts, keys, query  # noqa: E402
from src.store.history import load_derived  # noqa: E402
from src.pipeline.data import load_system_config  # noqa: E402
from src.stages import common  # noqa: E402
from src.stages.audit import latest_decisions  # noqa: E402
from src.utils.path_utils import data_root_rel  # noqa: E402

READ_COST_PER_CALL = 0.0019     # 经验值：之前 XAUT 1361/BTC 1269 新 read ≈ $2.54 → ~$0.0019/次（按历史日志粗估，非报价）
READ_COST_LO, READ_COST_HI = 0.0015, 0.0025
DAY_MS = 86_400_000


def sym_stats(sym: str, cfg: dict) -> dict:
    sym = common.resolve(sym, cfg)
    decs = latest_decisions(artifacts.list_artifacts("decision", sym, cfg))
    t0, t1 = int(decs[0]["ts"]), int(decs[-1]["ts"])
    days = (t1 - t0) / DAY_MS + 0.04
    reads = artifacts.list_artifacts("read", sym, cfg)
    els = [float(r.get("elapsed_ms") or 0) for r in reads]
    # derived coverage
    cov = {}
    for kind in ("open_interest", "long_short_ratio", "funding_rate", "liquidations"):
        rows = load_derived(sym, kind, cfg)
        cov[kind] = {"n": len(rows), "from": keys.iso_of(int(rows[0]["ts"])) if rows else None,
                     "to": keys.iso_of(int(rows[-1]["ts"])) if rows else None}
    # read.macro / orders
    h = query.selection_health(sym, cfg)
    macro_ct: Dict[str, int] = {}
    for r in h["usable_rows"]:
        if r.get("chosen"):
            m = str(((r.get("read") or {}).get("macro")) or "?")
            macro_ct[m] = macro_ct.get(m, 0) + 1
    acc = h.get("accepted") or {}
    sp = (h.get("accepted_split") or {}).get("test") or {}
    return {"symbol": sym, "decisions": len(decs), "days": days, "t0": keys.iso_of(t0), "t1": keys.iso_of(t1),
            "ts_per_day": len(decs) / days, "reads": len(reads),
            "read_elapsed_total_h": sum(els) / 3_600_000, "read_avg_s": (sum(els) / len(els) / 1000) if els else None,
            "derived": cov, "macro_ct": macro_ct,
            "accepted_closed": acc.get("closed"), "accepted_test_closed": sp.get("closed"),
            "accepted_net": acc.get("total_r"), "accepted_folds": [round(f["total_r"], 2) for f in (h.get("accepted_folds") or [])]}


def render(stats: Dict[str, dict], targets: List[int], data_root: str, out_path) -> str:
    now = _dt.datetime.now(_dt.timezone.utc)
    base_days = max(s["days"] for s in stats.values())
    L = ["# 数据扩展计划估算（只读、0 LLM）", "",
         f"> 生成：{now.isoformat(timespec='seconds')} · data_root=`{data_root}` · 脚本：`scripts/data_extension_plan.py`。",
         "> 目的：把「补 60–90 天数据」拆成新 ts/新 read/LLM 预算/耗时/派生数据阻塞点，供用户决策；**本轮未补数据、未重读**。", ""]
    L += ["## 1. 当前覆盖", "", "| symbol | 决策天数 | ts/天 | 当前 decisions | reads | read 平均耗时 | read 累计耗时 | OI/LS 覆盖 | funding 覆盖 |", "|---|---:|---:|---:|---:|---:|---:|---|---|"]
    for sym, s in stats.items():
        oi = s["derived"]["open_interest"]; fr = s["derived"]["funding_rate"]
        L.append(f"| {sym} | {s['days']:.1f} | {s['ts_per_day']:.1f} | {s['decisions']} | {s['reads']} | {s['read_avg_s']:.1f}s | {s['read_elapsed_total_h']:.1f}h | {oi['n']} 条（{oi['from']} .. {oi['to']}）| {fr['n']} 条（{fr['from']} ..）|")
    L += ["", "- 当前每 symbol 约 **48 ts/天**（30m 网格）；29.3 天 = 1409 ts。",
          "- **关键阻塞**：`open_interest` / `long_short_ratio` 只有约 30 天历史（Binance API 限制），当前从 11-15 23:00 起；再往前的 ts 因 `window_at` 到「有历史但 ts 前无数据」→ 窗口不完整（skipped_window）。`liquidations` 当前无数据（空）。",
          "- 现有 read 平均 ~8s/次、累计 ~3.1h/symbol（串行 ~3h；实际 wall 更长/可并行）；经验成本 ~$0.0019/次（$0.0015–0.0025 区间粗估，非报价）。",
          ""]
    L += ["## 2. 目标天数：需要多少新 ts / 新 read / 时间 / 成本", "",
          "| 目标天数 | 每 symbol 总 ts | 每 symbol 新增 ts | 两 symbol 新增 read | 新增 read 成本（$0.0019/次；区间） | 串行耗时估算（8s/次） |", "|---:|---:|---:|---:|---|---|"]
    for d in targets:
        per = int(round(48 * d))
        add_per = max(0, per - int(round(48 * base_days)))
        add_both = add_per * len(stats)
        cost = add_both * READ_COST_PER_CALL
        L.append(f"| {d} | ~{per} | ~{add_per} | ~{add_both} | ~${cost:.1f}（${add_both*READ_COST_LO:.1f}–{add_both*READ_COST_HI:.1f}）| ~{add_both*8/3600:.1f}h |")
    L += ["", "> 以上是「新增 ts 全要 LLM 读」的上限估算；若用 rule-read / 前向只补部分 / 找到历史 OI/LS 可分别降低。", ""]
    L += ["## 3. 样本充足度（按当前 accepted 速率线性外推；粗略）", "", "| symbol | 当前 accepted closed / test | 到 60 天预计 accepted closed / test | 到 90 天预计 | 门槛（总≥15, test≥5） |", "|---|---:|---|---|---|"]
    for sym, s in stats.items():
        ac = s["accepted_closed"] or 0; tc = s["accepted_test_closed"] or 0
        def est(n):
            f = n / base_days
            return f"{ac*f:.0f} / {tc*f:.0f}"
        L.append(f"| {sym} | {ac} / {tc} | {est(60)} | {est(90)} | 当前 {'✅' if ac>=15 and tc>=5 else '❌'} |")
    L += ["", "- 当前 BTC accepted 59 closed / test 20（过 fills 门槛），XAUT 13 / 2（不足）；但**过门禁还需成本后正期望 + ≥2/3 折正 + 每折 test 正**；线性外推只表示样本量会够，不代表会变正。",
          "- 订单/read.macro 分布（当前）：" + "；".join(f"{sym} {s['macro_ct']}" for sym, s in stats.items()) + " → 主要是 TREND_DOWN 单边；**更多天数的最大价值是 regime 多样性 + 独立 OOS**，不只是 fills。", ""]
    L += ["## 4. 数据扩展方案对比（阻塞点：OI/LS 只有 30 天）", "",
          "| 方案 | 做法 | 旧 29.3 天 read | 新数据 read | 成本/耗时 | 风险/改动 |", "|---|---|---|---|---|---|",
          "| **A 前向累积（推荐先做）** | 等/持续采集新天（保持 OI/LS 完整）；到 60 天约需再 ~31 天；期间可每周跑 0-LLM 自检/rule-read | 复用 | 只读新增 ~2947 次（60d） | ~$5.6（$4.4–7.4）/ ~6.5h 串行 | 无口径/代码改动；但等 1 个月，新 ts 才完整 |",
          "| **B 回填 60d + 放宽旧 ts 派生** | 回填 60d raw；对 OI/LS 起点前的旧 ts 允许缺失（改窗口/特征口径，**bump distill_version**）| 旧 read 失效（distill_version 变）→ 全部重读 ~5760 次 | 全部 60d | ~$10.9（$8.6–14.4）/ ~12.8h 串行 | 快；但**旧一半缺 OI/LS**（测量口径变了；read 质量/策略可能受影响），需设计+测试+重读 |",
          "| **C 找历史 OI/LS 源** | 若能用 Binance 归档/第三方补齐 60d OI/LS（需核对小时粒度/字段）| 复用（现有 29d 的 last-2/last-1 不变）| 新增 ~2947 次 | ~$5.6 / ~6.5h + 数据工程 | 最干净；但历史 OI/LS 可得性/粒度未验证（需另查；可能无小时级） |",
          "| **D rule-read（0 LLM）** | 用 features 规则 read 代替 LLM read（P0-3；rule r2.0_loose2 最接近门禁，仅 fills 13<15）| 0 LLM（但需新 read 表示/版本；决策需重算）| 0 LLM | **$0**；只需数据+特征+计算；耗时本地 | 需架构改动（read 层合成/新 read_key 或 rule version）+ 旧 OI/LS 缺失处理；且 rule 收益尚不稳健（P0-5） |",
          ""]
    L += ["## 5. 建议（本轮未执行任何数据/LLM 操作）",
          "1. **不要现在就为「回填 60d + 全量重读」批预算**：OI/LS 30 天限制使旧一半数据缺关键派生；直接回填+放宽会改变测量口径（需 distill_version 变更 + 全读），且近门禁候选在周窗/6 折/bootstrap 下不稳健（P0-5 walkforward）→ 先解决「数据可扩展性」更值。",
          "2. **优先方案 A（前向累积）+ 并行 0-LLM**：从今天起继续采集（OI/LS 完整），约 4 周后自然到 60 天；期间做 rule-read / 策略结构 / 代码变体（0 LLM）与每周 `system_healthcheck.py` / `validate_v2_*` 复核；届时新增 read ~$5.6、~6.5h（只需读新 ts，旧 read 复用）。",
          "3. 若想更快：先验证 **C（历史 OI/LS 可得性）**；若可得，则只需新 30d 读（~$5.6）且旧 read 复用；若不可得，再决定是否接受 B（缺 OI/LS 的旧半段 + distill 版本变更 + 60d 全读 ~$10.9）。",
          "4. **rule-read 是 0-LLM 的替代路径**（P0-3/P0-5 里最接近门禁：rule r2.0_loose2 accepted +1.99/test +0.49/folds [−0.25,+1.75,+0.49]，仅 fills 13<15；但 4 周窗 [−1.33,−2.10,4.77,0.65]、bootstrap P=0.611 → 仍需更多数据/架构设计）。若要评估，先做设计（read 层规则化 + 新版本 key + 旧数据兼容 + 门禁），0 LLM 可试算。",
          "5. 当前已 apply 的 XAUT 配置在新口径 −19.00R；不要实盘；是否回滚等你定。", ""]
    L += ["## 6. 口径/成本说明", "",
          "- 成本是**经验粗估**（之前 XAUT 1361 / BTC 1269 新 read ≈ $2.54/次 run ≈ $0.0019/read；按 $0.0015–0.0025 区间给范围）；实际以 DeepSeek 账单为准。",
          "- 新增 ts 数按 30m 网格 48/天估；若改 1h 网格（24/天）可减半 ts/read，但需重新设计网格/策略与旧数据兼容（另议）。",
          "- 本脚本只读；未改数据/config/read/decision；未调用 LLM；未启动 server。", ""]
    md = "\n".join(L) + "\n"
    if out_path:
        pp = Path(out_path)
        if not pp.is_absolute(): pp = ROOT / pp
        pp.parent.mkdir(parents=True, exist_ok=True)
        pp.write_text(md, encoding="utf-8")
        print(f"[written] {pp}")
    return md


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Data extension plan estimate (read-only, 0 LLM)")
    ap.add_argument("--symbols", default="BTCUSDT,XAUTUSDT")
    ap.add_argument("--days", default="60,90")
    ap.add_argument("--out", default=None)
    args = ap.parse_args(argv)
    cfg = load_system_config()
    data_root = os.environ.get("BINARY_STAR_DATA_ROOT") or data_root_rel()
    targets = [int(x) for x in args.days.split(",") if x.strip()]
    stats = {s.strip().upper(): sym_stats(s.strip().upper(), cfg) for s in args.symbols.split(",") if s.strip()}
    md = render(stats, targets, data_root, args.out)
    if not args.out:
        print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
