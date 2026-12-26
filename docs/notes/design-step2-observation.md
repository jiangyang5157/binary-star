# Step 2 — Observation v1（策略无关 / 方向无关的市场观测）

> **Historical spec（Step1/2 规格仍有效；2026-12-26 同步注）**：Step2 Observation 规格与当前实现一致，现作为 **Step2F TimesFM** 与 **Pure-LLM Strategy Engine**（[config/prompts/llm_strategy_v1.md](../../config/prompts/llm_strategy_v1.md)）的策略无关市场观测输入；文中涉及的旧 Step3 `observation_read`、snapshot generator（`scripts/snapshot.py`、`src/pipeline/snapshot.py`/`obs_chart.py`）、`stages/read.py` 与旧 `feature/distill` 已退役并删除。当前实际流程见 [`README.md`](../../README.md) 与 [current-workflows.md](current-workflows.md)；本文按 Step1/2 冻结规格保留。
>
> 新增的估算清算簇见 [design-liquidation-estimates.md](design-liquidation-estimates.md)。

> 状态：**Observation v1 已实现**（2026-12-18）。输入 = Step 1 raw（klines + derived）；输出 = 分组观测 JSON（`observation/<ts>_<key>.json`）。**不接 LLM、不做策略/方向判断、不生成订单**；Step 3 如何用（LLM 判方向/操作 or LLM 出 order）以后再说。旧 `feature`/`read`/`decision` 契约与 key 未改（冻结）；新 flow 在 Step 3 接入后切到 observation。

## 1. 目标与原则

- **只做观测**：把原始大量数据压缩成“有长期价值的市场事实”（指标、水平/带、结构、背离、持仓、状态），不替策略做决定。
- **可回放**：每个 observation 带 window hashes + 版本/config hash；raw 不重复存，回放用 Step 1 + window hash。
- **可扩展**：按维度分组；新指标加入对应组；配置驱动参数/阈值；版本化 key；不破坏旧 artifacts。
- **优雅存储**：内容寻址、不可变、自描述、无 NaN/Inf、JSON-safe、大小可控。

## 2. 决策（分析 → 推荐/采用）

1. **新 observation 独立于旧 feature/read（而不是改 distill.py/feature）**
   - 分析：旧 `distill.yaml`/`distill_version` 进入旧 feature/read/decision key；直接改会破坏冻结 artifacts 与 386+ tests；Step 2 需要新 schema/新分组，旧 v1/v2 只是研究前身。
   - 推荐/采用：新增 `config/observation.yaml`、`src/pipeline/observation/`、`src/stages/observation.py`、独立 artifact 目录 `observation/`、独立 key/version；**legacy `feature` 保留**，待 Step 3 接入后新 root 全 flow 改走 observation。
2. **JSON 分组：timeframe-first + 全局块（而不是 dimension-first 或全平铺）**
   - 分析：
     - 全平铺（`ema8`, `rsi14`, `vp_poc`…）指标一多就碰撞/难扩展，也没法表达 per-timeframe；
     - dimension-first（`trend.micro`/`trend.macro`）适合并排比较，但每个维度都要重复 micro/macro 层级，且 Step3 按 timeframe 阅读时要跳组；
     - timeframe-first（`timeframes.micro`、`timeframes.macro` 同一套 schema）+ 全局 `levels/positioning/regime/quality`：每个 timeframe 自包含、schema 复用、可直接按 `macro`/`micro` 展示；跨周期/全局信息只出现一次。
   - 推荐/采用：**timeframe-first**；每 timeframe 内按维度分组：`price / trend / momentum / volatility / volume / vp / divergences / patterns / events`；全局：`context / levels / positioning / regime / quality`。
3. **存什么值：原生水平 + 归一化指标 + 结构对象**
   - 分析：只存标量（RSI=39）丢掉结构（VP 带、swing、背离、事件）；存全 raw OHLC/全指标序列会重复 Step1 且体积爆炸；Step3/几何需要**真实价位**（S/R 带、POC/VAH/VAL、swing），跨品种/阈值需要**归一化**（ATR 距离、%、z、percentile、state/zone）。
   - 推荐/采用：原生价格水平 + 归一化值 + 状态/标签 + 结构/事件列表；**不复制 raw bars/完整指标序列**（需要时可按 window hashes 回放）；相关性/偏离等用摘要。
