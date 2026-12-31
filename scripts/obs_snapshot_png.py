#!/usr/bin/env python3
"""Render a readable Observation snapshot PNG (macro VP + micro structure).

This is a research/visualization helper, not a trading signal. It draws:
- 1h macro panel (336 bars): macro VP POC/VAH/VAL band, HVN/LVN, prior-day VA, EMA21/55/200, 1h swings.
- 15m micro panel (240 bars): macro VP levels + prior-day levels, nearest S/R bands, EMA21/55/200.
- volume strip + a compact state footer (regime/RSI/CVD/vol/VP levels/SR bands).
"""
from __future__ import annotations

import argparse
import datetime as _dt
import glob
import json
import os
from pathlib import Path

os.environ.setdefault("MPLCONFIGDIR", "/tmp/bs-mplcache")
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.patches import Rectangle

import sys
import copy
import yaml
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from src.pipeline.data import load_system_config
from src.store.history import load_klines
from src.pipeline.observation.vp import vp_snapshot

GREEN = "#1a9c5e"; RED = "#d24b4b"; INK = "#17212b"; MUTED = "#697586"
POC = "#1f6fb2"; VAH = "#2b8a5a"; VAL = "#2b8a5a"; HVN = "#d98b2b"; LVN = "#8b63c7"
PD = "#8a96a8"; SW = "#6f7e91"


