"""strategy_decision 配置加载/校验 + symbol binding + cost model。

配置模型：
- 主 workflow `config/strategy_decision.yaml`（schema 2）是 **symbol binding**：
  `symbols.<SYM> = {strategy, release, read_mode}`；策略参数在 `config/strategies/<release>.yaml`；
  `defaults` 提供 risk/read 默认值；`read_mode` 归属 symbol binding（none/required），并受 release `read_support` 约束。
- 历史 research 仍可用 flat config（schema 1，如 `research/step4/base/strategy_decision.vp_regime.yaml`）；
  `load_decision_config(path=..., symbol=...)` 两种都可加载。
- read_mode 是历史输入开关；legacy read 已退役，当前只有 none。
"""
from __future__ import annotations

import copy
from pathlib import Path
from typing import Optional

import yaml

from src.utils.path_utils import resolve_project_root

CONFIG_PATH = "config/strategy_decision.yaml"
STRATEGIES_DIR = "config/strategies"
STRATEGY_IDS = ("vp_regime", "ema_trend", "ema_adx_band", "squeeze_breakout", "macro_pullback", "trend_pullback_limit", "xaut_trend_pullback_short", "xaut_val_reclaim_long", "ny_pdvah_rejection_short", "capitulation_bounce_long", "eth_trend_short", "eth_funding_short", "xaut_pdva_short", "btc_pdva", "eth_fund_short")
ORDER_TYPES = ("market", "limit")
READ_MODES = ("none", "required")


def _root() -> Path:
    return Path(resolve_project_root())


def _read_yaml(p: Path) -> dict:
    if not p.is_file():
        raise ValueError(f"strategy_decision config 不存在: {p}")
    data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict):
        raise ValueError(f"strategy_decision config 必须是 mapping: {p}")
    return data


