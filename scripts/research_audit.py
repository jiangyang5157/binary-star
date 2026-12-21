#!/usr/bin/env python3
"""Research audit — a reusable decision-stream → one-position simulation → quality report.

Examples
--------
# stateless strategy (existing production evaluator / flat config)
python3 scripts/research_audit.py --symbol BTCUSDT \
  --config research/step4/base/strategy_decision.macro_pullback_btc_v1.yaml \
  --timeout-hours 48 --out /tmp/research-b0.md --json-out /tmp/research-b0.json

# stateful research strategy (pure sequence function; does not touch live binding)
python3 scripts/research_audit.py --symbol BTCUSDT \
  --config research/step4/configs/vp_value_rejection.yaml \
  --sequence-strategy research/step4/strategies/vp_scenarios.py:vp_value_rejection \
  --timeout-hours 48 --out /tmp/research-vp1.md

It does NOT place orders / write artifacts. It uses observation artifacts, the strategy's
decision stream, raw micro bars and `outcome_audit.simulate_selected` semantics (market and
limit entries, fee/slippage, fixed SL/TP, explicit timeout). For final paper execution use
`src.execution.paper_replay`; for actual executions use `execution_outcome_audit`.
"""
from __future__ import annotations

import argparse
import csv
import glob
import importlib.util
import inspect
import json
import os
import sys
from pathlib import Path
from typing import Callable, Dict, List, Optional

import yaml

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.pipeline import profile as _profile  # noqa: E402
from src.pipeline.data import load_system_config  # noqa: E402
from src.pipeline.strategy_decision import builder as sb  # noqa: E402
from src.pipeline.strategy_decision.config import cost_model, load_decision_config  # noqa: E402
from src.pipeline.strategy_decision.research import SPLITS, split_report  # noqa: E402
from src.stages import common  # noqa: E402
from src.store.history import load_klines  # noqa: E402


def _load_callable(spec: str) -> Callable:
    if ":" not in spec:
        raise SystemExit("--sequence-strategy must be path.py:function")
    path, fn = spec.rsplit(":", 1)
    p = Path(path)
    if not p.is_absolute():
        p = ROOT / p
    if not p.is_file():
        raise SystemExit(f"sequence strategy file not found: {p}")
    modname = "_research_sequence_" + p.stem
    s = importlib.util.spec_from_file_location(modname, str(p))
    if s is None or s.loader is None:
        raise SystemExit(f"cannot load sequence strategy: {p}")
    mod = importlib.util.module_from_spec(s); s.loader.exec_module(mod)
    fnobj = getattr(mod, fn, None)
    if not callable(fnobj):
        raise SystemExit(f"callable not found: {spec}")
    return fnobj


def _load_observations(root: Path, symbol: str) -> List[dict]:
    files = sorted(glob.glob(str(root / symbol / "observation" / "*.json")))
    if not files:
        raise SystemExit(f"no observations under {root / symbol / 'observation'}")
    return [json.loads(Path(f).read_text(encoding="utf-8")) for f in files]


def _decisions_stateless(obs: List[dict], dec_cfg: dict, cost: dict, pending: int) -> List[dict]:
    out: List[dict] = []
    for o in obs:
        r = sb.decide(o, dec_cfg, cost, pending, read_mode="none")
        dec = r.get("decision") or {}
        if str(dec.get("action") or "") == "enter":
            out.append({"ts": int(o["ts"]), "branch": r.get("branch"),
                        "decision": dec, "risk": r.get("risk"),
                        "release": dec_cfg.get("release"), "strategy": dec_cfg.get("strategy")})
    return out


def _decisions_stateful(fn: Callable, obs: List[dict], dec_cfg: dict, cost: dict, pending: int,
                        context: Optional[dict] = None) -> List[dict]:
    # Sequence strategies receive an optional fifth `context` argument for
    # timeframe/profile-aware research features (e.g. configurable macro VP).
    params = [p for p in inspect.signature(fn).parameters.values()
              if p.kind in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)]
    if len(params) >= 5:
        res = fn(obs, dec_cfg, cost, pending, context or {})
    else:
        res = fn(obs, dec_cfg, cost, pending)
    if not isinstance(res, list):
        raise SystemExit("sequence strategy must return a list of decision records")
    return [d for d in res if isinstance(d, dict)]


def _fmt(x, n=3):
    if x is None:
        return "—"
    if isinstance(x, float) and (abs(x) == float("inf") or x != x):
        return "—"
    return f"{x:.{n}f}"


