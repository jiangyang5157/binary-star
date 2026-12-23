#!/usr/bin/env python3
"""Build the machine-readable TimesFM capability summary from evaluation reports."""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.store.io import write_json  # noqa: E402

EVAL_ROOT = ROOT / "research" / "forecast_eval"
OUTPUT = EVAL_ROOT / "timesfm_capability_summary.json"

TARGETS = {
    "ln_rv24_v1": {
        "id": "volatility_24h",
        "verdict": "strong_baseline_not_cleared",
        "use": [],
        "limit": "比 EWMA/GARCH 好，但只比最强 HAR 好 4.2%，未达 5% 门槛",
    },
    "ln_rv72_v1": {
        "id": "volatility_72h",
        "verdict": "rejected_by_strong_baseline",
        "use": [],
        "limit": "覆盖率 71.6% 不足，且输给 HAR 基线约 2.7%",
    },
    "ln_range24_v1": {
        "id": "range_24h",
        "verdict": "strong_baseline_not_cleared",
        "use": [],
        "limit": "只比最强 HAR 好约 2.5%，未达 5% 门槛",
    },
    "ln_range72_v1": {
        "id": "range_72h",
        "verdict": "rejected_by_strong_baseline",
        "use": [],
        "limit": "相对无条件仅 -0.3%，且输给 HAR 约 10.8%",
    },
    "ln_volume24_v1": {
        "id": "volume_24h",
        "verdict": "activity_candidate",
        "use": ["liquidity_activity", "execution_estimate"],
        "limit": "不是方向信号；覆盖率略低于门槛",
    },
    "ln_volume72_v1": {
        "id": "volume_72h",
        "verdict": "activity_candidate",
        "use": ["liquidity_activity", "execution_estimate"],
        "limit": "不是方向信号；覆盖率略低于门槛",
    },
    "taker_buy_share24_v1": {
        "id": "taker_buy_share_24h",
        "verdict": "rejected_no_incremental_value",
        "use": [],
        "limit": "相对无条件分布基线更差（+1.8%）",
    },
    "taker_buy_share72_v1": {
        "id": "taker_buy_share_72h",
        "verdict": "rejected_no_incremental_value",
        "use": [],
        "limit": "相对无条件分布基线更差（+13.8%）",
    },
    "trend_efficiency24_v1": {
        "id": "trend_efficiency_24h",
        "verdict": "rejected_no_incremental_value",
        "use": [],
        "limit": "相对无条件分布基线更差（+1.5%）",
    },
    "trend_efficiency72_v1": {
        "id": "trend_efficiency_72h",
        "verdict": "rejected_no_incremental_value",
        "use": [],
        "limit": "相对无条件分布基线更差（+2.3%）",
    },
}


def _load_reports() -> list[dict[str, Any]]:
    reports = []
    for p in sorted(EVAL_ROOT.glob("**/*stride4h.json")):
        rec = json.loads(p.read_text(encoding="utf-8"))
        if rec.get("schema") == "forecast_volatility_evaluation/v1":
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


def build() -> dict:
    reports = _load_reports()
    targets = {}
    for rec in reports:
        transform = rec["target"]["transform"]
        meta = TARGETS.get(transform)
        if meta is None:
            continue
        h = str(next(iter(rec["results"])))
        result = rec["results"][h]
        f = result["forecast"]
        bp = result["baseline_persistence"]
        bu = result["baseline_unconditional"]
        pass_persistence = (
            result["pinball_improvement_pct"] <= -5.0
            and 0.75 <= f["coverage_80"] <= 0.85
            and f["median_abs_error"] <= bp["median_abs_error"]
        )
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
            strong_improvement[best_strong] <= -5.0
            if best_strong is not None else None
        )
        targets[meta["id"]] = {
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
                "passes_persistence_gate": pass_persistence,
                "beats_unconditional_by_5pct": result["pinball_improvement_vs_unconditional_pct"] <= -5.0,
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
            "verdict": meta["verdict"],
            "candidate_use": meta["use"],
            "direction_meaning": "not_price_direction",
            "caveat": meta["limit"],
            "evaluation_report": rec["_path"],
        }
    targets = dict(sorted(targets.items()))
    return {
        "schema": "timesfm_capability_summary/v1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "status": "research_only_not_policy_ready",
        "scope": {
            "symbol": "BTCUSDT",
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
        "status_note": "EWMA/GARCH/HAR strong-baseline check did not clear any volatility/range candidate",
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
        "recommended_next_research": [
            "no candidate cleared the strong-baseline gate",
            "do not enter Policy or live from the current summary",
            "if revisiting, use a new independent period/symbol or genuinely new data; do not retune on this sample",
        ],
        "other_findings": {
            "price_direction": "not supported as a stable edge in 15m/1h tests",
            "covariates": "calendar-only showed only small 15m improvement; not promoted",
            "volume": "strong magnitude forecast but likely activity/liquidity information, not alpha direction",
        },
    }


def main() -> int:
    summary = build()
    write_json(OUTPUT, summary)
    print(f"wrote {OUTPUT} ({len(summary['targets'])} targets)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
