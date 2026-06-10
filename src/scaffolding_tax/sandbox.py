"""Per-run workspace: task files are materialized into a fresh directory and
all tool execution (bash, python, file ops) is confined to it.

Note: agents execute model-generated shell commands on the local machine with
cwd set to the sandbox. The benchmark tasks are benign, but if that makes you
uncomfortable, run the whole benchmark inside a container. The Anthropic API
key is stripped from subprocess environments so an agent can't read it.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

TOOL_TIMEOUT_S = 30
MAX_TOOL_OUTPUT_CHARS = 8_000
MAX_FILE_READ_CHARS = 16_000


def make_workspace(root: Path, files: dict[str, str]) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    for rel, content in files.items():
        dest = root / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(content, encoding="utf-8")
    return root


def _clean_env() -> dict[str, str]:
    return {k: v for k, v in os.environ.items() if not k.startswith("ANTHROPIC")}


def _truncate(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + f"\n... [truncated, {len(text) - limit} chars omitted]"


def safe_path(ws: Path, rel: str) -> Path:
    """Resolve a path relative to the workspace, refusing escapes."""
    p = (ws / rel).resolve()
    if not p.is_relative_to(ws.resolve()):
        raise ValueError(f"path {rel!r} escapes the workspace")
    return p


def run_bash(ws: Path, command: str, timeout: int = TOOL_TIMEOUT_S) -> str:
    try:
        proc = subprocess.run(
            command,
            shell=True,
            cwd=ws,
            env=_clean_env(),
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return f"ERROR: command timed out after {timeout}s"
    out = proc.stdout
    if proc.stderr:
        out += ("\n" if out else "") + "STDERR: " + proc.stderr
    if proc.returncode != 0:
        out += f"\n[exit code: {proc.returncode}]"
    return _truncate(out, MAX_TOOL_OUTPUT_CHARS) or "(no output)"


def run_python_snippet(ws: Path, code: str, timeout: int = TOOL_TIMEOUT_S) -> str:
    try:
        proc = subprocess.run(
            ["python3", "-c", code],
            cwd=ws,
            env=_clean_env(),
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return f"ERROR: snippet timed out after {timeout}s"
    out = proc.stdout
    if proc.stderr:
        out += ("\n" if out else "") + "STDERR: " + proc.stderr
    if proc.returncode != 0:
        out += f"\n[exit code: {proc.returncode}]"
    return _truncate(out, MAX_TOOL_OUTPUT_CHARS) or "(no output)"


def read_file(ws: Path, rel: str) -> str:
    p = safe_path(ws, rel)
    if not p.exists():
        return f"ERROR: file not found: {rel}"
    if p.is_dir():
        entries = sorted(e.name + ("/" if e.is_dir() else "") for e in p.iterdir())
        return "\n".join(entries) or "(empty directory)"
    try:
        return _truncate(p.read_text(encoding="utf-8"), MAX_FILE_READ_CHARS)
    except UnicodeDecodeError:
        return f"ERROR: {rel} is not a text file"


def write_file(ws: Path, rel: str, content: str) -> str:
    p = safe_path(ws, rel)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")
    return f"wrote {len(content)} chars to {rel}"


def list_files(ws: Path) -> str:
    lines = []
    for p in sorted(ws.rglob("*")):
        if p.is_file():
            rel = p.relative_to(ws)
            lines.append(f"{rel} ({p.stat().st_size} bytes)")
    return "\n".join(lines) or "(empty workspace)"
