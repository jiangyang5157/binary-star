#!/usr/bin/env python3
"""统计 v2 feature artifacts 的覆盖/字段（只读）。"""
from __future__ import annotations
import glob, json, statistics, sys
from pathlib import Path
ROOTS = [("/tmp/bs_15m_1h_v2", "15m_1h_v2", ["BTCUSDT", "XAUTUSDT"]),
         ("/tmp/bs_1h_4h_v2", "1h_4h_v2", ["BTCUSDT", "XAUTUSDT"])]
L = ["# Feature v2 构建/覆盖统计（P0/P1 落 feature，新 scheme；legacy 不动）", "",
     "> 2026-12-18 · `scripts/feature_v2_stats.py`；新 profile `15m_1h_v2` / `1h_4h_v2`（`key_era: profile`, `schema_version: 2`, derived lookbacks 30h/30h/168h）；数据根 `/tmp/bs_15m_1h_v2`、`/tmp/bs_1h_4h_v2`（raw history 复制自原 shadow）；legacy `15m_1h`/`1h_4h` 与旧键不动。", ""]
for root, pid, syms in ROOTS:
    for sym in syms:
        fs = glob.glob(f"{root}/{sym}/feature/*.json")
        n = len(fs)
        if not n:
            continue
        c = {"v2": 0, "flow": 0, "rv24": 0, "cvd8": 0, "oi": 0, "ls": 0, "fr": 0, "zones": [], "ns": 0, "nr": 0, "div": 0, "n": n}
        for f in fs:
            d = json.load(open(f)); v2 = ((d.get("features") or {}).get("v2")) or {}
            if v2: c["v2"] += 1
            fl = v2.get("flow") or {}
            if fl.get("available"): c["flow"] += 1
            if (fl.get("volatility") or {}).get("rv24") is not None: c["rv24"] += 1
            if (fl.get("taker") or {}).get("cvd_8") is not None: c["cvd8"] += 1
            if (fl.get("taker") or {}).get("divergence_8"): c["div"] += 1
            ds = v2.get("derived_series") or {}
            if (ds.get("oi") or {}).get("last") is not None: c["oi"] += 1
            if (ds.get("ls") or {}).get("last") is not None: c["ls"] += 1
            if (ds.get("funding") or {}).get("last") is not None: c["fr"] += 1
            vp = v2.get("vp") or {}
            ma = vp.get("macro") or {}
            c["zones"].append(len(ma.get("zones") or []))
            if ma.get("nearest_support"): c["ns"] += 1
            if ma.get("nearest_resistance"): c["nr"] += 1
        L += [f"## {pid} / {sym}（n={n}）", "",
              f"- v2 present {c['v2']/n*100:.0f}%；flow available {c['flow']/n*100:.0f}%；rv24 {c['rv24']/n*100:.0f}%；cvd_8 {c['cvd8']/n*100:.0f}%；divergence非空 {c['div']/n*100:.0f}%",
              f"- derived last OI/LS/funding：{c['oi']/n*100:.0f}%/{c['ls']/n*100:.0f}%/{c['fr']/n*100:.0f}%；macro zones 平均 {statistics.mean(c['zones']):.1f}；nearest support/resistance 覆盖 {c['ns']/n*100:.0f}%/{c['nr']/n*100:.0f}%", ""]
Path("docs/notes/exp-feature-v2.md").write_text("\n".join(L) + "\n", encoding="utf-8")
print("written")
