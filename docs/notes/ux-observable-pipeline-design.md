# UX 可观测性：finalized plan（2026-12-28）

> 结论：只做**小版本可观测性升级**。先补真实只读状态，再让现有 `/live` 组件显示
> “最后发生了什么、为什么没继续”。不做大型 SVG 重绘、不猜阶段、不做定时假动画。

状态：**Phase 1 后端 `pipeline_trace` 已实现**；**Phase 2 文字状态已实现**；**Phase 3（`.strat-pipe` 状态亮灯与流向动画、折叠配置抽屉、`one_shot` 只读快照及 `positionLane` `+1R/BE` 标记）已实现**；**`/overview` 已升级为 Live Neural Flow 拓扑 HUD（`dash_overview.js`）**。

## 1. 现状（以当前代码为准）

- `/live` 已有静态 `.strat-pipe`（1h Bar → Light Gate → TimesFM → LLM → Hard Guard → One-Shot OCO）。
- `/live` 已有 `lifecycle`、`decisionStrip` 和 1D `positionLane`：
  SL / Entry / Mark / TP、unrealized R、OCO armed 状态。**不是从零实现**。
- `/api/live` 没有真实 stage 数据；`pipeline_trace` 之前不存在。
- `/tools` single-run 是一个同步请求，没有 job / progress 数据；**不做真 5 节点 stepper**。
- `/tools` single-run 不做 Light Gate；`hard_guard` 只是 record 字段，不是 manual
  OTOCO ticket 的阻断条件。
- TimesFM `range_*` 是 non-directional high-low span；不能把 q10–q90 画成绝对价格带。

## 2. Phase 1：只读 `pipeline_trace` 契约（已实现）

`/api/live` 每个 session snapshot 新增 `pipeline_trace`。纯展示用途，不参与下单、
风控、ledger 或任何状态转移。

```json
"pipeline_trace": {
  "state": "idle | ok | skipped | invalid | retryable | error",
  "cutoff_ms": 1798416000000,
  "started_at_ms": 1798416001200,
  "finished_at_ms": 1798416004800,
  "elapsed_ms": 3600,
  "skip_reason": "light_gate | open_position | not_macro_boundary | ... | null",
  "error": null,
  "in_flight": false,
  "retry_count": 0,
  "next_retry_at_ms": null,
  "gate": {
    "cutoff_ms": 1798416000000,
    "triggered": false,
    "reasons": [],
    "blocked_reason": "low_volatility",
    "metrics": {"micro_atr_pct": 22.1}
  },
  "llm": {
    "cutoff_ms": 1798416000000,
    "run_id": "r1",
    "status": "ok",
    "raw_action": "LIMIT",
    "confidence": 0.62
  },
  "guard": {
    "evaluated": true,
    "allowed": false,
    "blocks": ["fee_r_above_max"],
    "decision_ref": "llm_strategy_run:r1",
    "ts": 1798415100000
  }
}
```

语义：

- `state` 属于**最近一次完成的 cycle attempt**；`in_flight=true` 表示下一轮慢 cycle
  正在跑（此时 `state` 仍是上一轮结果）。`active_stage` 故意不做：没有真实数据就不猜。
- `skip_reason` 覆盖所有早退分支：`open_position` / `not_macro_boundary` /
  `light_gate_cooldown` / `light_gate` / `cutoff_retry_exhausted` /
  `missing_observation` / `forecast_error` / `invalid_cap_usdt` / `prepare_error`。
- `gate` / `llm` 是**最近一次真正评估过的结果**，跨后面的 skip cycle 保留，
  各自带 `cutoff_ms`；不要把它们当成当前 cycle 已运行到那里。
- `llm.raw_action` 是 LLM 原始 `HOLD | LIMIT | MARKET`。`last_decision` 是 Hard Guard
  之后的 `enter | hold`，二者不能混用。
