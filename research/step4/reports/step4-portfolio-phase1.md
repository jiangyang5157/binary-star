# Step4 multi-strategy portfolio — phase 1（priority arbitration；2026-12-19；0 LLM）

> 状态：**phase 1 已实现 research/portfolio simulator + multi-strategy binding**；主 `strategy_decision` stage / live / dashboard 的 stateful 仲裁**尚未接入**（multi binding 时 stage 会明确报错，避免静默只跑 top priority）。dashboard 仍按约定：只选 symbol / start-stop，priority 固定配置（本 phase 未改 dashboard）。

## 已实现

1. **config schema**：`symbols.<SYM>` 支持
   ```yaml
   portfolio: {max_positions: 1, selection: priority}
   strategies:
     - {strategy: ..., release: ..., priority: 10, read_mode: none, exit_overlay: none}
     - {strategy: ..., release: ..., priority: 20, read_mode: none, exit_overlay: none}
   ```
   - 显式 priority（整数越小越优先；唯一；按 priority 排序）；`max_positions` 仅 1，`selection` 仅 `priority`；
   - 兼容单 binding（`strategy/release` 旧形式 → 单条 priority 0）；
   - `load_decision_portfolio(symbol)` → 排序后的 flat configs + portfolio rules；`load_decision_configs`；旧 `load_decision_config` 返回 top（兼容）。
   - 主线 `config/strategy_decision.yaml` 已转为 `strategies: [...]` 形式；当前每 symbol 仍只有 1 条（BTC/XAUT 行为不变）。
2. **arbitration simulator** `src/pipeline/strategy_decision/portfolio.py`：
   - 一个 symbol 一个仓位/一张订单；flat 时按 priority 取第一个合法 enter；其他 `suppressed_by_priority`；
   - 持仓/挂单期间（含 exit bar 的 ts）所有 enter `suppressed_busy`；只有 owner 管理退出；
   - 固定 SL/TP、SL-first、gap-through open∓slip；market next-open；phase 1 仅 `read_mode=none` / `exit_overlay=none`；
   - 记录 selected events、suppressed events、owner_release/owner_priority、候选/选中/抑制 counts；无重叠。
3. **research runner** `scripts/step4_portfolio_research.py`：读 symbol portfolio、每 release 独立 decisions、仲裁/组合 P&L、单策略对照、owner 归因、checks；产出 Markdown/JSON。
4. **stage guard**：`strategy_decision.build_decision/run` 对 multi-strategy binding **明确 ValueError**（不静默只跑 top）；单策略路径不变。

## 验证

- `tests/unit/test_portfolio_priority.py`（4 tests）：
  - priority 10 在 ts 0 胜出、priority 20 被 `suppressed_by_priority`；exit bar 的 enter 都是 `suppressed_busy`；之后 flat 才让 priority20 selected；
  - priority 顺序不是列表顺序；重复 priority 报错；
  - 单 release portfolio 与既有 `_simulate_symbol` 等价；
  - multi-binding loader 排序/重复 priority/`max_positions=2` 校验。
- **全量 426 tests passed；config_validate 0/0**。
- 单策略等价 smoke（canonical data）：
  - BTC portfolio full n30 **+19.629R**，PF 2.53，worst −1.342，maxDD −2.490（= v1 基线）；
  - XAUT portfolio full n55 **+13.917R**，PF 1.408，worst −1.937，maxDD −6.862（= XAUT v1）；
  - 报告：`step4-portfolio-main-{BTCUSDT,XAUTUSDT}.md/.json`；checks 全 pass（XAUT 含一笔 gap-entry −1.94R）。
- 多策略 priority 行为目前由合成单测验证（当前还没有第二个 XAUT 正候选 release；等出现后用 `--config` 跑真实多策略 portfolio）。

## 尚未做（phase 2）

- **stateful stage / live loop 接入**：当前 `strategy_decision` stage / `LiveRunner` 仍单策略；需把 arbitration 接入决策/执行链（包括 owner 状态持久化、order manager 一 symbol 一订单、候选 artifact）。
- **dashboard**：仅 later；按约定只选 symbol + start/stop + 只读 binding/priority（不做 live 拖拽）。
- **多 release 真实数据 demo**：需要第二个 XAUT release（long-only 或 both）；目前没有。
- 另：portfolio phase1 不支持 `read_mode=required` / `exit_overlay != none` / limit；这些进入 phase2 再扩展。

## 配置例子（未来第二个 XAUT 策略）

```yaml
symbols:
  XAUTUSDT:
    portfolio: {max_positions: 1, selection: priority}
    strategies:
      - {strategy: ema_trend, release: ema_macro_trend_xaut_v1, priority: 10, read_mode: none}
      - {strategy: ema_trend, release: xaut_long_v1,             priority: 20, read_mode: none}
```
- 同时 enter → priority 10 选；priority 20 记 suppressed_by_priority；
- 已有持仓 → 所有 enter suppressed_busy；只有 owner 退出；flat 后才竞争。
- 改 priority → 改配置 + 重启 run（新 config snapshot），不做 live 拖动。
