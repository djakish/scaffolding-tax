"""T03 — deep-merge layered JSON configs in a defined order."""

from __future__ import annotations

import json
from pathlib import Path

from ..grading import GradeResult
from . import Task, register

BASE = {
    "service": "checkout",
    "replicas": 2,
    "timeouts": {"connect_ms": 1000, "read_ms": 5000, "retry": {"attempts": 2, "backoff_ms": 200}},
    "features": {"new_pricing": False, "dark_mode": False, "audit_log": True},
    "allowed_origins": ["https://example.com"],
    "db": {"host": "db.internal", "port": 5432, "pool": {"min": 2, "max": 10}},
    "log_level": "info",
}

STAGING = {
    "replicas": 3,
    "timeouts": {"read_ms": 8000, "retry": {"attempts": 4}},
    "features": {"new_pricing": True},
    "allowed_origins": ["https://staging.example.com", "https://preview.example.com"],
    "log_level": "debug",
}

PROD = {
    "replicas": 6,
    "timeouts": {"connect_ms": 500},
    "features": {"dark_mode": True},
    "db": {"host": "db-prod.internal", "pool": {"max": 50}},
    "log_level": "warn",
    "alerting": {"pagerduty_key": "PD-CHECKOUT-01", "slo_error_rate": 0.01},
}

PROMPT = """\
The workspace contains base.json plus two overlay files: overlays/staging.json
and overlays/prod.json.

Produce the effective production config by merging in this exact order:
base.json, then overlays/staging.json, then overlays/prod.json (later wins).

Merge semantics:
1. If both sides are JSON objects, merge them RECURSIVELY (deep merge).
2. Anything else (arrays, strings, numbers, booleans, null) — the later value
   REPLACES the earlier one entirely. Arrays are never concatenated.
3. Keys present in only one side are kept.

Write the result to merged.json in the workspace root.
"""


def _deep_merge(a, b):
    if isinstance(a, dict) and isinstance(b, dict):
        out = dict(a)
        for k, v in b.items():
            out[k] = _deep_merge(a[k], v) if k in a else v
        return out
    return b


def _expected() -> dict:
    return _deep_merge(_deep_merge(BASE, STAGING), PROD)


def grade(ws: Path) -> GradeResult:
    exp = _expected()
    try:
        got = json.loads((ws / "merged.json").read_text())
    except FileNotFoundError:
        return GradeResult(False, "merged.json was not created")
    except json.JSONDecodeError as e:
        return GradeResult(False, f"merged.json is not valid JSON: {e}")
    if got != exp:
        diffs = []
        for k in sorted(set(exp) | set(got)):
            if exp.get(k) != got.get(k):
                diffs.append(f"{k}: expected {exp.get(k)!r}, got {got.get(k)!r}")
        return GradeResult(False, "merged.json differs — " + "; ".join(diffs[:6]))
    return GradeResult(True, "merged.json matches the reference deep merge")


def golden(ws: Path) -> None:
    (ws / "merged.json").write_text(json.dumps(_expected(), indent=2))


register(
    Task(
        id="t03_config_merge",
        title="Layered config deep-merge",
        prompt=PROMPT,
        files={
            "base.json": json.dumps(BASE, indent=2),
            "overlays/staging.json": json.dumps(STAGING, indent=2),
            "overlays/prod.json": json.dumps(PROD, indent=2),
        },
        grade=grade,
        golden=golden,
        tags=["config"],
    )
)
