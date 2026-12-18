"""Observation-driven overlay chart (Step 2.5 runtime PNG；不落盘数据根)。

与旧 ``chart.py``（mplfinance + VP 自算 + trendline + 清算热力）独立：
- 只从 Step1 raw 取 K 线/成交量（Observation 不重复存 bars）；
- **overlays 全部来自 Step2 Observation**（VP POC/VAH/VAL/zones、nearest S/R bands、Fib、round、
  prior-day、BOS/CHoCH、divergences；EMA/BB 曲线用同一 observation params 从 raw 重算，末值应与 observation 一致）；
- preset：structure（默认：VP+nearest S/R+EMA8/21/55+BOS/CHoCH）/ volatility（VP+BB+nearest S/R+ATR/squeeze）/
  levels（VP+S/R top3+Fib+round+prior-day）/ events（VP+BOS/CHoCH/divergence）；
- **不再画空 liquidation heatmap / 旧 trendline**；图片由调用方 runtime 生成（默认临时目录），用完即弃。
"""
from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional

import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402

from src.pipeline import indicators as ind  # noqa: E402
from src.pipeline.observation.config import resolve_timeframe_config  # noqa: E402

PRESETS: Dict[str, dict] = {
    "structure": {"ema": [8, 21, 55], "bands_per_side": 1, "fib": False, "round": False,
                  "prior_day": False, "bb": False, "vp": True,
                  "structure_events": ["bos", "choch"], "divergences": False, "stats": "structure"},
    "volatility": {"ema": [], "bands_per_side": 1, "fib": False, "round": False,
                   "prior_day": False, "bb": True, "vp": True,
                   "structure_events": [], "divergences": False, "stats": "volatility"},
    "levels": {"ema": [], "bands_per_side": 3, "fib": True, "round": True,
               "prior_day": True, "bb": False, "vp": True,
               "structure_events": [], "divergences": False, "stats": "levels"},
    "events": {"ema": [], "bands_per_side": 0, "fib": False, "round": False,
               "prior_day": False, "bb": False, "vp": True,
               "structure_events": ["bos", "choch", "breakout"], "divergences": True, "stats": "events"},
}

DEFAULT_COLORS = {"up": "#26a69a", "down": "#ef5350", "bg": "#0d1117", "poc": "#B0B0B0",
                  "vah_val": "#A0A0A0", "current": "#FFD700", "text": "#d0d7de"}


def build_overlay_spec(preset: str = "structure") -> dict:
    """preset → overlay 选择（可测试/可扩展；不包含任何 liquidation 热力）。"""
    p = str(preset or "structure").lower()
    if p not in PRESETS:
        raise ValueError(f"unknown overlay preset: {preset!r}（可选: {sorted(PRESETS)}）")
    spec = dict(PRESETS[p])
    spec.update({"preset": p, "liquidation_heatmap": False, "legacy_trendline": False, "vp": True})
    return spec


def _load_visual_config() -> Optional[dict]:
    """只读 config/visual.yaml（不 import legacy chart.py；旧 chart 将来可独立退役）。"""
    try:
        import yaml
        from src.utils.path_utils import resolve_project_root
        p = Path(resolve_project_root()) / "config" / "visual.yaml"
        return yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    except Exception:  # noqa: BLE001
        return None


def _colors(vis: Optional[dict] = None) -> dict:
    c = dict(DEFAULT_COLORS)
    if vis and isinstance(vis.get("chart"), dict):
        ch = vis["chart"]
        c.update({"up": ch.get("up_color", c["up"]), "down": ch.get("down_color", c["down"]),
                  "bg": ch.get("bg_color", c["bg"]), "poc": ch.get("poc_color", c["poc"]),
                  "vah_val": ch.get("vah_val_color", c["vah_val"]), "current": ch.get("current_price_color", c["current"])})
    return c


def _xmap(bars: List[dict]) -> Dict[int, int]:
    return {int(b["open_time"]): i for i, b in enumerate(bars)}


