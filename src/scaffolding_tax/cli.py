"""Command-line interface."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

DEFAULT_MODEL = "claude-opus-4-8"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="scaffolding-tax",
        description="Eval-driven benchmark of agent over-engineering.",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("list-tasks", help="List the task suite.")

    p_golden = sub.add_parser(
        "golden",
        help="Run every task's reference solution through its grader (no API calls). "
        "Validates the harness itself.",
    )
    p_golden.add_argument("--tasks", help="comma-separated task ids (default: all)")

    p_run = sub.add_parser("run", help="Run the benchmark.")
    p_run.add_argument(
        "--configs",
        default="minimal,bloated,crew",
        help="comma-separated: minimal,bloated,crew (default: all three)",
    )
    p_run.add_argument("--tasks", help="comma-separated task ids (default: all)")
    p_run.add_argument("--trials", type=int, default=3)
    p_run.add_argument("--model", default=DEFAULT_MODEL)
    p_run.add_argument(
        "--thinking",
        action="store_true",
        help="enable adaptive thinking (applied to every config equally)",
    )
    p_run.add_argument(
        "--max-calls",
        type=int,
        default=80,
        help="model-call budget per task run; exceeding it fails the run (default 80)",
    )
    p_run.add_argument("--out", default="results", help="output root directory")
    p_run.add_argument("--parallel", type=int, default=1, help="concurrent runs (default 1)")
    p_run.add_argument(
        "--rpm",
        type=int,
        default=0,
        help="client-side requests-per-minute cap matched to your org tier "
        "(e.g. 4 on a 5-rpm org). 0 = no throttle. With --rpm set, judge wall-clock "
        "latency is throttle-polluted; compare cost/tokens instead.",
    )
    p_run.add_argument(
        "--budget-usd",
        type=float,
        default=0.0,
        help="stop launching new runs once cumulative spend reaches this cap. "
        "Checked before each run starts, so leave ~1 worst-case run of headroom "
        "below your actual wallet balance. 0 = no cap.",
    )

    p_rep = sub.add_parser(
        "report",
        help="Rebuild the report for a run. Pass several run dirs to merge them "
        "(valid records beat infra-errored ones; later dirs win ties) — this is "
        "how you resume an interrupted benchmark.",
    )
    p_rep.add_argument("run_dir", nargs="*", help="results/<run_id> [more...] (default: latest)")

    args = parser.parse_args(argv)

    if args.cmd == "list-tasks":
        from .tasks import all_tasks

        for t in all_tasks():
            judged = " [+LLM judge]" if t.rubric else ""
            print(f"{t.id:24s} {t.title}{judged}  ({', '.join(t.tags)})")
        return 0

    if args.cmd == "golden":
        return _golden(args.tasks.split(",") if args.tasks else None)

    if args.cmd == "report":
        from .runner import report_from_dirs

        dirs = [Path(d) for d in args.run_dir] if args.run_dir else [_latest_run(Path("results"))]
        print(report_from_dirs(dirs))
        return 0

    if args.cmd == "run":
        if not os.environ.get("ANTHROPIC_API_KEY"):
            print(
                "ANTHROPIC_API_KEY is not set. Export it first (or run the no-API "
                "`golden` command to validate the harness).",
                file=sys.stderr,
            )
            return 2
        from .runner import run_benchmark

        run_benchmark(
            configs=[c.strip() for c in args.configs.split(",") if c.strip()],
            task_ids=args.tasks.split(",") if args.tasks else None,
            trials=args.trials,
            model=args.model,
            thinking=args.thinking,
            max_calls=args.max_calls,
            out_root=Path(args.out),
            parallel=args.parallel,
            rpm=args.rpm,
            budget_usd=args.budget_usd,
        )
        return 0

    return 1


def _latest_run(root: Path) -> Path:
    runs = sorted(d for d in root.iterdir() if d.is_dir()) if root.exists() else []
    if not runs:
        raise SystemExit("no runs found under results/")
    return runs[-1]


def _golden(task_ids: list[str] | None) -> int:
    """Reference solution -> grader, for every task. Must be 100% PASS."""
    import shutil
    import tempfile

    from .tasks import get_tasks

    failures = 0
    tmp_root = Path(tempfile.mkdtemp(prefix="scaffolding-tax-golden-"))
    try:
        for task in get_tasks(task_ids):
            from .sandbox import make_workspace

            ws = make_workspace(tmp_root / task.id, task.files)
            task.golden(ws)
            result = task.grade(ws)
            status = "PASS" if result.passed else "FAIL"
            print(f"[{status}] {task.id:24s} {result.details[:120]}")
            failures += 0 if result.passed else 1

            # And the inverse check: an untouched workspace must NOT pass —
            # a grader that passes on no-op output is not measuring anything.
            ws2 = make_workspace(tmp_root / (task.id + "_noop"), task.files)
            noop = task.grade(ws2)
            if noop.passed:
                print(f"[FAIL] {task.id:24s} grader passed an untouched workspace!")
                failures += 1
    finally:
        shutil.rmtree(tmp_root, ignore_errors=True)

    if failures:
        print(f"\n{failures} grader problem(s) — fix the harness before benchmarking.")
        return 1
    print("\nAll graders validated: reference solutions pass, no-op workspaces fail.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
