# Step2 structure 样式参考图（canonical `data/`，2026-11-30 15:30 UTC）

- 生成：`scripts/snapshot.py` 只读 `data/`，`--png --preset structure`（macro 1h + micro 15m）。
- 用途：人工查看 Step3 送 LLM 的两张 structure 图样式；**tests 不依赖，runtime 每次临时生成不落盘**。
- 源数据：canonical `data/`；ts=1796052600000；key `4a6b3077d237`。
- 旧 `samples/` 目录已清理；测试 Observation fixture 在 `tests/fixtures/step2/`。