4. **存储格式：每 (symbol, ts) 一个内容寻址 JSON**
   - 分析：与现有 artifact 体系一致（不可变、按 ts 复用/审计）；比单一大 JSON/DB 易增量、易回溯、易并行；Step3 可按 ts/key 读取；JSONL/Parquet 合并表可后置（若分析需要）。
   - 推荐/采用：`<root>/<SYMBOL>/observation/<ts>_<key>.json`；key = `H("observation", symbol, ts, klines_hash, derived_full_hash, obs_version)`；`obs_version = schema + observation_config_hash(config + profile identity)`；旧 key 不变。`--no-write` 可只校验不落盘。
5. **配置：独立 `config/observation.yaml` + 可选 per-profile 覆盖**
   - 分析：不改 `distill.yaml` → 不改变旧 `distill_version`/旧 key；但 profile 差异（周期/窗口）仍需要可配；参数错误应早失败。
   - 推荐/采用：全局 `config/observation.yaml` → 可选 `config/timeframes/<id>/observation.yaml` 深合并；`config_validate.py` 校验所有 profile；配置 hash 进版本/key，并写入 artifact `params` 自描述。
6. **缺失/失败处理**
   - 核心窗口不足 → 不产 observation（skip）；可选 derived 缺失（旧根无 taker/top LS；liquidations 无公开 API）→ 对应 `available=false`/null + `quality.missing/warnings`，整体 `ok=true`；不阻塞。liquidations 明确记录“按缺失处理”。

## 3. JSON 结构（分组 / schema）

