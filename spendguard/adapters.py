"""Provider adapters: read token usage off each SDK's response shape.

The guard core is provider-neutral. These three-line helpers are all that
differ between vendors. ``default_usage_of`` in guard.py already handles the
common cases; use these when you want to be explicit, or as a template for a
provider not covered here.
"""
from __future__ import annotations

from .guard import Usage


def usage_from_anthropic(resp: object) -> Usage:
    """Anthropic Messages API: resp.usage.input_tokens / output_tokens."""
    u = resp.usage  # type: ignore[attr-defined]
    return Usage(input_tokens=int(u.input_tokens), output_tokens=int(u.output_tokens))


def usage_from_openai(resp: object) -> Usage:
    """OpenAI Chat Completions: resp.usage.prompt_tokens / completion_tokens."""
    u = resp.usage  # type: ignore[attr-defined]
    return Usage(input_tokens=int(u.prompt_tokens), output_tokens=int(u.completion_tokens))


def usage_from_azure_openai(resp: object) -> Usage:
    """Azure OpenAI mirrors the OpenAI shape (prompt_tokens / completion_tokens)."""
    return usage_from_openai(resp)
