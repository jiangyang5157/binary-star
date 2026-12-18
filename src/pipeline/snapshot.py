"""Snapshot generator（Step 2.5）——按需生成，不持久化图片。

两类输入：
  - source="observation"：读/构建 Step 2 Observation → 生成**文本观测摘要**（prompt/report 用）；PNG 可选（用同一 ts 的 raw bars 渲染）。
  - source="raw"：只用 Step 1 raw → 现有文本全景（VisualContextSummarizer）+ 可选 PNG。

约定：
  - **默认不保存图片**（render_png=False）；需要时 runtime 生成到临时目录（或显式 out_dir），用完即弃；
  - 不写数据根（除非 `write_observation=True` 显式落 observation artifact）；
  - Step3 LLM runtime / dashboard 报告按需调用；旧 read 流程不改。
"""
from __future__ import annotations

import tempfile
from typing import Any, Dict, Optional

from src.pipeline.data import RawMarketData, load_system_config
from src.pipeline.observation import build_observation, load_observation_config
from src.store.history import derived_digest_inputs, to_candles, window_at
from src.stages import common


def _f(x, nd=2):
    if x is None:
        return "—"
    try:
        return f"{float(x):.{nd}f}"
    except Exception:  # noqa: BLE001
        return str(x)


def _tf_digest(tf: dict, name: str) -> str:
    if not isinstance(tf, dict) or not tf.get("available"):
        return f"[{name}] unavailable"
    tr = tf.get("trend") or {}; mo = tf.get("momentum") or {}; vo = tf.get("volatility") or {}; vm = tf.get("volume") or {}; vp = tf.get("vp") or {}
    ema = tr.get("ema") or {}
    lines = [
        f"[{name} {tf.get('interval')}] price={_f((tf.get('price') or {}).get('close'), 2)} "
        f"return_1={_f((tf.get('price') or {}).get('return_1_pct'), 2)}% range_atr={_f((tf.get('price') or {}).get('range_atr'), 2)}",
        f"  trend: stack={tr.get('ema_stack')} align={tr.get('alignment')} "
        + " ".join(f"ema{p}={_f((ema.get(str(p)) or {}).get('value'), 2)}({_f((ema.get(str(p)) or {}).get('dist_atr'), 2)}ATR)" for p in (8, 21, 55, 200))
        + f" adx={_f((tr.get('adx') or {}).get('value'), 1)}/{((tr.get('adx') or {}).get('state'))} er={_f(tr.get('efficiency_ratio'), 2)}",
    ]
    ms = tr.get("market_structure") or {}
    if ms:
        lines.append(f"  structure: state={ms.get('state')} bias={ms.get('bias')} "
                     f"last_bos={((ms.get('last_bos') or {}).get('type'))}/{((ms.get('last_bos') or {}).get('side'))} "
                     f"last_choch={((ms.get('last_choch') or {}).get('type'))}/{((ms.get('last_choch') or {}).get('side'))}")
    rsi = mo.get("rsi") or {}
    lines.append("  momentum: " + " ".join(f"rsi{k}={_f((rsi.get(k) or {}).get('value'), 1)}[{(rsi.get(k) or {}).get('zone')}]" for k in ("7", "14", "21"))
                 + f" macd={(mo.get('macd') or {}).get('state')} hist={_f((mo.get('macd') or {}).get('hist'), 2)}"
                 + f" stoch={(mo.get('stochastic') or {}).get('k')}/{((mo.get('stochastic') or {}).get('zone'))}"
                 + f" stoch_rsi={(mo.get('stoch_rsi') or {}).get('k')}/{((mo.get('stoch_rsi') or {}).get('zone'))}")
    lines.append(f"  vol: atr={_f((vo.get('atr') or {}).get('value'), 2)} ({_f((vo.get('atr') or {}).get('pct_of_price'), 2)}% "
                 f"exp={_f((vo.get('atr') or {}).get('expansion_index'), 2)}) state={vo.get('state')} squeeze={(vo.get('squeeze') or {}).get('state')}({_f((vo.get('squeeze') or {}).get('ratio'), 2)}) "
                 f"bb_pctB={_f((vo.get('bollinger') or {}).get('percent_b'), 2)}")
    vinfo = vm.get("volume") or {}
    lines.append(f"  volume: vol_ratio={_f(vinfo.get('ratio_vs_ma'), 2)} z={_f(vinfo.get('z'), 2)} taker_buy={_f(vinfo.get('taker_buy_ratio'), 3)} "
                 f"cvd8={_f(((vm.get('cvd') or {}).get('ratio') or {}).get('8'), 3)} obv={(vm.get('obv') or {}).get('state')} "
                 f"cmf={_f((vm.get('cmf') or {}).get('value'), 3)}")
    vw = vm.get("vwap") or {}
    lines.append(f"  vwap: day={_f((vw.get('utc_day') or {}).get('value'), 2)}({_f((vw.get('utc_day') or {}).get('dist_atr'), 2)}ATR) "
                 f"session={(vw.get('session') or {}).get('session')}:{_f((vw.get('session') or {}).get('value'), 2)} "
                 + " ".join(f"{k}={_f((vw.get(k) or {}).get('value'), 2)}" for k in ("6h", "24h", "72h") if isinstance(vw.get(k), dict)))
    if vp.get("available"):
        lines.append(f"  VP: poc={_f(vp.get('poc'), 2)} vah={_f(vp.get('vah'), 2)} val={_f(vp.get('val'), 2)} loc={vp.get('price_location')} "
                     f"va_atr={_f(vp.get('va_width_atr'), 2)} zones={len(vp.get('zones') or [])} "
                     f"nearS={_f(((vp.get('nearest_support') or {}).get('center')), 2)} nearR={_f(((vp.get('nearest_resistance') or {}).get('center')), 2)}")
    divs = tf.get("divergences") or []
    if divs:
        lines.append("  divergences: " + "; ".join(f"{d.get('indicator')}:{d.get('kind')} age={d.get('age_bars')} str={d.get('strength')}" for d in divs[:4]))
    evs = tf.get("events") or []
    if evs:
        lines.append("  events: " + "; ".join(f"{e.get('type')}/{e.get('side') or e.get('pair') or e.get('level')}@-{e.get('bars_ago')}" for e in evs[:6]))
    pats = tf.get("patterns") or []
    if pats:
        lines.append("  patterns: " + "; ".join(f"{p.get('name')}@{p.get('bars_ago')}" for p in pats[:5]))
    return "\n".join(lines)