```
observation/v1
├─ schema / schema_version / key / stage / symbol / ts / created_at
├─ context             # as_of(收盘时刻), hour_utc, weekday, session(asia/europe/us/late), is_weekend, intervals, last_price, atr_micro/macro
├─ version             # obs_version, config_hash, profile, profile_hash, window_klines_hash, window_derived_hash, extra_derived_hash(=全量 derived hash)
├─ window              # micro/macro interval, bars, start_ms/end_ms（不重复 raw bars）
├─ timeframes
│  ├─ micro.{interval,bars,last_ts,available}
│  │  ├─ price          # 最后 bar OHLCV/quote/trades、return_1_pct、range_atr、gap_atr、clv、body/wick 比、wick_skew
│  │  ├─ trend          # ema{8,21,55,200}{value,dist_pct,dist_atr,slope_atr}、ema_stack、alignment、crosses{8x21,21x55,55x200}{state,bars_ago,last_cross_ts}、
│  │  │                 # adx{value,+di,-di,state,direction}、efficiency_ratio、linreg{slope,r2,direction}、
│  │  │                 # swings{structure:HH_HL|LH_LL|mixed, highs/lows[{ts,price,age_bars}], broke_last_high/low}、
│  │  │                 # market_structure{state,bias,last_bos,last_choch,events[{type:bos|choch|breakout,side,level,pivot_ts,break_ts,age_bars,close,context}]}
│  │  ├─ momentum       # rsi{7,14,21}{value,zone,slope_3,percentile}、macd{macd,signal,hist,state,cross,hist_percentile}、
│  │  │                 # stochastic{k,d,zone,state,k_slope_3}、kdj{k,d,j}、cci、williams_r、mfi、roc_pct{4,8,24}、stoch_rsi{k,d,zone,state,k_slope_3}
│  │  ├─ volatility     # atr{value,pct_of_price,percentile,z,change_5,baseline,expansion_index}、
│  │  │                 # bollinger{upper,mid,lower,width,width_pct,percent_b,bandwidth_percentile}、keltner、squeeze{ratio,state}、
│  │  │                 # donchian{upper,mid,lower,width_atr,position,broke_upper/lower}、realized_vol{24h,72h}、range_24h、state(normal/expanding/extreme/compressing)
│  │  ├─ volume         # volume{volume,quote_volume,trades,avg_trade_quote,ma{20,50},ratio_vs_ma,z,percentile,taker_buy_ratio,large_trade_z}、
│  │  │                 # cvd{ratio{4,8,24,48},state,net_quote_24}、obv{slope_norm,state,percentile}、cmf{value,zone}、
│  │  │                 # vwap{6h,24h,72h, utc_day, session}(roll/锚定；dist/state)、price_volume_corr_20
│  │  ├─ vp             # poc/vah/val、price_location(above_vah/in_va/below_val)、va_width_atr、dist_poc_atr、
│  │  │                 # hvn/lvn、zones[{type,low,high,center,width_atr,strength,volume_share,side,dist_atr,touches,holds,breaks,last_touch,role}]、
│  │  │                 # nearest_support/resistance、rolling_24h{current,prior,migration{poc_delta*,poc_direction,va_direction}}
│  │  ├─ divergences    # [{indicator:rsi|macd_hist|obv|cvd, side:bull|bear, kind:regular_*|hidden_*, price_pivots, osc_pivots, bars_between, age_bars, strength}]
│  │  ├─ patterns       # 最近 6 bar：doji/hammer/shooting_star/engulfing/inside/outside/marubozu/spinning_top/harami/tweezer/three_white_soldiers/three_black_crows/morning_star/evening_star（bars_ago/side/strength）
│  │  └─ events         # 最近 24 bar：bos/choch/breakout/ema_cross/macd_cross/rsi_threshold/donchian_break/volume_surge/divergence（bars_ago/ts/…）
│  └─ macro             # 同 micro schema
├─ levels               # price、atr_ref；support[] / resistance[] / at_price[]（按 dist_atr 排序，最多 8/边）：
│                       # {side,center,low,high,width_atr,dist_atr,dist_pct,sources,types,n_sources,strength,touches,holds,breaks,role,score}
│                       # nearest_support/resistance；prior_day{date,open,high,low,close,vwap,poc,vah,val}；
│                       # fibonacci{basis,swing_high/low,retracements,extensions,nearest}、round_numbers{steps,levels}；bands_total
├─ cross_asset          # peers[{symbol,available,peer_price,ratio,ratio_change_pct{24h,48h,72h,168h},ratio_percentile_168h,ratio_z_168h,
│                       #   correlation{micro{24h,48h},macro{24h,72h,168h}}{corr,beta,returns,relative_strength},
│                       #   beta{...},relative_strength_pct,lead_lag{best_lag,best_corr,interpretation},state}]
├─ positioning          # open_interest{value,delta_pct{1h,4h,24h},percentile_168h,z_168h,change_24h_pct}
│                       # long_short_ratio / taker_long_short_ratio / top_long_short_accounts{value,delta,z,pct,level,crowding}
│                       # funding_rate{last,mean_24h,sum_24h,percentile,z,state}；liquidations{available:false,reason}
│                       # oi_price_regime(long_buildup|short_buildup|short_covering|long_unwind|neutral|unavailable)、price_change_24h_pct
├─ regime               # flags{micro_*/macro_*/near_*/crowded_*/funding_*/oi_*/liquidation_data_missing/optional_derived_missing...}
│                       # cross_timeframe{trend_direction/alignment, momentum_direction/alignment, volatility_state/alignment, structure_location/alignment}
│                       # labels[]（人类可读标签，如 macro_trend_down / micro_squeeze / near_resistance / oi_price_short_buildup）
├─ quality              # ok, warnings[], missing[], derived{kind:available}, window{bars,start/end}, notes[]
└─ params               # 本次生效 observation 配置快照（自描述；便于回放/审计）
```

**示例（真实数据 BTCUSDT ts=1796052600000，截取）**：
```json
"trend": {"ema": {"8": {"value": 59002.05, "dist_atr": -0.329, "slope_atr": -0.135}, "55": {"value": 59517.71, "dist_atr": -1.718}, "200": {"value": 59633.26, "dist_atr": -2.029}},
          "ema_stack": "bearish", "alignment": "bearish_stack",
          "crosses": {"8x21": {"state": "bear", "bars_ago": 38}, "21x55": {"state": "bear", "bars_ago": 30}, "55x200": {"state": "bear", "bars_ago": 8}},
          "adx": {"value": 23.5, "state": "trending", "direction": "bear"}, "efficiency_ratio": -0.31},
"momentum": {"rsi": {"14": {"value": 39.41, "zone": "neutral", "percentile": 27.6}}, "macd": {"state": "bearish"}, "stochastic": {"zone": "neutral"}},
"volatility": {"atr": {"value": 371.24, "pct_of_price": 0.63, "percentile": 100.0, "expansion_index": 1.68}, "squeeze": {"ratio": 1.316, "state": "normal"}, "state": "expanding"},
"volume": {"cvd": {"ratio": {"4": -0.023, "8": -0.039, "24": -0.018, "48": -0.041}, "state": "neutral"}, "obv": {"state": "falling"}, "cmf": {"value": 0.012}},
"vp": {"poc": 59295.49, "vah": 60056.7, "val": 59035.57, "price_location": "below_val", "va_width_atr": 2.75, "zones": 3},
"divergences": [{"indicator": "obv", "kind": "hidden_bearish", "age_bars": 4}],
"patterns": [{"name": "bullish_engulfing", "bars_ago": 0}, {"name": "inside_bar", "bars_ago": 2}]
```
真实 sample：约 **27.4 KB/observation**，**~0.13 s/ts**（单次构建）；旧根缺失 taker/top LS → `quality.missing` 注明、对应 `available=false`；`liquidations` 固定缺失。

