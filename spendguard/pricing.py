"""Illustrative model prices and a tiny model-tiering helper.

IMPORTANT: the numbers below are ILLUSTRATIVE round figures for the demo, not a
live price list. Provider prices change; replace these with your own contract
rates before relying on them. The point of the table is the *shape* of tiering,
not the exact dollars.
"""
from __future__ import annotations

from typing import Dict, List, Tuple

from .guard import Pricing

# name -> Pricing(USD per 1k input, USD per 1k output). ILLUSTRATIVE ONLY.
EXAMPLE_PRICES: Dict[str, Pricing] = {
    "frontier": Pricing(in_per_1k=3.00, out_per_1k=15.00),   # a top-tier reasoning model
    "mid": Pricing(in_per_1k=0.80, out_per_1k=4.00),         # a balanced workhorse
    "small": Pricing(in_per_1k=0.10, out_per_1k=0.40),       # a cheap, fast model
}


def tier(
    est_in: int,
    est_out: int,
    *,
    needs_reasoning: bool = False,
    small_token_ceiling: int = 2_000,
    prices: Dict[str, Pricing] = EXAMPLE_PRICES,
) -> Tuple[str, Pricing]:
    """Pick the cheapest model that fits the job.

    The cheapest model that still does the work is almost always the right one;
    routing trivial calls to a small model is the single biggest lever on an
    agent's bill. This is a deliberately simple heuristic you can replace with a
    real classifier:

      * an explicit ``needs_reasoning`` flag forces the frontier tier,
      * small jobs (few tokens) go to the small model,
      * everything else takes the mid tier.
    """
    if needs_reasoning:
        return "frontier", prices["frontier"]
    if (est_in + est_out) <= small_token_ceiling:
        return "small", prices["small"]
    return "mid", prices["mid"]


def cheapest(prices: Dict[str, Pricing] = EXAMPLE_PRICES) -> List[str]:
    """Model names sorted cheapest-first by blended 1:1 in/out cost."""
    return sorted(prices, key=lambda n: prices[n].cost(1000, 1000))
