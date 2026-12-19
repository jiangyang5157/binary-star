"""Stage 4 — strategy_decision（本地确定性 vp_regime + risk/cost gate → OrderIntent / HOLD）。

- 输入：Step2 Observation（主输入；缺失时内存构建、不写）；按 read_mode 的 Step3 observation_read（可选/required）。
- 产物：``<root>/<SYM>/strategy_decision/<ts>_<key>.json``（新目录/新 key/新 artifact；旧 decision 不动）。
- v0 只产 OrderIntent；不调交易所/不调 LLM；read_mode=required 时只读已有 read（缺失 fail-closed hold）。
"""
from __future__ import annotations

import argparse
import time
from typing import List, Optional

from src.pipeline.data import load_system_config
from src.pipeline.observation.config import load_observation_config
from src.pipeline.strategy_decision.builder import build_decision_artifact
from src.pipeline.strategy_decision.config import load_decision_config, load_decision_portfolio, validate_decision_config
from src.pipeline.strategy_decision.portfolio_output import build_portfolio_decision_artifact
from src.stages import common
from src.stages import observation as obs_stage
from src.stages import observation_read as read_stage
from src.store import artifacts, keys
from src.store.history import HistoryCache
from src.utils.env_switch import add_switch_args, apply_switch_args
from src.utils.run_log import log_event


def _log_decision(symbol: str, ts: int, payload: dict, *, run_id: str, mode: str,
                  reused: bool, read_mode: Optional[str] = None) -> None:
    """One structured decision log per ts — action/selected/hold reason (for live diagnosis)."""
    if not isinstance(payload, dict):
        return
    q = payload.get("selected")
    if q is None and mode == "portfolio":
        q = payload.get("selected") or {}
    selected = q or {}
    dec = payload.get("decision") or {}
    action = str(dec.get("action") or ("enter" if selected else "hold"))
    fields = {
        "symbol": symbol, "run_id": run_id, "mode": mode, "decision_ts": int(ts),
        "key": payload.get("key"), "action": action, "reused": bool(reused),
        "release": selected.get("release") or payload.get("release") or "",
        "priority": selected.get("priority"),
        "side": selected.get("side") or dec.get("side") or "none",
        "reason_codes": dec.get("reason_codes") or [],
        "read_mode": read_mode or payload.get("read_mode") or "none",
        "read_used": bool(payload.get("read_used")),
    }
    if mode == "portfolio":
        fields["candidates"] = len(payload.get("candidates") or [])
        fields["suppressed_by_priority"] = payload.get("suppressed_by_priority") or []
    log_event("strategy_decision", "decision", **fields)


def _obs_for(symbol: str, ts: int, cfg: dict, obs_cfg: dict,
             cache: Optional[HistoryCache] = None) -> Optional[dict]:
    rec = obs_stage.existing_observation(symbol, int(ts), cfg, obs_cfg, cache=cache)
    if rec is not None:
        return rec
    return obs_stage.build_observation_artifact(symbol, int(ts), cfg, obs_cfg, write=False, cache=cache)




def _read_for(symbol: str, ts: int, cfg: dict, dec_cfg: Optional[dict], read_mode: str) -> Optional[dict]:
    if read_mode != "required":
        return None
    try:
        return read_stage.existing_observation_read(symbol, int(ts), cfg)
    except Exception:  # noqa: BLE001
        return None


def _portfolio_payload(symbol: str, ts: int, cfg: dict, portfolio: dict, *,
                       read_mode: Optional[str] = None, write: bool = True, force: bool = False) -> Optional[dict]:
    """构造/落盘一个 ts 的无状态 portfolio_decision artifact（candidates + selected；无 busy/owner）。"""
    ts = int(ts)
    strategies = portfolio["strategies"]
    if len(strategies) <= 1:
        raise ValueError("portfolio path requires >=2 strategies")
    required = any(str(x.get("read_mode") or "none") == "required" for x in strategies)
    obs = _obs_for(symbol, ts, cfg, load_observation_config())
    if obs is None:
        return None
    read_rec = _read_for(symbol, ts, cfg, None, "required") if required else None
    payload = build_portfolio_decision_artifact(
        symbol, ts, obs, cfg, strategies, portfolio["portfolio"], read_record=read_rec,
        read_mode_override=read_mode, write=False)
    path = artifacts.artifact_path("portfolio_decision", symbol, ts, payload["key"], cfg)
    if path.is_file() and not force:
        rec = artifacts.load_artifact("portfolio_decision", symbol, ts, payload["key"], cfg)
        if rec is not None:
            return rec
    if write:
        if path.is_file():
            path.unlink()
        artifacts.write_artifact("portfolio_decision", symbol, ts, payload["key"], payload, cfg)
    return payload