## 3.1 周期/配置关系（micro/macro 与 profile）

- **同一套 schema**：`timeframes.micro` 与 `timeframes.macro` 都走同一个 `build_timeframe()`，字段/公式完全一致；快照文本也是「macro 块 + micro 块 + 全局块（levels/positioning/cross/regime/quality）」。**不做两套设计**，LLM 看两周期时可直接并排比较。
- **默认参数共用**：`config/observation.yaml` 同时作用于 micro/macro。bar-based 指标（EMA/RSI/MACD/ATR/BB/Stoch/pivot lookback/形态窗口）用相同 **bar 数**，所以实际覆盖时间跨度不同（120 bar = 30h on 15m、120h=5d on 1h），这是“按各自周期结构看”的默认口径；time-based 项（VWAP 6/24/72h、realized vol 24/72h、rolling VP 24h、cross corr hours）按小时换算，两周期口径一致。
- **可按周期/按 profile 覆盖（已实现 + 测试）**：
  - 全局文件 `config/observation.yaml` → 可选 `config/timeframes/<id>/observation.yaml`（整份覆盖，影响该 profile 的 micro+macro）；
  - 可选顶层 `micro:` / `macro:` 覆盖块：只覆盖该 timeframe 的指标/结构/阈值参数（trend/momentum/volatility/volume/volume_profile/divergence/structure/patterns/events/thresholds）；该 timeframe 的 regime flags 阈值跟随 micro/macro thresholds；`levels`、`positioning`、`cross`、全局 near/crowding/funding/OI flags 与跨周期 alignment 仍用全局 base cfg；
  - 合并函数 `resolve_timeframe_config()`；`config_validate` 校验（覆盖类型/部分合并）；
  - 配置合并后进 `observation_config_hash` → 不同参数/不同 profile 生成不同 `obs_version`/key，不会混。
  - 示例（真实可用）：
    ```yaml
    # config/observation.yaml（或 config/timeframes/15m_1h/observation.yaml）
    micro:
      divergence: {lookback_bars: 90}
    macro:
      trend: {swing_lookback: 240}
      divergence: {lookback_bars: 180, max_age_bars: 18}
    ```
  - 测试：`test_per_timeframe_override_scope_and_thresholds`（micro RSI7 vs macro 默认 7/14/21；micro volume_surge 阈值生效、macro 999 不触发；非法覆盖类型报错）、`test_history_cache_and_batch_workers`（覆盖改变 obs key）。
- **建议**：默认先共用一个参数集（公式/统计口径一致、便于对比/校准）；只有样本发现某周期尺度不合适时（例如 4h macro 的 swing/divergence lookback 需要更长）再加 `micro:/macro:` 覆盖，不预先分叉。
- profile 决定 micro/macro 的 interval/window bar 数（如 15m_1h=240/336；1h_4h=240/210），observation 自动适配；不同 profile 需独立数据根（Step1 manifest 绑定）。

## 3.2 批处理：缓存 + 多进程并行（`HistoryCache` + `--workers`）

