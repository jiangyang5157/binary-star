"""Step4 builder：Observation + 可选 Step3 read → 本地 vp_regime → OrderIntent → artifact payload。"""
from __future__ import annotations

from typing import Any, Dict, Optional

from src.pipeline.observation_read import validate_read_grounding, validate_read_payload
from src.pipeline.strategy_decision.config import cost_model
from src.pipeline.strategy_decision.vp_regime import evaluate_vp_regime
from src.pipeline.strategy_decision.ema_trend import evaluate_ema_trend
from src.pipeline.strategy_decision.squeeze_breakout import evaluate_squeeze_breakout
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


def _read_ok(read_record: Optional[dict], observation: dict) -> Optional[dict]:
    """required 模式：read 必须 schema + grounding 通过；返回 read dict 或 None。"""
    if not isinstance(read_record, dict):
        return None
    rd = read_record.get("read")
    try:
        validate_read_payload(rd)
        validate_read_grounding(rd, observation)
    except Exception:  # noqa: BLE001
        return None
    if str(read_record.get("schema") or "") != "observation_read/v1":
        return None
    if not read_record.get("key"):
        return None
    return rd


def decide(observation: dict, dec_cfg: dict, cost: dict, pending_timeout_min: int, *,
           read_record: Optional[dict] = None, read_mode: Optional[str] = None) -> dict:
    """纯决策（无 IO/无 LLM）：返回 branch/decision/risk/read 使用情况。

    read_mode=none：不读 read；required：read 必须有效（否则 fail-closed hold），且只作 filter/veto，
    不改 entry/SL/TP/size；read 失败/不符合方向/低 confidence/conflicting → 不出新 order。
    """
    mode = str(read_mode or dec_cfg.get("read_mode") or "none")
    if mode not in ("none", "required"):
        raise ValueError(f"read_mode 必须是 none|required: {mode!r}")
    sid = str(dec_cfg.get("strategy") or STRATEGY_ID)
    if sid == "vp_regime":
        eff = evaluate_vp_regime(observation, dec_cfg, dec_cfg.get("risk") or {}, cost, int(pending_timeout_min))
    elif sid in ("ema_trend", "ema_adx_band"):
        eff = evaluate_ema_trend(observation, dec_cfg, dec_cfg.get("risk") or {}, cost, int(pending_timeout_min))
    elif sid == "squeeze_breakout":
        eff = evaluate_squeeze_breakout(observation, dec_cfg, dec_cfg.get("risk") or {}, cost, int(pending_timeout_min))
    else:
        raise ValueError(f"unknown strategy: {sid}")
    branch = eff["branch"]; decision = eff["decision"]; risk = eff["risk"]
    risk.setdefault("checks", {})
    read_used = False; read_key = ""; read_val = None
    if mode == "required":
        read_val = _read_ok(read_record, observation)
        if read_val is None:
            decision.update({"action": "hold", "side": "none", "order_intent": None,
                             "reason": "observation_read unavailable/invalid (required)",
                             "reason_codes": ["observation_read_unavailable"],
                             "degraded": True, "degraded_reason": "observation_read_unavailable"})
            risk["checks"]["read_gate"] = False
            risk.setdefault("notes", []).append("read_mode=required but read missing/invalid; fail-closed")
            read_used = False; read_key = ""
        else:
            read_used = True; read_key = str(read_record.get("key") or "")
            if decision.get("action") == "enter":
                side = decision.get("side"); want = "bullish" if side == "long" else "bearish"
                bias = str(read_val.get("bias") or ""); conf = float(read_val.get("confidence") or 0.0)
                align = str(read_val.get("timeframe_alignment") or "")
                rd_cfg = dec_cfg.get("read") or {}
                min_conf = float(rd_cfg.get("min_confidence", 0.55))
                checks = {"bias_ok": bias == want, "confidence_ok": conf >= min_conf,
                          "alignment_ok": (align != "conflicting") if rd_cfg.get("require_alignment_not_conflicting", True) else True}
                ok = all(checks.values())
                risk["checks"]["read_gate"] = ok
                if not ok:
                    fails = [k for k, v in checks.items() if not v]
                    decision.update({"action": "hold", "side": "none", "order_intent": None,
                                     "reason": f"read gate failed: {','.join(fails)} (bias={bias}, confidence={conf}, alignment={align})",
                                     "reason_codes": ["read_gate"] + [f"read_{k}" for k in fails],
                                     "degraded": False, "degraded_reason": None})
            else:
                risk["checks"]["read_gate"] = None   # local hold; read loaded but no order to gate
    else:
        risk["checks"]["read_gate"] = None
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
