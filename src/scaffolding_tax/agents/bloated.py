"""Configuration `bloated` — the minimal architecture under a ~400-line
"prompt-engineered" system prompt.

Identical loop, identical tools, identical task prompts. The ONLY independent
variable vs `minimal` is the instruction mass, so this configuration isolates
what prompt bloat alone costs (tokens, latency, and — per the hypothesis —
zero or negative accuracy effect).
"""

from __future__ import annotations

from pathlib import Path

from .base import AgentRuntime, primitive_tools
from .prompts import BLOATED_SYSTEM


def run(rt: AgentRuntime, ws: Path, task_prompt: str, max_turns: int) -> str:
    return rt.run_loop(
        agent_name="bloated",
        system=BLOATED_SYSTEM,
        tools=primitive_tools(ws),
        user_prompt=task_prompt,
        max_turns=max_turns,
    )
