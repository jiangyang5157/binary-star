"""数据存储层：内容寻址的产物（feature / read / decision / audit / patch）+ raw history + live 运行态。

数据根 `<data.root>/`（默认 `data/`）布局：

    data/
      logs/app.jsonl                    # 统一结构化日志（component = stage/live/server）
      <SYMBOL>/
        manifest.json                   # {schema, symbol, timeframes, default_grid_step, created_at}
        history/15m.jsonl 1h.jsonl      # 1 raw klines（append-only；已收 bar 不可变）
        history/derived/*.jsonl         #   raw derived（OI / 多空比 / 资金费率 / 清算）
        feature/<ts>_<key>.json         # 2 distill（有界窗口；input-addressed）
        read/<ts>_<key>.json            # 3 LLM read（input-addressed）
        decision/<ts>_<key>.json        # 4 decision（= session：1–4 的链）
        audit/<ts>_<key>.json           # 6 audit outcome（只 resolved）
        patch/<run_id>.json             # 7 进化报告
        live/loop_state.json trades.jsonl   # 5 运行态（唯一 mutable）

设计见 docs/data-sop.md；样例见 mock/。
"""
