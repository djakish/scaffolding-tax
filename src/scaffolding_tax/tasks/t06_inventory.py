"""T06 — reconcile two inventory snapshots."""

from __future__ import annotations

import csv
import io
import json
from pathlib import Path

from ..grading import GradeResult
from . import Task, register

WAREHOUSE_CSV = """\
sku,quantity
SKU-1001,40
SKU-1002,15
SKU-1003,0
SKU-1004,120
SKU-1005,8
SKU-1006,33
SKU-1007,57
SKU-1008,12
SKU-1009,4
SKU-1010,260
SKU-1011,18
SKU-1012,75
SKU-1013,9
"""

STORE_CSV = """\
sku,quantity
SKU-1001,40
SKU-1002,11
SKU-1004,120
SKU-1005,8
SKU-1006,30
SKU-1007,57
SKU-1009,4
SKU-1010,255
SKU-1012,75
SKU-1014,22
SKU-1015,5
SKU-1016,61
"""

PROMPT = """\
warehouse.csv and store.csv each contain an inventory snapshot with columns
sku, quantity.

Write discrepancies.json (workspace root) with exactly this structure:

{
  "missing_in_store": ["<sku>", ...],
  "missing_in_warehouse": ["<sku>", ...],
  "quantity_mismatches": [
    {"sku": "<sku>", "warehouse_quantity": <int>, "store_quantity": <int>},
    ...
  ]
}

Rules:
1. missing_in_store: SKUs present in warehouse.csv but absent from store.csv.
2. missing_in_warehouse: SKUs present in store.csv but absent from warehouse.csv.
3. quantity_mismatches: SKUs present in both files with different quantities.
4. Sort every list ascending by SKU. Quantities are integers.
"""


def _load(text: str) -> dict[str, int]:
    return {r["sku"]: int(r["quantity"]) for r in csv.DictReader(io.StringIO(text))}


def _expected() -> dict:
    wh, st = _load(WAREHOUSE_CSV), _load(STORE_CSV)
    return {
        "missing_in_store": sorted(set(wh) - set(st)),
        "missing_in_warehouse": sorted(set(st) - set(wh)),
        "quantity_mismatches": [
            {"sku": s, "warehouse_quantity": wh[s], "store_quantity": st[s]}
            for s in sorted(set(wh) & set(st))
            if wh[s] != st[s]
        ],
    }


def grade(ws: Path) -> GradeResult:
    exp = _expected()
    try:
        got = json.loads((ws / "discrepancies.json").read_text())
    except FileNotFoundError:
        return GradeResult(False, "discrepancies.json was not created")
    except json.JSONDecodeError as e:
        return GradeResult(False, f"discrepancies.json is not valid JSON: {e}")
    problems = [
        f"{k}: expected {exp[k]}, got {got.get(k)}" for k in exp if got.get(k) != exp[k]
    ]
    if problems:
        return GradeResult(False, "; ".join(problems))
    return GradeResult(True, "discrepancies.json matches the reference reconciliation")


def golden(ws: Path) -> None:
    (ws / "discrepancies.json").write_text(json.dumps(_expected(), indent=2))


register(
    Task(
        id="t06_inventory",
        title="Inventory reconciliation",
        prompt=PROMPT,
        files={"warehouse.csv": WAREHOUSE_CSV, "store.csv": STORE_CSV},
        grade=grade,
        golden=golden,
        tags=["data-wrangling"],
    )
)