- **背景**：单 ts 构建需读全量 derived（OI/LS/taker/top/funding，几千行）+ peer raw；逐 ts 重读会慢（旧：~0.19–0.25s/ts → 1416 ts ≈ 5–6 分钟/品种）。
- **缓存**：`HistoryCache`（`store/history.py`）一次 run 内按 (symbol, interval/kind) 读入全量 raw/derived 并排序，之后按 `(start_ms,end_ms)` 切片；`window_at(..., cache=cache)`/observation 的 derived/peer 都走同一缓存；与磁盘 loader 逐字段一致（有测试）；**生命周期仅本次 run**，不跨 run（避免 raw 更新后陈旧）；内存 ~几 MB。
- **并行**：`run(..., workers=N)` 在 ts 数足够（≥ max(2N,6)）且 POSIX 时用 **fork 进程池**（每进程加载一次缓存后顺序处理一段 ts）；小批量/非 POSIX 自动退回单进程（缓存仍生效）；单个 ts 异常计入 `failed/errors` 不拖垮全批；worker 输出与单 ts 完全一致（有测试；created_at 除外）。
- **实测**（真实参考根 BTC 24 ts，只读/不写）：
  - 旧路径（无缓存，逐 ts 重读）：~4.5 s；
  - 新缓存、workers=1：**2.57 s**（~107 ms/ts）；
  - workers=2（process）：**1.33 s**（~55 ms/ts）；
  - workers=4（process）：**0.72 s**（~30 ms/ts）；
  - 1416 ts 投影：单进程 ~2.5 min → 4 进程 ~40–60 s（另加启动/磁盘写）。
- **CLI**：`python3 -m src.stages.observation BTC --from ... --to ... --workers 4`；默认 workers=4（小批量自动单进程）；单 ts 实时路径仍为 ~0.13–0.25 s。
- 说明：线程池未采用（pandas/numpy CPU 计算受 GIL 限制，实测无加速）；进程池需 fork，Windows 环境会自动退回单进程。

## 4. 指标目录（v1 已实现）

| 组 | 指标（策略无关） |
|---|---|
| price | 最后 OHLCV、quote_volume、trades、1-bar return、range_atr、gap_atr、CLV、body/wick 比、wick_skew |
| trend | **EMA 8/21/55/200**（值/距价 ATR/%/斜率 ATR）、EMA stack/alignment、EMA 交叉 8×21 / 21×55 / 55×200（方向/bar 龄/ts）、ADX(14)+DI、Efficiency Ratio(20)、线性回归(50) 斜率/R²、swing 高低点与 HH/HL/LH/LL、突破最近 swing、**显式 BOS / CHoCH / breakout 事件**（pivot+结构上下文；market_structure + events） |
| momentum | **RSI 7/14/21**（值/超买超卖区/3-bar 斜率/percentile）、**MACD**(12,26,9 值/signal/hist/状态/交叉/perc)、**Stochastic**(14,3,3 K/D/区/交叉)、**Stoch RSI**(14/14/3/3 K/D/区/状态)、KDJ(9,3,3)、CCI(20)、Williams %R(14)、MFI(14)、ROC 4/8/24 |
| volatility | ATR(14)（值/%/perc/z/5-bar 变化/基线/expansion）、Bollinger(20,2)（上下轨/width/%B/带宽 perc）、Keltner(20,1.5)、Squeeze(bb/kc)、Donchian(20)（位置/突破）、Realized vol 24h/72h、24h range/位置、状态 normal/expanding/extreme/compressing |
| volume | volume/quote/trades/avg trade size、MA20/50、vol ratio/z/percentile、taker buy ratio、large trade z、**CVD 4/8/24/48** + 24h net、OBV 斜率/状态、CMF(20)、**VWAP 6h/24h/72h + UTC-day VWAP + session VWAP（asia/europe/us/late）**（距价 ATR/%）、price-volume corr(20) |
| volume_profile | POC/VAH/VAL、price_location、VA width、dist POC、HVN/LVN、**zones**（HVN/LVN 带：边界/宽度/强度/volume_share/距价/touches/holds/breaks/role）、nearest S/R、**rolling 24h 当前 vs 前 24h VP 迁移**；全局 **prior-day**（前 UTC 日 OHLC+POC/VAH/VAL） |
| levels | 由 micro/macro VP zones + swing 高低点 + prior-day H/L/POC/VAH/VAL + **Fib 回撤/扩展位** + **整数关口（按价格量级 1000/500/100…）** 合并的**支撑/阻力带**（ATR 合并/多源合流评分/距离/触碰/守住/突破/broken support/resistance 角色）；按距离排序；nearest；dedicated `fibonacci`/`round_numbers` |
| divergences | **RSI14 / MACD hist / OBV / CVD 累计** 的 regular/hidden bull/bear 背离（最近两个 swing；pivot/最小间隔/最大龄/强度/两 pivot 详情） |
| patterns | doji、hammer、shooting star、bullish/bearish engulfing、inside/outside bar、marubozu、spinning top、bullish/bearish harami、tweezer、three_white_soldiers/three_black_crows、morning/evening star（最近 6 bar） |
| events | EMA cross、MACD cross、RSI 70/30 穿越、Donchian 突破、volume surge、divergence（最近 24 bar） |
| positioning | OI（值、1/4/24h delta、168h 分位/z）、LS 账户比、taker LS、top LS 账户比（同统计 + crowding）、funding（last/24h mean/sum/168h 分位/z/state）、**OI×price 24h 状态**、liquidations 缺失标记 |
| regime | 每 tf 状态（trend up/down/range/strong、squeeze/expanding/high_vol/low_vol、overbought/oversold、volume surge、bull/bear flow、divergence、breakout、ADX/ER）、全局 near S/R、crowding、funding、OI regime、**cross-timeframe alignment**、labels |
| context | as_of、UTC hour/weekday、session（asia/europe/us/late）、is_weekend、intervals、last price、ATR micro/macro |
| cross_asset | **BTC↔XAUT**：比值（self/peer）+ 24/48/72/168h 变化/168h 分位/z；micro corr 24/48h、macro corr 24/72/168h、beta、相对强弱、lead-lag（±3 bars；peer_leads/self_leads/synchronous）；state |

