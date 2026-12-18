# samples/ — 可读样例（Step1 / Step2）

> 这里是**样例输出**，不是数据根；数据根仍是 `backtest/`（旧参考数据，finalize 后重拉新根）。样例由当前代码（commit 见 git log）从 `backtest/` 只读生成。

## Step 2 Observation（JSON + 文本快照）

- `samples/step2/BTCUSDT_20261130T143000Z.observation.json` — BTCUSDT，ts=2026-11-30 14:30 UTC 的完整 Observation v1（timeframes + levels/fib/round + positioning + cross_asset + regime + quality + params）。
- `samples/step2/BTCUSDT_20261130T143000Z.snapshot.md` — 同一 ts 的 Step2 文本快照（`scripts/snapshot.py --source observation` 输出；适合直接看/Step3 prompt 草稿）。
- `samples/step2/XAUTUSDT_20261130T143000Z.*` — XAUTUSDT 同一 ts（跨品种 peer 视角；大小/结构略有差异）。

重新生成（只读，不写数据根）：

```bash
DATA_ROOT=backtest python3 - <<'PY'
import json
from pathlib import Path
from src.pipeline.data import load_system_config
from src.pipeline.snapshot import render_snapshot
from src.stages.observation import build_observation_artifact
cfg = load_system_config(); ts = 1796052600000
for sym in ("BTCUSDT", "XAUTUSDT"):
    rec = build_observation_artifact(sym, ts, cfg, write=False)
    (Path("samples/step2") / f"{sym}_20261130T143000Z.observation.json").write_text(json.dumps(rec, ensure_ascii=False, indent=1) + "\n")
    sn = render_snapshot(sym, ts, cfg, source="observation")
    (Path("samples/step2") / f"{sym}_20261130T143000Z.snapshot.md").write_text(sn["observation_text"] + "\n")
PY
```

CLI 预览文本快照（不落盘图片）：

```bash
DATA_ROOT=backtest python3 scripts/snapshot.py BTC --ts 1796052600000 --source observation
DATA_ROOT=backtest python3 scripts/snapshot.py BTC --ts 1796052600000 --source raw
```

## Step 1 raw 样例路径（真实数据，不在 samples 复制）

- `backtest/BTCUSDT/history/15m.jsonl`、`backtest/BTCUSDT/history/1h.jsonl`（klines；11 字段）
- `backtest/BTCUSDT/history/derived/{open_interest,long_short_ratio,funding_rate}.jsonl`（旧根；新根会多 taker/top LS）
- `backtest/BTCUSDT/manifest.json`（profile/timeframes/grid 绑定）
- 校验/清单：`docs/notes/data-v1-manifest.json`、`docs/notes/data-inventory.md`
- 旧根缺失说明：`liquidations`（无公开 API，按缺失）；`taker_long_short_ratio`、`top_long_short_accounts`（新增项，旧根未采）。

## 文档

- Step2 设计/字段：`docs/notes/design-step2-observation.md`
- Snapshot：`docs/notes/snapshot-generator.md`
- 数据清单：`docs/notes/data-inventory.md`
- Step1 数据契约：`docs/notes/data-v1.md`
