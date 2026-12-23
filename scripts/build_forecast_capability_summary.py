#!/usr/bin/env python3
"""Build the machine-readable TimesFM capability summary for one symbol."""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.pipeline.forecast import load_forecast_input_spec  # noqa: E402
from src.store.io import write_json  # noqa: E402

EVAL_ROOT = ROOT / "research" / "forecast_eval"
OUTPUTS = {
    "BTCUSDT": EVAL_ROOT / "timesfm_capability_summary.json",
    "XAUTUSDT": EVAL_ROOT / "xaut" / "timesfm_capability_summary.json",
}

TARGET_IDS = {
    "ln_rv24_v1": "volatility_24h",
    "ln_rv72_v1": "volatility_72h",
    "ln_range24_v1": "range_24h",
    "ln_range72_v1": "range_72h",
    "up_excursion24_v1": "upside_excursion_24h",
    "up_excursion72_v1": "upside_excursion_72h",
    "down_excursion24_v1": "downside_excursion_24h",
    "down_excursion72_v1": "downside_excursion_72h",
    "ln_volume24_v1": "volume_24h",
    "ln_volume72_v1": "volume_72h",
    "taker_buy_share24_v1": "taker_buy_share_24h",
    "taker_buy_share72_v1": "taker_buy_share_72h",
    "trend_efficiency24_v1": "trend_efficiency_24h",
    "trend_efficiency72_v1": "trend_efficiency_72h",
}
RISK_TRANSFORMS = {"ln_rv24_v1", "ln_rv72_v1", "ln_range24_v1", "ln_range72_v1"}
ACTIVITY_TRANSFORMS = {"ln_volume24_v1", "ln_volume72_v1"}

OTHER_FINDINGS = {
    "BTCUSDT": {
        "price_direction": "not supported as a stable edge in 15m/1h tests",
        "covariates": "calendar-only showed only small 15m improvement; not promoted",
        "volume": "strong magnitude forecast but likely activity/liquidity information, not alpha direction",
        "excursion": "tested for directional TP/SL bounds; not better than strong baselines",
    },
    "XAUTUSDT": {
        "price_direction": "no reliable direction edge; covariates improve long-horizon pinball slightly, not direction accuracy",
        "covariates": "unlike BTC, most covariate groups improve long-horizon pinball vs no-cov; requires stronger price baselines",
        "volume": "strong magnitude forecast but likely activity/liquidity information, not alpha direction",
        "excursion": "tested for directional TP/SL bounds; not better than strong baselines",
    },
}


def _load_reports(symbol: str) -> list[dict[str, Any]]:
    reports = []
    for p in sorted(EVAL_ROOT.glob("**/*stride4h.json")):
        rec = json.loads(p.read_text(encoding="utf-8"))
        if rec.get("schema") != "forecast_volatility_evaluation/v1":
            continue
        spec = load_forecast_input_spec(rec["input_spec"]["id"])
        if spec.target_symbol != symbol:
            continue
        rec["_path"] = str(p.relative_to(ROOT))
        reports.append(rec)
    return reports


def _compact_metrics(section: dict) -> dict:
    return {
        "pinball": section["pinball"],
        "coverage_80": section["coverage_80"],
        "interval_width_log": section["interval_width_log"],
        "median_abs_error": section["median_abs_error"],
        "direction_accuracy": section["direction_accuracy"],
    }


def _classify(transform: str, passes_persistence: bool, coverage_ok: bool,
              beats_unconditional: bool, strong_gate: bool | None,
              better_than_strong: bool = False) -> tuple[str, list[str]]:
    if strong_gate is not None:
        if passes_persistence and strong_gate:
            return "strong_baseline_passed", (
                ["risk_regime", "position_sizing", "stop_width"]
                if transform in RISK_TRANSFORMS else []
            )
        if strong_gate and not coverage_ok:
            return "strong_signal_coverage_fail", []
        if better_than_strong:
            return "strong_baseline_not_cleared", []
        return "rejected_by_strong_baseline", []
    if transform in ACTIVITY_TRANSFORMS and beats_unconditional:
        return "activity_candidate", ["liquidity_activity", "execution_estimate"]
    if passes_persistence and beats_unconditional:
        return "first_screen_candidate_no_strong_baseline", []
    return "rejected_no_incremental_value", []