def observation_digest(obs: dict, max_levels: int = 4) -> Dict[str, str]:
    """Observation → 文本摘要（prompt/report 用；只读、确定性）。"""
    tfs = obs.get("timeframes") or {}
    macro = _tf_digest(tfs.get("macro") or {}, "macro")
    micro = _tf_digest(tfs.get("micro") or {}, "micro")
    lines = []
    reg = obs.get("regime") or {}
    if reg.get("labels"):
        lines.append("regime: " + ", ".join(reg["labels"][:20]))
    cross_tf = reg.get("cross_timeframe") or {}
    if cross_tf:
        lines.append(f"cross_tf: trend={cross_tf.get('trend_alignment')} momentum={cross_tf.get('momentum_alignment')} "
                     f"vol={cross_tf.get('volatility_alignment')} structure={cross_tf.get('structure_alignment')}")
    lv = obs.get("levels") or {}
    def _band(b):
        if not b:
            return "—"
        return (f"{_f(b.get('center'), 2)}[{_f(b.get('low'), 2)}..{_f(b.get('high'), 2)}] "
                f"dist={_f(b.get('dist_atr'), 2)}ATR src={','.join(b.get('sources') or [])} score={_f(b.get('score'), 2)} role={b.get('role')}")
    lines.append("levels: nearest_support=" + _band(lv.get("nearest_support")))
    lines.append("        nearest_resistance=" + _band(lv.get("nearest_resistance")))
    if lv.get("support"):
        lines.append("        support: " + " | ".join(_band(b) for b in lv["support"][:max_levels]))
    if lv.get("resistance"):
        lines.append("        resistance: " + " | ".join(_band(b) for b in lv["resistance"][:max_levels]))
    fib = lv.get("fibonacci")
    if fib:
        lines.append(f"fib: basis={fib.get('basis')} high={_f((fib.get('swing_high') or {}).get('price'), 2)} low={_f((fib.get('swing_low') or {}).get('price'), 2)} "
                     f"nearest={(fib.get('nearest') or {}).get('label')}@{_f((fib.get('nearest') or {}).get('level'), 2)}")
    rnd = lv.get("round_numbers")
    if rnd:
        lines.append("round: " + ", ".join(f"{_f(r.get('value'), 2)}[{r.get('kind')},{r.get('side')},{_f(r.get('dist_atr'), 2)}ATR]" for r in (rnd.get("levels") or [])[:6]))
    p = obs.get("positioning") or {}
    oi = p.get("open_interest") or {}; ls = p.get("long_short_ratio") or {}; tls = p.get("taker_long_short_ratio") or {}; top = p.get("top_long_short_accounts") or {}; fr = p.get("funding_rate") or {}
    lines.append(f"positioning: oi={_f(oi.get('value'), 0)} d24={_f((oi.get('delta_pct') or {}).get('24h'), 2)}% z={_f(oi.get('z_168h'), 2)} "
                 f"oi_price={p.get('oi_price_regime')} | ls={_f(ls.get('value'), 2)}(z={_f(ls.get('z_168h'), 2)},{ls.get('crowding')}) "
                 f"takerLS={_f(tls.get('value'), 2) if tls.get('available') else 'n/a'} topLS={_f(top.get('value'), 2) if top.get('available') else 'n/a'} "
                 f"| funding={_f(fr.get('last'), 6)}({fr.get('state')}) liquidations=unavailable")
    ca = obs.get("cross_asset") or {}
    for cp in (ca.get("peers") or []):
        if cp.get("available"):
            c_m = (((cp.get("correlation") or {}).get("micro") or {}).get("24h") or {})
            c_M = (((cp.get("correlation") or {}).get("macro") or {}).get("72h") or {})
            lines.append(f"cross_asset {cp.get('symbol')}: ratio={_f(cp.get('ratio'), 4)} chg24={_f(((cp.get('ratio_change_pct') or {}).get('24h') or {}).get('change_pct'), 2)}% "
                         f"pct168={_f(cp.get('ratio_percentile_168h'), 1)} corr24m={_f(c_m.get('corr'), 2)} corr72M={_f(c_M.get('corr'), 2)} "
                         f"rs24={_f((cp.get('relative_strength_pct') or {}).get('24h'), 2)}% state={cp.get('state')} "
                         f"leadlag={(cp.get('lead_lag') or {}).get('interpretation')}")
    q = obs.get("quality") or {}
    if q.get("warnings"):
        lines.append("quality warnings: " + "; ".join(q["warnings"]))
    return {"macro": macro, "micro": micro, "global": "\n".join(lines),
            "combined": macro + "\n\n" + micro + "\n\n" + "\n".join(lines)}


