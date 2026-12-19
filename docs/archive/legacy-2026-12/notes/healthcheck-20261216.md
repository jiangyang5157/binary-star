# 系统健康/可信度自检

> 生成：2026-12-16T05:05:58+00:00 · data_root=`backtest` · 脚本：`scripts/system_healthcheck.py`（只读、0 LLM）。
> 对应 `docs/evolution-system.md` §4：数据/审计覆盖、成本模型、当前配置在 v2 评估层的就绪度、报告新旧口径。

## BTCUSDT

- 数据：decisions=1409 · latest=2026-12-15T08:00:00+00:00 · up_to_date=True · stale={'strategy': 0, 'read': 0, 'distill': 0}
- 审计 v2：orders=222 · resolved=222 · open=0 · cost_model 不一致=0（fee=0.001/边, SL buffer=10.0）· 旧 v1 audit 保留命中=222
- v2 评估（当前配置 accepted）：orders=108 · closed=59 · net **-22.1898R** · test=-2.1235R · folds=[-11.01, -8.67, -2.51] · skipped_overlap=114 · breakeven fee/边=None
- 订单 read.macro 分布：{'TREND_DOWN': 206, 'TREND_UP': 13, 'RANGE': 3}

## XAUTUSDT

- 数据：decisions=1409 · latest=2026-12-15T08:00:00+00:00 · up_to_date=True · stale={'strategy': 0, 'read': 0, 'distill': 0}
- 审计 v2：orders=40 · resolved=40 · open=0 · cost_model 不一致=0（fee=0.001/边, SL buffer=1.0）· 旧 v1 audit 保留命中=40
- v2 评估（当前配置 accepted）：orders=21 · closed=13 · net **-11.0388R** · test=-3.2606R · folds=[-0.5, -5.6, -4.94] · skipped_overlap=19 · breakeven fee/边=6.1e-05
- 订单 read.macro 分布：{'TREND_DOWN': 27, 'TREND_UP': 12, 'RANGE': 1}

## 报告 / 口径

- patch 报告：旧口径 4 条（不可 apply）· v2 口径 0 条

## 结论

**WARN（需处理/知情）**：
- BTCUSDT: 当前配置 v2 不达标 → accepted net ≤0；breakeven fee <0.0008/边；folds 正 <2/3（不要实盘；进化需先过门禁/更多数据）
- XAUTUSDT: 当前配置 v2 不达标 → accepted fills 13 <15；test fills <5；accepted net ≤0；breakeven fee <0.0008/边；folds 正 <2/3（不要实盘；进化需先过门禁/更多数据）

**建议**：当前 28 天样本下若无可过 v2 门禁的配置，按 kill gate 暂停参数进化；下一步需用户决定补 60–90 天数据（LLM 预算）或转策略/特征/周期/数据；不要实盘。