def build_decision(symbol: str, ts: int, cfg: Optional[dict] = None, dec_cfg: Optional[dict] = None,
                   *, read_mode: Optional[str] = None, write: bool = True,
                   force: bool = False) -> Optional[dict]:
    cfg = cfg or load_system_config()
    symbol = common.resolve(symbol, cfg)
    ts = int(ts)
    if dec_cfg is None:
        portfolio = load_decision_portfolio(symbol)
        if len(portfolio["strategies"]) > 1:
            return _portfolio_payload(symbol, ts, cfg, portfolio, read_mode=read_mode, write=write, force=force)
        dec_cfg = validate_decision_config(portfolio["strategies"][0])
    else:
        dec_cfg = validate_decision_config(dec_cfg)
    mode = str(read_mode or dec_cfg.get("read_mode") or "none")
    if dec_cfg.get("read_support") is not None and mode not in dec_cfg["read_support"]:
        raise ValueError(f"{symbol}: read_mode={mode} 不被 release read_support={dec_cfg['read_support']} 支持")
    if str((dec_cfg.get("exit_overlay") or {}).get("mode") or "none") != "none":
        raise ValueError(f"{symbol}: exit_overlay non-none 尚未接入主执行链（research only）；当前只允许 none")
    obs = _obs_for(symbol, ts, cfg, load_observation_config())
    if obs is None:
        return None
    read_rec = _read_for(symbol, ts, cfg, dec_cfg, mode)
    payload = build_decision_artifact(symbol, ts, obs, cfg, dec_cfg, read_record=read_rec,
                                      read_mode=mode, write=False)
    path = artifacts.artifact_path("strategy_decision", symbol, ts, payload["key"], cfg)
    if path.is_file() and not force:
        rec = artifacts.load_artifact("strategy_decision", symbol, ts, payload["key"], cfg)
        if rec is not None:
            return rec
    if write:
        if path.is_file():
            path.unlink()
        artifacts.write_artifact("strategy_decision", symbol, ts, payload["key"], payload, cfg)
    return payload


def _run_portfolio(symbol: str, ts_list: List[int], cfg: dict, portfolio: dict, *,
                   read_mode: Optional[str] = None, write: bool = True, force: bool = False,
                   log: bool = True, run_id: Optional[str] = None) -> dict:
    t0 = time.monotonic()
    run_id = run_id or keys.ts_name(int(time.time() * 1000)).replace("T", "_").replace("Z", "")
    strategies = sorted(portfolio["strategies"], key=lambda x: int(x.get("priority", 0)))
    rels = [s.get("release") for s in strategies]
    if log:
        log_event("strategy_decision", "start", symbol=symbol, count=len(ts_list), read_mode=read_mode or "per-strategy",
                  mode="portfolio", strategies=rels, run_id=run_id)
    built = reused = skipped = failed = 0
    obs_cache = HistoryCache(cfg)
    for ts in ts_list:
        ts = int(ts)
        try:
            obs = _obs_for(symbol, ts, cfg, load_observation_config(), cache=obs_cache)
            if obs is None:
                skipped += 1
                if log:
                    log_event("strategy_decision", "skipped", level="warn", symbol=symbol, decision_ts=int(ts),
                              run_id=run_id, reason="no_observation", mode="portfolio")
                continue
            required = any(str(x.get("read_mode") or "none") == "required" for x in strategies)
            read_rec = _read_for(symbol, ts, cfg, None, "required") if required else None
            payload = build_portfolio_decision_artifact(
                symbol, ts, obs, cfg, strategies, portfolio["portfolio"], read_record=read_rec,
                read_mode_override=read_mode, write=False)
            path = artifacts.artifact_path("portfolio_decision", symbol, ts, payload["key"], cfg)
            if path.is_file() and not force:
                reused += 1
                rec = artifacts.load_artifact("portfolio_decision", symbol, ts, payload["key"], cfg)
                if log and rec is not None:
                    _log_decision(symbol, ts, rec, run_id=run_id, mode="portfolio", reused=True,
                                  read_mode=read_mode)
                continue
            if write:
                if path.is_file():
                    path.unlink()
                artifacts.write_artifact("portfolio_decision", symbol, ts, payload["key"], payload, cfg)
            built += 1
            if log:
                _log_decision(symbol, ts, payload, run_id=run_id, mode="portfolio", reused=False,
                              read_mode=read_mode)
        except Exception as exc:  # noqa: BLE001
            failed += 1
            log_event("strategy_decision", "error", level="error", symbol=symbol, decision_ts=int(ts), error=str(exc)[:300], run_id=run_id)
    stats = {"symbol": symbol, "built": built, "reused": reused, "skipped": skipped, "failed": failed,
             "read_mode": read_mode or "per-strategy", "mode": "portfolio", "strategies": rels,
             "elapsed_ms": int((time.monotonic() - t0) * 1000)}
    if log:
        log_event("strategy_decision", "done", run_id=run_id, **stats)
    return stats


