"""Configuration `minimal` — what the docs actually recommend.

One loop. Three primitive tools. A system prompt that states the job, the
environment, and the finish condition. Nothing else.
"""

from __future__ import annotations

from pathlib import Path

from .base import AgentRuntime, primitive_tools
from .prompts import MINIMAL_SYSTEM


def run(rt: AgentRuntime, ws: Path, task_prompt: str, max_turns: int) -> str:
    return rt.run_loop(
        agent_name="minimal",
        system=MINIMAL_SYSTEM,
        tools=primitive_tools(ws),
        user_prompt=task_prompt,
        max_turns=max_turns,
    )
