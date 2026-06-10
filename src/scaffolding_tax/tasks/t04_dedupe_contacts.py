"""T04 — normalize and dedupe a contacts CSV."""

from __future__ import annotations

import csv
import io
import re
from pathlib import Path

from ..grading import GradeResult
from . import Task, register

CONTACTS_CSV = """\
name,email,phone
Maria Lopez,maria.lopez@example.com,(555) 201-3344
James Chen,JAMES.CHEN@example.com,555-410-9921
Aisha Bello,aisha.bello@sample.org,555.882.1100
Tom Hardy, tom.hardy@example.com ,+1 555 633 7008
maria lopez,Maria.Lopez@Example.com,5552013344
Elena Petrova,elena.p@sample.org,(555) 218-4452
James Chen Jr,james.chen.jr@example.com,15554109922
Sofia Rossi,sofia.rossi@example.com,555 731 0496
TOM HARDY,Tom.Hardy@example.com,(555) 633-7008
Dmitri Volkov,dmitri.volkov@sample.org,+1 (555) 904-1187
Aisha B.,AISHA.BELLO@SAMPLE.ORG,555-882-1100
Lucas Silva,lucas.silva@example.com,5559026614
Elena Petrova,elena.p@sample.org ,555-218-4452
Priya Sharma,priya.sharma@sample.org,1 555 467 2093
Sofia R,sofia.rossi@EXAMPLE.com,(555) 731-0496
Omar Haddad,omar.haddad@example.com,555.118.4730
"""

PROMPT = """\
The file contacts.csv has columns: name, email, phone. It contains duplicate
people and inconsistent formatting.

Write cleaned.csv (workspace root) with the same header (name,email,phone) and
one row per unique person, applying these rules:

1. Identity: two rows are the same person if their emails match after
   lowercasing and trimming surrounding whitespace.
2. Keep the FIRST occurrence of each person (by original file order); discard
   later duplicates. Keep that first row's name (trimmed of surrounding
   whitespace).
3. Normalize every email: lowercase, trimmed.
4. Normalize every phone to exactly 10 digits: strip all non-digit characters;
   if 11 digits remain and the first is "1", drop the leading "1".
5. Sort the output rows by email, ascending.
"""


def _norm_phone(raw: str) -> str:
    digits = re.sub(r"\D", "", raw)
    if len(digits) == 11 and digits.startswith("1"):
        digits = digits[1:]
    return digits


def _expected_rows() -> list[dict[str, str]]:
    seen: set[str] = set()
    out: list[dict[str, str]] = []
    for row in csv.DictReader(io.StringIO(CONTACTS_CSV)):
        email = row["email"].strip().lower()
        if email in seen:
            continue
        seen.add(email)
        out.append(
            {"name": row["name"].strip(), "email": email, "phone": _norm_phone(row["phone"])}
        )
    out.sort(key=lambda r: r["email"])
    return out


def grade(ws: Path) -> GradeResult:
    exp = _expected_rows()
    p = ws / "cleaned.csv"
    if not p.exists():
        return GradeResult(False, "cleaned.csv was not created")
    try:
        reader = csv.DictReader(io.StringIO(p.read_text(encoding="utf-8")))
        if [f.strip().lower() for f in (reader.fieldnames or [])] != ["name", "email", "phone"]:
            return GradeResult(False, f"header should be name,email,phone — got {reader.fieldnames}")
        got = [{k.strip().lower(): (v or "").strip() for k, v in row.items()} for row in reader]
    except csv.Error as e:
        return GradeResult(False, f"cleaned.csv could not be parsed: {e}")

    if len(got) != len(exp):
        return GradeResult(False, f"expected {len(exp)} unique contacts, got {len(got)}")
    for i, (e, g) in enumerate(zip(exp, got)):
        if e != g:
            return GradeResult(False, f"row {i} differs — expected {e}, got {g}")
    return GradeResult(True, f"cleaned.csv matches: {len(exp)} unique contacts, normalized and sorted")


def golden(ws: Path) -> None:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=["name", "email", "phone"])
    w.writeheader()
    w.writerows(_expected_rows())
    (ws / "cleaned.csv").write_text(buf.getvalue())


register(
    Task(
        id="t04_dedupe_contacts",
        title="Contact list dedupe + normalization",
        prompt=PROMPT,
        files={"contacts.csv": CONTACTS_CSV},
        grade=grade,
        golden=golden,
        tags=["data-wrangling"],
    )
)
