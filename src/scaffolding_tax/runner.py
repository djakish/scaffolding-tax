"""Benchmark runner and report generation."""

from __future__ import annotations

import datetime as _dt
import json
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from .grading import GradeResult, judge_artifact
from .metrics import BudgetExceeded, RunMetrics
from .sandbox import make_workspace
from .tasks import Task, get_tasks
from .transcript import Transcript


@dataclass
class RunSpec:
    config: str
    task: Task
    trial: int


def _run_one(
    spec: RunSpec, *, model: str, thinking: bool, max_calls: int, run_dir: Path, limiter=None
) -> dict:
    slug = f"{spec.config}/{spec.task.id}/trial{spec.trial}"
    ws = make_workspace(run_dir / "sandboxes" / slug, spec.task.files)
    metrics = RunMetrics(model=model, max_calls=max_calls)
    transcript = Transcript()
    error: str | None = None
    error_kind: str | None = None  # "budget" counts against the config; "api"/"crash" excluded from pass rates
    t0 = time.perf_counter()

    if spec.config == "golden":
        spec.task.golden(ws)
    else:
        from .agents import get_runner
        from .agents.base import AgentRuntime

        rt = AgentRuntime(
            model=model, metrics=metrics, transcript=transcript, thinking=thinking, limiter=limiter
        )
        try:
            get_runner(spec.config)(rt, ws, spec.task.prompt, spec.task.max_turns)
        except BudgetExceeded as e:
            error, error_kind = str(e), "budget"
        except Exception as e:
            error = f"{type(e).__name__}: {e}"
            error_kind = "api" if type(e).__module__.startswith("anthropic") else "crash"
            transcript.log_note("CRASH:\n" + traceback.format_exc())

    wall_s = time.perf_counter() - t0

    try:
        grade: GradeResult = spec.task.grade(ws)
    except Exception as e:
        grade = GradeResult(False, f"grader crashed: {type(e).__name__}: {e}")

    if (
        spec.task.rubric
        and spec.config != "golden"
        and grade.passed
        and (ws / (spec.task.judge_artifact or "")).exists()
    ):
        try:
            score, notes = judge_artifact(
                model=model,
                rubric=spec.task.rubric,
                artifact=(ws / spec.task.judge_artifact).read_text(encoding="utf-8")[:12_000],
                context=spec.task.judge_context or "",
                metrics=metrics,
                limiter=limiter,
            )
            grade.judge_score, grade.judge_notes = score, notes
            for n in notes:
                transcript.log_note(n)
        except Exception as e:
            transcript.log_note(f"judge failed: {type(e).__name__}: {e}")

    transcript.save(run_dir / "transcripts" / f"{slug.replace('/', '__')}.jsonl")

    record = {
        "ts": _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds"),
        "config": spec.config,
        "task": spec.task.id,
        "trial": spec.trial,
        "model": model,
        "thinking": thinking,
        "passed": grade.passed and error is None,
        "grade_details": grade.details,
        "judge_score": grade.judge_score,
        "error": error,
        "error_kind": error_kind,
        "wall_seconds": round(wall_s, 2),
        **metrics.as_dict(),
    }
    status = "PASS" if record["passed"] else "FAIL"
    extra = f" — {error}" if error else ""
    print(
        f"  [{status}] {spec.config:8s} {spec.task.id:22s} trial {spec.trial}  "
        f"${record['cost_usd']:.4f}  {record['wall_seconds']:.0f}s  "
        f"{record['calls']} calls{extra}",
        flush=True,
    )
    return record


class BudgetTracker:
    """Stops launching new runs once cumulative spend reaches the cap.

    The check happens before a run starts, so the cap needs headroom for one
    in-flight run (budget the cap ~$1 under your actual wallet)."""

    def __init__(self, limit_usd: float) -> None:
        import threading

        self.limit = limit_usd
        self.spent = 0.0
        self._lock = threading.Lock()

    def add(self, usd: float) -> None:
        with self._lock:
            self.spent += usd

    def exhausted(self) -> bool:
        with self._lock:
            return bool(self.limit) and self.spent >= self.limit