def build(symbol: str) -> dict:
    reports = _load_reports(symbol)
    targets = {}
    for rec in reports:
        transform = rec["target"]["transform"]
        if transform not in TARGET_IDS:
            continue
        h = str(next(iter(rec["results"])))
        result = rec["results"][h]
        f = result["forecast"]
        bp = result["baseline_persistence"]
        bu = result["baseline_unconditional"]
        coverage_ok = 0.75 <= f["coverage_80"] <= 0.85
        passes_persistence = (
            result["pinball_improvement_pct"] <= -5.0
            and coverage_ok
            and f["median_abs_error"] <= bp["median_abs_error"]
        )
        beats_unconditional = result["pinball_improvement_vs_unconditional_pct"] <= -5.0
        strong_names = [
            k[len("baseline_"):] for k in result
            if k.startswith("baseline_") and k not in ("baseline_persistence", "baseline_unconditional")
        ]
        strong_metrics = {
            name: _compact_metrics(result[f"baseline_{name}"]) for name in strong_names
        }
        strong_improvement = {
            name: result[f"pinball_improvement_vs_{name}_pct"] for name in strong_names
        }
        best_strong = min(strong_names, key=lambda x: strong_metrics[x]["pinball"]) if strong_names else None
        strong_gate = (
            strong_improvement[best_strong] <= -5.0 if best_strong is not None else None
        )
        verdict, candidate_use = _classify(
            transform, passes_persistence, coverage_ok, beats_unconditional, strong_gate,
            bool(strong_improvement.get(best_strong, 0) < 0),
        )
        caveats = []
        if not coverage_ok:
            caveats.append(f"80% coverage {f['coverage_80']:.1%} is outside 75-85%")
        if best_strong is not None:
            caveats.append(
                f"vs strongest baseline {best_strong}: pinball {strong_improvement[best_strong]:+.1f}% (negative=better)"
            )
        else:
            caveats.append("no statistical strong baseline was evaluated for this target family")
        targets[TARGET_IDS[transform]] = {
            "spec_id": rec["input_spec"]["id"],
            "spec_hash": rec["input_spec"]["hash"],
            "target_transform": transform,
            "unit": rec["target"]["unit"],
            "horizon_steps": int(h),
            "horizon_hours": int(h),  # all current specs are 1h grid
            "n_forecasts": result["n_forecasts"],
            "metrics": {
                "forecast": _compact_metrics(f),
                "baseline_persistence": _compact_metrics(bp),
                "baseline_unconditional": _compact_metrics(bu),
                "pinball_improvement_vs_persistence_pct": result["pinball_improvement_pct"],
                "pinball_improvement_vs_unconditional_pct": result["pinball_improvement_vs_unconditional_pct"],
            },
            "checks": {
                "passes_persistence_gate": passes_persistence,
                "beats_unconditional_by_5pct": beats_unconditional,
                "beats_best_strong_baseline_by_5pct": strong_gate,
            },
            "strong_baseline": {
                "best": best_strong,
                "best_pinball_improvement_pct": (
                    strong_improvement[best_strong] if best_strong is not None else None
                ),
                "metrics": strong_metrics,
                "improvement_pct": strong_improvement,
            },
            "verdict": verdict,
            "candidate_use": candidate_use,
            "direction_meaning": (
                "directional_excursion_boundary"
                if "excursion" in transform else "not_price_direction"
            ),
            "caveat": "; ".join(caveats),
            "evaluation_report": rec["_path"],
        }
    targets = dict(sorted(targets.items()))
    cleared = sorted(k for k, v in targets.items() if v["verdict"] == "strong_baseline_passed")
    if cleared:
        next_research = [
            f"{cleared[0]} cleared the current screen; validate on an independent period/symbol",
            "do not treat volatility or range as price direction",
            "do not enter Policy or live from this summary",
        ]
    else:
        next_research = [
            "no candidate cleared the strong-baseline gate",
            "do not enter Policy or live from the current summary",
            "if revisiting, use a new independent period/symbol or genuinely new data; do not retune on this sample",
        ]
    return {
        "schema": "timesfm_capability_summary/v1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "status": "research_candidate_passed_screen_not_policy_ready" if cleared else "research_only_not_policy_ready",
        "scope": {
            "symbol": symbol,
            "grid": "1h",
            "context_bars": 1024,
            "model_profile": "timesfm3_mlx_research",
            "evaluation": {
                "start": "2026-09-01",
                "end": "2026-12-19",
                "origin_stride_hours": 4,
                "n_origins": 659,
                "note": "overlapping forecast horizons; not 659 independent observations",
            },
        },
        "cleared_candidates": cleared,
        "artifacts": {
            "step2_observation": {
                "stage": "observation",
                "schema": "observation/v1",
                "path_template": "<DATA_ROOT>/<SYMBOL>/observation/<ts>_<key>.json",
                "note": "contains distilled observations and optional estimated liquidation clusters; distinct from TimesFM forecasts",
            },
            "forecast_input": {
                "stage": "forecast_input",
                "schema": "forecast_input/v1",
                "path_template": "<DATA_ROOT>/forecast_input/<input_spec_id>/<ts>_<key>.json",
            },
            "forecast": {
                "stage": "forecast",
                "schema": "forecast/v1",
                "path_template": "<DATA_ROOT>/forecast/<model_profile_id>/<ts>_<key>.json",
                "contains": "quantiles only; no side, SL/TP, risk or order",
                "quantile_levels": [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9],
            },
        },
        "targets": targets,
        "recommended_next_research": next_research,
        "other_findings": OTHER_FINDINGS.get(symbol, {}),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--symbol", default="BTCUSDT")
    ap.add_argument("--output", type=Path)
    args = ap.parse_args()
    summary = build(args.symbol)
    output = args.output or OUTPUTS.get(args.symbol)
    if output is None:
        raise SystemExit(f"no default output for {args.symbol}; pass --output")
    write_json(output, summary)
    print(f"wrote {output} ({len(summary['targets'])} targets, cleared={summary['cleared_candidates']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
