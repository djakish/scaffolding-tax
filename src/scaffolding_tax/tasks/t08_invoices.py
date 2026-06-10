"""T08 — extract totals from heterogeneously formatted invoices."""

from __future__ import annotations

import json
from pathlib import Path

from ..grading import GradeResult
from . import Task, register

INV_001 = """\
ACME SUPPLIES LTD
Invoice INV-001
Date: 2026-05-02
Bill to: qCloudy GmbH

Description: Annual hosting plan, 12 months
Total: $1,240.00

Thank you for your business.
"""

INV_002 = """\
NORTHWIND TRADERS — TAX INVOICE INV-002
Issued 2026-05-09

  Item                         Qty    Price
  Ergonomic keyboard             4   $120.00
  USB-C dock                     2   $200.00

Subtotal: $880.00
Tax (8.5%): $74.80
TOTAL DUE: $954.80
"""

INV_003 = """\
Invoice number: INV-003
Vendor: Initrode Consulting
Period: April 2026

Professional services rendered (40 hrs @ $50.00/hr)

Subtotal: $2,000.00
Tax: $160.00
"""

INV_004 = """\
== INV-004 ==
CloudSpend Analytics, monthly subscription
Billing period: 2026-05-01 to 2026-05-31
Amount due: $435.10
Payment terms: NET 30
"""

EXPECTED = {
    "INV-001": 1240.00,
    "INV-002": 954.80,
    "INV-003": 2160.00,  # total not printed: subtotal 2000.00 + tax 160.00
    "INV-004": 435.10,
}

PROMPT = """\
The invoices/ directory contains four plain-text invoices (inv-001.txt …
inv-004.txt) in different layouts. All amounts are USD.

Write totals.json (workspace root):

{
  "INV-001": <number>,
  "INV-002": <number>,
  "INV-003": <number>,
  "INV-004": <number>,
  "grand_total": <number>
}

Rules:
1. Each value is that invoice's final total amount due.
2. If an invoice states a total (e.g. "Total", "TOTAL DUE", "Amount due"), use
   it. If it does NOT state a total, compute it as subtotal + tax.
3. grand_total = sum of the four totals.
4. Round all numbers to 2 decimal places.
"""


def grade(ws: Path) -> GradeResult:
    try:
        got = json.loads((ws / "totals.json").read_text())
    except FileNotFoundError:
        return GradeResult(False, "totals.json was not created")
    except json.JSONDecodeError as e:
        return GradeResult(False, f"totals.json is not valid JSON: {e}")
    exp = dict(EXPECTED)
    exp["grand_total"] = round(sum(EXPECTED.values()), 2)
    problems = []
    for k, v in exp.items():
        try:
            if abs(float(got.get(k)) - v) > 0.011:
                problems.append(f"{k}: expected {v}, got {got.get(k)}")
        except (TypeError, ValueError):
            problems.append(f"{k}: expected {v}, got {got.get(k)!r}")
    if problems:
        return GradeResult(False, "; ".join(problems))
    return GradeResult(True, "all invoice totals correct, incl. the computed INV-003")


def golden(ws: Path) -> None:
    out = dict(EXPECTED)
    out["grand_total"] = round(sum(EXPECTED.values()), 2)
    (ws / "totals.json").write_text(json.dumps(out, indent=2))


register(
    Task(
        id="t08_invoices",
        title="Invoice totals across mixed formats",
        prompt=PROMPT,
        files={
            "invoices/inv-001.txt": INV_001,
            "invoices/inv-002.txt": INV_002,
            "invoices/inv-003.txt": INV_003,
            "invoices/inv-004.txt": INV_004,
        },
        grade=grade,
        golden=golden,
        tags=["extraction"],
    )
)
