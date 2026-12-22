"""strategy_decision builder: observation → bound strategies → OrderIntent → artifact payload (0 LLM)."""
from __future__ import annotations

from typing import Any, Dict, Optional

from src.pipeline.strategy_decision.config import cost_model
from src.pipeline.strategy_decision.vp_regime import evaluate_vp_regime
from src.pipeline.strategy_decision.ema_trend import evaluate_ema_trend
from src.pipeline.strategy_decision.squeeze_breakout import evaluate_squeeze_breakout
from src.pipeline.strategy_decision.macro_pullback import evaluate_macro_pullback
from src.pipeline.strategy_decision.trend_pullback_limit import evaluate_trend_pullback_limit
from src.pipeline.strategy_decision.xaut_trend_pullback_short import evaluate_xaut_trend_pullback_short
from src.pipeline.strategy_decision.xaut_val_reclaim_long import evaluate_xaut_val_reclaim_long
from src.pipeline.strategy_decision.ny_pdvah_rejection_short import evaluate_ny_pdvah_rejection_short
from src.pipeline.strategy_decision.capitulation_bounce_long import evaluate_capitulation_bounce_long
from src.pipeline.strategy_decision.eth_trend_short import evaluate_eth_trend_short
from src.pipeline.strategy_decision.eth_funding_short import evaluate_eth_funding_short
from src.pipeline.strategy_decision.xaut_pdva_short import evaluate_xaut_pdva_short
from src.pipeline.strategy_decision.btc_pdva import evaluate_btc_pdva
from src.pipeline.strategy_decision.eth_fund_short import evaluate_eth_fund_short
from src.store import artifacts, keys

STAGE = "strategy_decision"
SCHEMA = "strategy_decision/v1"
STRATEGY_ID = "vp_regime"


def strategy_identity(dec_cfg: dict) -> dict:
    """strategy/risk hash（新版本常量 + 参数；成本 hash 在 builder 里按 symbol 另算）。

    vp_regime hash 公式保持不变（兼容已有 artifacts）；新策略 hash 含自己的参数块。
    """
    sid = str(dec_cfg.get("strategy") or STRATEGY_ID)
    if sid == "vp_regime":
        h = {"strategy_id": sid, "version": keys.STRATEGY_DECISION_VERSION,
             "branches": dec_cfg.get("branches") or {}, "read": dec_cfg.get("read") or {}}
    else:
        params = dec_cfg.get(sid)
        if sid == "ema_adx_band":
            params = dec_cfg.get("ema_adx_band") or dec_cfg.get("ema_trend") or {}
        h = {"strategy_id": sid, "version": keys.STRATEGY_DECISION_VERSION,
             "config": params or {}, "read": dec_cfg.get("read") or {}}
        if dec_cfg.get("release"):
            h["release"] = dec_cfg.get("release")
    return {"strategy_id": sid, "strategy_hash": keys.canon_hash(h),
            "risk_hash": keys.canon_hash(dec_cfg.get("risk") or {})}


