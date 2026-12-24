"""Research-only LLM single-run strategy layer.

This package never writes StrategyDecision / PortfolioDecision / OrderIntent
and never places orders. It is a read-only experiment around one frozen
information cutoff.
"""
