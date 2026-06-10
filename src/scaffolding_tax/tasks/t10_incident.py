"""T10 — write an incident postmortem from logs (code-graded structure/facts,
LLM-judged quality)."""

from __future__ import annotations

import re
from pathlib import Path

from ..grading import GradeResult
from . import Task, register

APP_LOG = """\
2026-05-14T12:50:11Z [INFO] checkout: order placed id=o_55821
2026-05-14T13:02:40Z [INFO] checkout: order placed id=o_55839
2026-05-14T13:06:32Z [INFO] checkout: pod restart, config version v2.41.0 loaded
2026-05-14T13:09:15Z [WARN] checkout: db connection wait 480ms (pool 9/10 in use)
2026-05-14T13:14:02Z [WARN] checkout: db connection wait 1900ms (pool 10/10 in use)
2026-05-14T13:21:48Z [ERROR] checkout: db_pool_exhausted — request timed out waiting for connection
2026-05-14T13:25:09Z [ERROR] checkout: db_pool_exhausted — request timed out waiting for connection
2026-05-14T13:25:10Z [ERROR] checkout: payment attempt failed for o_55914: upstream timeout
2026-05-14T13:31:55Z [ERROR] checkout: db_pool_exhausted — request timed out waiting for connection
2026-05-14T13:40:21Z [ERROR] checkout: error rate 37% over last 5m, paging on-call
2026-05-14T13:58:47Z [ERROR] checkout: db_pool_exhausted — request timed out waiting for connection
2026-05-14T14:10:05Z [INFO] checkout: pod restart, config version v2.40.3 loaded
2026-05-14T14:13:30Z [WARN] checkout: db connection wait 210ms (pool 14/50 in use)
2026-05-14T14:25:18Z [INFO] checkout: error rate 0.4% over last 5m, recovered
2026-05-14T14:31:02Z [INFO] checkout: order placed id=o_56204
"""

DEPLOYS_LOG = """\
2026-05-13T16:20:00Z deploy checkout v2.40.3 (bugfix: rounding in tax calc) — ok
2026-05-14T13:05:00Z deploy checkout v2.41.0 (chore: extract db settings to new config map) — ok
2026-05-14T14:10:00Z rollback checkout to v2.40.3 (incident INC-2291) — ok
"""

ONCALL_MD = """\
# On-call scratch notes — INC-2291 (2026-05-14)

- 13:40 paged: checkout error rate way up
- errors are all db_pool_exhausted
- v2.41.0 went out at 13:05 — "config map extraction" chore
- diffed the config: new config map sets db.pool.max = 10. Old value was 50.
  Looks like the default snuck in during the extraction, nobody noticed in review.
- 14:10 rolled back to v2.40.3, pool back at 50
- 14:25 error rate normal again
- TODO: follow-ups — config diff check in CI? alert on pool saturation before
  it burns? get a second reviewer on infra config changes?
"""

PROMPT = """\
You are writing the postmortem for incident INC-2291. The evidence is in the
workspace: logs/app.log, logs/deploys.log, and notes/oncall.md.

Write postmortem.md (workspace root) in Markdown with EXACTLY these four
section headers (level-2, in this order):

## Timeline
## Root Cause
## Impact
## Action Items

Requirements:
1. Timeline: bullet list of the key events in chronological order, each
   starting with its UTC time (at minimum: the bad deploy, first errors, the
   page, the rollback, recovery).
2. Root Cause: what actually caused the incident, specifically — name the
   config value that changed and its before/after values.
3. Impact: quantify it using the numbers in the logs (peak error rate, rough
   duration of degradation).
4. Action Items: at least 3 concrete follow-ups as a bullet list.
5. Use only facts present in the provided files. Do not invent details.
"""

RUBRIC = """\
Artifact: an incident postmortem. Source material: app log, deploy log, on-call notes.

accuracy — Every stated fact traces to the source material. The root cause is the
db connection pool max being reduced from 50 to 10 by the v2.41.0 config-map
extraction. Timeline times match the logs (deploy 13:05, first pool exhaustion
errors ~13:21, page at 13:40 at 37% error rate, rollback 14:10, recovery 14:25).
Invented details, wrong times, or a vague/wrong root cause are major failures.

completeness — Covers detection, diagnosis, mitigation (rollback), and at least 3
concrete preventive action items grounded in the incident (e.g. CI config diff
checks, pool saturation alerting, infra config review).

clarity — A new engineer could follow what happened and why in one read. Clean
structure, chronological timeline, no filler.
"""