def run(symbol: str, ts_list: List[int], cfg: Optional[dict] = None, dec_cfg: Optional[dict] = None,
        *, read_mode: Optional[str] = None, write: bool = True, force: bool = False,
        log: bool = True, run_id: Optional[str] = None) -> dict:
    cfg = cfg or load_system_config()
    symbol = common.resolve(symbol, cfg)
    if dec_cfg is None:
        portfolio = load_decision_portfolio(symbol)
        if len(portfolio["strategies"]) > 1:
            return _run_portfolio(symbol, ts_list, cfg, portfolio, read_mode=read_mode, write=write,
                                  force=force, log=log, run_id=run_id)
        dec_cfg = validate_decision_config(portfolio["strategies"][0])
    else:
        dec_cfg = validate_decision_config(dec_cfg)
    mode = str(read_mode or dec_cfg.get("read_mode") or "none")
    if dec_cfg.get("read_support") is not None and mode not in dec_cfg["read_support"]:
        raise ValueError(f"{symbol}: read_mode={mode} 不被 release read_support={dec_cfg['read_support']} 支持")
    if str((dec_cfg.get("exit_overlay") or {}).get("mode") or "none") != "none":
        raise ValueError(f"{symbol}: exit_overlay non-none 尚未接入主执行链（research only）；当前只允许 none")
    t0 = time.monotonic()
    run_id = run_id or keys.ts_name(int(time.time() * 1000)).replace("T", "_").replace("Z", "")
    if log:
        log_event("strategy_decision", "start", symbol=symbol, count=len(ts_list), read_mode=mode, run_id=run_id)
    built = reused = skipped = failed = 0
    obs_cache = HistoryCache(cfg)
    for ts in ts_list:
        ts = int(ts)
        try:
            obs = _obs_for(symbol, ts, cfg, load_observation_config(), cache=obs_cache)
            if obs is None:
                skipped += 1
                if log:
                    log_event("strategy_decision", "skipped", level="warn", symbol=symbol, decision_ts=int(ts),
                              run_id=run_id, reason="no_observation", mode="single")
                continue
            read_rec = _read_for(symbol, ts, cfg, dec_cfg, mode)
            payload = build_decision_artifact(symbol, ts, obs, cfg, dec_cfg, read_record=read_rec,
                                              read_mode=mode, write=False)
            path = artifacts.artifact_path("strategy_decision", symbol, ts, payload["key"], cfg)
            if path.is_file() and not force:
                reused += 1
                rec = artifacts.load_artifact("strategy_decision", symbol, ts, payload["key"], cfg)
                if log and rec is not None:
                    _log_decision(symbol, ts, rec, run_id=run_id, mode="single", reused=True, read_mode=mode)
                continue
            if write:
                if path.is_file():
                    path.unlink()
                artifacts.write_artifact("strategy_decision", symbol, ts, payload["key"], payload, cfg)
            built += 1
            if log:
                _log_decision(symbol, ts, payload, run_id=run_id, mode="single", reused=False, read_mode=mode)
        except Exception as exc:  # noqa: BLE001
            failed += 1
            log_event("strategy_decision", "error", level="error", symbol=symbol, decision_ts=int(ts), error=str(exc)[:300], run_id=run_id)
    stats = {"symbol": symbol, "built": built, "reused": reused, "skipped": skipped, "failed": failed,
             "read_mode": mode, "mode": "single", "elapsed_ms": int((time.monotonic() - t0) * 1000)}
    if log:
        log_event("strategy_decision", "done", run_id=run_id, **stats)
    return stats

def main(argv: Optional[List[str]] = None) -> None:
    ap = argparse.ArgumentParser(description="Stage 4: strategy_decision（本地 vp_regime + risk/cost gate → OrderIntent/HOLD；不调 LLM）")
    ap.add_argument("symbol", help="如 BTC / BTCUSDT")
    ap.add_argument("--ts", default="now")
    ap.add_argument("--from", dest="ts_from", default=None)
    ap.add_argument("--to", dest="ts_to", default=None)
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--step", type=int, default=None)
    ap.add_argument("--read-mode", choices=["none", "required"], default=None,
                    help="覆盖实验 variant（默认 config；none=0-LLM baseline；required=需 Step3 read）")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--no-write", action="store_true")
    add_switch_args(ap)
    args = ap.parse_args(argv)
    try:
        apply_switch_args(args)
    except Exception as e:  # noqa: BLE001
        ap.error(f"timeframe/data-root 无效: {e}")
    cfg = load_system_config()
    symbol = common.resolve(args.symbol, cfg)
    if args.all or args.ts_from or args.ts_to:
        lo = common.parse_ts(args.ts_from, cfg) if args.ts_from else None
        hi = common.parse_ts(args.ts_to, cfg) if args.ts_to else None
        ts_list = common.grid_ts(symbol, cfg, args.step, lo, hi)
    else:
        ts_list = [common.parse_ts(args.ts, cfg)]
    st = run(symbol, ts_list, cfg, read_mode=args.read_mode, write=not args.no_write, force=args.force)
    print(f"{symbol}: built={st['built']} reused={st['reused']} skipped={st['skipped']} failed={st['failed']} "
          f"mode={st.get('mode','single')} read_mode={st['read_mode']} ({st['elapsed_ms']}ms)")
    if st["failed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
