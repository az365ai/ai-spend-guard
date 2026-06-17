"""Provider-neutral spend guardrails for AI agents.

A thin wrapper you put around every model call. It enforces three things
*before* the call is billed, not after:

  1. a hard per-run dollar budget  (BudgetExceeded)
  2. a loop circuit breaker         (LoopDetected)
  3. an absolute call ceiling       (CallCeilingExceeded)

Zero dependencies (Python stdlib only). Works with any provider: you hand it a
callable that makes the model call and a way to read token usage off the result.
"""
from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass
from typing import Callable, Deque, Optional, Tuple


class GuardTripped(Exception):
    """Base class for every guardrail stop."""


class BudgetExceeded(GuardTripped):
    """The projected cost of the next call would breach the run's dollar budget."""


class LoopDetected(GuardTripped):
    """The same call signature repeated too many times inside the window."""


class CallCeilingExceeded(GuardTripped):
    """The absolute per-run call ceiling was reached."""


@dataclass(frozen=True)
class Pricing:
    """USD per 1,000 tokens. Use your real contract rates."""

    in_per_1k: float
    out_per_1k: float

    def cost(self, input_tokens: int, output_tokens: int) -> float:
        return (input_tokens / 1000.0) * self.in_per_1k + (output_tokens / 1000.0) * self.out_per_1k


@dataclass(frozen=True)
class Usage:
    input_tokens: int
    output_tokens: int


@dataclass(frozen=True)
class GuardConfig:
    max_usd: float                 # hard per-run dollar ceiling (enforced pre-flight)
    max_calls: int = 1_000         # absolute number of model calls allowed per run
    max_identical: int = 5         # same signature this many times in the window -> loop
    window_seconds: float = 60.0   # sliding window for loop detection


def default_usage_of(resp: object) -> Usage:
    """Best-effort token-usage extraction for common SDK response shapes.

    Handles Anthropic-style (.usage.input_tokens / .output_tokens), OpenAI-style
    (.usage.prompt_tokens / .completion_tokens), and plain dicts. For anything
    else, pass your own ``usage_of=`` to :meth:`SpendGuard.run`.
    """
    u = getattr(resp, "usage", None)
    if u is None and isinstance(resp, dict):
        u = resp.get("usage")
    if u is None:
        raise ValueError("no .usage on response; pass usage_of=... to SpendGuard.run")

    def pick(*names: str) -> int:
        for n in names:
            v = getattr(u, n, None)
            if v is None and isinstance(u, dict):
                v = u.get(n)
            if v is not None:
                return int(v)
        return 0

    return Usage(
        input_tokens=pick("input_tokens", "prompt_tokens"),
        output_tokens=pick("output_tokens", "completion_tokens"),
    )


class SpendGuard:
    """Guard a single agent run. Construct one per run (or per agent) so a runaway
    in one cannot starve the others -- per-agent isolation by default.

    The dollar budget is enforced *pre-flight*: the guard refuses the call whose
    estimated cost would push the run over budget, so the over-budget call is
    never billed. Actual usage is recorded afterwards, so ``spent_usd`` reflects
    real cost. (If your estimate is lower than reality, the final call can still
    overshoot slightly -- estimate conservatively, and pair this with a circuit
    breaker, which is exactly what the loop guard below is for.)
    """

    def __init__(self, config: GuardConfig, clock: Callable[[], float] = time.monotonic):
        self.config = config
        self._clock = clock
        self.spent_usd: float = 0.0
        self.calls: int = 0
        self._events: Deque[Tuple[float, str]] = deque()  # (timestamp, signature)

    @property
    def remaining_usd(self) -> float:
        return max(0.0, self.config.max_usd - self.spent_usd)

    def preflight(
        self,
        signature: str,
        est_in: int,
        est_out: int,
        pricing: Pricing,
        now: Optional[float] = None,
    ) -> None:
        """Raise if this call should not be made. Cheap, side-effect-light, and
        the only place spend is *prevented* rather than merely observed."""
        now = self._clock() if now is None else now

        if self.calls >= self.config.max_calls:
            raise CallCeilingExceeded(f"call ceiling {self.config.max_calls} reached")

        # Loop circuit breaker: prune the window, then count this signature.
        cutoff = now - self.config.window_seconds
        while self._events and self._events[0][0] < cutoff:
            self._events.popleft()
        repeats = sum(1 for _, s in self._events if s == signature)
        if repeats >= self.config.max_identical:
            raise LoopDetected(
                f"signature {signature!r} repeated {repeats} times "
                f"within {self.config.window_seconds:.0f}s"
            )

        projected = self.spent_usd + pricing.cost(est_in, est_out)
        if projected > self.config.max_usd:
            raise BudgetExceeded(
                f"projected ${projected:.4f} would breach budget "
                f"${self.config.max_usd:.2f} (already spent ${self.spent_usd:.4f})"
            )

        self._events.append((now, signature))

    def run(
        self,
        call: Callable[[], object],
        *,
        signature: str,
        est_in: int,
        est_out: int,
        pricing: Pricing,
        usage_of: Callable[[object], Usage] = default_usage_of,
        now: Optional[float] = None,
    ) -> object:
        """Pre-flight the call, execute it, then record the ACTUAL cost.

        ``signature`` is what the call *is* (e.g. a hash of the prompt + tool name).
        Identical signatures repeating fast is the fingerprint of a stuck agent.
        """
        self.preflight(signature, est_in, est_out, pricing, now=now)
        resp = call()
        usage = usage_of(resp)
        self.spent_usd += pricing.cost(usage.input_tokens, usage.output_tokens)
        self.calls += 1
        return resp
