# Binary-Star 重构状态（2026-12-13）

> 本文件记录**当前真实架构**与已完成/剩余工作。设计细节见同目录下的
> `refactor-stability-plan-20261212.md`、`refactor-phase1-design-20261212.md`。

## 当前架构（Phase 1 + 2a 之后）

```
sniper daemon（Phase 2b 待改）
  └─ SniperTrigger.evaluate()   ← 9 探测器 / confluence / pre-AI gate
       └─ WAKE → run_session.py
             └─ MarketObserver.observe()          ← 确定性采集
             └─ BinaryStarOrchestrator.execute_flow()
                   ├─ SessionAgent.classify()     ← 1 次 LLM 调用，仅输出
                   │                                 {direction, template, thesis}
                   ├─ geometry_builder.build_geometry()  ← 确定性算 entry/tp/sl/RR
                   ├─ veto_chain.apply_vetoes()   ← 5 层确定性否决
                   ├─ MathFactChecker.verify()    ← 几何物理校验
                   └─ compute_confidence()        ← 4 因子可解释质量分
             └─ run_sniper._attempt_trade_execution() → (confidence≥阈值) → 下单
```

**核心原则**：LLM 只做分类（1 次调用）；所有价格由 Python 算；所有否决由 Python 执行。即使 LLM 选错，确定性层也能拦截，不会产生幻觉坐标。

## 已完成

| Phase | 内容 | 状态 |
|---|---|---|
| **Phase 0** | 单一真相源、6 个缺数据炸弹、math 硬执法、死代码清理 | ✅ 已实施 + 238 audit 回放验证（0 崩溃、0 verdict 差异） |
| **Phase 1** | LLM=分类器、确定性 geometry、确定性 veto、删除 debate/critic、重写 binary_star.md | ✅ 已实施（559 tests） |
| **Phase 2a** | confidence 13 维 → 4 因子；veto 强制策略-体制匹配 | ✅ 已实施 |

## 明确保留的高价值逻辑（不删）

- `src/infrastructure/binance/`（client / margin / net 配置）：买卖、订单、超时处理。
- `src/agent/order_executor.py`：Guardian、breakeven、exit ladder、合成 OCO、应急平仓。
- 这些是 operator 长期优化的成果，作为未来订单层优化的参考；除非验证出更好方案，否则不动。

## 剩余计划（按价值排序）

### Phase 2b — sniper gate 正交化（下一优先）
- 现状问题：9 个探测器里 4 个方向最终来自 `sign(cvd)`（"3 个信号 = 1 份信息"）；`squeeze` 权重最高但方向恒 NEUTRAL；`|cvd|` 三套阈值；emergency 用原始强度绕过冷却。
- 目标：用"独立来源"（flow / size / energy / structure / positioning）替代"同向计数"；统一阈值口径；保留 `scripts/sniper_gate_replay.py` 做反事实验证。
- 风险：影响 wake 频率，必须用 replay 对比后再切换。

### 进化支持（未来）
- 现状：`Evolver` 仍读旧的 `session.md` / `critic.md` 并基于 `debate_history` 计算状态；新流程的 `debate_history` 是单条确定性记录。
- 目标：让 Evolver 对"分类器 prompt + geometry 参数 + veto 阈值"做受控变异（白名单、最小样本、备份/回滚、影子验证）。
- 在此之前保持 frozen，避免用噪声驱动变异。

### 参数与策略校准
- 用 `scripts/phase1_geometry_feasibility.py` 类工具，对 6 个模板的 RR / fill-rate / 前瞻 MFE-MAE 做离线校准。
- 20/80 价值区替代 VP 作为 A/B 候选（Phase 3）。

## 测试与安全

- `python3 -m pytest tests/ -q` → **559 passed**。
- 回滚锚点：`p0-pre`（Phase 0 之前）；每个 Phase 独立 commit。
- 未动实盘配置（`config/symbol_config.yaml` 的 gate 值仍为现状）。

## 已知未决

- `config/prompts/session.md` 与 `critic.md` 已不被新流程使用，但 frozen evolver 仍读取——进化改造后即可删除。
- `session.md`/`critic.md` 若被删除，需同步 `run_evolution.py` / `run_patch.py` / MCP admin。
