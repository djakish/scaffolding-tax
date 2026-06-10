"""Usage accounting and cost computation.

Pricing is $/1M tokens, from https://platform.claude.com/docs/en/pricing
(checked 2026-06-10). Cache pricing per the prompt-caching docs:
writes cost 1.25x input (5-minute TTL), reads cost 0.1x input.
"""

from __future__ import annotations

from dataclasses import dataclass, field

# (input $/MTok, output $/MTok), matched by model-id prefix.
PRICING: dict[str, tuple[float, float]] = {
    "claude-fable-5": (10.00, 50.00),
    "claude-opus-4-8": (5.00, 25.00),
    "claude-opus-4-7": (5.00, 25.00),
    "claude-opus-4-6": (5.00, 25.00),
    "claude-sonnet-4-6": (3.00, 15.00),
    "claude-haiku-4-5": (1.00, 5.00),
}

CACHE_WRITE_MULT = 1.25  # 5-minute TTL ephemeral cache
CACHE_READ_MULT = 0.10


def pricing_for(model: str) -> tuple[float, float]:
    for prefix, p in PRICING.items():
        if model.startswith(prefix):
            return p
    raise ValueError(
        f"No pricing entry for model {model!r}. Add it to scaffolding_tax.metrics.PRICING."
    )


class BudgetExceeded(Exception):
    """Raised when a single task run exceeds its model-call budget."""


@dataclass
class RunMetrics:
    """Accumulates usage across every model call in one task run."""

    model: str
    max_calls: int = 80
    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cache_write_tokens: int = 0
    cache_read_tokens: int = 0
    api_seconds: float = 0.0
    judge_calls: int = 0
    judge_cost_usd: float = 0.0
    calls_by_agent: dict[str, int] = field(default_factory=dict)

    def check_budget(self) -> None:
        if self.calls >= self.max_calls:
            raise BudgetExceeded(
                f"run exceeded the model-call budget ({self.max_calls} calls)"
            )

    def add(self, usage, seconds: float, agent: str) -> None:
        self.calls += 1
        self.calls_by_agent[agent] = self.calls_by_agent.get(agent, 0) + 1
        self.input_tokens += usage.input_tokens
        self.output_tokens += usage.output_tokens
        self.cache_write_tokens += getattr(usage, "cache_creation_input_tokens", 0) or 0
        self.cache_read_tokens += getattr(usage, "cache_read_input_tokens", 0) or 0
        self.api_seconds += seconds

    @property
    def total_input_tokens(self) -> int:
        """Full prompt size: uncached + cache writes + cache reads."""
        return self.input_tokens + self.cache_write_tokens + self.cache_read_tokens

    @property
    def cache_hit_rate(self) -> float:
        total = self.total_input_tokens
        return self.cache_read_tokens / total if total else 0.0

    @property
    def cost_usd(self) -> float:
        inp, out = pricing_for(self.model)
        return (
            self.input_tokens * inp
            + self.cache_write_tokens * inp * CACHE_WRITE_MULT
            + self.cache_read_tokens * inp * CACHE_READ_MULT
            + self.output_tokens * out
        ) / 1_000_000

    def as_dict(self) -> dict:
        return {
            "calls": self.calls,
            "calls_by_agent": self.calls_by_agent,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "cache_write_tokens": self.cache_write_tokens,
            "cache_read_tokens": self.cache_read_tokens,
            "total_input_tokens": self.total_input_tokens,
            "cache_hit_rate": round(self.cache_hit_rate, 4),
            "api_seconds": round(self.api_seconds, 2),
            "cost_usd": round(self.cost_usd, 6),
            "judge_calls": self.judge_calls,
            "judge_cost_usd": round(self.judge_cost_usd, 6),
        }
