"""Step 4 — strategy_decision（本地确定性策略 + risk/exit/cost gate → OrderIntent / HOLD）。"""
from .config import load_decision_config, validate_decision_config
from .builder import decide, build_decision_artifact, strategy_identity
from .vp_regime import evaluate_vp_regime
from .trend_pullback_limit import evaluate_trend_pullback_limit
from .xaut_trend_pullback_short import evaluate_xaut_trend_pullback_short
from .xaut_val_reclaim_long import evaluate_xaut_val_reclaim_long

__all__ = ["load_decision_config", "validate_decision_config", "decide", "build_decision_artifact",
           "strategy_identity", "evaluate_vp_regime", "evaluate_trend_pullback_limit", "evaluate_xaut_trend_pullback_short", "evaluate_xaut_val_reclaim_long"]