def run_benchmark(
    *,
    configs: list[str],
    task_ids: list[str] | None,
    trials: int,
    model: str,
    thinking: bool,
    max_calls: int,
    out_root: Path,
    parallel: int,
    rpm: int = 0,
    budget_usd: float = 0.0,
) -> Path:
    tasks = get_tasks(task_ids)
    run_id = _dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    run_dir = out_root / run_id
    run_dir.mkdir(parents=True, exist_ok=True)

    limiter = None
    if rpm:
        from .throttle import RateLimiter

        limiter = RateLimiter(rpm)

    specs = [
        RunSpec(config=c, task=t, trial=n)
        for c in configs
        for t in tasks
        for n in range(1, trials + 1)
    ]
    meta = {
        "run_id": run_id,
        "model": model,
        "thinking": thinking,
        "configs": configs,
        "tasks": [t.id for t in tasks],
        "trials": trials,
        "max_calls": max_calls,
        "rpm": rpm,
        "budget_usd": budget_usd,
    }
    (run_dir / "meta.json").write_text(json.dumps(meta, indent=2))
    print(
        f"run {run_id}: {len(specs)} runs ({len(configs)} configs x {len(tasks)} tasks x "
        f"{trials} trials), model={model}, rpm={'unlimited' if not rpm else rpm}"
        + (f", budget=${budget_usd:.2f}" if budget_usd else "")
    )

    budget = BudgetTracker(budget_usd)

    def guarded_run(spec: RunSpec) -> dict | None:
        if budget.exhausted():
            print(f"  [SKIP] {spec.config:8s} {spec.task.id:22s} trial {spec.trial}  — budget cap reached")
            return None
        rec = _run_one(
            spec, model=model, thinking=thinking, max_calls=max_calls,
            run_dir=run_dir, limiter=limiter,
        )
        budget.add(rec["cost_usd"] + rec["judge_cost_usd"])
        return rec

    results_path = run_dir / "results.jsonl"
    records: list[dict] = []
    skipped = 0
    if parallel <= 1:
        for spec in specs:
            rec = guarded_run(spec)
            if rec is None:
                skipped += 1
                continue
            records.append(rec)
            _append(results_path, rec)
    else:
        with ThreadPoolExecutor(max_workers=parallel) as pool:
            futures = [pool.submit(guarded_run, spec) for spec in specs]
            for f in futures:
                rec = f.result()
                if rec is None:
                    skipped += 1
                    continue
                records.append(rec)
                _append(results_path, rec)

    if budget_usd:
        print(f"\nspend: ${budget.spent:.2f} of ${budget_usd:.2f} cap"
              + (f" — {skipped} run(s) skipped after cap" if skipped else ""))

    report = build_report(records, meta)
    (run_dir / "report.md").write_text(report)
    print("\n" + report)
    print(f"results: {results_path}\nreport:  {run_dir / 'report.md'}")
    return run_dir


def _append(path: Path, record: dict) -> None:
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


# ---------------------------------------------------------------------------
# Reporting
# ---------------------------------------------------------------------------


def _mean(xs: list[float]) -> float:
    return sum(xs) / len(xs) if xs else 0.0


def _is_infra(r: dict) -> bool:
    """API/crash failures say nothing about the architecture — excluded from
    pass rates (but reported). Budget exhaustion is a real result and counts."""
    if r.get("error_kind") in ("api", "crash"):
        return True
    if r.get("error_kind") is None and r.get("error"):
        # records written before error_kind existed: classify by message
        return any(
            s in r["error"]
            for s in (
                "RateLimitError",
                "OverloadedError",
                "InternalServerError",
                "APIConnectionError",
                "credit balance",
            )
        )
    return False