def decide(observation: dict, dec_cfg: dict, cost: dict, pending_timeout_min: int, *,
           read_record: Optional[dict] = None, read_mode: Optional[str] = None) -> dict:
    """纯决策（无 IO/无 LLM）：返回 branch/decision/risk/read 使用情况。

    read_mode=none：不读 read；required：read 必须有效（否则 fail-closed hold），且只作 filter/veto，
    不改 entry/SL/TP/size；read 失败/不符合方向/低 confidence/conflicting → 不出新 order。
    """
    mode = str(read_mode or dec_cfg.get("read_mode") or "none")
    if mode != "none":
        raise ValueError("read_mode=required is removed: 0-LLM architecture (read_mode must be none)")
    sid = str(dec_cfg.get("strategy") or STRATEGY_ID)
    if sid == "vp_regime":
        eff = evaluate_vp_regime(observation, dec_cfg, dec_cfg.get("risk") or {}, cost, int(pending_timeout_min))
    elif sid in ("ema_trend", "ema_adx_band"):
        eff = evaluate_ema_trend(observation, dec_cfg, dec_cfg.get("risk") or {}, cost, int(pending_timeout_min))
    elif sid == "squeeze_breakout":
        eff = evaluate_squeeze_breakout(observation, dec_cfg, dec_cfg.get("risk") or {}, cost, int(pending_timeout_min))
    elif sid == "macro_pullback":
        eff = evaluate_macro_pullback(observation, dec_cfg, dec_cfg.get("risk") or {}, cost, int(pending_timeout_min))
    elif sid == "trend_pullback_limit":
        eff = evaluate_trend_pullback_limit(observation, dec_cfg, dec_cfg.get("risk") or {}, cost, int(pending_timeout_min))
    elif sid == "xaut_trend_pullback_short":
        eff = evaluate_xaut_trend_pullback_short(observation, dec_cfg, dec_cfg.get("risk") or {}, cost, int(pending_timeout_min))
    elif sid == "xaut_val_reclaim_long":
        eff = evaluate_xaut_val_reclaim_long(observation, dec_cfg, dec_cfg.get("risk") or {}, cost, int(pending_timeout_min))
    elif sid == "ny_pdvah_rejection_short":
        eff = evaluate_ny_pdvah_rejection_short(observation, dec_cfg, dec_cfg.get("risk") or {}, cost, int(pending_timeout_min))
    elif sid == "capitulation_bounce_long":
        eff = evaluate_capitulation_bounce_long(observation, dec_cfg, dec_cfg.get("risk") or {}, cost, int(pending_timeout_min))
    elif sid == "eth_trend_short":
        eff = evaluate_eth_trend_short(observation, dec_cfg, dec_cfg.get("risk") or {}, cost, int(pending_timeout_min))
    elif sid == "eth_funding_short":
        eff = evaluate_eth_funding_short(observation, dec_cfg, dec_cfg.get("risk") or {}, cost, int(pending_timeout_min))
    elif sid == "xaut_pdva_short":
        eff = evaluate_xaut_pdva_short(observation, dec_cfg, dec_cfg.get("risk") or {}, cost, int(pending_timeout_min))
    elif sid == "btc_pdva":
        eff = evaluate_btc_pdva(observation, dec_cfg, dec_cfg.get("risk") or {}, cost, int(pending_timeout_min))
    elif sid == "eth_fund_short":
        eff = evaluate_eth_fund_short(observation, dec_cfg, dec_cfg.get("risk") or {}, cost, int(pending_timeout_min))
    else:
        raise ValueError(f"unknown strategy: {sid}")
    branch = eff["branch"]; decision = eff["decision"]; risk = eff["risk"]
    if str(decision.get("action") or "") == "enter":
        oi = decision.get("order_intent")
        if isinstance(oi, dict):
            otype = str(oi.get("order_type") or dec_cfg.get("default_order_type") or "market").lower()
            allowed = [str(x).lower() for x in (dec_cfg.get("order_types") or ["market", "limit"])]
            if otype not in allowed:
                raise ValueError(f"order_type={otype!r} not allowed by release order_types={allowed}")
            oi["order_type"] = otype
            if otype == "limit" and oi.get("limit_price") is None:
                oi["limit_price"] = oi.get("entry")
    risk.setdefault("checks", {})
    risk["checks"]["read_gate"] = None
    read_used = False; read_key = ""
    mode = "none"
    return {"branch": branch, "decision": decision, "risk": risk, "read_mode": mode,
            "read_used": read_used, "observation_read_key": read_key or None}


def build_decision_artifact(symbol: str, ts: int, observation: dict, cfg: dict, dec_cfg: dict, *,
                            cost: Optional[dict] = None, pending_timeout_min: Optional[int] = None,
                            read_record: Optional[dict] = None, read_mode: Optional[str] = None,
                            write: bool = True) -> dict:
    """构造 strategy_decision artifact payload（可写盘）；key 含 observation/strategy/read/risk/cost。"""
    from src.pipeline import profile as _profile
    symbol = str(symbol).upper()
    sid = str(dec_cfg.get("strategy") or STRATEGY_ID)
    ident = strategy_identity(dec_cfg)
    cost = cost if cost is not None else cost_model(symbol)
    if pending_timeout_min is None:
        pending_timeout_min = int(_profile.active_profile(cfg).get("pending_timeout_minutes", 120))
    res = decide(observation, dec_cfg, cost, int(pending_timeout_min),
                 read_record=read_record, read_mode=read_mode)
    cost_hash = keys.canon_hash(cost)
    rkey = keys.strategy_decision_key(str(observation.get("key") or ""), sid,
                                      ident["strategy_hash"], res["read_mode"],
                                      res.get("observation_read_key") or "", ident["risk_hash"], cost_hash)
    payload: Dict[str, Any] = {
        "key": rkey, "stage": STAGE, "schema": SCHEMA,
        "symbol": symbol, "ts": int(ts),
        "observation_key": observation.get("key"),
        "observation_ref": f"observation/{keys.ts_name(int(ts))}_{observation.get('key')}.json",
        "strategy_id": sid, "strategy_version": keys.STRATEGY_DECISION_VERSION,
        "release": dec_cfg.get("release"),
        "strategy_hash": ident["strategy_hash"],
        "branch": res["branch"],
        "read_mode": res["read_mode"], "read_used": bool(res["read_used"]),
        "observation_read_key": res.get("observation_read_key"),
        "observation_read_ref": (f"observation_read/{keys.ts_name(int(ts))}_{res['observation_read_key']}.json"
                                 if res.get("observation_read_key") else None),
        "decision": res["decision"], "risk": res["risk"],
        "config_hashes": {"strategy": ident["strategy_hash"], "risk": ident["risk_hash"], "cost": cost_hash},
        "cost_model": cost, "pending_timeout_min": int(pending_timeout_min),
        "created_at": keys.now_iso(),
    }
    if write:
        artifacts.write_artifact(STAGE, symbol, int(ts), rkey, payload, cfg)
    return payload
