"""eth_fund_short — ETH fresh funding-crowding short with EMA21/55 + px55; no EMA200.

Weekday NY overlap 12–17 UTC (bar-open), funding 90-event pct > 82,
micro ATR percentile >= 15, EMA21<EMA55 and close<EMA55.
Market short next open; SL=4×micro ATR; TP=4R; 72h audit; live no position timeout.
"""
from __future__ import annotations

from datetime import datetime, timezone

from .vp_regime import _checks_empty, _ev, _hold, _num


def evaluate_eth_fund_short(observation: dict, cfg: dict, risk_cfg: dict, cost: dict, pending_timeout_min: int) -> dict:
    p = cfg.get("eth_fund_short") or {}
    micro = (observation.get("timeframes") or {}).get("micro") or {}
    macro = (observation.get("timeframes") or {}).get("macro") or {}
    fr = (observation.get("positioning") or {}).get("funding_rate") or {}
    pr = micro.get("price") or {}; vo = micro.get("volatility") or {}
    tr = macro.get("trend") or {}; ema = tr.get("ema") or {}
    close = _num(pr.get("close")); atr = _num((vo.get("atr") or {}).get("value")); atr_pct = _num((vo.get("atr") or {}).get("percentile"))
    f_pct = _num(fr.get("percentile_90e")); f_last = _num(fr.get("last"))
    e21 = _num((ema.get("21") or {}).get("value")); e55 = _num((ema.get("55") or {}).get("value")); mclose = _num((macro.get("price") or {}).get("close"))
    dt = datetime.fromtimestamp(int(observation["ts"]) / 1000, tz=timezone.utc); day = dt.weekday(); hr = dt.hour
    evidence = [_ev("context.weekday_open_utc", f"weekday={day} ({dt.strftime('%A')})"), _ev("context.hour_open_utc", f"hour={hr}"),
                _ev("timeframes.macro.trend.ema.21", f"EMA21={e21}"), _ev("timeframes.macro.trend.ema.55", f"EMA55={e55}"),
                _ev("timeframes.macro.price.close", f"macro close={mclose}"), _ev("positioning.funding_rate.percentile_90e", f"funding 90-event pct={f_pct}"),
                _ev("positioning.funding_rate.last", f"funding last={f_last}"), _ev("timeframes.micro.volatility.atr.percentile", f"ATR pct={atr_pct}"),
                _ev("timeframes.micro.price.close", f"close={close}"), _ev("timeframes.micro.volatility.atr.value", f"micro ATR={atr}")]
    if any(x is None for x in (close, atr, atr_pct, f_pct, e21, e55, mclose)) or atr <= 0:
        return _hold("eth_fund_short", "missing inputs", ["missing_inputs"], evidence, _checks_empty())
    session = str(p.get("session", "ny_overlap"))
    in_sess = day < 5 and 12 <= hr < 17 if session == "ny_overlap" else (day < 5 and 7 <= hr < 21 if session == "london_ny" else day < 5)
    if not in_sess:
        return _hold("eth_fund_short", f"{session} session filter (bar-open UTC)", ["session_filter"], evidence, _checks_empty())
    mode = str(p.get("trend_mode", "ma2_px55"))
    if mode == "ma2": bear = e21 < e55
    elif mode == "ma2_px55": bear = e21 < e55 and mclose < e55
    elif mode == "ma3":
        e8 = _num((ema.get("8") or {}).get("value")); bear = e8 is not None and e8 < e21 < e55
    elif mode == "ma3_px55":
        e8 = _num((ema.get("8") or {}).get("value")); bear = e8 is not None and e8 < e21 < e55 and mclose < e55
    else: raise ValueError(mode)
    if not bear:
        return _hold("eth_fund_short", "no bearish 21/55 + px55 backdrop", ["trend_filter"], evidence, _checks_empty())
    fthr = float(p.get("funding_pct_threshold", 82.0))
    if f_pct <= fthr:
        return _hold("eth_fund_short", f"funding percentile {f_pct} <= {fthr}", ["funding_filter"], evidence, _checks_empty())
    atr_min = float(p.get("min_atr_percentile", 15.0))
    if atr_pct < atr_min:
        return _hold("eth_fund_short", f"ATR percentile {atr_pct} < {atr_min}", ["atr_filter"], evidence, _checks_empty())
    stop_atr = float(p.get("atr_stop", 4.0)); target_r = float(p.get("target_r", 4.0))
    if stop_atr <= 0 or target_r <= 0: return _hold("eth_fund_short", "invalid risk", ["invalid_risk"], evidence, _checks_empty())
    risk_dist = stop_atr * atr; entry = close; sl = entry + risk_dist; tp = entry - target_r * risk_dist
    checks = _checks_empty(); checks["rr"] = target_r >= float(risk_cfg.get("min_rr", 1.2)) - 1e-12
    fees = 2.0 * float(cost.get("taker_fee_rate", 0.0)); slip = float(cost.get("sl_slippage_buffer", 0.0))
    rr_net = (target_r * risk_dist - fees * entry) / (risk_dist + slip) if risk_dist + slip > 0 else -1.0
    checks["rr_net"] = rr_net >= float(risk_cfg.get("min_rr_net", 0.0001)); checks["cost"] = bool(checks["rr_net"]); checks["sl_atr"] = stop_atr >= float(risk_cfg.get("min_sl_atr", 0.5)) - 1e-12; checks["entry_distance"] = None
    if not (checks["rr"] and checks["rr_net"] and checks["sl_atr"]):
        fails = [k for k in ("rr", "rr_net", "sl_atr") if not checks[k]]
        return _hold("eth_fund_short", f"risk/cost gate failed: {','.join(fails)}", ["risk_gate"] + [f"{k}_failed" for k in fails], evidence, checks)
    order = {"order_type": "market", "entry": round(entry, 8), "stop_loss": round(sl, 8), "take_profit": round(tp, 8),
             "risk_pct": float(risk_cfg.get("risk_pct", 0.5)), "reward_risk": round(target_r, 4), "reward_risk_net": round(rr_net, 4), "pending_timeout_min": 0}
    _ = pending_timeout_min
    return {"branch": "eth_fund_short", "decision": {"action": "enter", "side": "short", "order_intent": order,
            "reason": f"eth_fund_short: {session} weekday bar-open; funding pct {f_pct:.1f}; ATR pct {atr_pct:.1f}; EMA21 {e21:.2f} < EMA55 {e55:.2f}; close {close:.2f} < EMA55; SL {sl:.2f}; TP {tp:.2f}; net RR {rr_net:.2f}",
            "reason_codes": ["eth_fund_short_setup"], "evidence": evidence, "degraded": False, "degraded_reason": None},
            "risk": {"checks": checks, "notes": []}}
