# 旧代码退役清单（legacy retirement）

> **✅ 已执行（2026-12-14）**：旧链路已删除（77 文件 / −18053 行）。
> 回滚点：`git tag pre-legacy-cleanup`；回滚：`git checkout pre-legacy-cleanup`。
> 保留的复用模块：`src/analyzer/{chart_generator,visual_context_summarizer,volume_profile}.py`、
> `src/infrastructure/**`、`config/visual_config.yaml`。
> 退役后：264 passed / 1 skipped；pipeline、audit、dashboard 端到端验证通过。
>
> 以下为当时（执行前）的计划与清单，保留作记录。

---

## 1. 前置条件（三者都满足才开始删）

1. **testnet/paper 验证通过**：`src/execution/loop.py` 的 live 模式在 testnet 跑通进场/OCO/部分平仓/退出；
2. **新链实盘跑通一个完整周期**（替代旧 `src/sniper/daemon.py`）；
3. **回滚方案演练过**（能切回旧 daemon）。

---

## 2. 新链依赖（**永久保留**）

| 模块 | 用途 | 被谁 import |
|---|---|---|
| `src/analyzer/chart_generator.py` | 图表渲染 | `src/pipeline/chart.py` |
| `src/analyzer/visual_context_summarizer.py` | 文本全景 | `src/pipeline/chart.py` |
| `src/analyzer/volume_profile.py` | VP 结构 | `src/pipeline/chart.py`、`src/pipeline/distill.py` |
| `src/infrastructure/**` | Binance 客户端/模型 | 多处 |
| `src/utils/**` | 工具 | 多处 |
| `config/visual_config.yaml` | 图表视觉配置 | `src/pipeline/chart.py` |
| **`src/agent/order_executor.py`** | **实盘执行器（MarginOrderExecutor）** | 旧 daemon；新链 live 注入 | 

> 这 3 个 analyzer 模块只依赖 `src/utils` 与 `src/infrastructure`，无旧 analyzer 内部耦合。

---

## 3. 删除顺序（每步删完跑一次测试）

### 步骤 1：`src/sniper/`（旧 live daemon）
```
src/sniper/daemon.py, scout.py, trigger.py, watchdog.py, simulation_sampler.py, __init__.py
```
- 前提：新 daemon 接管；
- 删后：`src/agent/order_executor.py` 仍在（执行器），但无调用方。

### 步骤 2：`src/agent/`（旧编排/会话/进化）
```
base_agent.py, binary_star_orchestrator.py, bs_agent_config.py,
evolver_agent.py, evolver_sandbox.py, session_agent.py, session_engine.py, __init__.py
```
- **保留 `order_executor.py`**，直到新执行器替代它。

### 步骤 3：`src/config/`（旧配置系统）
```
loader.py, symbol_resolver.py, prompt_registry.py, sub_configs.py, __init__.py
```
- 前提：`config/system.yaml` + `config/symbols/` + `config/strategies/` 完全覆盖旧 4 配置。

### 步骤 4：`src/analyzer/` 旧模块（保留 3 个）
```
删除: audit_assembler.py, audit_controller.py, confidence_calculator.py,
     geometry_builder.py, liquidation_estimator.py, market_observer.py,
     market_regime.py, math_fact_checker.py, regime_states.py,
     topography_engine.py, veto_chain.py
保留: chart_generator.py, visual_context_summarizer.py, volume_profile.py
```
- 删后：`src/pipeline/chart.py` / `distill.py` 仍可用（仅依赖保留的 3 个）。

### 步骤 5：旧 config
```
config/global_config.yaml, config/strategy_config.yaml, config/symbol_config.yaml
```
- 前提：新配置（system/distill/execution/symbols/strategies）已覆盖全部字段。

### 步骤 6：旧测试
依赖旧模块的 27 个测试文件（`tests/` 下）在步骤 1-5 时同步删除：
```
analyzer/test_audit_assembler.py, analyzer/test_liquidation_estimator.py,
conftest.py（旧夹具部分）, executor_fixtures.py,
integration/test_evolver_sandbox.py, integration/test_market_regime.py,
system/test_binary_star.py, system/test_chaos_logic.py, system/test_math_fact_check.py,
system/test_order_executor.py, test_classifier.py, test_confidence_calculator.py,
test_config.py, test_direction_helpers.py, test_geometry_builder.py,
test_oi_delta_sanity.py, test_orchestrator_math_veto.py, test_p0_hardening.py,
test_regime_states.py, test_scout_flow_probe.py, test_sniper_daemon.py,
test_symbol_gate_pinned.py, test_symbol_resolver.py, test_trigger.py,
test_veto_chain.py, test_visual_context_summarizer.py, test_watchdog.py
```
> ⚠️ `test_visual_context_summarizer.py` 测的是**保留**模块，可**保留**（不删）。
> `test_order_executor.py` 测的是保留的 `order_executor.py`，也**保留**。

---

## 4. 每步验证

```bash
# 删完后，新链测试必须全绿
python3 -m pytest tests/unit/test_pipeline*.py tests/unit/test_backtest*.py \
  tests/unit/test_strateg*.py tests/unit/test_execution*.py tests/unit/test_symbol_config.py -q

# 新链端到端冒烟
python3 -m src.pipeline.run XAUT --strategies vp_structure
python3 -m src.execution.loop XAUT --strategies vp_structure --ticks 2
```

---

## 5. 回滚

删除前打 tag（`git tag pre-legacy-cleanup`）；任一步骤出问题：
```bash
git checkout pre-legacy-cleanup -- src/sniper src/agent src/config
```