- `guard` 从 post-guard DecisionView 的 `reason_codes` 还原：
  `hard_guard:*` 是 blocks；`evaluated=false` 时 `allowed=null`（例如 LLM 自己 HOLD）。
- `retry_count` / `next_retry_at_ms` 来自当前 LiveLoop retry state。

数据来源：`LLMLiveCycle` 在已有返回 dict 中附带 `llm` 摘要；`LiveLoop` 在 live
async / live sync / paper cycle 结束时生成 compact trace；`capture_live_snapshot`
把 trace、最近 gate/llm 和由 `last_decision` 还原的 guard 一起放入 snapshot。
不新增持久化文件，不读取 Binance，不改已有 OK / retryable / error 判定。

## 3. Phase 2：现有组件文字化展示（已实现）

在 `/live` 直接用 `pipeline_trace` 做**文字状态**，不画新 SVG：

1. 现有 `.strat-pipe` 显示最近 cycle state、skip reason、elapsed。
2. 显示最近 gate：`triggered` / `blocked_reason` / reasons / metrics。
3. 显示 LLM raw action、Hard Guard blocks；区分“LLM HOLD”和“guard blocked LIMIT”。
4. `in_flight` 只显示“running / 已发起”；不声称正在 TimesFM 或 LLM。
5. 订单/持仓继续由现有 `lifecycle`、`positionLane` 表达，避免重复状态机。

实现位置：`dash_live.js` 的 `pipelineTraceHtml()`，渲染为现有 `.strat-pipe` 下方
一行 `.live-pipeline-trace`（仅文字 + 已有 badge）；静态 strip 本身不猜 stage。

## 4. Phase 3（后做）：图形化节点亮灯 + 流向动画 & One-Shot 价格尺

### 4.1 `.strat-pipe` 图形亮灯与流向动画（纯前端，零后端风险）
基于已上线的只读 `pipeline_trace` 真实数据，后续仅修改 `dash_live.js` + `dashboard.css` 即可把现有 `.strat-pipe` 6 节点升级为真正可观测的流向图（不猜阶段、不做假定时器）：
- **Gate 拦截**：点亮前 2 节点，第 2 节点标出拦截原因，后半截连线虚灰；
- **`in_flight=true`**：整条管路启用轻量 CSS `stroke-dashoffset` / 流光动画表示慢 cycle 正在执行；
- **LLM `HOLD`**：亮到第 4 节点（`LLM`）；
- **Hard Guard 拦截**：亮到第 5 节点并标红显示 `guard.blocks`；
- **挂单 / 持仓**：亮到第 6 节点，并按需折叠参数表单释放移动端首屏空间。

### 4.2 One-Shot 与价格尺扩展
当前 snapshot 只有 `position.stop_loss` / `orig_sl`，没有 One-Shot 触发状态。
需要从 `ledger.partial_exit` 和 `policy.one_shot_cfg` 规范化为：

```json
"one_shot": {
  "enabled": true, "trigger_r": 1.0, "partial_frac": 0.7, "be_offset_r": 0.15,
  "triggered": true,
  "partial_exit": {"ts": 0, "price": 0, "partial_qty": 0, "remaining_qty": 0,
                    "new_sl": 0, "new_tp": 0}
}
```

有了它再扩展已有 `positionLane` 的 `+1.0R` / BE 标记。

## 5. 不做 / 不采用

- 全量 SVG 六节点动画、呼吸脉冲、顶部 Hero 重做。
- 没有 job/progress API 时的 `/tools` 5 节点 timer stepper（那是假动画）。
- 把 TimesFM range q10–q90 画成绝对价格边界。
- 任何让 `pipeline_trace` 参与执行判断的做法。

## 6. 验证

- Phase 1 契约测试：ok + gate/llm/guard allow、guard block 的 HOLD 归因、retryable
  state/retry metadata。
- 后续 UI 改动走 `./scripts/check.sh`；如果加 375px 检查，必须加进 Chrome smoke 而不是
  只在文档里写。
