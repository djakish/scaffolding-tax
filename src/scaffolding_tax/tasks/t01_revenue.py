"""T01 — revenue report from a messy orders CSV."""

from __future__ import annotations

import csv
import io
import json
from pathlib import Path

from ..grading import GradeResult
from . import Task, register

ORDERS_CSV = """\
order_id,customer,amount,status
1001,Acme Corp,"$1,250.00",completed
1002,Globex,$340.50,completed
1003,Initech,"$2,100.00",completed
1004,Acme Corp,$89.99,refunded
1005,Hooli,$560.00,completed
1006,Globex,"$1,200.00",completed
1003,Initech,"$2,100.00",completed
1007,Acme Corp,$430.25,completed
1008,Stark Industries,$99.00,completed
1009,Hooli,"$3,420.10",completed
1010,Globex,$75.40,refunded
1011,Initech,$310.00,completed
1012,Acme Corp,"$1,999.99",completed
1013,Wayne Enterprises,$840.00,completed
1014,Hooli,$120.50,completed
1015,Stark Industries,"$2,750.00",completed
1009,Hooli,"$3,420.10",completed
1016,Globex,$610.75,completed
1017,Initech,$95.10,refunded
1018,Wayne Enterprises,"$1,500.00",completed
1019,Acme Corp,$220.00,completed
1020,Stark Industries,$185.25,completed
"""

PROMPT = """\
The file orders.csv contains order records with columns: order_id, customer, amount, status.

Compute a revenue report and write it to report.json (in the workspace root) with exactly this structure:

{
  "top_customers": [{"customer": "<name>", "revenue": <number>}, ...],
  "total_revenue": <number>
}

Rules:
1. Some order_id values appear more than once. Deduplicate: keep only the FIRST occurrence of each order_id.
2. Exclude orders with status "refunded" entirely.
3. amount values are strings like "$1,250.00" — parse them as USD numbers.
4. revenue per customer = sum of their remaining order amounts.
5. top_customers = the 3 customers with the highest revenue, sorted by revenue descending.
6. total_revenue = sum of revenue across ALL customers (not just the top 3).
7. Round all numbers to 2 decimal places.
"""


def _expected() -> dict:
    seen: set[str] = set()
    revenue: dict[str, float] = {}
    for row in csv.DictReader(io.StringIO(ORDERS_CSV)):
        if row["order_id"] in seen:
            continue
        seen.add(row["order_id"])
        if row["status"] == "refunded":
            continue
        amount = float(row["amount"].replace("$", "").replace(",", ""))
        revenue[row["customer"]] = revenue.get(row["customer"], 0.0) + amount
    top = sorted(revenue.items(), key=lambda kv: kv[1], reverse=True)[:3]
    return {
        "top_customers": [{"customer": c, "revenue": round(r, 2)} for c, r in top],
        "total_revenue": round(sum(revenue.values()), 2),
    }


def grade(ws: Path) -> GradeResult:
    exp = _expected()
    try:
        got = json.loads((ws / "report.json").read_text())
    except FileNotFoundError:
        return GradeResult(False, "report.json was not created")
    except json.JSONDecodeError as e:
        return GradeResult(False, f"report.json is not valid JSON: {e}")

    problems: list[str] = []
    tops = got.get("top_customers")
    if not isinstance(tops, list) or len(tops) != 3:
        problems.append(f"top_customers should be a list of 3, got {tops!r}")
    else:
        for i, (e, g) in enumerate(zip(exp["top_customers"], tops)):
            if not isinstance(g, dict) or g.get("customer") != e["customer"]:
                problems.append(f"top_customers[{i}].customer: expected {e['customer']!r}, got {g!r}")
            elif abs(float(g.get("revenue", 0)) - e["revenue"]) > 0.011:
                problems.append(
                    f"top_customers[{i}].revenue: expected {e['revenue']}, got {g.get('revenue')}"
                )
    try:
        if abs(float(got.get("total_revenue", 0)) - exp["total_revenue"]) > 0.011:
            problems.append(
                f"total_revenue: expected {exp['total_revenue']}, got {got.get('total_revenue')}"
            )
    except (TypeError, ValueError):
        problems.append(f"total_revenue is not a number: {got.get('total_revenue')!r}")

    if problems:
        return GradeResult(False, "; ".join(problems))
    return GradeResult(True, "report.json matches the reference computation")


def golden(ws: Path) -> None:
    (ws / "report.json").write_text(json.dumps(_expected(), indent=2))


register(
    Task(
        id="t01_revenue",
        title="Revenue report from messy orders CSV",
        prompt=PROMPT,
        files={"orders.csv": ORDERS_CSV},
        grade=grade,
        golden=golden,
        tags=["data-wrangling"],
    )
)
