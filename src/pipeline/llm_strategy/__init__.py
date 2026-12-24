"""LLM single-run strategy layer.

The runner/prompt are a research experiment around one frozen cutoff and never
write StrategyDecision / PortfolioDecision. A separate, explicitly
user-confirmed submission sends a LIMIT as an independent margin OTOCO ticket
(LIMIT entry + qty-matched OCO; see otoco_submit).
"""
