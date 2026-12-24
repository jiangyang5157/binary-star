"""LLM single-run strategy layer.

The runner/prompt are a research experiment around one frozen cutoff and never
write StrategyDecision / PortfolioDecision. A separate, explicitly
user-confirmed submission can turn a LIMIT into an OrderIntent via a
manual-only LiveLoop (see live_submit).
"""