def build_report(records: list[dict], meta: dict | None = None) -> str:
    configs = sorted({r["config"] for r in records})
    lines: list[str] = ["# The Scaffolding Tax — results\n"]
    if meta:
        rpm = meta.get("rpm")
        lines.append(
            f"model `{meta['model']}` · thinking={'on' if meta.get('thinking') else 'off'} · "
            f"{len(meta['tasks'])} tasks x {meta['trials']} trials"
            + (f" · client-side throttle {rpm} rpm" if rpm else "")
            + "\n"
        )

    infra_total = sum(1 for r in records if _is_infra(r))
    if infra_total:
        lines.append(
            f"> ⚠️ {infra_total} run(s) hit API-infrastructure errors (rate limits, "
            f"credit exhaustion, crashes) and are EXCLUDED from pass rates below. "
            f"They appear in the failure list. If this number is large, the run is "
            f"not trustworthy — rerun with `--rpm` matched to your org tier.\n"
        )

    lines.append(
        "| config | pass rate (valid runs) | excluded (infra) | cost / run | "
        "**cost / successful outcome** | latency / run | model calls | "
        "total in-tokens | out-tokens | cache hit |"
    )
    lines.append("|---|---|---|---|---|---|---|---|---|---|")
    for c in configs:
        rs_all = [r for r in records if r["config"] == c]
        rs = [r for r in rs_all if not _is_infra(r)]
        excluded = len(rs_all) - len(rs)
        passes = [r for r in rs if r["passed"]]
        if not rs:
            lines.append(f"| {c} | 0/0 | {excluded} | – | – | – | – | – | – | – |")
            continue
        total_cost = sum(r["cost_usd"] for r in rs)
        cpso_s = f"**${total_cost / len(passes):.4f}**" if passes else "**∞ (0 passes)**"
        lines.append(
            f"| {c} | {len(passes)}/{len(rs)} ({100 * len(passes) / len(rs):.0f}%) "
            f"| {excluded} "
            f"| ${_mean([r['cost_usd'] for r in rs]):.4f} "
            f"| {cpso_s} "
            f"| {_mean([r['wall_seconds'] for r in rs]):.1f}s "
            f"| {_mean([r['calls'] for r in rs]):.1f} "
            f"| {_mean([r['total_input_tokens'] for r in rs]):,.0f} "
            f"| {_mean([r['output_tokens'] for r in rs]):,.0f} "
            f"| {100 * _mean([r['cache_hit_rate'] for r in rs]):.0f}% |"
        )

    judged = [r for r in records if r.get("judge_score") is not None]
    if judged:
        lines.append("\n**LLM-judge quality (judged tasks only, 1-5, 3-judge median):**\n")
        for c in configs:
            js = [r["judge_score"] for r in judged if r["config"] == c]
            if js:
                lines.append(f"- {c}: {_mean(js):.2f}")

    lines.append("\n## Per-task pass rate (passed / valid runs)\n")
    task_ids = sorted({r["task"] for r in records})
    lines.append("| task | " + " | ".join(configs) + " |")
    lines.append("|---|" + "---|" * len(configs))
    for t in task_ids:
        row = [t]
        for c in configs:
            rs = [r for r in records if r["task"] == t and r["config"] == c and not _is_infra(r)]
            row.append(f"{sum(r['passed'] for r in rs)}/{len(rs)}")
        lines.append("| " + " | ".join(row) + " |")

    failures = [r for r in records if not r["passed"] and not _is_infra(r)]
    if failures:
        lines.append("\n## Failures (read the transcripts)\n")
        for r in failures:
            reason = r["error"] or r["grade_details"]
            lines.append(f"- `{r['config']}/{r['task']}/trial{r['trial']}`: {reason[:300]}")

    infra = [r for r in records if _is_infra(r)]
    if infra:
        lines.append("\n## Excluded: infrastructure errors\n")
        for r in infra:
            first_line = (r["error"] or "").splitlines()[0]
            lines.append(
                f"- `{r['config']}/{r['task']}/trial{r['trial']}` [{r.get('error_kind')}]: {first_line[:160]}"
            )

    return "\n".join(lines) + "\n"


def report_from_dir(run_dir: Path) -> str:
    results = run_dir / "results.jsonl"
    if not results.exists():
        raise FileNotFoundError(f"no results.jsonl in {run_dir}")
    records = [json.loads(line) for line in results.read_text().splitlines() if line.strip()]
    meta_path = run_dir / "meta.json"
    meta = json.loads(meta_path.read_text()) if meta_path.exists() else None
    report = build_report(records, meta)
    (run_dir / "report.md").write_text(report)
    return report


def report_from_dirs(run_dirs: list[Path]) -> str:
    """Merge several (possibly partial) runs into one report.

    Per (config, task, trial): a valid record always beats an infra-errored
    one; among records of the same kind, the later directory wins. This makes
    resuming an interrupted benchmark a matter of rerunning only the missing
    config/task slices and merging.
    """
    if len(run_dirs) == 1:
        return report_from_dir(run_dirs[0])

    by_key: dict[tuple, dict] = {}
    metas: list[dict] = []
    for d in run_dirs:
        results = d / "results.jsonl"
        if not results.exists():
            raise FileNotFoundError(f"no results.jsonl in {d}")
        meta_path = d / "meta.json"
        if meta_path.exists():
            metas.append(json.loads(meta_path.read_text()))
        for line in results.read_text().splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            key = (r["config"], r["task"], r["trial"])
            prev = by_key.get(key)
            if prev is not None and not _is_infra(prev) and _is_infra(r):
                continue  # never replace a valid record with an infra error
            by_key[key] = r

    records = list(by_key.values())
    meta = None
    if metas:
        meta = {
            "model": metas[-1]["model"],
            "thinking": metas[-1].get("thinking", False),
            "tasks": sorted({t for m in metas for t in m["tasks"]}),
            "trials": max(m["trials"] for m in metas),
            "rpm": metas[-1].get("rpm"),
        }
    report = build_report(records, meta)
    report = (
        f"> merged from {len(run_dirs)} runs: "
        + ", ".join(d.name for d in run_dirs)
        + "\n\n"
        + report
    )
    out = run_dirs[-1] / "report-merged.md"
    out.write_text(report)
    return report