def _md(report: dict, cfg_path: str, strategy_spec: Optional[str], args) -> str:
    L = []
    L += ["# Research audit（one-position / explicit timeout）", "",
          f"- symbol: `{report['symbol']}`",
          f"- config: `{cfg_path}`" + (f" · sequence: `{strategy_spec}`" if strategy_spec else " · stateless"),
          f"- data root: `{args.root}` · timeout: **{report['timeout_hours']}h**"
          + (f" (`{report['timeout_macro_bars']}` macro bars)" if report.get('timeout_macro_bars') else " (disabled)"),
          f"- semantics: market/limit via `simulate_selected`; one-position/busy; fee/slippage from cost model; fixed SL/TP; timeout exit at first open after deadline; **research only**", ""]
    L += ["## Summary", "",
          "| split | enter | busy | filled | net R | avg R | win | PF | maxDD R | worst | TP/SL/TO | pending timeout | open_end | fee R | gross R |",
          "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|"]
    for sp in [s for s in SPLITS if s in report["splits"]]:
        s = report["splits"][sp]["stats"]; sim = report["splits"][sp]["sim"]
        L.append(f"| {sp} | {s.get('enter_signals',0)} | {s.get('busy',0)} | {s.get('n',0)} | {_fmt(s.get('net_r'))} | {_fmt(s.get('avg_r'))} | "
                 f"{_fmt((s.get('win_rate') or 0)*100,1)}% | {_fmt(s.get('pf'),2)} | {_fmt(s.get('max_dd_r'),2)} | {_fmt(s.get('worst_trade_r'),2)} | "
                 f"{s.get('tp_n',0)}/{s.get('sl_n',0)}/{s.get('timeout_n',0)} | {sim.get('pending_timeout',0)} | {sim.get('open_end',0)} | {_fmt(s.get('fee_r'),2)} | {_fmt(s.get('gross_r'),2)} |")
    L += ["", "## Integrity", ""]
    for sp in [s for s in SPLITS if s in report["splits"]]:
        L += [f"### {sp}"]
        for c in report["splits"][sp]["integrity"]:
            L.append(f"- {'✅' if c['ok'] else '❌'} {c['check']} — {c['detail']}")
        L.append("")
    L += ["## By side", ""]
    for sp in [s for s in SPLITS if s in report["splits"]]:
        bs = report["splits"][sp]["stats"].get("by_side") or {}
        if bs:
            L += [f"### {sp}", "", "| side | n | net R | avg R | win | PF | maxDD R | TP/SL/TO |", "|---|---:|---:|---:|---:|---:|---:|---|"]
            for side, v in bs.items():
                L.append(f"| {side} | {v.get('n')} | {_fmt(v.get('net_r'))} | {_fmt(v.get('avg_r'))} | {_fmt((v.get('win_rate') or 0)*100,1)}% | {_fmt(v.get('pf'),2)} | {_fmt(v.get('max_dd_r'),2)} | {v.get('tp_n')}/{v.get('sl_n')}/{v.get('timeout_n')} |")
            L.append("")
    return "\n".join(L) + "\n"


def _csv_rows(report: dict) -> List[dict]:
    rows = []
    for sp, item in report["splits"].items():
        for t in item["trades"]:
            r = dict(t); r["split"] = sp
            rows.append(r)
    return rows