def _merge(a: dict, b: dict) -> dict:
    out = copy.deepcopy(a or {})
    for k, v in (b or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def _resolve_binding(symbol: str, raw: dict, binding: dict) -> dict:
    """symbol binding（单个 strategy entry）→ resolved flat config。"""
    sym = str(symbol).upper()
    release = str(binding.get("release") or "")
    if not release:
        raise ValueError(f"{sym}: binding 缺少 release")
    rpath = _root() / STRATEGIES_DIR / f"{release}.yaml"
    rcfg = _read_yaml(rpath)
    if int(rcfg.get("schema") or 0) != 1:
        raise ValueError(f"release config schema 必须为 1: {rpath}")
    sid = str(binding.get("strategy") or rcfg.get("strategy") or "")
    if sid and rcfg.get("strategy") and sid != rcfg.get("strategy"):
        raise ValueError(f"{sym}: binding strategy={sid} 与 release strategy={rcfg.get('strategy')} 不一致")
    flat = copy.deepcopy(raw.get("defaults") or {})
    flat = _merge(flat, {"risk": rcfg.get("risk") or {}, "read": rcfg.get("read") or {}})
    flat["schema"] = 1
    flat["strategy"] = sid or rcfg.get("strategy")
    # exit overlay: defaults (none) < release default < symbol binding override; BTC v1 has no override
    _ov = copy.deepcopy(flat.get("exit_overlay") or {})
    if rcfg.get("exit_overlay"):
        _ov = _merge(_ov, rcfg.get("exit_overlay") or {})
    if binding.get("exit_overlay"):
        _ov = _merge(_ov, binding.get("exit_overlay") or {})
    flat["exit_overlay"] = _ov or {"mode": "none"}
    flat["read_mode"] = str(binding.get("read_mode") or flat.get("read_mode") or "none")
    flat["read_support"] = list(rcfg.get("read_support") or ["none", "required"])
    # Order-type capability/default are release-level declarations; the actual type
    # is chosen per OrderIntent by the strategy. Keep legacy flat configs working.
    if "order_types" in rcfg:
        flat["order_types"] = copy.deepcopy(rcfg["order_types"])
    if "default_order_type" in rcfg:
        flat["default_order_type"] = rcfg["default_order_type"]
    if rcfg.get("audit_timeout_macro_bars") is not None:
        _at = int(rcfg["audit_timeout_macro_bars"])
        if _at <= 0:
            raise ValueError(f"{sym}: audit_timeout_macro_bars 必须 >0")
        flat["audit_timeout_macro_bars"] = _at
    flat["release"] = str(rcfg.get("release") or release)
    flat["symbol"] = sym
    flat["binding"] = copy.deepcopy(binding)
    params = copy.deepcopy(rcfg.get("params") or {})
    if flat["strategy"] == "ema_adx_band":
        flat["ema_adx_band"] = params
    elif flat["strategy"] == "ema_trend":
        flat["ema_trend"] = params
    elif flat["strategy"] == "vp_regime":
        flat["branches"] = params
    elif flat["strategy"] == "squeeze_breakout":
        flat["squeeze_breakout"] = params
    elif flat["strategy"] == "macro_pullback":
        flat["macro_pullback"] = params
    elif flat["strategy"] == "trend_pullback_limit":
        flat["trend_pullback_limit"] = params
    elif flat["strategy"] == "xaut_trend_pullback_short":
        flat["xaut_trend_pullback_short"] = params
    elif flat["strategy"] == "xaut_val_reclaim_long":
        flat["xaut_val_reclaim_long"] = params
    elif flat["strategy"] == "ny_pdvah_rejection_short":
        flat["ny_pdvah_rejection_short"] = params
    elif flat["strategy"] == "capitulation_bounce_long":
        flat["capitulation_bounce_long"] = params
    elif flat["strategy"] == "eth_trend_short":
        flat["eth_trend_short"] = params
    elif flat["strategy"] == "eth_funding_short":
        flat["eth_funding_short"] = params
    elif flat["strategy"] == "xaut_pdva_short":
        flat["xaut_pdva_short"] = params
    elif flat["strategy"] == "btc_pdva":
        flat["btc_pdva"] = params
    elif flat["strategy"] == "eth_fund_short":
        flat["eth_fund_short"] = params
    else:
        raise ValueError(f"{sym}: unsupported strategy in binding: {flat['strategy']}")
    return validate_decision_config(flat)


def _symbol_entries(symbol: str, raw: dict) -> tuple:
    """返回 (binding_entries, portfolio) —— 兼容 single binding 与 `strategies: [...]` 列表。"""
    sym = str(symbol).upper()
    symbols = raw.get("symbols") or {}
    binding = symbols.get(sym)
    if not isinstance(binding, dict):
        raise ValueError(f"no strategy binding for symbol {sym!r}; 未绑定 symbol 不会交易（fail-closed）")
    portfolio = copy.deepcopy(binding.get("portfolio") or raw.get("portfolio") or {"max_positions": 1, "selection": "priority"})
    if int(portfolio.get("max_positions", 1) or 1) != 1:
        raise ValueError("portfolio.max_positions 目前只支持 1（one symbol one order）")
    if str(portfolio.get("selection") or "priority") != "priority":
        raise ValueError("portfolio.selection 目前只支持 priority")
    entries = binding.get("strategies")
    if entries is None:
        entries = [{"strategy": binding.get("strategy"), "release": binding.get("release"),
                    "read_mode": binding.get("read_mode"), "exit_overlay": binding.get("exit_overlay"),
                    "priority": binding.get("priority", 0)}]
    if not isinstance(entries, list) or not entries:
        raise ValueError(f"{sym}: strategies 必须是非空列表")
    out = []
    seen_priority = set()
    for i, e in enumerate(entries):
        if not isinstance(e, dict):
            raise ValueError(f"{sym}: strategies[{i}] 必须是 mapping")
        pr = e.get("priority", i + 1)
        try:
            pr = int(pr)
        except Exception:
            raise ValueError(f"{sym}: strategies[{i}].priority 必须是整数")
        if pr in seen_priority:
            raise ValueError(f"{sym}: priority 重复 {pr}（需要唯一、显式；越小越优先）")
        seen_priority.add(pr)
        out.append((pr, i, e))
    out.sort(key=lambda x: (x[0], x[1]))
    return out, portfolio


def load_decision_portfolio(symbol: str, path: Optional[str] = None) -> dict:
    """加载 symbol 的完整 portfolio binding：返回 strategies（按 priority）+ portfolio 规则。

    - 支持 `symbols.<SYM>.strategies: [{strategy, release, priority, read_mode, exit_overlay}]`
    - 兼容 legacy single binding（`strategy/release`）→ 视为单条目 priority=0。
    - 不改变 flat config 校验；`portfolio.max_positions` 目前仅 1、`selection` 仅 priority。
    """
    p = Path(path) if path else _root() / CONFIG_PATH
    if not p.is_absolute():
        p = _root() / p
    raw = _read_yaml(p)
    if "symbols" not in raw:
        flat = validate_decision_config(raw)
        return {"symbol": str(symbol).upper(), "strategies": [flat], "portfolio": {"max_positions": 1, "selection": "priority"}}
    entries, portfolio = _symbol_entries(symbol, raw)
    strategies = []
    for pr, _i, e in entries:
        flat = _resolve_binding(symbol, raw, e)
        flat["priority"] = pr
        flat["portfolio"] = copy.deepcopy(portfolio)
        strategies.append(flat)
    return {"symbol": str(symbol).upper(), "strategies": strategies, "portfolio": portfolio}


def load_decision_configs(symbol: Optional[str] = None, path: Optional[str] = None) -> list:
    """按 priority 排序的 resolved flat configs（多策略）。flat research config 返回单元素。"""
    p = Path(path) if path else _root() / CONFIG_PATH
    if not p.is_absolute():
        p = _root() / p
    raw = _read_yaml(p)
    if "symbols" not in raw:
        return [validate_decision_config(raw)]
    return load_decision_portfolio(str(symbol or ""), path=str(p))["strategies"]


def load_decision_config(symbol: Optional[str] = None, path: Optional[str] = None) -> dict:
    """兼容 API：返回该 symbol 的最高优先级 flat config（单策略路径）；多策略用 load_decision_portfolio。"""
    configs = load_decision_configs(symbol=symbol, path=path)
    return configs[0]


def validate_decision_config(cfg: Optional[dict]) -> dict:
    if not isinstance(cfg, dict):
        raise ValueError("strategy_decision config 必须是 mapping")
    if int(cfg.get("schema") or 0) != 1:
        raise ValueError("strategy_decision flat config schema 必须为 1（主 binding 文件由 load_decision_config 解析）")
    sid = str(cfg.get("strategy") or "")
    if sid not in STRATEGY_IDS:
        raise ValueError(f"strategy_decision.strategy 只能是 {'|'.join(STRATEGY_IDS)}")
    rm = str(cfg.get("read_mode") or "none")
    if rm not in READ_MODES:
        raise ValueError("strategy_decision.read_mode 必须是 none|required")
    # order_types / default_order_type: optional for legacy flat configs; shipped
    # releases declare them explicitly. Default for legacy is both (old vp_regime
    # emits limit; old ema/macro emit market); default type is market (vp: limit).
    ots = cfg.get("order_types")
    if ots is None:
        ots = list(ORDER_TYPES)
    if not isinstance(ots, (list, tuple)) or not ots or any(str(x) not in ORDER_TYPES for x in ots):
        raise ValueError(f"strategy_decision.order_types 必须是 {ORDER_TYPES} 的非空子集")
    ots = [str(x) for x in ots]
    default_order_type = str(cfg.get("default_order_type") or ("limit" if sid == "vp_regime" else "market"))
    if default_order_type not in ORDER_TYPES or default_order_type not in ots:
        raise ValueError("strategy_decision.default_order_type 必须是 order_types 之一")
    cfg["order_types"] = ots
    cfg["default_order_type"] = default_order_type
    support = cfg.get("read_support")
    if support is not None and rm not in support:
        raise ValueError(f"read_mode={rm} 不被 release read_support={support} 支持")
    ov = cfg.get("exit_overlay")
    if ov is not None:
        if not isinstance(ov, dict):
            raise ValueError("strategy_decision.exit_overlay 必须是 mapping 或省略（默认 none）")
        om = str(ov.get("mode") or "none")
        if om not in ("none", "be", "atr_trail"):
            raise ValueError("exit_overlay.mode 必须是 none|be|atr_trail")
        if float(ov.get("activation_r", 0) or 0) < 0 or float(ov.get("floor_r", 0) or 0) < 0:
            raise ValueError("exit_overlay activation_r/floor_r 必须 >=0")
        if om == "atr_trail" and float(ov.get("trail_atr", 0) or 0) <= 0:
            raise ValueError("exit_overlay atr_trail 需要 trail_atr>0")
    rd = cfg.get("read") or {}
    mc = rd.get("min_confidence", 0.55)
    if not isinstance(mc, (int, float)) or not (0 <= float(mc) <= 1):
        raise ValueError("strategy_decision.read.min_confidence 应在 0..1")
    risk = cfg.get("risk") or {}
    for k in ("risk_pct", "min_sl_atr", "min_rr", "min_rr_net"):
        v = risk.get(k)
        if not isinstance(v, (int, float)) or float(v) <= 0:
            raise ValueError(f"strategy_decision.risk.{k} 必须是正数")
    if sid == "vp_regime":
        br = cfg.get("branches") or {}
        for name in ("trend", "range"):
            b = br.get(name)
            if not isinstance(b, dict):
                raise ValueError(f"strategy_decision.branches.{name} 缺失")
            if not isinstance(b.get("enabled", True), bool):
                raise ValueError(f"strategy_decision.branches.{name}.enabled 必须是 bool")
    elif sid in ("ema_trend", "ema_adx_band"):
        ep = cfg.get("ema_adx_band") or cfg.get("ema_trend") or {}
        if not isinstance(ep, dict) or not ep:
            raise ValueError(f"strategy_decision.{sid} 参数缺失")
        for k in ("fast", "slow", "trend"):
            if int(ep.get(k) or 0) not in (8, 21, 55, 200):
                raise ValueError(f"{sid}.{k} 必须是 8|21|55|200")
        if not (int(ep["fast"]) < int(ep["slow"]) < int(ep["trend"])):
            raise ValueError(f"{sid} 需要 fast < slow < trend")
        if float(ep.get("atr_stop", 0) or 0) <= 0 or float(ep.get("target_r", 0) or 0) <= 0:
            raise ValueError(f"{sid} atr_stop/target_r 必须为正")
        if str(ep.get("order_type") or "market") != "market":
            raise ValueError(f"{sid} 目前只支持 order_type=market")
        if str(ep.get("allow_side") or "both") not in ("both", "long", "short"):
            raise ValueError(f"{sid}.allow_side 必须是 both|long|short")
        if str(ep.get("signal_timeframe") or "micro") not in ("micro", "macro"):
            raise ValueError(f"{sid}.signal_timeframe 必须是 micro|macro")
        _ev = ep.get("exclude_vol_states") or []
        if not isinstance(_ev, list) or any(str(x) not in ("normal", "compressing", "expanding", "extreme") for x in _ev):
            raise ValueError(f"{sid}.exclude_vol_states 必须是 vol state 列表")
        if not isinstance(ep.get("exclude_squeeze", False), bool):
            raise ValueError(f"{sid}.exclude_squeeze 必须是 bool")
        _mn = float(ep.get("min_adx", 0) or 0); _mx = float(ep.get("max_adx", 0) or 0)
        if _mn < 0 or _mx < 0 or (_mx and _mx < _mn):
            raise ValueError(f"{sid} min_adx/max_adx 无效（max_adx 为 0 关闭）")
    elif sid == "macro_pullback":
        pp = cfg.get("macro_pullback")
        if not isinstance(pp, dict) or not pp:
            raise ValueError("strategy_decision.macro_pullback 参数缺失")
        for k in ("fast_ema", "slow_ema", "trend_ema"):
            if int(pp.get(k) or 0) not in (8, 21, 55, 200):
                raise ValueError(f"macro_pullback.{k} 必须是 8|21|55|200")
        if not (int(pp["fast_ema"]) < int(pp["slow_ema"]) < int(pp["trend_ema"])):
            raise ValueError("macro_pullback 需要 fast_ema < slow_ema < trend_ema")
        if float(pp.get("atr_stop", 0) or 0) <= 0 or float(pp.get("target_r", 0) or 0) <= 0:
            raise ValueError("macro_pullback atr_stop/target_r 必须为正")
        if str(pp.get("order_type") or "market") != "market":
            raise ValueError("macro_pullback 目前只支持 order_type=market")
        if str(pp.get("allow_side") or "both") not in ("both", "long", "short"):
            raise ValueError("macro_pullback.allow_side 必须是 both|long|short")
        if not (0 < float(pp.get("rsi_long_max", 40)) < 50) or not (50 < float(pp.get("rsi_short_min", 60)) < 100):
            raise ValueError("macro_pullback RSI thresholds 无效")
    elif sid == "xaut_trend_pullback_short":
        xp = cfg.get("xaut_trend_pullback_short")
        if not isinstance(xp, dict) or not xp:
            raise ValueError("strategy_decision.xaut_trend_pullback_short 参数缺失")
        if float(xp.get("atr_stop", 0) or 0) <= 0 or float(xp.get("target_r", 0) or 0) <= 0:
            raise ValueError("xaut_trend_pullback_short atr_stop/target_r 必须为正")
        if str(xp.get("order_type") or "limit") != "limit":
            raise ValueError("xaut_trend_pullback_short 目前只支持 order_type=limit")
        if not (0 <= float(xp.get("min_atr_percentile", 50)) <= 100):
            raise ValueError("xaut_trend_pullback_short min_atr_percentile 应在 0..100")
    elif sid == "ny_pdvah_rejection_short":
        xp = cfg.get("ny_pdvah_rejection_short")
        if not isinstance(xp, dict) or not xp:
            raise ValueError("strategy_decision.ny_pdvah_rejection_short 参数缺失")
        if not (0 <= int(xp.get("hour_start", 12)) < int(xp.get("hour_end", 17)) <= 24):
            raise ValueError("ny_pdvah_rejection_short hour_start/hour_end 无效")
        if float(xp.get("stop_h_atr", 0) or 0) <= 0 or float(xp.get("target_r", 0) or 0) <= 0:
            raise ValueError("ny_pdvah_rejection_short stop_h_atr/target_r 必须为正")
        if str(xp.get("order_type") or "market") != "market":
            raise ValueError("ny_pdvah_rejection_short 目前只支持 order_type=market")
        if not (0 <= float(xp.get("min_atr_percentile", 40)) <= 100):
            raise ValueError("ny_pdvah_rejection_short min_atr_percentile 应在 0..100")
    elif sid == "eth_fund_short":
        xp = cfg.get("eth_fund_short")
        if not isinstance(xp, dict) or not xp:
            raise ValueError("strategy_decision.eth_fund_short 参数缺失")
        if float(xp.get("atr_stop", 0) or 0) <= 0 or float(xp.get("target_r", 0) or 0) <= 0:
            raise ValueError("eth_fund_short atr_stop/target_r 必须为正")
        if str(xp.get("order_type") or "market") != "market":
            raise ValueError("eth_fund_short 目前只支持 order_type=market")
        if not (0 <= float(xp.get("min_atr_percentile", 15)) <= 100):
            raise ValueError("eth_fund_short min_atr_percentile 应在 0..100")
        if str(xp.get("session") or "ny_overlap") not in ("ny_overlap", "london_ny", "weekday"):
            raise ValueError("eth_fund_short session 无效")
        if str(xp.get("trend_mode") or "ma2_px55") not in ("ma2", "ma2_px55", "ma3", "ma3_px55"):
            raise ValueError("eth_fund_short trend_mode 无效")
    elif sid == "btc_pdva":
        xp = cfg.get("btc_pdva")
        if not isinstance(xp, dict) or not xp:
            raise ValueError("strategy_decision.btc_pdva 参数缺失")
        if float(xp.get("atr_stop", 0) or 0) <= 0 or float(xp.get("target_r", 0) or 0) <= 0:
            raise ValueError("btc_pdva atr_stop/target_r 必须为正")
        if str(xp.get("order_type") or "market") != "market":
            raise ValueError("btc_pdva 目前只支持 order_type=market")
        if not (0 <= float(xp.get("min_atr_percentile", 30)) <= 100):
            raise ValueError("btc_pdva min_atr_percentile 应在 0..100")
        if str(xp.get("session") or "ny_overlap") not in ("ny_overlap", "london_ny", "weekday"):
            raise ValueError("btc_pdva session 无效")
        if str(xp.get("trend_mode") or "ma2_px55") not in ("ma2", "ma2_px55", "ma3", "ma3_px55"):
            raise ValueError("btc_pdva trend_mode 无效")
    elif sid == "xaut_pdva_short":
        xp = cfg.get("xaut_pdva_short")
        if not isinstance(xp, dict) or not xp:
            raise ValueError("strategy_decision.xaut_pdva_short 参数缺失")
        if float(xp.get("stop_atr", 0) or 0) <= 0 or float(xp.get("target_r", 0) or 0) <= 0:
            raise ValueError("xaut_pdva_short stop_atr/target_r 必须为正")
        if str(xp.get("order_type") or "market") != "market":
            raise ValueError("xaut_pdva_short 目前只支持 order_type=market")
        if not (0 <= float(xp.get("min_atr_percentile", 60)) <= 100):
            raise ValueError("xaut_pdva_short min_atr_percentile 应在 0..100")
    elif sid == "eth_funding_short":
        xp = cfg.get("eth_funding_short")
        if not isinstance(xp, dict) or not xp:
            raise ValueError("strategy_decision.eth_funding_short 参数缺失")
        if float(xp.get("atr_stop", 0) or 0) <= 0 or float(xp.get("target_r", 0) or 0) <= 0:
            raise ValueError("eth_funding_short atr_stop/target_r 必须为正")
        if str(xp.get("order_type") or "market") != "market":
            raise ValueError("eth_funding_short 目前只支持 order_type=market")
        if not (0 <= float(xp.get("min_atr_percentile", 60)) <= 100):
            raise ValueError("eth_funding_short min_atr_percentile 应在 0..100")
        if not (0 <= float(xp.get("funding_pct_threshold", 85)) <= 100):
            raise ValueError("eth_funding_short funding_pct_threshold 应在 0..100")
        if not (0 < float(xp.get("max_tp_pct", 20)) <= 100):
            raise ValueError("eth_funding_short max_tp_pct 应在 (0,100]")
    elif sid == "eth_trend_short":
        xp = cfg.get("eth_trend_short")
        if not isinstance(xp, dict) or not xp:
            raise ValueError("strategy_decision.eth_trend_short 参数缺失")
        if float(xp.get("atr_stop", 0) or 0) <= 0 or float(xp.get("target_r", 0) or 0) <= 0:
            raise ValueError("eth_trend_short atr_stop/target_r 必须为正")
        if str(xp.get("order_type") or "market") != "market":
            raise ValueError("eth_trend_short 目前只支持 order_type=market")
        if not (0 <= float(xp.get("min_atr_percentile", 60)) <= 100):
            raise ValueError("eth_trend_short min_atr_percentile 应在 0..100")
        if not (0 <= float(xp.get("rsi_min", 65)) <= 100):
            raise ValueError("eth_trend_short rsi_min 应在 0..100")
    elif sid == "capitulation_bounce_long":
        xp = cfg.get("capitulation_bounce_long")
        if not isinstance(xp, dict) or not xp:
            raise ValueError("strategy_decision.capitulation_bounce_long 参数缺失")
        if float(xp.get("stop_h_atr", 0) or 0) <= 0 or float(xp.get("target_r", 0) or 0) <= 0:
            raise ValueError("capitulation_bounce_long stop_h_atr/target_r 必须为正")
        if str(xp.get("order_type") or "market") != "market":
            raise ValueError("capitulation_bounce_long 目前只支持 order_type=market")
        if not (0 <= float(xp.get("min_atr_percentile", 30)) <= 100):
            raise ValueError("capitulation_bounce_long min_atr_percentile 应在 0..100")
    elif sid == "xaut_val_reclaim_long":
        xp = cfg.get("xaut_val_reclaim_long")
        if not isinstance(xp, dict) or not xp:
            raise ValueError("strategy_decision.xaut_val_reclaim_long 参数缺失")
        if float(xp.get("atr_stop", 0) or 0) <= 0 or float(xp.get("target_r", 0) or 0) <= 0:
            raise ValueError("xaut_val_reclaim_long atr_stop/target_r 必须为正")
        if str(xp.get("order_type") or "market") != "market":
            raise ValueError("xaut_val_reclaim_long 目前只支持 order_type=market")
        if not (0 <= float(xp.get("min_atr_percentile", 30)) <= 100):
            raise ValueError("xaut_val_reclaim_long min_atr_percentile 应在 0..100")
    elif sid == "trend_pullback_limit":
        tp = cfg.get("trend_pullback_limit")
        if not isinstance(tp, dict) or not tp:
            raise ValueError("strategy_decision.trend_pullback_limit 参数缺失")
        if not (0 < float(tp.get("rsi_long_max", 50)) <= 50) or not (50 <= float(tp.get("rsi_short_min", 50)) < 100):
            raise ValueError("trend_pullback_limit RSI thresholds 无效")
        if float(tp.get("atr_stop", 0) or 0) <= 0 or float(tp.get("target_r", 0) or 0) <= 0:
            raise ValueError("trend_pullback_limit atr_stop/target_r 必须为正")
        if str(tp.get("order_type") or "limit") != "limit":
            raise ValueError("trend_pullback_limit 目前只支持 order_type=limit")
        if str(tp.get("allow_side") or "both") not in ("both", "long", "short"):
            raise ValueError("trend_pullback_limit.allow_side 必须是 both|long|short")
    elif sid == "squeeze_breakout":
        sp = cfg.get("squeeze_breakout")
        if not isinstance(sp, dict):
            raise ValueError("strategy_decision.squeeze_breakout 缺失")
        if not (0 <= float(sp.get("max_bandwidth_percentile", 20)) <= 100):
            raise ValueError("squeeze_breakout.max_bandwidth_percentile 应在 0..100")
        if float(sp.get("atr_stop", 0) or 0) <= 0 or float(sp.get("target_r", 0) or 0) <= 0:
            raise ValueError("squeeze_breakout atr_stop/target_r 必须为正")
        if str(sp.get("order_type") or "market") != "market":
            raise ValueError("squeeze_breakout 目前只支持 order_type=market")
    # Strategy params may carry a default/legacy order_type; it must be allowed.
    for _key in ("ema_adx_band", "ema_trend", "macro_pullback", "squeeze_breakout", "trend_pullback_limit", "xaut_trend_pullback_short", "xaut_val_reclaim_long", "ny_pdvah_rejection_short", "capitulation_bounce_long", "eth_trend_short", "eth_funding_short", "xaut_pdva_short", "btc_pdva", "eth_fund_short"):
        _pp = cfg.get(_key)
        if isinstance(_pp, dict) and _pp.get("order_type"):
            if str(_pp["order_type"]).lower() not in cfg.get("order_types", list(ORDER_TYPES)):
                raise ValueError(f"strategy_decision.{_key}.order_type 不被 order_types 支持")
    return cfg


def cost_model(symbol: str) -> dict:
    """成本口径：taker fee（execution.yaml）+ 品种 sl_slippage_buffer（instruments.yaml 绝对价格）。"""
    import yaml
    from src.pipeline.symbol_config import instrument_base
    from src.utils.path_utils import resolve_project_root
    p = Path(resolve_project_root()) / "config" / "execution.yaml"
    fee = float((yaml.safe_load(p.read_text(encoding="utf-8")) or {}).get("taker_fee_rate", 0.001) or 0.0) if p.exists() else 0.001
    slip = float((instrument_base(symbol) or {}).get("sl_slippage_buffer") or 0.0)
    return {"taker_fee_rate": fee, "sl_slippage_buffer": slip}
