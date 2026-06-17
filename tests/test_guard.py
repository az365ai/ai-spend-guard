"""Tests that prove each guardrail actually fires. Stdlib unittest, no deps:

    python -m unittest discover -s tests -v
"""
import unittest

from spendguard import (
    BudgetExceeded,
    CallCeilingExceeded,
    GuardConfig,
    LoopDetected,
    Pricing,
    SpendGuard,
    tier,
)


class FakeClock:
    """Deterministic clock so loop-window tests are not timing-flaky."""

    def __init__(self, t: float = 0.0):
        self.t = t

    def __call__(self) -> float:
        return self.t

    def advance(self, dt: float) -> None:
        self.t += dt


def call_with(in_tok: int = 1000, out_tok: int = 0):
    """A fake provider response carrying fixed usage."""
    return lambda: {"usage": {"input_tokens": in_tok, "output_tokens": out_tok}}


class BudgetTests(unittest.TestCase):
    def test_budget_refuses_call_before_overspending(self):
        # $0.40 per call, $1.00 budget -> 2 calls allowed, 3rd refused pre-flight.
        guard = SpendGuard(GuardConfig(max_usd=1.0, max_identical=100))
        pricing = Pricing(in_per_1k=0.40, out_per_1k=0.0)  # cost(1000,0) = $0.40

        guard.run(call_with(1000, 0), signature="a", est_in=1000, est_out=0, pricing=pricing)
        guard.run(call_with(1000, 0), signature="b", est_in=1000, est_out=0, pricing=pricing)
        self.assertAlmostEqual(guard.spent_usd, 0.80, places=6)

        with self.assertRaises(BudgetExceeded):
            guard.run(call_with(1000, 0), signature="c", est_in=1000, est_out=0, pricing=pricing)

        # The refused call was never billed: spend stays at or below the cap.
        self.assertLessEqual(guard.spent_usd, guard.config.max_usd)
        self.assertEqual(guard.calls, 2)

    def test_records_actual_cost(self):
        guard = SpendGuard(GuardConfig(max_usd=1000.0))
        pricing = Pricing(in_per_1k=3.0, out_per_1k=15.0)
        guard.run(call_with(1000, 500), signature="x", est_in=1000, est_out=500, pricing=pricing)
        # 1000/1000*3 + 500/1000*15 = 3 + 7.5
        self.assertAlmostEqual(guard.spent_usd, 10.5, places=6)
        self.assertAlmostEqual(guard.remaining_usd, 1000.0 - 10.5, places=6)


class LoopTests(unittest.TestCase):
    def test_circuit_breaker_trips_on_repeat(self):
        clk = FakeClock()
        guard = SpendGuard(GuardConfig(max_usd=1e9, max_identical=3, window_seconds=60), clock=clk)
        cheap = Pricing(0.0, 0.0)
        for _ in range(3):  # 3 identical allowed
            guard.run(call_with(), signature="loop", est_in=1, est_out=1, pricing=cheap)
        with self.assertRaises(LoopDetected):  # 4th trips
            guard.run(call_with(), signature="loop", est_in=1, est_out=1, pricing=cheap)

    def test_window_prunes_old_repeats(self):
        clk = FakeClock()
        guard = SpendGuard(GuardConfig(max_usd=1e9, max_identical=3, window_seconds=60), clock=clk)
        cheap = Pricing(0.0, 0.0)
        for _ in range(3):
            guard.run(call_with(), signature="loop", est_in=1, est_out=1, pricing=cheap)
        clk.advance(61)  # the earlier repeats fall outside the window
        # 3 more identical calls now succeed instead of tripping
        for _ in range(3):
            guard.run(call_with(), signature="loop", est_in=1, est_out=1, pricing=cheap)
        self.assertEqual(guard.calls, 6)

    def test_distinct_signatures_do_not_trip(self):
        guard = SpendGuard(GuardConfig(max_usd=1e9, max_identical=2))
        cheap = Pricing(0.0, 0.0)
        for i in range(10):
            guard.run(call_with(), signature=f"step-{i}", est_in=1, est_out=1, pricing=cheap)
        self.assertEqual(guard.calls, 10)


class CeilingAndIsolationTests(unittest.TestCase):
    def test_call_ceiling(self):
        guard = SpendGuard(GuardConfig(max_usd=1e9, max_calls=2, max_identical=100))
        cheap = Pricing(0.0, 0.0)
        guard.run(call_with(), signature="a", est_in=1, est_out=1, pricing=cheap)
        guard.run(call_with(), signature="b", est_in=1, est_out=1, pricing=cheap)
        with self.assertRaises(CallCeilingExceeded):
            guard.run(call_with(), signature="c", est_in=1, est_out=1, pricing=cheap)

    def test_per_agent_isolation(self):
        # Two agents, two guards. Exhausting one must not affect the other.
        pricing = Pricing(in_per_1k=1.0, out_per_1k=0.0)  # $1 per 1k-in call
        a = SpendGuard(GuardConfig(max_usd=1.0, max_identical=100))
        b = SpendGuard(GuardConfig(max_usd=1.0, max_identical=100))
        a.run(call_with(1000, 0), signature="s", est_in=1000, est_out=0, pricing=pricing)
        with self.assertRaises(BudgetExceeded):  # a is now exhausted
            a.run(call_with(1000, 0), signature="s2", est_in=1000, est_out=0, pricing=pricing)
        # b is untouched and still works
        b.run(call_with(1000, 0), signature="s", est_in=1000, est_out=0, pricing=pricing)
        self.assertEqual(b.calls, 1)


class TierTests(unittest.TestCase):
    def test_tier_routes_small_jobs_cheap(self):
        name, _ = tier(est_in=300, est_out=200)
        self.assertEqual(name, "small")

    def test_tier_forces_frontier_when_reasoning_needed(self):
        name, _ = tier(est_in=300, est_out=200, needs_reasoning=True)
        self.assertEqual(name, "frontier")

    def test_tier_uses_mid_for_large_routine_jobs(self):
        name, _ = tier(est_in=10_000, est_out=2_000)
        self.assertEqual(name, "mid")


if __name__ == "__main__":
    unittest.main(verbosity=2)
