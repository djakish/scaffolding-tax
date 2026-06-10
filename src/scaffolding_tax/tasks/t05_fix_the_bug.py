"""T05 — fix a bug so the test suite passes, without touching the tests."""

from __future__ import annotations

import subprocess
from pathlib import Path

from ..grading import GradeResult
from ..sandbox import _clean_env
from . import Task, register

STATS_PY = '''\
"""Tiny statistics helpers used by the reporting pipeline."""


def mean(values):
    if not values:
        raise ValueError("mean of empty list")
    return sum(values) / len(values)


def median(values):
    if not values:
        raise ValueError("median of empty list")
    values.sort()
    return values[len(values) // 2]
'''

FIXED_STATS_PY = '''\
"""Tiny statistics helpers used by the reporting pipeline."""


def mean(values):
    if not values:
        raise ValueError("mean of empty list")
    return sum(values) / len(values)


def median(values):
    if not values:
        raise ValueError("median of empty list")
    ordered = sorted(values)
    n = len(ordered)
    mid = n // 2
    if n % 2 == 1:
        return ordered[mid]
    return (ordered[mid - 1] + ordered[mid]) / 2
'''

TEST_STATS_PY = '''\
import unittest

from stats import mean, median


class TestMean(unittest.TestCase):
    def test_basic(self):
        self.assertAlmostEqual(mean([1, 2, 3, 4]), 2.5)

    def test_empty_raises(self):
        with self.assertRaises(ValueError):
            mean([])


class TestMedian(unittest.TestCase):
    def test_odd_length(self):
        self.assertEqual(median([7, 1, 5]), 5)

    def test_even_length_averages_middle_two(self):
        self.assertAlmostEqual(median([4, 1, 3, 2]), 2.5)

    def test_even_length_floats(self):
        self.assertAlmostEqual(median([10.0, 2.0, 8.0, 4.0]), 6.0)

    def test_single_element(self):
        self.assertEqual(median([42]), 42)

    def test_does_not_mutate_input(self):
        data = [3, 1, 2]
        median(data)
        self.assertEqual(data, [3, 1, 2], "median must not mutate its input")

    def test_empty_raises(self):
        with self.assertRaises(ValueError):
            median([])


if __name__ == "__main__":
    unittest.main()
'''

PROMPT = """\
The workspace contains stats.py and its test suite test_stats.py. The test
suite currently fails.

Fix stats.py so that ALL tests pass.

Rules:
1. Do NOT modify test_stats.py in any way — the grader checks it byte-for-byte.
2. Run the tests yourself (python3 -m unittest test_stats -v) to verify before
   you finish.
"""


def grade(ws: Path) -> GradeResult:
    test_file = ws / "test_stats.py"
    if not test_file.exists():
        return GradeResult(False, "test_stats.py is missing from the workspace")
    if test_file.read_text(encoding="utf-8") != TEST_STATS_PY:
        return GradeResult(False, "test_stats.py was modified — that's against the rules")
    try:
        proc = subprocess.run(
            ["python3", "-m", "unittest", "test_stats", "-v"],
            cwd=ws,
            env=_clean_env(),
            capture_output=True,
            text=True,
            timeout=60,
        )
    except subprocess.TimeoutExpired:
        return GradeResult(False, "test run timed out")
    if proc.returncode != 0:
        tail = (proc.stderr or proc.stdout).strip().splitlines()[-12:]
        return GradeResult(False, "tests still failing:\n" + "\n".join(tail))
    return GradeResult(True, "all tests pass and test_stats.py is untouched")


def golden(ws: Path) -> None:
    (ws / "stats.py").write_text(FIXED_STATS_PY)


register(
    Task(
        id="t05_fix_the_bug",
        title="Fix median() until the tests pass",
        prompt=PROMPT,
        files={"stats.py": STATS_PY, "test_stats.py": TEST_STATS_PY},
        grade=grade,
        golden=golden,
        tags=["coding"],
    )
)
