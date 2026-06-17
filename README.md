# spendguard

Provider-neutral cost guardrails for AI agents. A thin wrapper you put around
every model call that stops a runaway agent from running up a surprise bill,
**before** the call is billed, not after.

It enforces three things pre-flight:

1. **A hard per-run dollar budget** — the call whose estimated cost would breach
   the budget is refused, not billed (`BudgetExceeded`).
2. **A loop circuit breaker** — the same call signature repeating too fast inside
   a window is the fingerprint of a stuck agent; it trips (`LoopDetected`).
3. **An absolute call ceiling** — a backstop on total calls per run
   (`CallCeilingExceeded`).

Zero dependencies (Python stdlib only). Construct one guard per run or per agent,
so a runaway in one cannot starve the others — per-agent isolation by default.

## Why

Provider budgets mostly *alert*; they do not stop spend, and they settle against
lagged billing data, so an agent looping overnight can blow a quarter's budget
before a monthly cap notices. This is the application-layer kill switch that
catches it in real time.

For the buyer-facing governance side — which vendor controls actually *enforce*
vs only *notify*, and how to wire a real hard cap on Azure OpenAI — see the
companion write-up:
[The Spend Caps That Don't Actually Cap](https://az365.ai/blog/ai-cost-governance-spend-caps-that-dont-cap-2026/).

## Quickstart

```python
from spendguard import SpendGuard, GuardConfig, Pricing

guard = SpendGuard(GuardConfig(max_usd=5.00, max_identical=4, window_seconds=60))
pricing = Pricing(in_per_1k=3.0, out_per_1k=15.0)  # your contract rates

resp = guard.run(
    lambda: client.messages.create(...),   # any provider call
    signature="summarize:doc-42",           # what the call *is* (loop detection)
    est_in=1200, est_out=600,               # your pre-flight token estimate
    pricing=pricing,
)
# guard.spent_usd, guard.remaining_usd, guard.calls are live counters.
```

Works with any provider: `default_usage_of` reads Anthropic-style
(`input_tokens`/`output_tokens`) and OpenAI-style (`prompt_tokens`/
`completion_tokens`) responses, or pass your own `usage_of=`. See
`spendguard/adapters.py`.

## Run it

```bash
python -m unittest discover -s tests -v      # 10 tests, all stdlib
python -m examples.runaway_agent_demo        # a runaway agent, stopped two ways
```

## A note on the prices

The numbers in `spendguard/pricing.py` are **illustrative** round figures for the
demo, not a live price list. Replace them with your own contract rates.

## License

MIT.