def build_raw_from_window(symbol: str, ts: int, cfg: dict) -> Optional[RawMarketData]:
    window = window_at(symbol, ts, cfg)
    if window is None:
        return None
    return RawMarketData(
        symbol=symbol, collected_at="", macro=to_candles(window["macro"]), micro=to_candles(window["micro"]),
        **derived_digest_inputs(window),
    )


def _observation_for(symbol: str, ts: int, cfg: dict, obs_cfg: dict, *,
                     build: bool = True, write: bool = False) -> tuple:
    """读已有 observation；缺失时按 build 构建（默认不落盘）。"""
    from src.stages import observation as obs_stage
    rec = obs_stage.existing_observation(symbol, ts, cfg, obs_cfg)
    built = False
    if rec is None and build:
        rec = obs_stage.build_observation_artifact(symbol, ts, cfg, obs_cfg, write=write)
        built = rec is not None
    return rec, built


PRESET_NAMES = ("structure", "volatility", "levels", "events")


def render_snapshot(symbol: str, ts: int, cfg: Optional[dict] = None,
                    source: str = "observation", render_png: bool = False,
                    out_dir: Optional[str] = None, write_observation: bool = False,
                    obs_cfg: Optional[dict] = None, preset: str = "structure") -> Dict[str, Any]:
    """按需生成快照（文本；可选 PNG）。默认不落盘图片、不写数据根。

    - source=observation：文本=Observation digest；PNG（render_png=True）用 obs_chart overlay presets
      （structure 默认 / volatility / levels / events；overlays 来自 Observation，不再画空 liquidation/旧 trendline）；
    - source=raw：文本/PNG 仍走旧 chart.py（raw 全景 + mplfinance），PNG 时忽略 preset。
    返回：{available, symbol, ts, source, observation_key, observation_built, preset,
           macro_text, micro_text, observation_text, png:{macro,micro}, png_dir, ephemeral, notes}
    """
    cfg = cfg or load_system_config()
    symbol = common.resolve(symbol, cfg)
    ts = int(ts)
    source = str(source or "observation").lower()
    if source not in ("observation", "raw"):
        raise ValueError(f"source 必须是 observation|raw: {source!r}")
    obs_cfg = obs_cfg or load_observation_config()
    preset = str(preset or "structure").lower()
    if render_png and source == "observation" and preset not in PRESET_NAMES:
        raise ValueError(f"unknown preset: {preset!r}（可选: {PRESET_NAMES}）")
    out: Dict[str, Any] = {"available": False, "symbol": symbol, "ts": ts, "source": source,
                           "preset": preset if source == "observation" else None,
                           "observation_key": None, "observation_built": False,
                           "macro_text": "", "micro_text": "", "observation_text": "",
                           "png": {"macro": None, "micro": None}, "png_dir": None,
                           "ephemeral": True, "notes": []}
    if source == "observation":
        rec, built = _observation_for(symbol, ts, cfg, obs_cfg, build=True, write=write_observation)
        if rec is None:
            out["notes"].append("observation unavailable（窗口不足/无法构建）"); return out
        out["observation_key"] = rec.get("key"); out["observation_built"] = bool(built)
        dig = observation_digest(rec)
        out["observation_text"] = dig["combined"]
        out["macro_text"] = dig["macro"]
        out["micro_text"] = dig["micro"]
        out["global_text"] = dig["global"]
        out["available"] = True
        if render_png:
            from src.store.history import window_at
            win = window_at(symbol, ts, cfg)
            if win is None:
                out["notes"].append("PNG 生成跳过：raw window 不可用"); return out
            from src.pipeline.obs_chart import render_observation_chart
            png_dir = str(out_dir) if out_dir else tempfile.mkdtemp(prefix="snapshot-")
            chart = render_observation_chart(symbol, int(ts), win, rec, cfg=cfg, preset=preset, out_dir=png_dir)
            out["png"] = {"macro": chart.get("macro"), "micro": chart.get("micro")}
            out["png_dir"] = png_dir; out["ephemeral"] = out_dir is None
            out["notes"].append(f"PNG 由 Observation overlays 临时生成（preset={preset}；ephemeral={out['ephemeral']}）；不落数据根；用完由调用方清理；不再画空 liquidation/旧 trendline")
        return out
    # raw source：Step1 raw → 文本全景（+ 可选 PNG）
    raw = build_raw_from_window(symbol, ts, cfg)
    if raw is None:
        out["notes"].append("raw window 不可用（窗口不足/derived 缺失）"); return out
    from src.pipeline import profile as _profile
    dcfg = _profile.active_profile()["distill"]
    if render_png:
        from src.pipeline.chart import load_visual_config, render_snapshots
        png_dir = str(out_dir) if out_dir else tempfile.mkdtemp(prefix="snapshot-")
        bundle = render_snapshots(symbol, raw, cfg, dcfg, vis_cfg=load_visual_config(), out_dir=png_dir)
        out["png"] = {"macro": bundle.macro.png_path, "micro": bundle.micro.png_path}
        out["png_dir"] = png_dir; out["ephemeral"] = out_dir is None
    else:
        from src.pipeline.chart import render_text_snapshots
        bundle = render_text_snapshots(symbol, raw, cfg, dcfg)
    out["macro_text"] = bundle.macro.text or ""
    out["micro_text"] = bundle.micro.text or ""
    out["available"] = bool(out["macro_text"] or out["micro_text"])
    if render_png:
        out["notes"].append("PNG 仅临时生成（默认 ephemeral）；不落数据根；用完由调用方清理")
    return out