def _nearest_x(xm: Dict[int, int], ts: int) -> Optional[int]:
    if ts in xm:
        return xm[ts]
    if not xm:
        return None
    return min(xm, key=lambda t: abs(t - int(ts)))


def _render_one(symbol: str, ts: int, interval: str, bars: List[dict], tf_obs: dict,
                obs: dict, tfname: str, preset: str, out_dir: str,
                vis: Optional[dict] = None) -> str:
    spec = build_overlay_spec(preset)
    cols = _colors(vis)
    df = tf_obs  # observation timeframe block
    params = resolve_timeframe_config(obs.get("params") or {}, tfname)
    x = list(range(len(bars)))
    opens = [float(b["open"]) for b in bars]; highs = [float(b["high"]) for b in bars]
    lows = [float(b["low"]) for b in bars]; closes = [float(b["close"]) for b in bars]
    vols = [float(b.get("volume") or 0) for b in bars]
    times = [int(b["open_time"]) for b in bars]
    price = closes[-1]
    atr = float((df.get("volatility") or {}).get("atr", {}).get("value") or 0) or max(price * 1e-4, 1e-9)
    xm = _xmap(bars)

    fig = plt.figure(figsize=(14, 8), facecolor=cols["bg"])
    gs = fig.add_gridspec(2, 1, height_ratios=[4.2, 1.0], hspace=0.06)
    ax = fig.add_subplot(gs[0]); axv = fig.add_subplot(gs[1], sharex=ax)
    for a in (ax, axv):
        a.set_facecolor(cols["bg"]); a.tick_params(colors=cols["text"], labelsize=7)
        for sp in a.spines.values():
            sp.set_color("#30363d")
        a.grid(True, color="#21262d", linewidth=0.5, alpha=0.7)
    # candles
    body_w = 0.62
    for i, (o, h, l, c) in enumerate(zip(opens, highs, lows, closes)):
        col = cols["up"] if c >= o else cols["down"]
        ax.vlines(i, l, h, color=col, linewidth=0.8, alpha=0.9)
        lo, hi = min(o, c), max(o, c)
        if hi - lo < price * 1e-9:
            hi = lo + price * 1e-6
        ax.add_patch(Rectangle((i - body_w / 2, lo), body_w, hi - lo, facecolor=col, edgecolor=col, linewidth=0.5, alpha=0.9))
    # volume
    vcols = [cols["up"] if c >= o else cols["down"] for o, c in zip(opens, closes)]
    axv.bar(x, vols, color=vcols, width=0.7, alpha=0.55)
    axv.set_ylabel("VOL", color=cols["text"], fontsize=7)
    ax.set_xlim(-1, len(bars) + 0.2)
    # labels / ticks
    step = max(1, len(bars) // 6)
    ticks = x[::step]
    axv.set_xticks(ticks)
    import datetime as _dt
    axv.set_xticklabels([_dt.datetime.fromtimestamp(times[i] / 1000, _dt.timezone.utc).strftime("%m-%d %H:%M") for i in ticks], fontsize=7)
    ax.set_ylabel(f"{symbol} {interval}", color=cols["text"], fontsize=8)

    right_labels: List[dict] = []

    def _hline(y, color, ls="-", lw=1.0, alpha=0.75, label=None, lab_side="right"):
        ax.axhline(y, color=color, linestyle=ls, linewidth=lw, alpha=alpha)
        if label:
            right_labels.append({"y": float(y), "text": label, "color": color})

    # current price
    _hline(price, cols["current"], ls="-", lw=0.8, alpha=0.7, label=f"{price:.2f}")

    # VP (from observation)
    vp = df.get("vp") or {}
    if spec.get("vp") and vp.get("available"):
        for key, col, ls, lw in (("poc", cols["poc"], "-", 1.3), ("vah", cols["vah_val"], "--", 0.9), ("val", cols["vah_val"], "--", 0.9)):
            v = vp.get(key)
            if v is not None:
                _hline(float(v), col, ls=ls, lw=lw, alpha=0.65, label=f"{key.upper()} {v:.2f}")
        zs = sorted([z for z in (vp.get("zones") or []) if z.get("low") is not None and z.get("high") is not None],
                    key=lambda z: -float(z.get("strength") or 0))[:4]
        for z in zs:
            ax.axhspan(float(z["low"]), float(z["high"]), color=cols["vah_val"], alpha=0.06)
    # EMA
    close_s = pd.Series(closes)
    for p in spec.get("ema") or []:
        s = ind.ema(close_s, int(p))
        col = {8: "#58a6ff", 21: "#d29922", 55: "#bc8cff", 200: "#8b949e"}.get(int(p), "#58a6ff")
        ax.plot(x, s.to_numpy(), color=col, linewidth=1.0, alpha=0.9, label=f"EMA{p}")
    # Bollinger (volatility preset; computed from raw using observation params)
    if spec.get("bb"):
        bcfg = params.get("volatility", {}).get("bollinger", {})
        up, mid, lo, _ = ind.bollinger(close_s, int(bcfg.get("period", 20)), float(bcfg.get("std_dev", 2.0)))
        ax.plot(x, up.to_numpy(), color="#f0883e", linewidth=0.9, alpha=0.8, label="BB upper")
        ax.plot(x, mid.to_numpy(), color="#f0883e", linewidth=0.8, alpha=0.6, linestyle="--")
        ax.plot(x, lo.to_numpy(), color="#f0883e", linewidth=0.9, alpha=0.8, label="BB lower")
        ax.fill_between(x, lo.to_numpy(), up.to_numpy(), color="#f0883e", alpha=0.06)
    # S/R bands (observation levels)
    lv = obs.get("levels") or {}
    nband = int(spec.get("bands_per_side") or 0)
    if nband > 0:
        for side, key, col in (("support", "support", cols["up"]), ("resistance", "resistance", cols["down"])):
            for bi, b in enumerate((lv.get(key) or [])[:nband]):
                ax.axhspan(float(b["low"]), float(b["high"]), color=col, alpha=0.13, zorder=0)
                _hline(float(b["center"]), col, ls=":", lw=0.7, alpha=0.6,
                       label=(f"{'S' if side == 'support' else 'R'} {b['center']:.1f} {b.get('dist_atr')}ATR" if bi < 2 else None))
    # Fib
    if spec.get("fib"):
        fib = lv.get("fibonacci") or {}
        shown = 0
        main_fib = ("0.382", "0.5", "0.618", "0.786")
        for label, item in list((fib.get("retracements") or {}).items()) + list((fib.get("extensions") or {}).items()):
            lvl = item.get("level")
            if lvl is None:
                continue
            if shown >= 6:
                break
            col = "#e3b341" if label in main_fib else "#9e8b3b"
            _hline(float(lvl), col, ls=":", lw=0.8, alpha=0.7,
                   label=(f"fib {label} {lvl:.1f}" if label in main_fib else None))
            shown += 1
    # round numbers
    if spec.get("round"):
        for ri, r in enumerate((lv.get("round_numbers") or {}).get("levels", [])[:3]):
            _hline(float(r["value"]), "#8b949e", ls=":", lw=0.7, alpha=0.55,
                   label=(f"round {r['value']:.0f}({r.get('kind')})" if ri < 2 else None))
    # prior day
    if spec.get("prior_day") and lv.get("prior_day"):
        pd_ = lv["prior_day"]
        for key, col, ls in (("high", "#f0883e", "--"), ("low", "#f0883e", "--"), ("poc", cols["poc"], ":"),
                             ("vah", cols["vah_val"], ":"), ("val", cols["vah_val"], ":")):
            if pd_.get(key) is not None:
                _hline(float(pd_[key]), col, ls=ls, lw=0.8, alpha=0.55,
                       label=(f"PD {key} {float(pd_[key]):.1f}" if key in ("high", "low", "poc") else None))
    # BOS/CHoCH events
    ms = (df.get("trend") or {}).get("market_structure") or {}
    allowed = set(spec.get("structure_events") or [])
    shown_ev = 0
    for ev in (ms.get("events") or []):
        if ev.get("type") not in allowed or shown_ev >= 2:
            continue
        lvl = float(ev.get("level") or 0)
        i1 = _nearest_x(xm, int(ev.get("pivot_ts") or 0)); i2 = _nearest_x(xm, int(ev.get("break_ts") or 0))
        if not lvl or i1 is None or i2 is None:
            continue
        col = cols["up"] if ev.get("side") == "bull" else cols["down"]
        ax.hlines(lvl, min(i1, i2), max(i1, i2) + 0.6, color=col, linewidth=1.3, alpha=0.85)
        ax.plot([i2], [lvl], marker=("^" if ev.get("side") == "bull" else "v"), color=col, markersize=4)
        # 标注放左侧（break 在末端时不与右侧标签/边界冲突）
        ax.text(max(i2 - 0.3, 0.2), lvl, f"{ev.get('type')} {ev.get('side')}", color=col,
                fontsize=6, va="center", ha="right")
        shown_ev += 1
    # divergences
    if spec.get("divergences"):
        for d in (df.get("divergences") or [])[:2]:
            col = cols["up"] if d.get("side") == "bull" else cols["down"]
            for pv in (d.get("price_pivots") or [])[-1:]:
                ix = _nearest_x(xm, int(pv.get("ts") or 0))
                if ix is None:
                    continue
                ax.plot([ix], [float(pv["price"])], marker=("^" if d.get("side") == "bull" else "v"),
                        color=col, markersize=6, markeredgecolor="white", markeredgewidth=0.4)
                ax.text(ix, float(pv["price"]) + (atr * 0.35 if d.get("side") == "bull" else -atr * 0.35),
                        f"{d.get('indicator')} {d.get('kind')}", color=col, fontsize=6, ha="center")
    # 右侧标签防重叠：按 y 排序后按最小间距上推/整体下移（颜色对应各自线）
    if right_labels:
        y0, y1 = ax.get_ylim(); span = max(y1 - y0, 1e-9)
        min_gap = span / max(14.0, len(right_labels) * 1.15)
        ordered = sorted(right_labels, key=lambda d: d["y"])
        ys: List[float] = []
        for d in ordered:
            y = d["y"]
            if ys and y - ys[-1] < min_gap:
                y = ys[-1] + min_gap
            ys.append(y)
        overflow = ys[-1] - (y1 - span * 0.015) if ys else 0.0
        if overflow > 0:
            ys = [y - overflow for y in ys]
        for d, y in zip(ordered, ys):
            ax.text(len(bars) + 0.25, y, d["text"], color=d["color"], fontsize=6.4, va="center", ha="left", alpha=0.95, clip_on=False)
    # stats text box
    st = spec.get("stats")
    lines: List[str] = []
    tr = df.get("trend") or {}; mo = df.get("momentum") or {}; vo = df.get("volatility") or {}
    if st == "structure":
        em = tr.get("ema") or {}
        lines += [f"EMA stack {tr.get('ema_stack')} / align {tr.get('alignment')}",
                  "EMA " + " ".join(f"{k}={((em.get(k) or {}).get('value')):.2f}" for k in ("8", "21", "55") if (em.get(k) or {}).get("value") is not None),
                  f"ADX {(tr.get('adx') or {}).get('value')} ({(tr.get('adx') or {}).get('state')})  ER {tr.get('efficiency_ratio')}",
                  f"RSI14 {(mo.get('rsi') or {}).get('14', {}).get('value')}  StochRSI {(mo.get('stoch_rsi') or {}).get('k')}",
                  f"structure {ms.get('state')} bias {ms.get('bias')}",
                  "labels: " + ", ".join((obs.get("regime") or {}).get("labels", [])[:4])]
    elif st == "volatility":
        bb_ = vo.get("bollinger") or {}
        lines += [f"ATR {vo.get('atr', {}).get('value')} ({vo.get('atr', {}).get('pct_of_price')}% price)  exp {vo.get('atr', {}).get('expansion_index')}",
                  f"vol state {vo.get('state')}  squeeze {(vo.get('squeeze') or {}).get('ratio')} ({(vo.get('squeeze') or {}).get('state')})",
                  f"BB up/mid/lo {bb_.get('upper')}/{bb_.get('mid')}/{bb_.get('lower')}  %B {bb_.get('percent_b')}  width% {bb_.get('width_pct')}",
                  f"RV24 {(vo.get('realized_vol') or {}).get('24h', {}).get('value_pct')}%",
                  "labels: " + ", ".join((obs.get("regime") or {}).get("labels", [])[:4])]
    elif st == "levels":
        ns = lv.get("nearest_support") or {}; nr = lv.get("nearest_resistance") or {}
        lines += [f"nearest S {ns.get('center')} ({ns.get('dist_atr')}ATR, {','.join(ns.get('sources') or [])})",
                  f"nearest R {nr.get('center')} ({nr.get('dist_atr')}ATR, {','.join(nr.get('sources') or [])})",
                  f"Fib {(lv.get('fibonacci') or {}).get('basis')} nearest {((lv.get('fibonacci') or {}).get('nearest') or {}).get('label')} @ {((lv.get('fibonacci') or {}).get('nearest') or {}).get('level')}",
                  f"VP loc {vp.get('price_location')}  POC {vp.get('poc')}  VAH {vp.get('vah')}  VAL {vp.get('val')}"]
    else:
        for e in (df.get("events") or [])[:6]:
            lines.append(f"{e.get('type')}/{e.get('side') or e.get('pair') or e.get('level')} @-{e.get('bars_ago')}")
        if not lines:
            lines = ["no recent events"]
    if lines:
        ax.text(0.01, 0.99, "\n".join(lines), transform=ax.transAxes, va="top", ha="left", color=cols["text"],
                fontsize=6.8, family="monospace", bbox=dict(boxstyle="round,pad=0.25", facecolor="#161b22", edgecolor="#30363d", alpha=0.82))
    title = f"{symbol} {interval} · {preset} · {_dt.datetime.fromtimestamp((ts + 0) / 1000, _dt.timezone.utc).strftime('%Y-%m-%d %H:%M')} UTC"
    fig.suptitle(title, color=cols["text"], fontsize=10, y=0.995)
    fig.subplots_adjust(left=0.06, right=0.84, top=0.95, bottom=0.07)
    from pathlib import Path
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    tag = _dt.datetime.fromtimestamp(ts / 1000, _dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = out / f"{symbol}_{interval}_{tag}_{preset}.png"
    dpi = int(((vis or {}).get("chart") or {}).get("render_dpi", 120))
    fig.savefig(path, dpi=dpi, facecolor=cols["bg"])
    plt.close(fig)
    return str(path)


def render_observation_chart(symbol: str, ts: int, window: dict, observation: dict, *,
                             preset: str = "structure", out_dir: str = ".",
                             vis: Optional[dict] = None) -> dict:
    """按 preset 渲染 macro/micro 两张 overlay PNG（overlays 来自 observation）。返回 {preset, macro, micro, dir}。"""
    build_overlay_spec(preset)   # validate early
    if vis is None:
        vis = _load_visual_config()
    out = {"preset": str(preset).lower(), "macro": None, "micro": None, "dir": str(out_dir)}
    for tfname, key in (("macro", "macro"), ("micro", "micro")):
        bars = window.get(key) or []
        tf_obs = (observation.get("timeframes") or {}).get(tfname) or {}
        if not bars or not tf_obs.get("available"):
            continue
        out[tfname] = _render_one(symbol, int(ts), str(tf_obs.get("interval") or key), bars, tf_obs,
                                  observation, tfname, out["preset"], out_dir, vis=vis)
    return out