def _fmt_ts(ms: int) -> str:
    return _dt.datetime.fromtimestamp(ms / 1000, _dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def _nice_date(i: int, bars: list[dict], macro: bool) -> str:
    t = _dt.datetime.fromtimestamp(int(bars[i]["open_time"]) / 1000, _dt.timezone.utc)
    return t.strftime("%m-%d") if macro else t.strftime("%m-%d %H:%M")


def _candles(ax, bars, width=0.62):
    for i, b in enumerate(bars):
        o, h, l, c = float(b["open"]), float(b["high"]), float(b["low"]), float(b["close"])
        col = GREEN if c >= o else RED
        ax.vlines(i, l, h, color=col, linewidth=0.7, zorder=2)
        ax.add_patch(Rectangle((i - width / 2, min(o, c)), width, max(abs(c - o), 1e-9),
                               facecolor=col, edgecolor=col, linewidth=0.45, zorder=2))


def _ema(vals, span):
    return pd.Series(vals, dtype=float).ewm(span=span, adjust=False).mean().to_numpy()


def _h(ax, value, color, ls="-", lw=1.0, alpha=0.9, z=3):
    if value is None or not np.isfinite(value):
        return
    ax.axhline(float(value), color=color, linestyle=ls, linewidth=lw, alpha=alpha, zorder=z)


def _label_right(ax, value, text, color=INK, fontsize=7.5, bold=False):
    if value is None or not np.isfinite(value):
        return
    ax.text(1.008, float(value), text, transform=ax.get_yaxis_transform(), color=color,
            fontsize=fontsize, va="center", ha="left", fontweight=("bold" if bold else "normal"),
            clip_on=False)


def _macro_tune(obs, macro, va_ratio=None):
    """Recompute macro VP from raw macro bars with the chart's VA ratio (default: observation.yaml)."""
    try:
        base = yaml.safe_load((ROOT / "config" / "observation.yaml").read_text()).get("volume_profile") or {}
    except Exception:
        base = {}
    vcfg = dict(base)
    if va_ratio is not None:
        vcfg["value_area_ratio"] = float(va_ratio)
    vcfg.setdefault("value_area_ratio", 0.84)
    snap = vp_snapshot(macro, {"volume_profile": vcfg}, price=float(obs["timeframes"]["macro"]["price"]["close"]))
    o = copy.deepcopy(obs)
    vp = dict((o["timeframes"].get("macro") or {}).get("vp") or {})
    vp.update({k: snap.get(k) for k in ("poc", "vah", "val", "va_width_atr", "price_location", "hvn", "lvn", "zones") if snap.get(k) is not None})
    o["timeframes"]["macro"]["vp"] = vp
    o["_va_ratio"] = float(vcfg["value_area_ratio"])
    return o


def _draw_macro(ax, obs, macro):
    ma = obs["timeframes"]["macro"]; vp = ma.get("vp") or {}; lv = obs.get("levels") or {}
    _candles(ax, macro)
    closes = [float(b["close"]) for b in macro]
    for span, col in ((21, "#4c78a8"), (55, "#f0a23a"), (200, "#8e6bbf")):
        e = _ema(closes, span)
        ax.plot(range(len(e)), e, color=col, lw=1.0, alpha=0.9, label=f"EMA{span}", zorder=3)
    poc, vah, val = vp.get("poc"), vp.get("vah"), vp.get("val")
    if vah is not None and val is not None:
        ax.axhspan(float(val), float(vah), color="#9ecae1", alpha=0.12, zorder=0)
    _h(ax, vah, VAH, "-", 1.1); _h(ax, val, VAL, "-", 1.1); _h(ax, poc, POC, "--", 1.2)
    _label_right(ax, vah, f"VAH {vah:,.1f}", VAH, 8, True)
    _label_right(ax, val, f"VAL {val:,.1f}", VAL, 8, True)
    _label_right(ax, poc, f"POC {poc:,.1f}", POC, 8, True)
    for node in (vp.get("hvn") or []):
        p = node.get("price")
        if p:
            _h(ax, p, HVN, ":", 0.9, 0.7)
    for node in (vp.get("lvn") or []):
        p = node.get("price")
        if p:
            _h(ax, p, LVN, ":", 0.8, 0.55)
    pd_ = lv.get("prior_day") or {}
    for k, col in (("poc", PD), ("vah", PD), ("val", PD)):
        if pd_.get(k):
            _h(ax, pd_[k], col, (0, (2, 2)), 0.8, 0.7)
    # 1h swings
    sw = (ma.get("trend") or {}).get("swings") or {}
    sw_t = {int(x["ts"]): ("high", float(x["price"])) for x in (sw.get("highs") or [])}
    sw_t.update({int(x["ts"]): ("low", float(x["price"])) for x in (sw.get("lows") or [])})
    for i, b in enumerate(macro):
        if int(b["open_time"]) in sw_t:
            kind, p = sw_t[int(b["open_time"])]
            ax.scatter([i], [p], marker=("v" if kind == "high" else "^"), s=30,
                       color=SW, edgecolor="white", linewidth=0.5, zorder=5, alpha=0.9)
    price = float(ma["price"]["close"])
    ax.axhline(price, color=INK, lw=0.75, ls=":", alpha=0.7)
    _label_right(ax, price, f"now {price:,.1f}", INK, 8, True)
    ax.set_ylabel("Price (USDT)", color=MUTED)
    ax.set_title("1h MACRO  ·  VP terrain 336×1h (14d)  ·  snapshot VP "
                 f"(VA {obs.get('_va_ratio', 84)*100:.0f}%)  ·  "
                 f"VA width {vp.get('va_width_atr','—')} ATR", loc="left", fontsize=10.5, color=INK, pad=9)
    ax.grid(axis="y", color="#e5e9ef", lw=0.6, zorder=0)
    ax.set_xlim(-1, len(macro))
    ticks = list(range(0, len(macro), max(1, len(macro) // 8)))
    ax.set_xticks(ticks); ax.set_xticklabels([_nice_date(i, macro, True) for i in ticks], fontsize=7.5)
    ax.tick_params(axis="y", labelsize=7.5, colors=MUTED)
    ax.legend(loc="upper left", fontsize=7, frameon=False, ncol=3)


def _draw_micro(ax, obs, micro):
    mi = obs["timeframes"]["micro"]; mv = mi.get("vp") or {}; ma = obs["timeframes"]["macro"]; mv_macro = ma.get("vp") or {}
    lv = obs.get("levels") or {}
    _candles(ax, micro)
    closes = [float(b["close"]) for b in micro]
    for span, col in ((21, "#4c78a8"), (55, "#f0a23a"), (200, "#8e6bbf")):
        e = _ema(closes, span)
        ax.plot(range(len(e)), e, color=col, lw=1.0, alpha=0.9, label=f"EMA{span}", zorder=3)
    # macro VP levels over the micro window
    for k, col, tag in (("poc", POC, "macro POC"), ("vah", VAH, "macro VAH"), ("val", VAL, "macro VAL")):
        v = mv_macro.get(k)
        _h(ax, v, col, "--" if k == "poc" else "-", 1.05, 0.9)
        _label_right(ax, v, f"{tag} {v:,.1f}", col, 8, True)
    for node in (mv_macro.get("hvn") or [])[:2]:
        _h(ax, node.get("price"), HVN, ":", 0.8, 0.55)
    for node in (mv_macro.get("lvn") or [])[:2]:
        _h(ax, node.get("price"), LVN, ":", 0.8, 0.45)
    pd_ = lv.get("prior_day") or {}
    for k, tag in (("poc", "PD POC"), ("vah", "PD VAH"), ("val", "PD VAL")):
        if pd_.get(k):
            _h(ax, pd_[k], PD, (0, (2, 2)), 0.8, 0.75)
    # nearest S/R bands from observation levels
    for side, color, tag in (("support", "#2e8b57", "S"), ("resistance", "#c0392b", "R")):
        arr = lv.get(side) or []
        for j, z in enumerate(arr[:3]):
            lo, hi, c = z.get("low"), z.get("high"), z.get("center")
            if lo is not None and hi is not None:
                ax.axhspan(float(lo), float(hi), color=color, alpha=0.08, zorder=0)
                if c is not None:
                    ax.axhline(float(c), color=color, lw=0.65, ls=":", alpha=0.65, zorder=1)
    price = float(mi["price"]["close"])
    ax.axhline(price, color=INK, lw=0.8, ls=":", alpha=0.75)
    _label_right(ax, price, f"now {price:,.1f}", INK, 8, True)
    ax.set_ylabel("Price (USDT)", color=MUTED)
    ax.set_title("15m MICRO  ·  240 bars (60h)  ·  macro VP levels overlaid  ·  nearest S/R shaded (top 3 each)", loc="left", fontsize=11, color=INK, pad=7)
    ax.grid(axis="y", color="#e5e9ef", lw=0.6, zorder=0)
    ax.set_xlim(-1, len(micro))
    ticks = list(range(0, len(micro), max(1, len(micro) // 8)))
    ax.set_xticks(ticks); ax.set_xticklabels([_nice_date(i, micro, False) for i in ticks], fontsize=7.2)
    ax.tick_params(axis="y", labelsize=7.5, colors=MUTED)
    ax.legend(loc="upper left", fontsize=7, frameon=False, ncol=3)


def _draw_volume(ax, micro):
    vols = [float(b.get("volume", 0)) for b in micro]
    cols = [GREEN if float(b["close"]) >= float(b["open"]) else RED for b in micro]
    ax.bar(range(len(vols)), vols, color=cols, alpha=0.55, width=0.75)
    ma = pd.Series(vols).rolling(20).mean().to_numpy()
    ax.plot(range(len(vols)), ma, color="#f0a23a", lw=0.9, alpha=0.9)
    ax.set_ylabel("Vol", color=MUTED, fontsize=8)
    ax.grid(axis="y", color="#e5e9ef", lw=0.5)
    ax.set_xlim(-1, len(vols)); ax.tick_params(axis="both", labelsize=7, colors=MUTED)
    ax.set_xticks([])


def _footer(obs):
    ma = obs["timeframes"]["macro"]; mi = obs["timeframes"]["micro"]; lv = obs.get("levels") or {}
    vp = ma.get("vp") or {}; mv = mi.get("volume") or {}; mtr = ma.get("trend") or {}; mt = mi.get("trend") or {}
    adx = (mtr.get("adx") or {}); rsi = ((mi.get("momentum") or {}).get("rsi") or {}).get("14", {}); cvd = (mv.get("cvd") or {})
    vol = (mv.get("volume") or {}); ema = mt.get("ema") or {}
    pd_ = lv.get("prior_day") or {}; ns = lv.get("nearest_support") or {}; nr = lv.get("nearest_resistance") or {}
    def f(x, nd=1):
        try: return f"{float(x):,.{nd}f}"
        except Exception: return "—"
    def band(z, name):
        if not z: return f"{name}: —"
        return f"{name}: {f(z.get('center'))} [{f(z.get('low'))}–{f(z.get('high'))}] {z.get('role','')}"
    lines = [
        f"{obs.get('symbol','?')}   {_fmt_ts(int(obs.get('ts',0)))}   profile=15m_1h_m15   window: macro 1h×336 / micro 15m×240   (latest closed bars; observation source)",
        f"MACRO 1h: alignment={mtr.get('alignment','—')}  ADX={f(adx.get('value'))} {adx.get('state','')}/{adx.get('direction','')}  price_location={vp.get('price_location','—')}  VP: POC {f(vp.get('poc'))} | VAH {f(vp.get('vah'))} | VAL {f(vp.get('val'))}   (snapshot VP VA {obs.get('_va_ratio',84)*100:.0f}%)",
        f"PRIOR DAY: {pd_.get('date','—')}  POC {f(pd_.get('poc'))} | VAH {f(pd_.get('vah'))} | VAL {f(pd_.get('val'))} | high {f(pd_.get('high'))} low {f(pd_.get('low'))}",
        f"MICRO 15m: RSI14 {f((rsi or {}).get('value'))}  CVD={cvd.get('state','—')}  vol_ratio={f(vol.get('ratio_vs_ma'),2)}  EMA21 {f((ema.get('21') or {}).get('value'))} / EMA55 {f((ema.get('55') or {}).get('value'))} / EMA200 {f((ema.get('200') or {}).get('value'))}",
        f"BANDS: {band(ns,'nearest support')}   |   {band(nr,'nearest resistance')}",
    ]
    return "\n".join(lines)


def render(symbol="BTC", ts=None, out=None, obs_dir="data/live_fut_15m", va_ratio=None):
    cfg = load_system_config()
    sym = symbol.upper()
    if not sym.endswith("USDT"):
        sym += "USDT"
    obs_files = sorted(glob.glob(f"{obs_dir}/{sym}/observation/*.json"))
    if not obs_files:
        raise SystemExit(f"no observation for {sym} under {obs_dir}")
    if ts is None:
        obs_path = obs_files[-1]
    else:
        ts_i = int(ts)
        obs_path = next((f for f in obs_files if int(os.path.basename(f).split("_")[0][:8]) == 0), None)
        # match by parsed filename timestamp (robust enough for CLI)
        import re
        target = _dt.datetime.fromtimestamp(ts_i / 1000, _dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        obs_path = next((f for f in obs_files if os.path.basename(f).startswith(target + "_")), None)
        if obs_path is None:
            raise SystemExit(f"observation ts={target} not found for {sym}")
    obs = json.load(open(obs_path))
    ots = int(obs["ts"])
    from src.pipeline import profile as _profile
    _prof = _profile.active_profile(cfg)
    micro_all = load_klines(sym, str(_prof["micro"]), cfg); macro_all = load_klines(sym, str(_prof["macro"]), cfg)
    micro = [b for b in micro_all if int(b["open_time"]) < ots][-240:]
    macro = [b for b in macro_all if int(b["open_time"]) < ots][-336:]
    obs = _macro_tune(obs, macro, va_ratio)
    fig = plt.figure(figsize=(18, 11.6), facecolor="white")
    gs = fig.add_gridspec(4, 1, height_ratios=[4.1, 4.1, 0.85, 1.55], hspace=0.34,
                          left=0.055, right=0.865, top=0.90, bottom=0.035)
    ax1 = fig.add_subplot(gs[0]); _draw_macro(ax1, obs, macro)
    ax2 = fig.add_subplot(gs[1], sharex=None); _draw_micro(ax2, obs, micro)
    ax3 = fig.add_subplot(gs[2]); _draw_volume(ax3, micro)
    ax4 = fig.add_subplot(gs[3]); ax4.axis("off")
    ax4.text(0.0, 1.0, _footer(obs), va="top", ha="left", family="monospace", fontsize=8.1,
             color=INK, linespacing=1.45)
    fig.suptitle(f"OBSERVATION SNAPSHOT  ·  {sym}  ·  {_fmt_ts(ots)}  ·  structure / VP / bands",
                 x=0.055, y=0.985, ha="left", fontsize=15, fontweight="bold", color=INK)
    out = Path(out or f"research/step4/reports/snapshots/obs_snapshot_{sym}_{_fmt_ts(ots).split(' ')[0].replace('-','')}.png")
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=150, facecolor="white", bbox_inches="tight")
    plt.close(fig)
    return out


def render_separate(symbol="BTC", ts=None, out_dir=None, obs_dir="data/live_fut_15m", va_ratio=None):
    """Render one PNG per workflow timeframe using the actual Observation window.

    This follows the old main / current Observation-window convention:
      - macro PNG: macro bars only (current profile: 1h x 336 = 14d)
      - micro PNG: micro bars only (current profile: 15m x 240 = 60h)
    Both use the same Observation's VP/regime/level data; no combined image.
    """
    cfg = load_system_config(); sym = symbol.upper()
    if not sym.endswith("USDT"): sym += "USDT"
    obs_files = sorted(glob.glob(f"{obs_dir}/{sym}/observation/*.json"))
    if not obs_files: raise SystemExit(f"no observation for {sym}")
    if ts is None:
        obs_path = obs_files[-1]
    else:
        target = _dt.datetime.fromtimestamp(int(ts) / 1000, _dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        obs_path = next((f for f in obs_files if os.path.basename(f).startswith(target + "_")), None)
        if obs_path is None: raise SystemExit(f"observation ts={target} not found for {sym}")
    obs = json.load(open(obs_path)); ots = int(obs["ts"]); win = obs.get("window") or {}
    from src.pipeline import profile as _profile
    _prof = _profile.active_profile(cfg)
    micro_all = load_klines(sym, str(_prof["micro"]), cfg); macro_all = load_klines(sym, str(_prof["macro"]), cfg)
    mb = int(win.get("macro_bars") or 336); nb = int(win.get("micro_bars") or 240)
    micro = [b for b in micro_all if int(b["open_time"]) < ots][-nb:]
    macro = [b for b in macro_all if int(b["open_time"]) < ots][-mb:]
    obs = _macro_tune(obs, macro, va_ratio)
    out_dir = Path(out_dir or "research/step4/reports/snapshots"); out_dir.mkdir(parents=True, exist_ok=True)
    date = _fmt_ts(ots).split(" ")[0].replace("-", "")
    # Macro-only image
    fig = plt.figure(figsize=(17, 7.8), facecolor="white")
    gs = fig.add_gridspec(2, 1, height_ratios=[5.4, 1.35], hspace=0.30,
                          left=0.06, right=0.86, top=0.86, bottom=0.04)
    ax = fig.add_subplot(gs[0]); _draw_macro(ax, obs, macro)
    ax.set_title(f"WORKFLOW SNAPSHOT · MACRO 1h · {len(macro)} bars / {len(macro)*60/60/24:.0f}d  ·  observation window {win.get('macro_interval','1h')}×{win.get('macro_bars','—')}",
                 loc="left", fontsize=11, color=INK, pad=9)
    axf = fig.add_subplot(gs[1]); axf.axis("off")
    lines = _footer(obs).split("\n")
    axf.text(0.0, 1.0, "\n".join([lines[0], lines[1], lines[2], lines[4]]), va="top", ha="left",
             family="monospace", fontsize=8.0, color=INK, linespacing=1.45)
    fig.suptitle(f"OBSERVATION SNAPSHOT  ·  {sym}  ·  {_fmt_ts(ots)}  ·  macro workflow view",
                 x=0.06, y=0.975, ha="left", fontsize=14, fontweight="bold", color=INK)
    out_m = out_dir / f"obs_macro_1h_{sym}_{date}.png"
    fig.savefig(out_m, dpi=150, facecolor="white", bbox_inches="tight"); plt.close(fig)
    # Micro-only image
    fig = plt.figure(figsize=(17, 9.0), facecolor="white")
    gs = fig.add_gridspec(3, 1, height_ratios=[5.0, 0.9, 1.35], hspace=0.30,
                          left=0.06, right=0.86, top=0.87, bottom=0.04)
    ax = fig.add_subplot(gs[0]); _draw_micro(ax, obs, micro)
    ax.set_title(f"WORKFLOW SNAPSHOT · MICRO 15m · {len(micro)} bars / {len(micro)*15/60:.0f}h  ·  observation window {win.get('micro_interval','15m')}×{win.get('micro_bars','—')}  ·  macro VP overlaid",
                 loc="left", fontsize=10.5, color=INK, pad=9)
    axv = fig.add_subplot(gs[1]); _draw_volume(axv, micro)
    axf = fig.add_subplot(gs[2]); axf.axis("off")
    lines = _footer(obs).split("\n")
    axf.text(0.0, 1.0, "\n".join([lines[0], lines[3], lines[4]]), va="top", ha="left",
             family="monospace", fontsize=8.5, color=INK, linespacing=1.45)
    fig.suptitle(f"OBSERVATION SNAPSHOT  ·  {sym}  ·  {_fmt_ts(ots)}  ·  micro workflow view",
                 x=0.06, y=0.975, ha="left", fontsize=14, fontweight="bold", color=INK)
    out_n = out_dir / f"obs_micro_15m_{sym}_{date}.png"
    fig.savefig(out_n, dpi=150, facecolor="white", bbox_inches="tight"); plt.close(fig)
    return out_m, out_n


def main():
    ap = argparse.ArgumentParser(description="Render an Observation snapshot PNG (research visualization)")
    ap.add_argument("--symbol", default="BTC")
    ap.add_argument("--ts", default=None, help="observation ts (ms); default latest")
    ap.add_argument("--layout", choices=["combined", "separate"], default="combined")
    ap.add_argument("--out", default=None)
    ap.add_argument("--out-dir", default=None)
    ap.add_argument("--obs-dir", default="data/live_fut_15m")
    ap.add_argument("--va-ratio", type=float, default=None, help="override observation.yaml value_area_ratio (default: current config 0.84)")
    a = ap.parse_args()
    if a.layout == "separate":
        print(*render_separate(a.symbol, a.ts, a.out_dir, a.obs_dir, a.va_ratio), sep="\n")
    else:
        print(render(a.symbol, a.ts, a.out, a.obs_dir, a.va_ratio))


if __name__ == "__main__":
    main()