**明确不做**：策略参数/阈值决策、方向/交易建议、entry/SL/TP、订单、LLM、跨品种相关（raw_v1 只有 BTC/XAUT）、orderbook/逐笔（Step1 未采集；klines 的 taker-buy 聚合用于 CVD）、清算（无公开数据）。

## 5. 存储、版本与运行

- 文件：`<data_root>/<SYMBOL>/observation/<UTC ts>_<key>.json`（如 `observation/20261130T153000Z_<12hex>.json`）；不可变；旧 `feature/` 不动。
- Key：`H("observation", symbol, ts, window_klines_hash, window_derived_hash, derived_full_hash, obs_version)`；`obs_version = "1-" + observation_config_hash`（config + profile identity）；`derived_full_hash` 覆盖全量 derived（切 `window_at` 的短 lookback 不足以算 OI/LS/funding 的 delta/z/pct）。
- 配置：`config/observation.yaml`（全局默认；所有参数在文件内）+ 可选 `config/timeframes/<id>/observation.yaml`（覆盖）；`config_validate.py` 校验各 profile；artifact `params` 存生效配置快照。
- 命令：
  ```bash
  # 单 ts 构建（只校验不落盘）：新 env/CLI 命名
  DATA_ROOT=backtest python3 -m src.stages.observation BTC --ts 2026-11-30T15:30:00Z --no-write
  # 窗口/全量（写 observation/；不调用 LLM）
  DATA_ROOT=backtest python3 -m src.stages.observation BTC --from 2026-11-16 --to 2026-12-15
  # 切换周期/数据根
  python3 -m src.stages.observation BTC --timeframe 15m_1h --data-root backtest --ts ...
  ```
- 性能：单 ts 约 0.25 s（含 336 macro + 240 micro 指标 + VP + 全量 derived + peer 跨品种读；跨品种关闭/无 peer 时约 0.13 s）；**批处理缓存+多进程已实现**：24 ts 实测 2.57s(1 worker)/1.33s(2)/0.72s(4)，见 §3.2。样本 **33.7–36.1 KB/ts**（最新配置含选择性旋钮；cross_asset 约 2KB；见 `data-inventory.md`）；40d×30m ≈ 1416 ts → 约 46.6–50.0MB/symbol（投影）。
- 测试：`tests/unit/test_obs_indicators.py`（新指标/背离）、`tests/unit/test_observation.py`（结构/分组/levels/positioning/质量/key/幂等/配置版本/round-trip）；全量 **393 passed**；`config_validate` 0 err/0 warn（含四 profile observation 校验）。

## 6. Step 3 接口（先约定、不实现）

- Step 3 可按 `(symbol, ts)` 读 `observation`（或直接读 JSON），取所需组；Step3 的 prompt/decision 不直接依赖 `feature`；旧 `read`/`decision` 暂留（冻结/历史）。
- 不预判 Step3 形态：observation 同时服务“LLM 读结构化观测”和“本地确定性规则/几何”两种消费；真实价位+ATR/百分比归一化+状态标签都在。
- 后续若 Step3 需要时间序列（如指标轨迹/多 bar 演化），优先在 Step3/分析层按 `window hashes` 回放，或后续加可选 `series` 块；v1 不复制 raw/全序列。

