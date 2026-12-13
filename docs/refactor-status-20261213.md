# Binary-Star 重构状态（2026-12-13）

> 本文件是**唯一架构文档**，记录当前真实架构与已完成/剩余工作。

## 当前架构（Phase 0/1/2a/2b + 进化之后）

```
sniper daemon
  └─ SniperTrigger.evaluate()   ← 9 探测器 / confluence / pre-AI gate（数值 FROZEN）
       └─ WAKE → src/cli/session.py
             └─ MarketObserver.observe()          ← 确定性采集
             └─ BinaryStarOrchestrator.execute_flow()
                   ├─ SessionAgent.classify()     ← 1 次 LLM 调用，仅输出
                   │                                 {direction, template, thesis}
                   ├─ geometry_builder.build_geometry()  ← 确定性算 entry/tp/sl/RR
                   ├─ veto_chain.apply_vetoes()   ← 5 层确定性否决 + 策略-体制匹配
                   ├─ MathFactChecker.verify()    ← 几何物理校验
                   └─ compute_confidence()        ← 4 因子可解释质量分
             └─ run_sniper._attempt_trade_execution() → (confidence≥阈值) → 下单
```

**核心原则**：LLM 只做分类（1 次调用）；所有价格由 Python 算；所有否决由 Python 执行。即使 LLM 选错，确定性层也能拦截，不会产生幻觉坐标。

## 会话 schema

```python
session = {
    "final_decision": {opinion, confidence_score, tactical_parameters,
                       reasoning_chain, template, geometry_reference},
    "pipeline": {
        "classifier": {direction, template, thesis},
        "veto":       {level, layer, invalidations, evidence, summary},
        "math_check": mfc,
    },
    "observation": ..., "metadata": ...,
}
```

`debate_history` / `round` / `plan` / `critic` / `critic_impact` / `max_rounds` 等旧字段已全部移除。

## 已完成

| Phase | 内容 | 状态 |
|---|---|---|
| **Phase 0** | 单一真相源、6 个缺数据炸弹、math 硬执法、死代码清理 | ✅ 已实施 + 238 audit 回放验证（0 崩溃、0 verdict 差异） |
| **Phase 1** | LLM=分类器、确定性 geometry、确定性 veto、删除 debate/critic、重写 binary_star.md | ✅ 已实施 |
| **Phase 2a** | confidence 13 维 → 4 因子；veto 强制策略-体制匹配 | ✅ 已实施 |
| **Phase 2b（策略）** | 删除不可能的 `liquidity_hunt`；修正 `sweep_and_fade`/`hit_and_run`；流水线验证脚本 | ✅ 已实施 |
| **进化支持** | evolver 重指向 classifier/binary_star；写前备份 + key 白名单；VETO_SUPPRESSION 读 classifier.direction；重写 evolver.md | ✅ 已实施 |
| **schema 清理** | `debate_history` → `pipeline{classifier, veto, math_check}`；删 `compute_critic_states`/`compute_session_states`/`max_rounds`/`critic_impact`；旧 API 与 `sessions.py` 删除；`data/` 清空重建 | ✅ 已实施 |

## 明确保留的高价值逻辑（不删）

- `src/infrastructure/binance/`（client / margin / net 配置）：买卖、订单、超时处理。
- `src/agent/order_executor.py`：Guardian、breakeven、exit ladder、合成 OCO、应急平仓。
- 这些是 operator 长期优化的成果，作为未来订单层优化的参考；除非验证出更好方案，否则不动。

## 剩余计划（按价值排序）

### 参数与策略校准（已落地第一轮）
- ✅ 已删 `momentum`（市价追涨，84 样本 10% 胜率）。
- ✅ 已删 `sweep_and_fade`（逆势接飞刀，0% 胜率）。
- ✅ 已落地 `structural_buffer_atr: 1.0 → 0.75`（base + XAUT/BTC 覆盖）。回测反映 dle 胜率 34.9%→37.8%、RR 2.16→2.78。
- ✅ 45 组参数扫描：见 [param-sweep-20261213.md](param-sweep-20261213.md)。
- 当前模板：`pullback` / `dle_mean_reversion` / `hit_and_run`。
- 待定：`pullback` 所有组合负期望，**暂保留**，等影子验证再定去留；`structural_buffer_atr` 是否继续压到 0.5 也待影子验证。
- 20/80 价值区替代 VP 作为 A/B 候选（Phase 3）。

### sniper gate（谨慎，不擅自改数值）
- 现有 gate 数值在 `config/global_config.yaml` 明确标注 `FROZEN 2026-09-18`，来源闸门附有 A/B 数据"不擅自打开"。
- 我尊重该决定，**不改 gate 数值**。结构诚实性修正（策略模板、确定性流水线）已完成。
- 若未来要动 gate，须用 `scripts/sniper_gate_replay.py` 做反事实对比，且需要新的实盘日志佐证。

## 测试与安全

- `python3 -m pytest tests/ -q` → **571 passed, 2 skipped**（含 JS 运行时 harness）。
- 回滚锚点：`p0-pre`（Phase 0 之前）；每个 Phase 独立 commit。
- 未动实盘配置（`config/symbol_config.yaml` 的 gate 值仍为现状）。
- 进化安全：`ConfigPatcher`/`PromptDistiller` 写前备份 `.bak`；config key 白名单（`MUTABLE_CONFIG_KEYS`）。

## 已知未决（后续清理，非阻塞）

- 暂无阻塞项。已删：`session.md`/`critic.md`、`debate_loop`/`critic_agent`、LLM 工具派发机制、`SessionConfig` 遗留字段、`compute_critic_states`/`compute_session_states`、旧版 API（`/api/audits*`、`/api/config`、`/api/live-sessions`、`/api/sessions/{file}`、`sessions.py`）。
