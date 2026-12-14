# 旧代码退役记录

旧架构（sniper / agent / config / 旧 analyzer / run.py）已整体删除，新架构独立运行。

## 回滚

```bash
git checkout pre-legacy-cleanup    # 删旧代码前的完整快照
```

## 永久保留（新链依赖）

- `src/analyzer/{chart_generator,visual_context_summarizer,volume_profile}.py`（图表 / 文本全景 / VP）
- `src/infrastructure/**`（Binance 客户端、AI、模型）
- `src/utils/**`（工具）
- `config/visual.yaml`（图表样式）

## 已删除

`src/sniper/`、`src/agent/`、`src/config/`、`src/cli/`、`run.py`、旧 analyzer 模块、旧 config
（`global_config.yaml` / `strategy_config.yaml` / `symbol_config.yaml`）、旧测试、`scripts/`。

> 删除前的完整清单与每步验证见 git 历史（tag `pre-legacy-cleanup` 之后）。
