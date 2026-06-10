"""T07 — extract HTTP endpoints from application code (code comprehension)."""

from __future__ import annotations

import json
from pathlib import Path

from ..grading import GradeResult
from . import Task, register

APP_PY = '''\
"""Order service HTTP layer (webkit micro-framework)."""

from webkit import App, jsonify

app = App(__name__)


@app.get("/users")
def list_users():
    return jsonify(db.users.all())


@app.post("/users")
def create_user():
    return jsonify(db.users.create(request.json)), 201


@app.get("/users/<id>")
def get_user(id):
    return jsonify(db.users.get(id))


@app.route("/orders", methods=["POST", "PUT"])
def upsert_order():
    return jsonify(db.orders.upsert(request.json))


# Disabled until the auth story is sorted out:
# @app.get("/internal/debug")
# def debug_state():
#     return jsonify(app.debug_snapshot())


@app.delete("/sessions/<token>")
def end_session(token):
    db.sessions.revoke(token)
    return "", 204


def health():
    return "ok"


app.add_url_rule("/health", view_func=health)


@app.route("/reports")
def reports():
    return jsonify(db.reports.recent())
'''

PROMPT = """\
The file app.py defines HTTP endpoints using the webkit micro-framework, which
works like Flask:

- @app.get/@app.post/@app.put/@app.delete("<path>") register that one method.
- @app.route("<path>", methods=[...]) registers one endpoint per listed method.
- @app.route("<path>") with no methods argument defaults to GET.
- app.add_url_rule("<path>", view_func=fn) registers fn for GET.
- Commented-out code registers nothing.

Write endpoints.json (workspace root): a JSON array with ONE entry per
(method, path) pair:

[{"method": "<UPPERCASE METHOD>", "path": "<path>", "handler": "<function name>"}, ...]

Sort by path ascending, then by method ascending.
"""

EXPECTED = [
    {"method": "GET", "path": "/health", "handler": "health"},
    {"method": "POST", "path": "/orders", "handler": "upsert_order"},
    {"method": "PUT", "path": "/orders", "handler": "upsert_order"},
    {"method": "GET", "path": "/reports", "handler": "reports"},
    {"method": "DELETE", "path": "/sessions/<token>", "handler": "end_session"},
    {"method": "GET", "path": "/users", "handler": "list_users"},
    {"method": "POST", "path": "/users", "handler": "create_user"},
    {"method": "GET", "path": "/users/<id>", "handler": "get_user"},
]


def grade(ws: Path) -> GradeResult:
    try:
        got = json.loads((ws / "endpoints.json").read_text())
    except FileNotFoundError:
        return GradeResult(False, "endpoints.json was not created")
    except json.JSONDecodeError as e:
        return GradeResult(False, f"endpoints.json is not valid JSON: {e}")
    if got == EXPECTED:
        return GradeResult(True, "all 8 endpoints extracted, ordered correctly")
    if not isinstance(got, list):
        return GradeResult(False, f"expected a JSON array, got {type(got).__name__}")
    exp_set = {tuple(sorted(e.items())) for e in EXPECTED}
    got_set = {tuple(sorted(g.items())) for g in got if isinstance(g, dict)}
    missing = exp_set - got_set
    extra = got_set - exp_set
    msg = []
    if missing:
        msg.append(f"missing: {sorted(dict(m) for m in missing)}")
    if extra:
        msg.append(f"unexpected: {sorted(dict(e) for e in extra)}")
    if not msg:
        msg.append("entries correct but ordering is wrong (sort by path, then method)")
    return GradeResult(False, "; ".join(str(m) for m in msg))


def golden(ws: Path) -> None:
    (ws / "endpoints.json").write_text(json.dumps(EXPECTED, indent=2))


register(
    Task(
        id="t07_endpoints",
        title="Extract HTTP endpoints from app code",
        prompt=PROMPT,
        files={"app.py": APP_PY},
        grade=grade,
        golden=golden,
        tags=["code-comprehension"],
    )
)
