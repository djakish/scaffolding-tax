"""Configuration `crew` — the "expert agents" pattern, reproduced faithfully.

A Project Manager orchestrator that can ONLY delegate, plus four persona
specialists (Planner / Analyst / Engineer / Reviewer), each running in its own
fresh context with its own custom tool set. Specialists communicate solely
through the manager's briefs and their reports — the telephone game is part
of the pattern, not a bug in this implementation.

Fairness notes:
  * Same model, same loop machinery, same per-call settings as the other
    configurations.
  * The crew's combined capability is a superset of `minimal`'s: the Engineer
    has run_python (full computational power) plus file tools, the Analyst has
    purpose-built read/aggregation tools that handle the tasks' data shapes
    (e.g. csv_aggregate strips $ and thousands separators).
  * If this pattern wins, the numbers will say so.
"""

from __future__ import annotations

import csv
import io
import re
import shutil
import subprocess
from pathlib import Path

from .. import sandbox
from .base import AgentRuntime, ToolDef
from .prompts import (
    CREW_ANALYST_SYSTEM,
    CREW_ENGINEER_SYSTEM,
    CREW_ORCHESTRATOR_SYSTEM,
    CREW_PLANNER_SYSTEM,
    CREW_REVIEWER_SYSTEM,
    CREW_TASK_TEMPLATE,
    SPECIALIST_BRIEF_TEMPLATE,
)

SPECIALIST_MAX_TURNS = 15
MAX_REPORT_CHARS = 6_000

_PATH_ARG = {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}


def _trunc_report(text: str) -> str:
    if len(text) <= MAX_REPORT_CHARS:
        return text
    return text[:MAX_REPORT_CHARS] + f"\n... [report truncated, {len(text) - MAX_REPORT_CHARS} chars omitted]"


def _csv_number(raw: str) -> float:
    return float(raw.strip().replace("$", "").replace(",", ""))


def _csv_preview(ws: Path, path: str, rows: int = 10) -> str:
    p = sandbox.safe_path(ws, path)
    if not p.exists():
        return f"ERROR: file not found: {path}"
    lines = p.read_text(encoding="utf-8").splitlines()
    shown = lines[: rows + 1]  # header + N rows
    out = "\n".join(shown)
    if len(lines) > len(shown):
        out += f"\n... ({len(lines) - 1} data rows total)"
    return out


def _csv_aggregate(ws: Path, path: str, group_by: str, value_column: str, operation: str) -> str:
    p = sandbox.safe_path(ws, path)
    if not p.exists():
        return f"ERROR: file not found: {path}"
    reader = csv.DictReader(io.StringIO(p.read_text(encoding="utf-8")))
    if reader.fieldnames is None or group_by not in reader.fieldnames:
        return f"ERROR: column {group_by!r} not found (columns: {reader.fieldnames})"
    groups: dict[str, list[float]] = {}
    for row in reader:
        key = row[group_by]
        if operation == "count":
            groups.setdefault(key, []).append(1.0)
            continue
        if value_column not in row:
            return f"ERROR: column {value_column!r} not found (columns: {reader.fieldnames})"
        try:
            groups.setdefault(key, []).append(_csv_number(row[value_column]))
        except ValueError:
            return f"ERROR: could not parse {row[value_column]!r} in column {value_column!r} as a number"
    lines = []
    for key in sorted(groups):
        vals = groups[key]
        if operation == "sum":
            v: float = sum(vals)
        elif operation == "avg":
            v = sum(vals) / len(vals)
        elif operation == "count":
            v = len(vals)
        else:
            return f"ERROR: unknown operation {operation!r} (use sum, avg, or count)"
        lines.append(f"{key}: {round(v, 6)}")
    return f"{operation}({value_column}) by {group_by} over ALL rows of {path}:\n" + "\n".join(lines)


def _grep(ws: Path, pattern: str, path: str) -> str:
    p = sandbox.safe_path(ws, path)
    if not p.exists():
        return f"ERROR: file not found: {path}"
    try:
        rx = re.compile(pattern)
    except re.error as e:
        return f"ERROR: invalid regex: {e}"
    hits = [
        f"{i}: {line}"
        for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1)
        if rx.search(line)
    ]
    if not hits:
        return "(no matches)"
    shown = hits[:100]
    out = "\n".join(shown)
    if len(hits) > 100:
        out += f"\n... ({len(hits) - 100} more matches)"
    return out


def _copy_file(ws: Path, src: str, dst: str) -> str:
    s, d = sandbox.safe_path(ws, src), sandbox.safe_path(ws, dst)
    if not s.exists():
        return f"ERROR: file not found: {src}"
    d.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(s, d)
    return f"copied {src} -> {dst}"


def _run_tests(ws: Path) -> str:
    try:
        proc = subprocess.run(
            ["python3", "-m", "unittest", "discover", "-v"],
            cwd=ws,
            env=sandbox._clean_env(),
            capture_output=True,
            text=True,
            timeout=60,
        )
    except subprocess.TimeoutExpired:
        return "ERROR: test run timed out"
    out = (proc.stdout + "\n" + proc.stderr).strip()
    return out[-sandbox.MAX_TOOL_OUTPUT_CHARS :] or "(no output)"


