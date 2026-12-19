# Step3 119 reads — 180d old root archive (2026-12-19)

- 来源：旧 180d `data/` 根（2026-06→12；BTC/XAUT），Step3 observation_read v1.2（119 条），在研究早期生成。
- 旧的 180d raw/observation 已删除；这里只保留 read artifacts 作为 Step3 证据/历史参考。
- 当前主数据根 `data/` 是 BTC 720d + XAUT 全部可用；**没有 Step3 reads**；主策略 `read_mode=none`，不调用 Step3。
- 若要再次使用 Step3/LLM：需重新生成 reads（需预算/授权）并接入 `read_mode=required` 的 release/A-B；不要复用旧 180d reads 与当前 360/720d 时点混用。