## 7. 自评与 residual（9.5/10）

已达成：策略/方向无关；EMA8/21/55/200、RSI7/14/21、MACD/Stoch/StochRSI/KDJ/CCI/WR/MFI/ROC、ADX/ER/linreg、ATR/BB/KC/Donchian/RV/squeeze、量能/CVD/OBV/CMF/VWAP（rolling+UTC-day+session）、VP/zones/rolling/prior-day（含 VWAP）、S/R 带合流、Fib/整数关口、BOS/CHoCH、四类背离、更多 K 线形态、事件、持仓/funding/OI-price、regime/cross、context/quality、**跨品种相关/比值/相对强弱/lead-lag**；分组与存储/key/配置/测试/文档齐备；不改旧 key；snapshot generator（按需、不持久化图）已提供。

到 10/10 的候选（按需）：
1. ~~bulk 构建优化~~（已实现：HistoryCache + fork 进程池 + `--workers`；24 ts 实测 0.72s@4；1416 ts 投影 ~40–60s；后续若需可在全量跑时再确认内存/磁盘/失败重试）。
2. 可选 `series`/多 bar 演化块 + 压缩/索引（若 Step3 需要轨迹）。
3. ~~session VWAP / Stoch RSI / Fib / round / BOS-CHoCH / more patterns / 跨品种~~（已实现；见上）；**选择性启发式配置化**（§3.3）与 **Observation overlay charts** 已实现；可继续：跨品种 lead-lag 多窗口、更多形态、round/Fib 权重校准（full flow 后）。
4. 校准：用已知 chart/参考库核对 EMA/RSI/ADX/VP 数值；参数/阈值调优（先由 Step3/研究反馈驱动）。
5. 旧 `distill.py`/`feature` 与 v2 研究代码在 Step3 接入后归档/清理。

## 3.3 选择性启发式配置化（已实现；不是“全部配置化”）

原则：**可调的量/阈值/权重进 config；算法语义留在代码**（避免配置爆炸与不可推理）。

| 配置项（`config/observation.yaml`） | 对应启发式 | 默认/说明 |
|---|---|---|
| `levels.weights.*` | level 合并评分权重：vp_base/vp_strength/vp_touch/prior_day/prior_vp/fib/fib_ext/round_major/round_minor/swing/source_bonus | 默认等于此前硬编码值（行为不变）；`_merge` 加成用 `source_bonus` |
| `volume_profile.touch_bars` | 区带触碰回看 bars | `null`=auto（micro 120 / macro 60，保持原行为）；可按 tf 覆盖为正整数 |
| `levels.fibonacci.basis` | Fib 回撤方向 | `auto`（最近 swing high/low 谁更近）/`up`/`down`（强制） |
| `levels.round_numbers.tiers` | 整数关口按价格量级选 major/minor 步长 | 默认 10000→1000/500、1000→100/50、100→10/5、10→1/0.5、0→0.1/0.05 |
| `patterns.thresholds.*` | 形态阈值：doji_body_ratio、hammer_wick_ratio/body_mult、shooting_body_mult、marubozu_body_ratio、spinning_body_max/wick_min、harami_body_ratio、tweezer_tol_ratio、star_body_ratio | 默认等于此前硬编码值 |
| `cross.state_corr_high/medium` | cross state 相关阈值 | 默认 0.7 / 0.4（`0<medium<high<=1`） |

**保留在代码的算法/语义（不配置）**：BOS/CHoCH 上下文判定、pivot 右确认、Fib auto 算法（只暴露 basis 覆盖）、zone touch/hold/break 与 role 判定、level 合并算法、K 线形态定义本身、cross 比值/corr/beta/lead-lag 计算与 lead-lag 判定、level band 合并的 `merge_atr` 逻辑（参数本身已配置）。`validate_observation_config` 对上述旋钮做类型/范围校验；测试见 `test_selective_heuristic_knobs`（fib basis/weights、round tiers、pattern 阈值、cross state、非法值报错）。

## 8. Snapshot generator（Observation → runtime overlay PNG；不保存图片；无文本 digest）

