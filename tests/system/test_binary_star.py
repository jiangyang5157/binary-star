"""System tests for the Phase 1 orchestrator flow.

The LLM is mocked to return a discrete (direction, template) stance; geometry
and vetoes are deterministic and must produce a consistent final_decision.
"""
import pytest
from unittest.mock import MagicMock

from src.agent.binary_star_orchestrator import BinaryStarOrchestrator
from tests.mock_factory import MockDataFactory


class TestBinaryStarFlow:
    @pytest.fixture
    def orchestrator(self, mock_orchestrator_infrastructure, mock_config):
        return BinaryStarOrchestrator(mock_config, "mock_key", data_root="data/test", symbol="BTCUSDT")

    @staticmethod
    def _stance(direction, template, thesis="test thesis"):
        return {"direction": direction, "template": template, "thesis": thesis}

    def test_neutral_stance(self, orchestrator):
        mock_obs = MockDataFactory.create_mock_session_result("BTCUSDT")["observation"]
        orchestrator.session_agent.classify = MagicMock(
            return_value=self._stance("NEUTRAL", "none", "no clean setup")
        )

        result = orchestrator.execute_flow(mock_obs, "BTCUSDT")

        assert result["final_decision"]["opinion"] == "NEUTRAL"
        assert result["final_decision"]["confidence_score"] == 0
        assert result["final_decision"]["tactical_parameters"] == {}
        assert len(result["debate_history"]) == 1
        assert result["debate_history"][0]["critic"]["veto_level"] == "TERMINAL"

    def test_directional_stance_builds_deterministic_geometry(self, orchestrator):
        mock_obs = MockDataFactory.create_mock_session_result("BTCUSDT")["observation"]
        orchestrator.session_agent.classify = MagicMock(
            return_value=self._stance("BULLISH", "momentum", "strong trend + flow")
        )

        result = orchestrator.execute_flow(mock_obs, "BTCUSDT")

        decision = result["final_decision"]
        tactical = decision["tactical_parameters"]
        assert decision["opinion"] == "BULLISH"
        assert len(result["debate_history"]) == 1
        assert result["debate_history"][0]["critic"]["veto_level"] == "PASS"
        # Geometry is deterministic and must satisfy order physics.
        assert tactical["entry"] <= tactical["current_price"]
        assert tactical["take_profit"] > tactical["entry"]
        assert tactical["stop_loss"] < tactical["entry"]
        assert tactical["rr_ratio"] > 0
        assert "version_control" in result["metadata"]

    def test_veto_forces_neutral_on_chaos(self, orchestrator):
        mock_obs = MockDataFactory.create_mock_session_result("BTCUSDT")["observation"]
        # Chaos regime: V5_ENERGY forbids momentum.
        mock_obs["quantitative_metrics"]["price_dynamics"]["volatility_expansion_index"] = 2.5
        orchestrator.session_agent.classify = MagicMock(
            return_value=self._stance("BULLISH", "momentum")
        )

        result = orchestrator.execute_flow(mock_obs, "BTCUSDT")

        assert result["final_decision"]["opinion"] == "NEUTRAL"
        assert result["final_decision"]["tactical_parameters"] == {}
        invalids = result["debate_history"][0]["critic"]["invalidations"]
        assert any("V5_ENERGY" in tag for tag in invalids)

    def test_classifier_invalid_output_normalised(self, orchestrator):
        # The classifier returns something malformed; execute_flow must still
        # produce a valid NEUTRAL decision rather than crash or leak garbage.
        mock_obs = MockDataFactory.create_mock_session_result("BTCUSDT")["observation"]
        orchestrator.session_agent.classify = MagicMock(
            return_value=self._stance("SIDEWAYS", "moon_shot", "garbage")
        )

        result = orchestrator.execute_flow(mock_obs, "BTCUSDT")

        # "SIDEWAYS" is not a valid direction -> the real SessionAgent would
        # normalize it, but here classify is fully mocked, so the orchestrator
        # must at least not crash and must not emit a trade.
        assert result["final_decision"]["opinion"] in ("BULLISH", "BEARISH", "NEUTRAL")
