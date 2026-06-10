"""Full per-run transcripts. "Read the transcripts, not just the headline
metric" is the whole ethos — every model call and tool execution is recorded
and rendered to markdown so any result can be audited."""

from __future__ import annotations

import json
from pathlib import Path

_TRUNC = 4_000


def _short(text: str, limit: int = _TRUNC) -> str:
    text = str(text)
    return text if len(text) <= limit else text[:limit] + f"\n... [+{len(text) - limit} chars]"


class Transcript:
    def __init__(self) -> None:
        self.events: list[dict] = []

    def log_api(self, agent: str, blocks: list[dict], usage, seconds: float) -> None:
        self.events.append(
            {
                "type": "model_response",
                "agent": agent,
                "blocks": blocks,
                "usage": {
                    "input_tokens": usage.input_tokens,
                    "output_tokens": usage.output_tokens,
                    "cache_write": getattr(usage, "cache_creation_input_tokens", 0) or 0,
                    "cache_read": getattr(usage, "cache_read_input_tokens", 0) or 0,
                },
                "seconds": round(seconds, 2),
            }
        )

    def log_tool(self, agent: str, name: str, tool_input: dict, output: str) -> None:
        self.events.append(
            {
                "type": "tool_execution",
                "agent": agent,
                "tool": name,
                "input": tool_input,
                "output": _short(output, 2_000),
            }
        )

    def log_note(self, text: str) -> None:
        self.events.append({"type": "note", "text": text})

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8") as f:
            for e in self.events:
                f.write(json.dumps(e, ensure_ascii=False) + "\n")
        path.with_suffix(".md").write_text(self.to_markdown(), encoding="utf-8")

    def to_markdown(self) -> str:
        lines: list[str] = []
        for e in self.events:
            if e["type"] == "model_response":
                u = e["usage"]
                lines.append(
                    f"\n## [{e['agent']}] model response "
                    f"({e['seconds']}s · in {u['input_tokens']} / out {u['output_tokens']} "
                    f"/ cache-w {u['cache_write']} / cache-r {u['cache_read']})\n"
                )
                for b in e["blocks"]:
                    if b["type"] == "text":
                        lines.append(b["text"])
                    elif b["type"] == "tool_use":
                        lines.append(
                            f"**→ tool call `{b['name']}`**\n```json\n"
                            + _short(json.dumps(b["input"], indent=2, ensure_ascii=False), 1_500)
                            + "\n```"
                        )
                    elif b["type"] == "thinking":
                        lines.append("*(thinking block omitted)*")
            elif e["type"] == "tool_execution":
                lines.append(
                    f"\n**← `{e['tool']}` result (to {e['agent']}):**\n```\n{e['output']}\n```"
                )
            elif e["type"] == "note":
                lines.append(f"\n> {e['text']}")
        return "\n".join(lines) + "\n"
