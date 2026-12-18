# samples/ — 可读样例（Step1 / Step2 / Snapshot charts）

> 这里是**样例输出**，不是数据根；数据根仍是 `backtest/`（旧参考数据，finalize 后重拉新根）。样例由当前代码只读生成。
> 时间基准：`ts=1796052600000` = **2026-11-30 15:30 UTC**（observation `as_of` = 15:45 UTC，最后一根已收盘 15m bar）；样例 tag `20261130T153000Z`。

## Step 2 Observation（JSON + 文本快照）

- `samples/step2/BTCUSDT_20261130T153000Z.observation.json` — BTCUSDT，ts=2026-11-30 15:30 UTC 的完整 Observation v1（timeframes + levels/fib/round + positioning + cross_asset + regime + quality + params；pretty 约 51KB，紧凑约 38KB）。
- `samples/step2/BTCUSDT_20261130T153000Z.snapshot.md` — 同一 ts 的 Step2 文本快照（`scripts/snapshot.py --source observation` 输出；适合直接看/Step3 prompt 草稿）。
- `samples/step2/XAUTUSDT_20261130T153000Z.*` — XAUTUSDT 同一 ts（跨品种 peer 视角；大小/结构略有差异）。

## Snapshot charts（overlay presets；仅 samples 参考，runtime 默认不落盘）

由 `render_snapshot(..., source="observation", render_png=True, preset=..., out_dir="samples/step2")` 生成；
overlays 来自 Observation（VP/POC/VAH/VAL、nearest S/R bands、Fib、round、prior-day、BOS/CHoCH、divergences；EMA/BB 曲线按同一 Observation params 从 raw 重算）；**不画空 liquidation heatmap / 旧 trendline**。

- `samples/step2/BTCUSDT_15m_20261130T153000Z_structure.png` — 默认结构图：K线+量+VP(POC/VAH/VAL+zones)+nearest S/R(1/边)+EMA8/21/55+BOS/CHoCH(≤2)。
- `samples/step2/BTCUSDT_15m_20261130T153000Z_volatility.png` — 波动图：VP+nearest S/R+Bollinger(20,2)+ATR/squeeze/vol stats（无 EMA）。
- `samples/step2/BTCUSDT_15m_20261130T153000Z_levels.png` — 水平图：VP+S/R top3/边+Fib retracements/extensions+round+prior-day（无 EMA/BB）。
- `samples/step2/BTCUSDT_15m_20261130T153000Z_events.png` — 事件图：VP+BOS/CHoCH/divergence markers（无满 levels）。
- `samples/step2/BTCUSDT_1h_20261130T153000Z_structure.png`、`samples/step2/XAUTUSDT_1h_20261130T153000Z_structure.png` — 1h 结构图对照。

> 图片不进入数据根/不持久化为 workflow 产物；这里只是 samples 参考。Step3/dashboard 需要时 runtime 临时生成（`--png` 默认临时目录，用完即弃）。
> `--source raw --png` 仍走旧 `chart.py`（mplfinance+VP自算+旧 trendline），保留给 legacy/对照；`--source observation --png` 才走新的 Observation overlay 渲染器。

重新生成（只读，不写数据根）：

```bash
DATA_ROOT=backtest python3 - <<'PY'
import json
from pathlib import Path
from src.pipeline.data import load_system_config
from src.pipeline.snapshot import render_snapshot
from src.stages.observation import build_observation_artifact
cfg = load_system_config(); ts = 1796052600000; tag = "20261130T153000Z"
for sym in ("BTCUSDT", "XAUTUSDT"):
    rec = build_observation_artifact(sym, ts, cfg, write=False)
    (Path("samples/step2") / f"{sym}_{tag}.observation.json").write_text(json.dumps(rec, ensure_ascii=False, indent=1) + "\n")
    sn = render_snapshot(sym, ts, cfg, source="observation")
    (Path("samples/step2") / f"{sym}_{tag}.snapshot.md").write_text(sn["observation_text"] + "\n")
for preset in ("structure", "volatility", "levels", "events"):
    render_snapshot("BTCUSDT", ts, cfg, source="observation", render_png=True, out_dir="samples/step2", preset=preset)
render_snapshot("XAUTUSDT", ts, cfg, source="observation", render_png=True, out_dir="samples/step2", preset="structure")
PY
```

CLI 预览文本快照（不落盘图片）：

```bash
DATA_ROOT=backtest python3 scripts/snapshot.py BTC --ts 1796052600000 --source observation
DATA_ROOT=backtest python3 scripts/snapshot.py BTC --ts 1796052600000 --source observation --png --preset volatility --out-dir /tmp/snap-demo
```

## Step 1 raw 样例路径（真实数据，不在 samples 复制）

- `backtest/BTCUSDT/history/15m.jsonl`、`backtest/BTCUSDT/history/1h.jsonl`（klines；11 字段）
- `backtest/BTCUSDT/history/derived/{open_interest,long_short_ratio,funding_rate}.jsonl`（旧根；新根会多 taker/top LS）
- `backtest/BTCUSDT/manifest.json`（profile/timeframes/grid 绑定）
- 校验/清单：`docs/notes/data-v1-manifest.json`、`docs/notes/data-inventory.md`
- 旧根缺失说明：`liquidations`（无公开 API，按缺失）；`taker_long_short_ratio`、`top_long_short_accounts`（新增项，旧根未采）。

## 文档

- Step2 设计/字段/选择性启发式配置：`docs/notes/design-step2-observation.md`
- Snapshot（文本 + overlay presets）：`docs/notes/snapshot-generator.md`
- 数据清单：`docs/notes/data-inventory.md`
- 一次性校准：`docs/notes/step2-calibration.md`
- Step1 数据契约：`docs/notes/data-v1.md`
