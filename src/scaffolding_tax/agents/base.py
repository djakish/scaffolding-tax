"""Shared agent-loop machinery: one API-call wrapper (usage accounting,
caching, transcripts) and one tool-use loop used by every configuration.
The configurations differ ONLY in prompts, tool surface, and topology —
the loop itself is identical, so the comparison isolates architecture."""

from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from ..metrics import RunMetrics
from ..transcript import Transcript

MAX_TOKENS = 8192


def block_to_param(block) -> dict:
    """Convert an SDK response content block to a request-safe plain dict."""
    t = block.type
    if t == "text":
        return {"type": "text", "text": block.text}
    if t == "tool_use":
        return {"type": "tool_use", "id": block.id, "name": block.name, "input": block.input}
    if t == "thinking":
        return {"type": "thinking", "thinking": block.thinking, "signature": block.signature}
    if t == "redacted_thinking":
        return {"type": "redacted_thinking", "data": block.data}
    raise ValueError(f"unhandled content block type: {t}")


def mark_cache(messages: list[dict]) -> None:
    """Move the message-history cache breakpoint to the last content block.

    Best-practice incremental caching for multi-turn loops: the breakpoint on
    the system prompt covers tools+system; this one lets each request reuse
    the whole prior conversation. Old markers are removed (max 4 allowed).
    """
    for m in messages:
        if isinstance(m["content"], list):
            for b in m["content"]:
                if isinstance(b, dict):
                    b.pop("cache_control", None)
    last = messages[-1]
    if isinstance(last["content"], str):
        last["content"] = [{"type": "text", "text": last["content"]}]
    if isinstance(last["content"][-1], dict):
        last["content"][-1]["cache_control"] = {"type": "ephemeral"}


@dataclass
class ToolDef:
    name: str
    description: str
    input_schema: dict
    fn: Callable[..., str]

    def as_param(self) -> dict:
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": self.input_schema,
        }


class AgentRuntime:
    """One per task run. Owns the client, budget, transcript."""

    def __init__(
        self,
        *,
        model: str,
        metrics: RunMetrics,
        transcript: Transcript,
        thinking: bool = False,
        limiter=None,
    ) -> None:
        import anthropic  # lazy so golden/report work without the SDK installed

        self.client = anthropic.Anthropic(max_retries=3)
        self.model = model
        self.metrics = metrics
        self.transcript = transcript
        self.thinking = thinking
        self.limiter = limiter

    def call(self, *, agent_name: str, system: str, tools: list[dict], messages: list[dict]):
        self.metrics.check_budget()
        kwargs: dict = {
            "model": self.model,
            "max_tokens": MAX_TOKENS,
            "system": [
                {"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}
            ],
            "messages": messages,
        }
        if tools:
            kwargs["tools"] = tools
        if self.thinking:
            kwargs["thinking"] = {"type": "adaptive"}
        from ..throttle import patient_create

        t0 = time.perf_counter()
        resp = patient_create(self.client, kwargs, self.limiter)
        dt = time.perf_counter() - t0
        blocks = [block_to_param(b) for b in resp.content]
        self.metrics.add(resp.usage, dt, agent_name)
        self.transcript.log_api(agent_name, blocks, resp.usage, dt)
        return resp, blocks

    def run_loop(
        self,
        *,
        agent_name: str,
        system: str,
        tools: list[ToolDef],
        user_prompt: str,
        max_turns: int,
    ) -> str:
        """Standard tool-use loop. Returns the agent's final text."""
        tool_params = [t.as_param() for t in tools]
        dispatch = {t.name: t.fn for t in tools}
        messages: list[dict] = [
            {"role": "user", "content": [{"type": "text", "text": user_prompt}]}
        ]
        final_text = ""

        for _ in range(max_turns):
            mark_cache(messages)
            resp, blocks = self.call(
                agent_name=agent_name, system=system, tools=tool_params, messages=messages
            )
            messages.append({"role": "assistant", "content": blocks})
            final_text = "\n".join(b["text"] for b in blocks if b["type"] == "text")

            tool_uses = [b for b in blocks if b["type"] == "tool_use"]
            if resp.stop_reason != "tool_use" or not tool_uses:
                return final_text

            results = []
            for tu in tool_uses:
                try:
                    output = dispatch[tu["name"]](**tu["input"])
                except KeyError:
                    output = f"ERROR: unknown tool {tu['name']!r}"
                except TypeError as e:
                    output = f"ERROR: bad arguments for {tu['name']}: {e}"
                except Exception as e:  # tool crashes must not kill the run
                    output = f"ERROR: {type(e).__name__}: {e}"
                self.transcript.log_tool(agent_name, tu["name"], tu["input"], output)
                result: dict = {
                    "type": "tool_result",
                    "tool_use_id": tu["id"],
                    "content": output,
                }
                if output.startswith("ERROR"):
                    result["is_error"] = True
                results.append(result)
            messages.append({"role": "user", "content": results})

        self.transcript.log_note(f"{agent_name}: hit max_turns ({max_turns}) without finishing")
        return final_text or "(max turns reached without a final answer)"


def primitive_tools(ws: Path) -> list[ToolDef]:
    """The three primitives the docs-aligned agent gets. Capability lives
    here, not in prose: bash alone can do everything the tasks need."""
    from .. import sandbox

    return [
        ToolDef(
            "bash",
            "Run a shell command in the workspace (cwd = workspace root). "
            "Returns stdout/stderr. 30s timeout.",
            {
                "type": "object",
                "properties": {"command": {"type": "string", "description": "Shell command to run"}},
                "required": ["command"],
            },
            lambda command: sandbox.run_bash(ws, command),
        ),
        ToolDef(
            "read_file",
            "Read a text file (or list a directory) at a path relative to the workspace root.",
            {
                "type": "object",
                "properties": {"path": {"type": "string"}},
                "required": ["path"],
            },
            lambda path: sandbox.read_file(ws, path),
        ),
        ToolDef(
            "write_file",
            "Write content to a file at a path relative to the workspace root "
            "(parent directories are created).",
            {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "content": {"type": "string"},
                },
                "required": ["path", "content"],
            },
            lambda path, content: sandbox.write_file(ws, path, content),
        ),
    ]