- 模块 `src/pipeline/snapshot.py` + `src/pipeline/obs_chart.py` + CLI `scripts/snapshot.py`；详情 `docs/notes/snapshot-generator.md`。
- **`render_snapshot(symbol, ts, cfg=None, render_png=False, out_dir=None, write_observation=False, obs_cfg=None, preset="structure")`**：
  - 只消费 Step2 Observation（读已有/内存构建；默认不写 artifact；`write_observation=True` 才落）；
  - `render_png=True` → `obs_chart.py` 渲染两周期 overlay PNG：**structure（默认：VP+nearest S/R+EMA8/21/55+BOS/CHoCH≤2）** / volatility（VP+BB+ATR/squeeze）/ levels（VP+S/R top3+Fib+round+prior-day）/ events（VP+BOS/CHoCH/divergence≤2）；
  - 返回 JSON metadata：`available, symbol, ts, preset, observation_key, observation_built, png, png_dir, ephemeral, notes`；**无 text 字段**；
  - **默认不落盘图片**（临时目录或显式 out_dir，用完即弃；不写数据根）。
- **文本 digest 已删除**：`observation_digest` / `_tf_digest` / `snapshot.md` / `source=raw` 文本全景入口全部移除；新版本不生成/不使用（Step3 默认 = **Observation JSON + 两周期 PNG**）。旧 `chart.py`/`render_snapshots`/`render_text_snapshots` 保留给 legacy `stages/read.py`，不属于新 snapshot。
- **旧图元素替换**：K线/量来自 raw；VP/S/R/Fib/round/prior-day/BOS/divergences 来自 Observation；EMA/BB 按 Observation params 从 raw 重算；不再画空 liquidation heatmap / 旧 trendline；右轴标签外置防重叠；当前 structure 参考图见 `docs/notes/evidence/step2-structure/`（旧 samples 已清理）。
- Step3 LLM runtime / dashboard 按需调用；旧 `read` 流程（`stages/read.py`）保持原逻辑。

## 8.1 周期/快照设计补充（回答「不同周期快照区别/一起用」）

- Observation：共享 schema、共享默认参数；可按 profile / 按 `micro:` `macro:` 覆盖（见 §3.1）；memo：micro/macro 同一公式但 bar 数相同→时间跨度不同，time-based 项口径一致。
- Snapshot：只消费 Observation；`--png` 按 profile 渲染两张 overlay 图（macro/micro，preset：structure/volatility/levels/events），同一 visual 配置；**默认不落盘**；**无文本 digest**（已删除，Step3 默认 JSON+PNG）。不同 profile 的 snapshot 由 active profile 决定（数据根/interval/window）。
- 若未来希望「同一图/同一 prompt 对比不同周期」，用 profile 切换/不同数据根各生成一份即可，不混跑。

## 9. 文件地图

- `config/observation.yaml` — 参数/阈值默认（每 profile 可覆盖）。
- `src/pipeline/indicators.py` — 新增 MACD/Stoch/ADX/CCI/WR/MFI/OBV/CMF/VWAP/Donchian/linreg/percentile/z/pivots（原函数未改）。
- `src/pipeline/observation/` — `config.py`（加载/hash/校验）、`vp.py`（VP/zones/rolling/prior-day）、`divergence.py`、`timeframe.py`（单周期指标/事件/形态）、`levels.py`（S/R 带合并）、`positioning.py`（derived/OI-price）、`regime.py`（flags/cross/labels）、`builder.py`（组装/quality/clean）。
- `src/stages/observation.py` — Stage 2 observation CLI/artifact（`--timeframe/--data-root/--ts/--all/--no-write/--workers/--force`）；`build_one`/`run` 缓存+并行；`HistoryCache` 在 `store/history.py`。
- `src/pipeline/observation/cross.py` — 跨品种（比值/相关/beta/相对强弱/lead-lag）；`scripts/snapshot.py` — 按需 snapshot CLI（JSON metadata + overlay PNG；无文本 digest）；`src/pipeline/obs_chart.py` — Observation overlay PNG（presets；runtime）。
- `src/store/{keys,paths,artifacts}.py` — observation key/dir/artifact 注册（旧 key 不变）。
- `tests/unit/test_obs_indicators.py`、`tests/unit/test_observation.py`。
- 数据清单：`scripts/data_inventory.py` → `docs/notes/data-inventory.md`。
