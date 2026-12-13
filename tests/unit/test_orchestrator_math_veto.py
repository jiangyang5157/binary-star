"""Decision assembly: a blocking math check must veto the plan."""
import src.agent.binary_star_orchestrator as mod
from src.agent.binary_star_orchestrator import BinaryStarOrchestrator


class _Geometry:
    entry = 100.0
    take_profit = 110.0
    stop_loss = 95.0
    rr_ratio = 2.0
    reference = "test-geometry"


class _GeometryResult:
    geometry = _Geometry()
    reason = None


class _Veto:
    passed = True
    layer = "OK"
    reason = "pass"


class _MathChecker:
    def __init__(self, result):
        self.result = result

    def verify(self, plan, observation):
        return self.result


class _Cfg:
    regime = object()
    risk = object()


def _orchestrator(math_result):
    orch = object.__new__(BinaryStarOrchestrator)
    orch.session_config = _Cfg()
    orch.bs_agent_config = _Cfg()
    orch.math_checker = _MathChecker(math_result)
    return orch


def _observation():
    return {
        "quantitative_metrics": {
            "price_dynamics": {"current_price": 100.0, "atr_macro": 2.0},
            "volume_profile": {"poc": 101.0, "vah": 103.0, "val": 97.0},
        }
    }


def test_blocking_math_failure_vetoes(monkeypatch):
    monkeypatch.setattr(mod, "build_geometry", lambda *a, **k: _GeometryResult())
    monkeypatch.setattr(mod, "apply_vetoes", lambda *a, **k: _Veto())
    monkeypatch.setattr(mod, "compute_confidence", lambda *a, **k: 50.0)

    orch = _orchestrator(
        {"status": "VERIFICATION_FAILURE", "blocking": True, "details": "boom"}
    )
    decision, entry = orch._assemble_decision(
        {"direction": "BULLISH", "template": "pullback", "thesis": "test thesis"},
        _observation(),
        "XAUTUSDT",
    )

    assert decision["opinion"] == "NEUTRAL"
    assert "MATH" in decision["critic_impact"]
    assert entry["critic"]["veto_level"] == "TERMINAL"
    assert any("MATH" in inv for inv in entry["critic"]["invalidations"])


def test_verified_math_passes(monkeypatch):
    monkeypatch.setattr(mod, "build_geometry", lambda *a, **k: _GeometryResult())
    monkeypatch.setattr(mod, "apply_vetoes", lambda *a, **k: _Veto())
    monkeypatch.setattr(mod, "compute_confidence", lambda *a, **k: 50.0)

    orch = _orchestrator(
        {
            "status": "VERIFIED",
            "blocking": False,
            "rr_verification": {"rr_ratio": 2.0},
            "holding_time_verification": {
                "projected_holding_hours": 3.0,
                "projected_waiting_hours": 0.0,
            },
        }
    )
    decision, entry = orch._assemble_decision(
        {"direction": "BULLISH", "template": "pullback", "thesis": "test thesis"},
        _observation(),
        "XAUTUSDT",
    )

    assert decision["opinion"] == "BULLISH"
    assert entry["critic"]["veto_level"] == "PASS"
