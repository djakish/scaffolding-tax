"""The Scaffolding Tax — an eval-driven benchmark of agent over-engineering.

Three agent configurations, same model, same tasks:

  minimal  — what Anthropic's docs actually recommend: one loop, three
             primitive tools (bash / read_file / write_file), a short prompt.
  bloated  — identical architecture, but with a ~400-line "prompt-engineered"
             system prompt assembled from real-world anti-patterns.
  crew     — the "expert agents" pattern: a Project Manager orchestrator that
             delegates to four role-play specialists, each with its own
             persona prompt and custom tool set.

Measured per run: pass rate (code-graded), tokens (incl. cache), $ cost,
latency — and the metric that matters: cost per successful outcome.
"""

__version__ = "0.1.0"
