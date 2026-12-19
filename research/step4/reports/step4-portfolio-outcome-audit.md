# Step4 portfolio_outcome_audit — post-trade / outcome audit（2026-12-19；0 LLM）

> 状态：**独立 Step4 outcome audit stage 已准备**；消费 `portfolio_decision.selected`（兼容 single `strategy_decision` enter）+ 未来 raw；写 `portfolio_outcome_audit` artifact。**不读 order management 的 busy/owner/实际成交**；`basis=selected_decision`、`counterfactual=true`、`execution_ref=null`。**timeout 已实现（macro-relative）**；旧 Stage 6 audit 不动；order management/live/evolution 未改；dashboard v2 只读页已接。

## 这是什么

```
portfolio_decision (selected) / strategy_decision (enter)
        + future raw bars
            → portfolio_outcome_audit（独立 stage）
                → resolved audit artifact: tp/sl outcome / forward window / cost / R
```

- 只审计 **selected decision** 的 forward outcome（**counterfactual**：如果这笔 selected 被执行，结果会怎样）；
- 不是 pre-trade gate；不重算策略；不调 LLM；
- 无状态：不读/不写 busy、owner、positions；multi-strategy 里被 busy 压掉的 selected 仍会被审计（所以标 counterfactual；evolution 的 actual 要等 execution_ref）。

## 口径（与 Step4 固定 SL/TP 模拟一致）

- market：**下一根 micro bar open** 成交；
- **fixed SL/TP**（来自 `selected.order_intent`）；**SL-first**；**timeout = macro-relative**（profile `audit.timeout_macro_bars`：15m_1h=48 / 1h_4h=24；t1=next micro open；deadline 后第一根 micro open 平仓；不 hardcode）；
- **gap-through**：next bar open 已跳过 stop → 按 `open∓slip` 成交；
- fee = 2×taker_fee_rate×entry；sl_slippage_buffer 计入 risk_unit/stop fill；
- **无 trailing/partial**；无资金费；不重算策略。

## 输入 / 输出

**输入 source**（`--source auto`：已有 `portfolio_decision` 则用 multi，否则 `strategy_decision`）：

- `portfolio_decision`：`selected`（release/strategy/priority/branch/side/order_intent/decision_key）；
- `strategy_decision`：`decision.action == "enter"` 时取 `side/order_intent`。

**输出**：`<root>/<SYM>/portfolio_outcome_audit/<ts>_<key>.json`

```json
{
  "key": "...", "stage": "portfolio_outcome_audit", "schema": "portfolio_outcome_audit/v1",
  "symbol": "XAUTUSDT", "ts": 0,
  "source_stage": "portfolio_decision", "source_key": "...", "decision_key": "...",
  "decision_ref": "portfolio_decision/20261130T153000Z_<sourcekey>.json",
  "basis": "selected_decision", "counterfactual": true, "execution_ref": null,
  "selected": {"release": "...", "strategy": "ema_trend", "priority": 10, "side": "short",
               "order_intent": {...}, "decision_key": "..."},
  "outcome": {"filled": true, "entry": 100.0, "exit": 120.0, "exit_reason": "tp",
              "sl": 90.0, "tp": 120.0, "risk_unit": 11.0,
              "gross": 20.0, "fee": 0.2, "net": 19.8,
              "gross_r": 1.818, "fee_r": 0.018, "pnl_r": 1.8,
              "fill_ts": ..., "exit_ts": ..., "fill_wait_bars": 1, "bars_held": 2,
              "gap_stop": false, "forward_end_ms": ...},
  "cost_model": {"taker_fee_rate": 0.001, "sl_slippage_buffer": 1.0},
  "audit_params_hash": "...", "audit_version": "1", "resolved": true
}
```

