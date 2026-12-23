import json
from pathlib import Path

from src.pipeline.forecast import load_forecast_input_spec

ROOT = Path(__file__).resolve().parents[2]
SUMMARY = ROOT / "research" / "forecast_eval" / "timesfm_capability_summary.json"
SUMMARY_XAUT = ROOT / "research" / "forecast_eval" / "xaut" / "timesfm_capability_summary.json"


def test_capability_summary_is_self_consistent_and_not_policy_ready():
    s = json.loads(SUMMARY.read_text(encoding="utf-8"))
    assert s["schema"] == "timesfm_capability_summary/v1"
    assert s["status"] == "research_only_not_policy_ready"
    assert s["scope"]["evaluation"]["n_origins"] == 659
    assert len(s["targets"]) == 14
    for target in s["targets"].values():
        if "excursion" in target["target_transform"]:
            assert target["direction_meaning"] == "directional_excursion_boundary"
        else:
            assert target["direction_meaning"] == "not_price_direction"
        spec = load_forecast_input_spec(target["spec_id"])
        assert spec.transform == target["target_transform"]
        assert spec.horizon_steps == target["horizon_steps"]
        assert (ROOT / target["evaluation_report"]).is_file()
        assert target["metrics"]["forecast"]["coverage_80"] >= 0
        assert target["metrics"]["forecast"]["coverage_80"] <= 1
        assert target["checks"]["passes_persistence_gate"] in (True, False)


def test_capability_summary_first_screen_and_strong_baseline_status():
    s = json.loads(SUMMARY.read_text(encoding="utf-8"))
    candidates = {
        k for k, v in s["targets"].items()
        if v["checks"]["passes_persistence_gate"]
        and v["checks"]["beats_unconditional_by_5pct"]
    }
    assert candidates == {"volatility_24h", "range_24h"}
    for key in candidates:
        assert s["targets"][key]["verdict"] == "strong_baseline_not_cleared"
        assert s["targets"][key]["checks"]["beats_best_strong_baseline_by_5pct"] is False
    assert s["targets"]["volatility_72h"]["verdict"] == "rejected_by_strong_baseline"


def test_xaut_summary_keeps_the_strong_range_candidate_separate():
    s = json.loads(SUMMARY_XAUT.read_text(encoding="utf-8"))
    assert s["scope"]["symbol"] == "XAUTUSDT"
    assert s["status"] == "research_candidate_passed_screen_not_policy_ready"
    assert s["cleared_candidates"] == ["range_24h"]
    assert s["targets"]["range_24h"]["verdict"] == "strong_baseline_passed"
    assert s["targets"]["volatility_24h"]["verdict"] == "strong_signal_coverage_fail"
    assert s["targets"]["volatility_24h"]["metrics"]["forecast"]["coverage_80"] < 0.75
    assert s["targets"]["range_24h"]["n_forecasts"] == 659
    assert len(s["targets"]) == 14
    assert s["targets"]["upside_excursion_24h"]["verdict"] in (
        "rejected_by_strong_baseline", "strong_baseline_not_cleared"
    )
