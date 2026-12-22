"""btc_pdva — BTC Step13 fresh prior-day Value Area mean-reversion (EMA21/55 + px55; no EMA200).

Weekday NY overlap 12–17 UTC (bar-open). Long: prior-day VAL sweep + close back above VAL,
with EMA21>EMA55 and close>EMA55. Short mirror (VAH rejection). ATR pct>=30;
stop 3.5×micro ATR; TP 3R; market next open; no position timeout.
"""
from __future__ import annotations

from datetime import datetime, timezone

from .vp_regime import _checks_empty, _ev, _hold, _num


def evaluate_btc_pdva(observation: dict, cfg: dict, risk_cfg: dict, cost: dict, pending_timeout_min: int) -> dict:
    p = cfg.get("btc_pdva") or {}
    micro = (observation.get("timeframes") or {}).get("micro") or {}
    macro = (observation.get("timeframes") or {}).get("macro") or {}
    levels = observation.get("levels") or {}; pd_lv = levels.get("prior_day") or {}
    pr = micro.get("price") or {}; vo = micro.get("volatility") or {}
    tr = macro.get("trend") or {}; ema = tr.get("ema") or {}
    close = _num(pr.get("close")); high = _num(pr.get("high")); low = _num(pr.get("low"))
    m_atr = _num((vo.get("atr") or {}).get("value")); atr_pct = _num((vo.get("atr") or {}).get("percentile"))
    vah = _num(pd_lv.get("vah")); val = _num(pd_lv.get("val"))
    e21 = _num((ema.get("21") or {}).get("value")); e55 = _num((ema.get("55") or {}).get("value")); m_close = _num((macro.get("price") or {}).get("close"))
    dt = datetime.fromtimestamp(int(observation["ts"]) / 1000, tz=timezone.utc); day = dt.weekday(); hr = dt.hour
    evidence = [_ev("context.weekday_open_utc", f"weekday={day} ({dt.strftime('%A')})"), _ev("context.hour_open_utc", f"hour={hr}"),
                _ev("timeframes.micro.price.high", f"high={high}"), _ev("timeframes.micro.price.low", f"low={low}"), _ev("timeframes.micro.price.close", f"close={close}"),
                _ev("levels.prior_day.vah", f"prior-day VAH={vah}"), _ev("levels.prior_day.val", f"prior-day VAL={val}"),
                _ev("timeframes.macro.trend.ema.21", f"EMA21={e21}"), _ev("timeframes.macro.trend.ema.55", f"EMA55={e55}"),
                _ev("timeframes.micro.volatility.atr.percentile", f"ATR pct={atr_pct}")]
    if any(x is None for x in (close, high, low, m_atr, atr_pct, vah, val, e21, e55, m_close)) or m_atr <= 0:
        return _hold("btc_pdva", "missing inputs", ["missing_inputs"], evidence, _checks_empty())
    session = str(p.get("session", "ny_overlap"))
    in_sess = True
    if session == "weekday": in_sess = day < 5
    elif session == "ny_overlap": in_sess = day < 5 and 12 <= hr < 17
    elif session == "london_ny": in_sess = day < 5 and 7 <= hr < 21
    if not in_sess:
        return _hold("btc_pdva", f"{session} session filter (bar-open UTC)", ["session_filter"], evidence, _checks_empty())
    if atr_pct < float(p.get("min_atr_percentile", 30)):
        return _hold("btc_pdva", f"ATR percentile {atr_pct} < {p.get('min_atr_percentile', 30)}", ["atr_filter"], evidence, _checks_empty())
    mode = str(p.get("trend_mode", "ma2_px55"))
    if mode == "ma2": bull = e21 > e55; bear = e21 < e55
    elif mode == "ma2_px55": bull = e21 > e55 and m_close > e55; bear = e21 < e55 and m_close < e55
    elif mode == "ma3":
        e8 = _num((ema.get("8") or {}).get("value")); bull = e8 is not None and e8 > e21 > e55; bear = e8 is not None and e8 < e21 < e55
    elif mode == "ma3_px55":
        e8 = _num((ema.get("8") or {}).get("value")); bull = e8 is not None and e8 > e21 > e55 and m_close > e55; bear = e8 is not None and e8 < e21 < e55 and m_close < e55
    else:
        raise ValueError(mode)
    side = None
    if bull and low <= val and close > val: side = "long"
    elif bear and high >= vah and close < vah: side = "short"
    if side is None:
        return _hold("btc_pdva", "no prior-day VA sweep/reclaim with 21/55 backdrop", ["no_pdva_setup"], evidence, _checks_empty())
    stop_atr = float(p.get("atr_stop", 3.5)); target_r = float(p.get("target_r", 3.0))
    if stop_atr <= 0 or target_r <= 0: return _hold("btc_pdva", "invalid risk params", ["invalid_risk"], evidence, _checks_empty())
    risk_dist = stop_atr * m_atr; entry = close
    sl = entry - risk_dist if side == "long" else entry + risk_dist
    tp = entry + target_r * risk_dist if side == "long" else entry - target_r * risk_dist
    checks = _checks_empty()
    checks["rr"] = target_r >= float(risk_cfg.get("min_rr", 1.2)) - 1e-12
    checks["sl_atr"] = stop_atr >= float(risk_cfg.get("min_sl_atr", 0.5)) - 1e-12
    fees = 2.0 * float(cost.get("taker_fee_rate", 0.0)); slip = float(cost.get("sl_slippage_buffer", 0.0))
    rr_net = (target_r * risk_dist - fees * entry) / (risk_dist + slip) if risk_dist + slip > 0 else -1.0
    checks["rr_net"] = rr_net >= float(risk_cfg.get("min_rr_net", 0.0001)); checks["cost"] = bool(checks["rr_net"]); checks["entry_distance"] = None
    if not (checks["rr"] and checks["rr_net"] and checks["sl_atr"]):
        fails = [k for k in ("rr", "rr_net", "sl_atr") if not checks[k]]
        return _hold("btc_pdva", f"risk/cost gate failed: {','.join(fails)}", ["risk_gate"] + [f"{k}_failed" for k in fails], evidence, checks)
    order = {"order_type": "market", "entry": round(entry, 8), "stop_loss": round(sl, 8), "take_profit": round(tp, 8),
             "risk_pct": float(risk_cfg.get("risk_pct", 0.5)), "reward_risk": round(target_r, 4), "reward_risk_net": round(rr_net, 4), "pending_timeout_min": 0}
    _ = pending_timeout_min
    return {"branch": "btc_pdva", "decision": {"action": "enter", "side": side, "order_intent": order,
            "reason": f"btc_pdva {side}: {session} weekdays; prior-day {'VAL reclaim' if side=='long' else 'VAH rejection'}; ATR pct {atr_pct:.1f}; EMA21 {e21:.2f} vs EMA55 {e55:.2f}; close {close:.2f}; SL {sl:.2f}; TP {tp:.2f}; net RR {rr_net:.2f}",
            "reason_codes": ["btc_pdva_setup"], "evidence": evidence, "degraded": False, "degraded_reason": None},
            "risk": {"checks": checks, "notes": []}}
