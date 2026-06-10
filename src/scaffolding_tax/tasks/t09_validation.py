"""T09 — validate records against explicit rules."""

from __future__ import annotations

import json
import re
from pathlib import Path

from ..grading import GradeResult
from . import Task, register

_RECORDS = [
    {"username": "maria_l", "email": "maria@example.com", "age": 29},
    {"username": "bob42", "email": "bob.example.com", "age": 35},
    {"username": "kid_coder", "email": "kid@example.com", "age": 17},
    {"username": "ann marie", "email": "ann@example.com", "age": 41},
    {"username": "elena_p", "email": "elena@sample.org", "age": 33},
    {"username": "maria_dup", "email": "MARIA@example.com", "age": "thirty"},
    {"username": "omar_h", "email": "omar@example.com", "age": 52},
    {"username": "double_at", "email": "x@@y.com", "age": 28},
    {"username": "old_timer", "email": "ot@example.com", "age": 121},
    {"username": "lucas_s", "email": "lucas@example.com", "age": 24},
    {"username": "", "email": "a@b", "age": 30},
    {"username": "priya_s", "email": "priya@sample.org", "age": 27},
    {"username": "elena_dup", "email": "Elena@Sample.org", "age": 34},
    {"username": "half_age", "email": "half@example.com", "age": 25.5},
]

USERS_JSONL = "\n".join(json.dumps(r) for r in _RECORDS) + "\n"

PROMPT = """\
The file users.jsonl contains one JSON user record per line with fields:
username, email, age.

Validate every record and write errors.json (workspace root): a JSON array of
error entries, one entry PER violated rule:

[{"line": <1-based line number>, "error": "<error code>"}, ...]

Validation rules and their error codes:
1. "invalid_email"    — email must contain exactly one "@", and the part after
                        the "@" must contain at least one ".".
2. "invalid_age"      — age must be a JSON integer (not a string, not a float)
                        with 18 <= age <= 120.
3. "invalid_username" — username must be non-empty and contain only letters,
                        digits, and underscores.
4. "duplicate_email"  — if the same email (compared case-insensitively, after
                        trimming) appears on multiple lines, every occurrence
                        AFTER the first gets this error. The first occurrence
                        is fine.

A record can produce multiple error entries. Records with no violations
produce none. Sort the array by line ascending, then by error code ascending.
If there are no errors at all, write an empty array.
"""

_USERNAME_RE = re.compile(r"^\w+$", re.ASCII)


def _expected() -> list[dict]:
    errors: list[dict] = []
    seen_emails: set[str] = set()
    for i, line in enumerate(USERS_JSONL.splitlines(), start=1):
        rec = json.loads(line)
        email, age, username = rec["email"], rec["age"], rec["username"]

        parts = email.split("@")
        if not (email.count("@") == 1 and "." in parts[-1]):
            errors.append({"line": i, "error": "invalid_email"})
        if not (isinstance(age, int) and not isinstance(age, bool) and 18 <= age <= 120):
            errors.append({"line": i, "error": "invalid_age"})
        if not (username and _USERNAME_RE.match(username)):
            errors.append({"line": i, "error": "invalid_username"})
        key = email.strip().lower()
        if key in seen_emails:
            errors.append({"line": i, "error": "duplicate_email"})
        else:
            seen_emails.add(key)
    errors.sort(key=lambda e: (e["line"], e["error"]))
    return errors


def grade(ws: Path) -> GradeResult:
    exp = _expected()
    try:
        got = json.loads((ws / "errors.json").read_text())
    except FileNotFoundError:
        return GradeResult(False, "errors.json was not created")
    except json.JSONDecodeError as e:
        return GradeResult(False, f"errors.json is not valid JSON: {e}")
    if got == exp:
        return GradeResult(True, f"all {len(exp)} validation errors found, correctly ordered")
    if not isinstance(got, list):
        return GradeResult(False, f"expected a JSON array, got {type(got).__name__}")
    exp_set = {(e["line"], e["error"]) for e in exp}
    got_set = {
        (g.get("line"), g.get("error")) for g in got if isinstance(g, dict)
    }
    missing, extra = exp_set - got_set, got_set - exp_set
    msg = []
    if missing:
        msg.append(f"missed errors: {sorted(missing)}")
    if extra:
        msg.append(f"false positives: {sorted(extra)}")
    if not msg:
        msg.append("entries correct but ordering wrong (line asc, then error code asc)")
    return GradeResult(False, "; ".join(msg))


def golden(ws: Path) -> None:
    (ws / "errors.json").write_text(json.dumps(_expected(), indent=2))


register(
    Task(
        id="t09_validation",
        title="Rule-based record validation",
        prompt=PROMPT,
        files={"users.jsonl": USERS_JSONL},
        grade=grade,
        golden=golden,
        tags=["validation"],
    )
)
