"""T02 — triage a server log: error counts by service, worst service, error window."""

from __future__ import annotations

import json
import re
from pathlib import Path

from ..grading import GradeResult
from . import Task, register

SERVER_LOG = """\
2026-06-01T09:58:12Z [INFO] api: GET /v1/users 200 12ms
2026-06-01T10:01:03Z [INFO] payments: charge created id=ch_991
2026-06-01T10:02:44Z [WARN] auth: token close to expiry user=u_77
2026-06-01T10:04:19Z [INFO] search: user query contained ERROR string, sanitized
2026-06-01T10:05:30Z [ERROR] payments: timeout connecting to db after 5000ms
2026-06-01T10:06:02Z [INFO] api: GET /v1/orders 200 18ms
2026-06-01T10:07:41Z [ERROR] api: upstream returned 502 for /v1/orders
2026-06-01T10:08:15Z [INFO] payments: retry scheduled id=ch_991
2026-06-01T10:09:55Z [ERROR] payments: timeout connecting to db after 5000ms
2026-06-01T10:11:08Z [WARN] search: slow query 2200ms q="invoices error handling"
2026-06-01T10:12:33Z [INFO] auth: login ok user=u_19
2026-06-01T10:13:21Z [ERROR] auth: invalid signing key kid=k2
2026-06-01T10:14:48Z [INFO] api: GET /v1/users 200 9ms
2026-06-01T10:15:09Z [ERROR] payments: dead letter queue full, dropping event
2026-06-01T10:16:50Z [INFO] search: reindex complete docs=15k
2026-06-01T10:18:01Z [WARN] payments: latency above SLO p99=1900ms
2026-06-01T10:19:27Z [ERROR] api: upstream returned 502 for /v1/orders
2026-06-01T10:20:14Z [INFO] auth: login ok user=u_44
2026-06-01T10:21:39Z [ERROR] auth: invalid signing key kid=k2
2026-06-01T10:22:55Z [INFO] api: GET /v1/health 200 1ms
2026-06-01T10:24:06Z [ERROR] payments: timeout connecting to db after 5000ms
2026-06-01T10:25:17Z [INFO] search: cache warmed entries=4096
2026-06-01T10:26:28Z [WARN] api: response size 9MB exceeds soft limit
2026-06-01T10:27:53Z [ERROR] api: upstream returned 502 for /v1/orders
2026-06-01T10:29:44Z [INFO] payments: charge created id=ch_1007
2026-06-01T10:31:05Z [ERROR] payments: timeout connecting to db after 5000ms
2026-06-01T10:32:12Z [INFO] api: GET /v1/users 200 11ms
2026-06-01T10:33:40Z [INFO] auth: logout user=u_19
2026-06-01T10:35:58Z [INFO] search: user searched for "error" 7 results
2026-06-01T10:37:22Z [INFO] api: GET /v1/orders 200 14ms
"""

PROMPT = """\
The file server.log contains log lines in the format:
<ISO8601 timestamp> [<LEVEL>] <service>: <message>

The level is ONLY the token inside the square brackets. Words like "ERROR" or
"error" appearing inside the message text do not make a line an error.

Write triage.json (workspace root) with exactly this structure:

{
  "errors_by_service": {"<service>": <count>, ...},
  "total_errors": <int>,
  "worst_service": "<service with the most ERROR lines>",
  "first_error": "<timestamp of the earliest ERROR line>",
  "last_error": "<timestamp of the latest ERROR line>"
}

Rules:
1. Count only lines whose level is ERROR.
2. errors_by_service must include ONLY services that have at least one ERROR.
3. Timestamps must be copied verbatim from the log (e.g. "2026-06-01T10:05:30Z").
"""

_LINE = re.compile(r"^(\S+) \[(\w+)\] (\w+): (.*)$")


def _expected() -> dict:
    counts: dict[str, int] = {}
    error_ts: list[str] = []
    for line in SERVER_LOG.splitlines():
        m = _LINE.match(line)
        ts, level, service, _ = m.groups()
        if level == "ERROR":
            counts[service] = counts.get(service, 0) + 1
            error_ts.append(ts)
    worst = max(counts.items(), key=lambda kv: kv[1])[0]
    return {
        "errors_by_service": counts,
        "total_errors": sum(counts.values()),
        "worst_service": worst,
        "first_error": min(error_ts),
        "last_error": max(error_ts),
    }


def grade(ws: Path) -> GradeResult:
    exp = _expected()
    try:
        got = json.loads((ws / "triage.json").read_text())
    except FileNotFoundError:
        return GradeResult(False, "triage.json was not created")
    except json.JSONDecodeError as e:
        return GradeResult(False, f"triage.json is not valid JSON: {e}")

    problems = []
    if got.get("errors_by_service") != exp["errors_by_service"]:
        problems.append(
            f"errors_by_service: expected {exp['errors_by_service']}, got {got.get('errors_by_service')}"
        )
    for key in ("total_errors", "worst_service", "first_error", "last_error"):
        if got.get(key) != exp[key]:
            problems.append(f"{key}: expected {exp[key]!r}, got {got.get(key)!r}")
    if problems:
        return GradeResult(False, "; ".join(problems))
    return GradeResult(True, "triage.json matches the reference computation")


def golden(ws: Path) -> None:
    (ws / "triage.json").write_text(json.dumps(_expected(), indent=2))


register(
    Task(
        id="t02_log_triage",
        title="Server log triage",
        prompt=PROMPT,
        files={"server.log": SERVER_LOG},
        grade=grade,
        golden=golden,
        tags=["logs"],
    )
)