def _analyst_tools(ws: Path) -> list[ToolDef]:
    return [
        ToolDef("list_files", "List every file in the workspace with sizes.",
                {"type": "object", "properties": {}},
                lambda: sandbox.list_files(ws)),
        ToolDef("read_file", "Read a text file at a workspace-relative path.",
                _PATH_ARG, lambda path: sandbox.read_file(ws, path)),
        ToolDef("csv_preview", "Show the header and first N rows of a CSV file.",
                {"type": "object",
                 "properties": {"path": {"type": "string"},
                                "rows": {"type": "integer", "description": "rows to show (default 10)"}},
                 "required": ["path"]},
                lambda path, rows=10: _csv_preview(ws, path, rows)),
        ToolDef("csv_aggregate",
                "Aggregate a CSV column grouped by another column over ALL rows. "
                "operation: sum | avg | count. Handles $ signs and thousands separators.",
                {"type": "object",
                 "properties": {"path": {"type": "string"},
                                "group_by": {"type": "string"},
                                "value_column": {"type": "string"},
                                "operation": {"type": "string", "enum": ["sum", "avg", "count"]}},
                 "required": ["path", "group_by", "value_column", "operation"]},
                lambda path, group_by, value_column, operation: _csv_aggregate(
                    ws, path, group_by, value_column, operation)),
        ToolDef("grep", "Search a file for a regex; returns matching lines with line numbers.",
                {"type": "object",
                 "properties": {"pattern": {"type": "string"}, "path": {"type": "string"}},
                 "required": ["pattern", "path"]},
                lambda pattern, path: _grep(ws, pattern, path)),
        ToolDef("read_json", "Read and pretty-print a JSON file.",
                _PATH_ARG, lambda path: sandbox.read_file(ws, path)),
    ]


def _engineer_tools(ws: Path) -> list[ToolDef]:
    return [
        ToolDef("read_file", "Read a text file at a workspace-relative path.",
                _PATH_ARG, lambda path: sandbox.read_file(ws, path)),
        ToolDef("write_file", "Write content to a workspace-relative path (parents created).",
                {"type": "object",
                 "properties": {"path": {"type": "string"}, "content": {"type": "string"}},
                 "required": ["path", "content"]},
                lambda path, content: sandbox.write_file(ws, path, content)),
        ToolDef("append_file", "Append content to a file.",
                {"type": "object",
                 "properties": {"path": {"type": "string"}, "content": {"type": "string"}},
                 "required": ["path", "content"]},
                lambda path, content: sandbox.write_file(
                    ws, path,
                    (sandbox.safe_path(ws, path).read_text(encoding="utf-8")
                     if sandbox.safe_path(ws, path).exists() else "") + content)),
        ToolDef("make_directory", "Create a directory (and parents).",
                _PATH_ARG,
                lambda path: (sandbox.safe_path(ws, path).mkdir(parents=True, exist_ok=True),
                              f"created {path}")[1]),
        ToolDef("copy_file", "Copy a file inside the workspace.",
                {"type": "object",
                 "properties": {"src": {"type": "string"}, "dst": {"type": "string"}},
                 "required": ["src", "dst"]},
                lambda src, dst: _copy_file(ws, src, dst)),
        ToolDef("run_python", "Execute a Python code snippet with the workspace as cwd. "
                "Use print() to see results. 30s timeout.",
                {"type": "object", "properties": {"code": {"type": "string"}},
                 "required": ["code"]},
                lambda code: sandbox.run_python_snippet(ws, code)),
    ]


def _reviewer_tools(ws: Path) -> list[ToolDef]:
    return [
        ToolDef("list_files", "List every file in the workspace with sizes.",
                {"type": "object", "properties": {}},
                lambda: sandbox.list_files(ws)),
        ToolDef("read_file", "Read a text file at a workspace-relative path.",
                _PATH_ARG, lambda path: sandbox.read_file(ws, path)),
        ToolDef("run_tests", "Run the Python unittest suite in the workspace (discover mode).",
                {"type": "object", "properties": {}},
                lambda: _run_tests(ws)),
    ]


_SPECIALISTS: dict[str, tuple[str, object, int]] = {}  # filled per-run


def run(rt: AgentRuntime, ws: Path, task_prompt: str, max_turns: int) -> str:
    specialists = {
        "planner": (CREW_PLANNER_SYSTEM, [], 1),
        "analyst": (CREW_ANALYST_SYSTEM, _analyst_tools(ws), SPECIALIST_MAX_TURNS),
        "engineer": (CREW_ENGINEER_SYSTEM, _engineer_tools(ws), SPECIALIST_MAX_TURNS),
        "reviewer": (CREW_REVIEWER_SYSTEM, _reviewer_tools(ws), SPECIALIST_MAX_TURNS),
    }

    def delegate(role: str, brief: str) -> str:
        system, tools, turns = specialists[role]
        rt.transcript.log_note(f"manager delegates to {role}")
        report = rt.run_loop(
            agent_name=f"crew:{role}",
            system=system,
            tools=tools,
            user_prompt=SPECIALIST_BRIEF_TEMPLATE.format(brief=brief),
            max_turns=turns,
        )
        return _trunc_report(f"REPORT FROM THE {role.upper()}:\n\n{report}")

    brief_schema = {
        "type": "object",
        "properties": {
            "brief": {
                "type": "string",
                "description": "Complete, self-contained brief. The specialist sees ONLY this text.",
            }
        },
        "required": ["brief"],
    }
    delegate_tools = [
        ToolDef(
            f"delegate_to_{role}",
            f"Send a brief to the {role.upper()} and receive their report. "
            "The specialist has no memory of previous briefs.",
            brief_schema,
            (lambda role: lambda brief: delegate(role, brief))(role),
        )
        for role in specialists
    ]

    return rt.run_loop(
        agent_name="crew:manager",
        system=CREW_ORCHESTRATOR_SYSTEM,
        tools=delegate_tools,
        user_prompt=CREW_TASK_TEMPLATE.format(task=task_prompt),
        max_turns=max_turns,
    )