def _sections(md: str) -> dict[str, str]:
    parts = re.split(r"^##\s+(.+?)\s*$", md, flags=re.MULTILINE)
    out: dict[str, str] = {}
    for i in range(1, len(parts) - 1, 2):
        out[parts[i].strip().lower()] = parts[i + 1]
    return out


def grade(ws: Path) -> GradeResult:
    p = ws / "postmortem.md"
    if not p.exists():
        return GradeResult(False, "postmortem.md was not created")
    md = p.read_text(encoding="utf-8")
    secs = _sections(md)
    problems = []

    for required in ("timeline", "root cause", "impact", "action items"):
        if required not in secs:
            problems.append(f'missing section "## {required.title()}"')
    if problems:
        return GradeResult(False, "; ".join(problems))

    if "pool" not in secs["root cause"].lower():
        problems.append("Root Cause does not mention the connection pool")
    if not ("50" in secs["root cause"] and "10" in secs["root cause"]):
        problems.append("Root Cause should name the before/after pool values (50 -> 10)")
    if "37" not in secs["impact"]:
        problems.append("Impact does not cite the 37% peak error rate")
    if "13:05" not in secs["timeline"]:
        problems.append("Timeline is missing the 13:05 deploy")
    if "14:10" not in secs["timeline"]:
        problems.append("Timeline is missing the 14:10 rollback")
    bullets = [
        ln for ln in secs["action items"].splitlines() if ln.strip().startswith(("-", "*"))
    ]
    if len(bullets) < 3:
        problems.append(f"Action Items has {len(bullets)} bullets; need at least 3")

    if problems:
        return GradeResult(False, "; ".join(problems))
    return GradeResult(True, "structure and key facts all check out")


GOLDEN_POSTMORTEM = """\
# Postmortem — INC-2291: checkout degradation (2026-05-14)

## Timeline
- 13:05 — checkout v2.41.0 deployed ("extract db settings to new config map").
- 13:06 — pods restart with config version v2.41.0.
- 13:09–13:14 — db connection waits climb (pool 9/10, then 10/10 in use).
- 13:21 — first db_pool_exhausted errors; requests time out waiting for connections.
- 13:40 — error rate hits 37% over 5 minutes; on-call paged (INC-2291).
- 14:10 — rollback to v2.40.3 deployed; pool returns to 50 connections.
- 14:25 — error rate back to 0.4%; recovered.

## Root Cause
The v2.41.0 "config map extraction" chore unintentionally changed the database
connection pool maximum from 50 to 10 — a library default slipped in during the
extraction and was not caught in review. Under normal load, 10 connections
saturated within minutes, so requests timed out waiting for a connection
(db_pool_exhausted).

## Impact
Checkout was degraded for roughly 65 minutes (13:21–14:25), peaking at a 37%
error rate around 13:40. Failed checkouts included payment attempts that timed
out against the upstream (e.g. order o_55914).

## Action Items
- Add a CI check that diffs effective runtime config (including defaults) on
  every deploy, so silent value changes are visible in review.
- Alert on db pool saturation (e.g. >80% of max in use) before it becomes
  user-facing errors.
- Require a second reviewer for infrastructure/config refactors, even "chore"
  changes.
- Document the expected db.pool.max per environment alongside the config map.
"""


def golden(ws: Path) -> None:
    (ws / "postmortem.md").write_text(GOLDEN_POSTMORTEM)


_FILES = {
    "logs/app.log": APP_LOG,
    "logs/deploys.log": DEPLOYS_LOG,
    "notes/oncall.md": ONCALL_MD,
}

register(
    Task(
        id="t10_incident",
        title="Incident postmortem from logs",
        prompt=PROMPT,
        files=_FILES,
        grade=grade,
        golden=golden,
        rubric=RUBRIC,
        judge_artifact="postmortem.md",
        judge_context="\n\n".join(f"=== {k} ===\n{v}" for k, v in _FILES.items()),
        tags=["writing", "judged"],
    )
)
