#!/usr/bin/env python3
"""Minimal Phase-2 hard gate for a research candidate.

Runs research_audit twice (standard 72h + no-timeout), checks exchange price-band
legality, bootstrap lower bound, quarter stability, interest sensitivity, and appends
the trial to research/experiments.jsonl. Deterministic; research only; never live.

Example:
  python3 scripts/experiment_gate.py --symbol XAUTUSDT \
    --config research/step6/configs/xaut_trend_pullback_short.yaml \
    --sequence-strategy research/step6/strategies/xaut_trend_pullback_short.py:xaut_trend_pullback_short \
    --exchange-info research/diagnostics/2026-12-21/xaut_exchange_info.json \
    --set target_r=4 --label xaut-trend-4r --out-md /tmp/gate-4r.md
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.infrastructure.binance.price_filters import percent_price_by_side


def _load_script(name: str):
    spec = importlib.util.spec_from_file_location(f"_diag_{name}", ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


DIAG = _load_script("diagnose_strategy")


def _pnl_after_interest(trades: list[dict], borrow_apr: float, bar_minutes: float = 15.0) -> np.ndarray:
    """Approximate margin interest in R.

    notional/risk = 1 / sl_distance_fraction; interest_R = apr * days/365 * notional/risk.
    Uses the recorded SL distance; no interest is currently in research_audit.
    """
    out = []
    for t in trades:
        p = float(t.get("pnl_r") or 0.0)
        entry = float(t.get("entry") or 0.0); sl = float(t.get("sl") or 0.0)
        sl_pct = abs(entry - sl) / entry * 100.0 if entry > 0 else 0.0
        bars = float(t.get("bars_held") or 0.0)
        days = bars * bar_minutes / 1440.0
        interest_r = (borrow_apr * days / 365.0 / (sl_pct / 100.0)) if sl_pct > 0 else 0.0
        out.append(p - interest_r)
    return np.asarray(out, dtype=float)


def _bootstrap_p05(pnl: np.ndarray, n_boot: int = 2000, seed: int = 7) -> dict:
    pnl = np.asarray(pnl, dtype=float)
    if len(pnl) == 0:
        return {"mean_p05": None, "net_p05": None}
    rng = np.random.default_rng(seed)
    means = np.mean(rng.choice(pnl, size=(n_boot, len(pnl)), replace=True), axis=1)
    return {"mean_p05": float(np.quantile(means, 0.05)),
            "mean_p50": float(np.quantile(means, 0.50)),
            "net_p05": float(np.quantile(means * len(pnl), 0.05))}


def _quarter_positive_ratio(trades: list[dict]) -> dict:
    if not trades:
        return {"ratio": None, "quarters": []}
    x = pd.DataFrame(trades)
    x["_dt"] = pd.to_datetime(x["decision_ts"], unit="ms", utc=True)
    x["_q"] = x["_dt"].dt.tz_convert(None).dt.to_period("Q").astype(str)
    sums = x.groupby("_q")["pnl_r"].sum()
    return {"ratio": float((sums > 0).mean()), "quarters": [{"q": str(q), "net_r": round(float(v), 3)} for q, v in sums.items()]}


def _audit(symbol: str, config: str, sequence: str, timeout: float,
           out_json: str, root: str) -> dict:
    cmd = [sys.executable, str(ROOT / "scripts/research_audit.py"),
           "--root", root, "--symbol", symbol, "--config", config,
           "--sequence-strategy", sequence, "--timeout-hours", str(timeout),
           "--split", "all", "--out", out_json + ".md", "--json-out", out_json]
    r = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"research_audit failed ({timeout}h): {r.stderr[-500:] or r.stdout[-500:]}")
    return json.loads(Path(out_json).read_text(encoding="utf-8"))


def _metrics(report: dict, filters: Optional[list[dict]], borrow_apr: float) -> dict:
    trades = list((report.get("splits", {}).get("full", {}) or {}).get("trades") or [])
    s = (report.get("splits", {}).get("full", {}) or {}).get("stats") or {}
    pnl = np.asarray([float(t.get("pnl_r") or 0.0) for t in trades], dtype=float)
    pnl_after = _pnl_after_interest(trades, borrow_apr)
    q = _quarter_positive_ratio(trades)
    boot = _bootstrap_p05(pnl_after)
    fee = DIAG._tp_sl_diagnostics(pd.DataFrame(trades), filters) if trades else {"has_filter": False}
    return {
        "n": int(len(trades)), "net_r": round(float(np.sum(pnl_after)), 3),
        "net_r_before_interest": round(float(np.sum(pnl)), 3),
        "avg_r": round(float(np.mean(pnl_after)), 3) if len(trades) else None,
        "interest_drag_r": round(float(np.sum(pnl) - np.sum(pnl_after)), 3),
        "win_rate": round(float((pnl > 0).mean()), 4) if len(trades) else None,
        "pf": s.get("pf"), "max_dd_r": s.get("max_dd_r"),
        "timeout_n": int(sum(1 for t in trades if t.get("exit_reason") == "timeout")),
        "filter_has": bool(fee.get("has_filter")),
        "tp_fail": int(fee.get("tp_fail") or 0), "sl_fail": int(fee.get("sl_fail") or 0),
        "tp_fail_rate": round((fee.get("tp_fail") or 0) / len(trades), 4) if trades else None,
        "bootstrap_p05": round(boot["mean_p05"], 4) if boot.get("mean_p05") is not None else None,
        "bootstrap_net_p05": round(boot["net_p05"], 3) if boot.get("net_p05") is not None else None,
        "quarter_ratio": round(q["ratio"], 3) if q.get("ratio") is not None else None,
        "quarters": q.get("quarters") or [],
    }


def _override_config(path: str, sets: list[str], tmpdir: str) -> str:
    cfg = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    for item in sets or []:
        if "=" not in item:
            raise SystemExit(f"--set expects key=value: {item}")
        k, v = item.split("=", 1)
        try:
            val = yaml.safe_load(v)
        except Exception:
            val = v
        cfg.setdefault("params", {})[k] = val
    out = Path(tmpdir) / "gate_config.yaml"
    out.write_text(yaml.safe_dump(cfg, sort_keys=False), encoding="utf-8")
    return str(out)


def _ledger_next(path: str) -> int:
    p = Path(path)
    last = 0
    if p.is_file():
        for line in p.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(line)
                last = max(last, int(r.get("cumulative_n_trials") or 0))
            except Exception:
                continue
    return last + 1


def _root_provenance(symbol: str, root: str) -> dict:
    """Record which data root/coverage a Gate verdict actually read (anti root-drift)."""
    base = Path(root) / symbol.upper()
    obs = sorted((base / "observation").glob("*.json")) if (base / "observation").is_dir() else []
    names = [p.name for p in obs]
    hist = {}
    for iv in ("15m", "1h"):
        f = base / "history" / f"{iv}.jsonl"
        if f.is_file():
            h = hashlib.sha256()
            with f.open("rb") as fh:
                for chunk in iter(lambda: fh.read(1 << 20), b""):
                    h.update(chunk)
            hist[iv] = {"rows": sum(1 for _ in f.open("rb")), "sha256": h.hexdigest()}
    mf = base / "manifest.json"
    try:
        sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(ROOT), capture_output=True, text=True, timeout=5).stdout.strip()
    except Exception:  # noqa: BLE001
        sha = ""
    return {
        "data_root": str(Path(root).resolve()),
        "observation_count": len(obs),
        "first_observation": names[0] if names else None,
        "last_observation": names[-1] if names else None,
        "observation_filenames_sha256": hashlib.sha256("\n".join(names).encode()).hexdigest(),
        "manifest_sha256": hashlib.sha256(mf.read_bytes()).hexdigest() if mf.is_file() else None,
        "history": hist,
        "git_sha": sha,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="Minimal Phase-2 hard gate")
    ap.add_argument("--symbol", required=True)
    ap.add_argument("--config", required=True)
    ap.add_argument("--sequence-strategy", required=True)
    ap.add_argument("--exchange-info", required=True)
    ap.add_argument("--features", default=None)
    ap.add_argument("--root", default="data/live_fut_15m")
    ap.add_argument("--standard-hours", type=float, default=72.0)
    ap.add_argument("--set", action="append", default=[])
    ap.add_argument("--label", default="candidate")
    ap.add_argument("--borrow-apr", type=float, default=0.0,
                    help="optional annualized margin borrow rate stress test (default 0.0 = no interest)")
    ap.add_argument("--min-n", type=int, default=30)
    ap.add_argument("--min-bootstrap-p05", type=float, default=0.0)
    ap.add_argument("--min-quarter-ratio", type=float, default=0.5)
    ap.add_argument("--ledger", default=str(ROOT / "research" / "experiments.jsonl"))
    ap.add_argument("--no-ledger", action="store_true")
    ap.add_argument("--out-md", default=None)
    ap.add_argument("--out-json", default=None)
    a = ap.parse_args()
    filters, fsrc = DIAG._load_filters(a.exchange_info, a.symbol)
    if filters is None:
        raise SystemExit(f"exchange-info required and must contain symbol filters: {fsrc}")
    with tempfile.TemporaryDirectory(prefix="exp_gate_") as td:
        cfg_path = _override_config(a.config, a.set, td)
        std = _audit(a.symbol, cfg_path, a.sequence_strategy, a.standard_hours,
                     str(Path(td) / "std.json"), a.root)
        noto = _audit(a.symbol, cfg_path, a.sequence_strategy, 0,
                      str(Path(td) / "no_timeout.json"), a.root)
    ms = _metrics(std, filters, a.borrow_apr)
    mn = _metrics(noto, filters, a.borrow_apr)
    criteria = {
        "no_timeout_net_r>0": bool((mn.get("net_r") or 0) > 0),
        "standard_net_r>0": bool((ms.get("net_r") or 0) > 0),
        "n>=min_n": bool(mn.get("n", 0) >= a.min_n),
        "bootstrap_p05>min": bool(mn.get("bootstrap_p05") is not None and mn["bootstrap_p05"] > a.min_bootstrap_p05),
        "quarter_positive_ratio>=min": bool((mn.get("quarter_ratio") or 0) >= a.min_quarter_ratio),
        "tp_exceedance==0": bool(mn.get("filter_has") and mn.get("tp_fail") == 0),
        "sl_exceedance==0": bool(mn.get("filter_has") and mn.get("sl_fail") == 0),
    }
    if a.borrow_apr > 0:
        criteria["interest:net_r>0"] = bool((mn.get("net_r") or 0) > 0)
    verdict = "PASS" if all(criteria.values()) else "REJECT"
    reasons = [k for k, v in criteria.items() if not v]
    ts = datetime.now(timezone.utc).isoformat()
    rec = {"ts": ts, "kind": "experiment", "label": a.label, "symbol": a.symbol.upper(),
           "config": a.config, "sequence_strategy": a.sequence_strategy, "sets": a.set,
           "standard_hours": a.standard_hours, "borrow_apr": a.borrow_apr,
           "metrics_standard": ms, "metrics_no_timeout": mn, "criteria": criteria,
           "verdict": verdict, "reject_reasons": reasons, "exchange_info": a.exchange_info,
           "root_provenance": _root_provenance(a.symbol, a.root)}
    if not a.no_ledger:
        n = _ledger_next(a.ledger)
        rec["cumulative_n_trials"] = n
        rec["n_trials_added"] = 1
        with Path(a.ledger).open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")
    L = [f"# Hard Gate — {a.label}", "", f"- verdict: **{verdict}**",
         f"- symbol: {a.symbol.upper()} · standard={a.standard_hours}h · borrow_apr={a.borrow_apr}"
         + (" (interest stress included)" if a.borrow_apr > 0 else " (interest excluded by default)"),
         f"- n_trials after: {rec.get('cumulative_n_trials', '—')}",
         f"- data root: `{a.root}` · obs {rec['root_provenance']['observation_count']} "
         f"({rec['root_provenance']['first_observation']} → {rec['root_provenance']['last_observation']})", "",
         "| metric | standard | no-timeout |", "|---|---:|---:|"]
    for k in ("n", "net_r", "net_r_before_interest", "avg_r", "win_rate", "pf", "max_dd_r",
              "timeout_n", "tp_fail", "sl_fail", "bootstrap_p05", "quarter_ratio", "interest_drag_r"):
        if k in ("net_r_before_interest", "interest_drag_r") and a.borrow_apr <= 0:
            continue
        L.append(f"| {k} | {ms.get(k)} | {mn.get(k)} |")
    L += ["", "## Criteria", "", "| criterion | pass |", "|---|---|"]
    for k, v in criteria.items():
        L.append(f"| {k} | {'✅' if v else '❌'} |")
    L += ["", "## Reject reasons", ""] + ([f"- {x}" for x in reasons] if reasons else ["- none"])
    L += ["", "_Research hard gate; no LLM; no live; deterministic. Interest is excluded by default; `--borrow-apr` is an optional sensitivity stress, not booked PnL._", ""]
    md = "\n".join(L)
    if a.out_md:
        Path(a.out_md).parent.mkdir(parents=True, exist_ok=True); Path(a.out_md).write_text(md, encoding="utf-8")
    if a.out_json:
        Path(a.out_json).parent.mkdir(parents=True, exist_ok=True); Path(a.out_json).write_text(json.dumps(rec, ensure_ascii=False, default=str, indent=1), encoding="utf-8")
    print(md)


if __name__ == "__main__":
    main()
