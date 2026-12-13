# UI UX Pro Max 对照版（reference only）

这**不是**项目的设计稿，而是把 [UI UX Pro Max](https://uupm.cc) 生成器针对
`internal trading operations dashboard` 给出的设计系统，套用到我们 v1 稿的同一套
内容上，用于**视觉体系对比**。

## 生成命令

```bash
cd /Users/yangjiang/workspace/ui-ux-pro-max-skill
python3 src/ui-ux-pro-max/scripts/search.py "internal trading operations dashboard" \
  --design-system --density 8 --motion 3 --variance 4 -f markdown
```

## 生成器给出的设计系统

| 维度 | 值 |
|---|---|
| Pattern | App Shell（Sidebar + Filterable Data Table + Detail Panel） |
| Style | Dark Mode (OLED) |
| Background / Card / Border | `#020617` / `#0E1223` / `#334155` |
| Primary / Secondary | `#0F172A` / `#1E293B` |
| Accent (CTA) | `#22C55E`（绿） |
| Destructive | `#EF4444` |
| Foreground / Muted fg | `#F8FAFC` / `#94A3B8` |
| Ring | `#FFFFFF` |
| Typography | Fira Code（标题）+ Fira Sans（正文） |
| Effects | Minimal glow（`text-shadow: 0 0 10px`）、低白发射、可见焦点 |
| Dials | Variance 4/10 · Motion 3/10 · Density 8/10 |

> 该调色板没有 "warning" 角色，本对照版自行补了 `#F59E0B` 并标注为扩展。

## 与我们的 v1 设计的差异

| 维度 | uupm 对照版 | 我们的 v1 稿 | 取舍 |
|---|---|---|---|
| 背景 | OLED 近黑 `#020617` | `#0b0f16`（更柔和） | 否决 uupm：长时间盯盘用纯黑对比过硬 |
| 强调色 | 绿色 `#22C55E` 作 CTA/强调 | 金色 `#d4a348` 作品牌色 | 否决 uupm：交易语境里绿=涨，作通用强调会误读 |
| 字体 | Fira Code / Fira Sans | Inter / 等宽数字 | 否决 uupm：Inter 的 UI 可读性更稳 |
| 发光 | 强调元素带 glow | 无 glow，用边框/色块分层 | 否决 uupm：glow 在密集看板里制造噪声 |
| 密度 | density 8（更紧） | 中等密度（14px 基数） | 部分吸收：表格/状态条已偏紧 |
| 外壳 | App Shell（侧栏） | 左侧栏 App Shell | **采纳** |
| 角色令牌 | primary/card/muted/border/ring | 同结构 | **采纳** |
| 焦点环 | `--color-ring` + 可见焦点 | `--ring` + `:focus-visible` | **采纳** |
| 图表 a11y | 实心/空心蜡烛、OHLC 表降级 | 写入设计稿 §5.1.1 | **采纳** |

## 如何查看

直接双击 `overview.html`（纯静态，不依赖服务端；字体走 Google Fonts，离线时回落到系统字体）。

对比对象：`../overview.html`（我们的 v1 稿）。
