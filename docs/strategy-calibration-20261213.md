# 策略离线校准报告（2026-12-13）

> 用 238 份历史 audit 的观测 + 记录窗口，对 Phase-1 确定性策略做**离线回测**。
> 脚本：`scripts/phase1_backtest.py`（只读、不联网、不下单）。

## 方法

对每份历史 audit：取 t0 观测，对每个 (方向 × 模板) 用**生产模块** `geometry_builder` + `veto_chain` 构建并否决，然后用记录窗口（`window_high` / `window_low`）估计结果：

- **fill**：限价单入场价是否在窗口内被触及。
- **TP / SL / BOTH / OPEN**：TP 或 SL 是否在窗口内被触及（两者都触及时记为 BOTH，因窗口内先后顺序不可重建，不计入胜率）。

**诚实局限**（数据不是完美模拟器）：
1. 窗口是**旧 session 的持仓窗口**（NEUTRAL=48h，方向单=holding+waiting），不是统一前向窗口。
2. 窗口内 TP/SL 先后顺序不可知 → BOTH 被排除。
3. 这是"计划质量"（fill + 方向 + RR），不是实现 PnL。
4. 观测是**旧 LLM 唤醒时**的上下文，未必是确定性策略最优的进场时刻。

## 结果

**删 momentum 前（原始 5 模板）**

| 模板 | viable | fill% | TP | SL | win% | rr_p50 |
|---|---|---|---|---|---|---|
| momentum | 84 | 100% | 6 | 54 | **10.0%** | 2.84 |
| pullback | 110 | 94.5% | 13 | 59 | 18.1% | 2.45 |
| dle_mean_reversion | 77 | 88.3% | 15 | 28 | **34.9%** | 2.16 |
| sweep_and_fade | 30 | 100% | 0 | 15 | **0.0%** | 4.89 |
| hit_and_run | 0 | — | — | — | — | — |

**删 momentum 后（当前 4 模板）**

| 模板 | viable | fill% | TP | SL | win% | rr_p50 | 期望(1R) |
|---|---|---|---|---|---|---|---|
| pullback | 110 | 94.5% | 13 | 59 | 18.1% | 2.45 | −0.38 |
| dle_mean_reversion | 77 | 88.3% | 15 | 28 | 34.9% | 2.16 | **+0.10** |
| sweep_and_fade | 30 | 100% | 0 | 15 | 0.0% | 4.89 | −1.00 |
| hit_and_run | 0 | — | — | — | — | — | — |

## 结论与已采取的行动

1. **删除 `momentum`**：市价追涨 + 动态护盾是结构性反模式——84 个样本 10% 胜率、SL:TP 9:1。已删除（`geometry_builder` / `classifier.md` / `veto_chain` / 测试同步）。
2. **`dle_mean_reversion` 是当前唯一正期望模板**（34.9% 胜率、RR 2.16 → +0.10R），且 fill 88.3%。结构性均值回归在历史数据上最稳。
3. **`pullback` 负期望**（−0.38R）但 fill 94.5%——不是"不进"，是"TP 太远/止损太宽"。可调参：收紧 SL、或把 TP 压到第一结构边界。
4. **`sweep_and_fade` 0% 胜率**（30 样本，样本偏小）——counter-trend 反抽在这个数据上不成立。暂保留（唯一的反向能力），但需更严的"价格刚穿刺 cluster"确认或更多样本再定去留。
5. **`hit_and_run` 0 样本**——chaos 极罕见（vol_exp > 2.2），本区间无混沌样本，无法评估。

## 下一步（参数校准，用同一脚本迭代）

- 用 `scripts/phase1_backtest.py` 做参数扫描：`min_rr_ranging/trending`、`max_entry_distance_atr`、`structural_buffer_atr`（SL 宽度）、TP 是否压到第一结构边界。
- 目标：把 `dle_mean_reversion` 的 +0.10R 期望做厚，并判断 `pullback` 能否通过参数而非删除救回。
- `sweep_and_fade`：加"cluster 必须价格刚穿刺（当前价距 cluster ≤ 0.5 ATR）"的硬条件，降低盲目反抽。

> 本报告为离线估计，**不代表实盘 PnL**；上线前建议用影子模式（只记录不下单）再验证。