- **只写 resolved（tp/sl/timeout）**；`hold`（selected null）/`pending`（没有下一根 bar）/`open`（已成交但未触及 SL/TP 且未到 deadline）/`bad_order` 不写最终 audit（可重跑；等未来数据够再 resolved；沿用旧 Stage 6 audit 语义）。
- 一个 source key 一个 audit：`portfolio_outcome_audit_key(source_key, symbol, audit_params_hash, basis='selected_decision')`；不含 forward_end → 幂等；已存在不覆盖。
- `basis=selected_decision` + `counterfactual=true` + `execution_ref=null`：明确这是 selected 决策的反事实结果，不是实际成交。

## 与旧 `src/stages/audit.py` 的关系

| | 旧 Stage 6 audit | 新 portfolio_outcome_audit |
|---|---|---|
| 输入 | 旧 `decision.chosen.order` | `portfolio_decision.selected` 或 single `strategy_decision` |
| 策略/口径 | 旧决策 + legacy exit_policy | Step4 固定 SL/TP + gap-through |
| artifact | `audit/` | `portfolio_outcome_audit/` |
| 状态 | 旧链路 | 独立 stage；无 order mgmt 状态；counterfactual 标注 |
| 关系 | 不动 | 并行新增；后续 dashboard/evolution 读这个 |

## 使用

```bash
# 全量（默认 auto：有 portfolio_decision 则 multi，否则 single strategy_decision）
python3 -m src.stages.portfolio_outcome_audit XAUTUSDT
python3 -m src.stages.portfolio_outcome_audit BTCUSDT --source single --ts-from 2026-11-01 --ts-to 2026-11-30
python3 -m src.stages.portfolio_outcome_audit XAUTUSDT --no-write
```

- CLI 打印 `decisions/hold/resolved/open/pending/bad_order/written/reused/failed`；
- 数据不足时状态 `pending/open` 不写；以后重跑即可；本地 raw 不拉网络。

## 测试 & 验证

- `tests/unit/test_portfolio_outcome_audit.py`（6 tests）：
  - selected source（portfolio/single）提取；HOLD/null → None；
  - resolved TP 口径与 Step4 模拟一致（next-open、fee、risk_unit、R）；
  - gap-through stop 按 open−slip；
  - pending/open 状态；
  - stage 写 `portfolio_outcome_audit`（basis/counterfactual/execution_ref；幂等；hold 不写；single source）。
- 全量 **435 tests passed**；config 0/0；0 LLM。
- 未改：旧 `src/stages/audit.py`、order management、LiveRunner、dashboard、evolution、portfolio_decision stage。

## 限制 / 下一步

- **counterfactual**：审计 selected 不等于实际成交。multi-strategy busy/owner 被压掉的 selected 也会被审计；**evolution 的 actual 不能直接用它**。
- order management / live 接入后应增加：`basis=executed_order` + `execution_ref/order_id/owner/fill`；或新 `execution_outcome_audit`；selected counterfactual 保留作对照。
- dashboard / evolution 尚未接入；后续读取 `portfolio_outcome_audit` 做展示/训练/进化。
- 旧 Stage 6 audit 仍保留（legacy 链路）；不要混用。


## 追加：macro-relative timeout（2026-12-19）

- `t1` 仍 = 下一根 micro bar open（market）；**timeout 不再 fixed**：profile `audit.timeout_macro_bars`（`15m_1h`: 48；`1h_4h`: 24）→ `deadline = ts + N*macro_minutes*60000`；release/binding 可 override `audit_timeout_macro_bars`。
- 到 deadline 后第一根 micro bar open 平仓（`exit_reason=timeout`），fee/R 同口径；`resolved = tp|sl|timeout`；`open` = 未到 deadline 且未碰；`pending` = 无下一根 bar。
- key：`audit_params_hash` 现在包含 timeout/macro_minutes（改 timeout → 新 audit key）；`outcome` 记录 `deadline_ms/timeout_macro_bars/macro_minutes`。
- 测试：`tests/unit/test_portfolio_outcome_audit.py` 7 tests（含 timeout）；全量 438 passed。
