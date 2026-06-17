"""A runaway agent, with and without the guard.

Run from the project root:
    python -m examples.runaway_agent_demo

The classic failure mode is an agent stuck re-issuing the same expensive call.
Without a guard it bills every iteration. With a guard, one of two things stops
it fast: the loop circuit breaker (it noticed the repeats) or the dollar budget
(the next call would breach the cap). This prints both.
"""
from __future__ import annotations

from spendguard import BudgetExceeded, GuardConfig, LoopDetected, Pricing, SpendGuard

# A frontier model on a fat agent step: big context in, real answer out.
PRICING = Pricing(in_per_1k=3.0, out_per_1k=15.0)
EST_IN, EST_OUT = 6_000, 1_200
COST_PER_CALL = PRICING.cost(EST_IN, EST_OUT)


def model_call() -> dict:
    """Pretend provider call. Returns usage matching the estimate."""
    return {"usage": {"input_tokens": EST_IN, "output_tokens": EST_OUT}}


def run_until_stopped(guard: SpendGuard, signature: str, limit: int = 500):
    for _ in range(limit):
        try:
            guard.run(model_call, signature=signature, est_in=EST_IN, est_out=EST_OUT, pricing=PRICING)
        except (LoopDetected, BudgetExceeded) as e:
            return type(e).__name__, str(e)
    return "no-stop", "ran to the demo limit"


if __name__ == "__main__":
    print(f"cost per looping call (est): ${COST_PER_CALL:.2f}\n")

    runaway = COST_PER_CALL * 200
    print(f"WITHOUT guard: 200 looping calls billed -> ${runaway:,.2f}\n")

    # Scenario 1: generous budget, but the loop circuit breaker catches the repeats.
    g1 = SpendGuard(GuardConfig(max_usd=100_000, max_identical=5, window_seconds=60))
    why, msg = run_until_stopped(g1, signature="search:weather:today")
    print(f"WITH guard, stuck loop:  stopped by {why} at ${g1.spent_usd:,.2f} "
          f"after {g1.calls} billed calls")
    print(f"                         {msg}\n")

    # Scenario 2: a tight budget on genuinely distinct (non-looping) calls.
    g2 = SpendGuard(GuardConfig(max_usd=100.0, max_identical=999))
    spent_calls = 0
    for i in range(500):
        try:
            g2.run(model_call, signature=f"step-{i}", est_in=EST_IN, est_out=EST_OUT, pricing=PRICING)
        except BudgetExceeded as e:
            print(f"WITH guard, tight budget: stopped by BudgetExceeded at ${g2.spent_usd:,.2f} "
                  f"after {g2.calls} billed calls")
            print(f"                         {e}")
            break

    print(f"\nWithout the guard those runs bill ${runaway:,.2f}; with it, tens of dollars.")
