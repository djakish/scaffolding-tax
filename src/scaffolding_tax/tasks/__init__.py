"""Task suite: realistic, small "ops agent" jobs over a file workspace.

Design rules:
  * Every prompt specifies the output file, schema, types, rounding, and sort
    order EXPLICITLY. The benchmark measures execution and instruction-
    following, not ambiguity-guessing — neither config gets to blame the spec.
  * Every grader is code. Where possible it recomputes the expected answer
    from the same input constants (single source of truth), so grader and
    fixture can't drift apart.
  * Every task ships a `golden(ws)` reference solution. `scaffolding-tax
    golden` runs them through the graders with zero API calls — if the harness
    can't grade its own reference solutions, no agent result is trustworthy.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from ..grading import GradeResult


@dataclass
class Task:
    id: str
    title: str
    prompt: str
    files: dict[str, str]
    grade: Callable[[Path], GradeResult]
    golden: Callable[[Path], None]
    rubric: str | None = None          # if set, LLM judge also scores quality
    judge_artifact: str | None = None  # workspace path of the artifact to judge
    judge_context: str | None = None   # source material shown to the judge
    max_turns: int = 30
    tags: list[str] = field(default_factory=list)


_REGISTRY: dict[str, Task] = {}


def register(task: Task) -> Task:
    if task.id in _REGISTRY:
        raise ValueError(f"duplicate task id {task.id}")
    _REGISTRY[task.id] = task
    return task


def all_tasks() -> list[Task]:
    _load()
    return [_REGISTRY[k] for k in sorted(_REGISTRY)]


def get_tasks(ids: list[str] | None) -> list[Task]:
    _load()
    if not ids:
        return all_tasks()
    missing = [i for i in ids if i not in _REGISTRY]
    if missing:
        raise KeyError(f"unknown task id(s): {missing}. Known: {sorted(_REGISTRY)}")
    return [_REGISTRY[i] for i in ids]


_loaded = False


def _load() -> None:
    global _loaded
    if _loaded:
        return
    from . import (  # noqa: F401
        t01_revenue,
        t02_log_triage,
        t03_config_merge,
        t04_dedupe_contacts,
        t05_fix_the_bug,
        t06_inventory,
        t07_endpoints,
        t08_invoices,
        t09_validation,
        t10_incident,
    )
    _loaded = True
