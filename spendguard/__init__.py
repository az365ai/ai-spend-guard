"""spendguard: provider-neutral cost guardrails for AI agents.

    from spendguard import SpendGuard, GuardConfig, Pricing
    guard = SpendGuard(GuardConfig(max_usd=5.0, max_identical=4))
    resp = guard.run(lambda: client.messages.create(...),
                     signature="summarize:doc-42", est_in=1200, est_out=600,
                     pricing=Pricing(in_per_1k=3.0, out_per_1k=15.0))
"""
from .guard import (
    BudgetExceeded,
    CallCeilingExceeded,
    GuardConfig,
    GuardTripped,
    LoopDetected,
    Pricing,
    SpendGuard,
    Usage,
    default_usage_of,
)
from .pricing import EXAMPLE_PRICES, tier

__all__ = [
    "SpendGuard",
    "GuardConfig",
    "Pricing",
    "Usage",
    "GuardTripped",
    "BudgetExceeded",
    "LoopDetected",
    "CallCeilingExceeded",
    "default_usage_of",
    "EXAMPLE_PRICES",
    "tier",
]