def _write_csv(path: Path, rows: List[dict]) -> None:
    fields = ["split", "decision_ts", "side", "branch", "strategy", "entry", "exit", "sl", "tp", "exit_reason",
              "filled", "fill_ts", "exit_ts", "fill_wait_bars", "bars_held", "rl", "gross", "fee", "net",
              "risk_unit", "gross_r", "fee_r", "pnl_r", "gap_stop", "order_type", "limit_price", "entry_ref"]
    if not rows:
        path.write_text(",".join(fields) + "\n", encoding="utf-8"); return
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore"); w.writeheader()
        for r in rows:
            flat = dict(r); flat["rl"] = r.get("r"); w.writerow(flat)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Reusable research audit (one-position, explicit timeout)")
    ap.add_argument("--root", default="data/live_fut_15m", help="data root (default data/live_fut_15m)")
    ap.add_argument("--symbol", default="BTCUSDT")
    ap.add_argument("--config", required=True, help="flat research config / release params YAML")
    ap.add_argument("--sequence-strategy", default="", help="path.py:function for stateful research strategies")
    ap.add_argument("--split", choices=["all", "dev", "val", "full"], default="all")
    ap.add_argument("--timeout-hours", type=float, default=None, help="research horizon override; default: config audit_timeout_macro_bars -> profile audit timeout -> 48h; 0 disables")
    ap.add_argument("--from", dest="ts_from", default=None)
    ap.add_argument("--to", dest="ts_to", default=None)
    ap.add_argument("--out", default="research/step4/reports/research-audit.md")
    ap.add_argument("--json-out", default="")
    ap.add_argument("--csv-out", default="")
    args = ap.parse_args(argv)
    os.environ["DATA_ROOT"] = str(Path(args.root).resolve())
    cfg = load_system_config()
    symbol = common.resolve(args.symbol, cfg)
    root = Path(args.root); root = root if root.is_absolute() else ROOT / root
    config_path = Path(args.config); config_path = config_path if config_path.is_absolute() else ROOT / config_path
    if not config_path.is_file():
        raise SystemExit(f"config not found: {config_path}")
    prof_for_context = _profile.active_profile(cfg)
    if args.sequence_strategy:
        raw = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
        if not isinstance(raw, dict):
            raise SystemExit("sequence strategy config must be a mapping")
        dec_cfg = raw
        pending = int((dec_cfg.get("pending_timeout_min") or
                       prof_for_context.get("pending_timeout_minutes") or 120))
        sequence_fn = _load_callable(args.sequence_strategy)
        observations = _load_observations(root, symbol)
        context = {"root": str(root), "symbol": symbol, "cfg": cfg, "profile": prof_for_context}
        decisions = _decisions_stateful(sequence_fn, observations, dec_cfg, cost_model(symbol), pending, context)
    else:
        dec_cfg = load_decision_config(path=str(config_path))
        pending = int(_profile.active_profile(cfg).get("pending_timeout_minutes") or 120)
        observations = _load_observations(root, symbol)
        decisions = _decisions_stateless(observations, dec_cfg, cost_model(symbol), pending)
    micro_iv = str(cfg["data"]["timeframes"]["micro"]["interval"])
    bars = load_klines(symbol, micro_iv, cfg)
    prof = _profile.active_profile(cfg)
    macro_minutes = int(prof.get("macro_minutes") or 60)
    # single-source timeout: explicit CLI > config audit_timeout_macro_bars >
    # release audit_timeout_macro_bars (config/strategies/<release>.yaml) > profile.
    if args.timeout_hours is None:
        _cfg_obj = raw if args.sequence_strategy and isinstance(raw, dict) else (dec_cfg or {})
        _cfg_timeout = _cfg_obj.get("audit_timeout_macro_bars")
        if _cfg_timeout is None and _cfg_obj.get("release"):
            _rp = ROOT / "config" / "strategies" / f"{_cfg_obj['release']}.yaml"
            if _rp.is_file():
                _rc = yaml.safe_load(_rp.read_text(encoding="utf-8")) or {}
                _cfg_timeout = _rc.get("audit_timeout_macro_bars")
        if _cfg_timeout is None:
            _cfg_timeout = prof.get("audit_timeout_macro_bars")
        if _cfg_timeout is None:
            raise SystemExit("no timeout configured: pass --timeout-hours or set audit_timeout_macro_bars (config/release/profile)")
        args.timeout_hours = float(_cfg_timeout)
    ts_from = common.parse_ts(args.ts_from, cfg) if args.ts_from else None
    ts_to = common.parse_ts(args.ts_to, cfg) if args.ts_to else None
    splits = SPLITS if args.split == "all" else (args.split,)
    report = split_report(symbol, decisions, bars, cost_model(symbol), splits=splits,
                          timeout_hours=args.timeout_hours, macro_minutes=macro_minutes,
                          ts_from=ts_from, ts_to=ts_to)
    report["config"] = str(args.config); report["sequence_strategy"] = args.sequence_strategy or None
    report["data_root"] = str(root)
    md = _md(report, args.config, args.sequence_strategy or None, args)
    out = Path(args.out); out = out if out.is_absolute() else ROOT / out
    out.parent.mkdir(parents=True, exist_ok=True); out.write_text(md, encoding="utf-8")
    if args.json_out:
        jp = Path(args.json_out); jp = jp if jp.is_absolute() else ROOT / jp
        jp.parent.mkdir(parents=True, exist_ok=True); jp.write_text(json.dumps(report, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    if args.csv_out:
        cp = Path(args.csv_out); cp = cp if cp.is_absolute() else ROOT / cp
        cp.parent.mkdir(parents=True, exist_ok=True); _write_csv(cp, _csv_rows(report))
    for sp, item in report["splits"].items():
        s = item["stats"]
        print(f"{sp}: enter={s.get('enter_signals',0)} busy={s.get('busy',0)} n={s.get('n',0)} "
              f"netR={s.get('net_r',0):.3f} avgR={s.get('avg_r',0):.3f} "
              f"PF={s.get('pf')} maxDD={s.get('max_dd_r',0):.2f} TP/SL/TO={s.get('tp_n',0)}/{s.get('sl_n',0)}/{s.get('timeout_n',0)}")
    print(f"written {out}" + (f", {args.json_out}" if args.json_out else "") + (f", {args.csv_out}" if args.csv_out else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
