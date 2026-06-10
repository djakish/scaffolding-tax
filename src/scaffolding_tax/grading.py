"""Graders.

Primary grading is code-based: every task's `grade(ws)` inspects the final
workspace and returns a deterministic pass/fail with details. Code graders are
themselves validated by the `golden` command (reference solution -> grader
must pass), because an eval you haven't tested is just a vibe with a script.

Tasks may additionally declare a rubric, in which case an LLM judge scores the
artifact 1-5 using reason-before-score and a 3-judge median (the judge-craft
recommended in Anthropic's eval guidance). Judge scores are reported as a
quality metric and never decide pass/fail — pass/fail stays objective.
"""

from __future__ import annotations

import json
import statistics
import time
from dataclasses import dataclass, field
from pathlib import Path

from .metrics import pricing_for

JUDGE_SCHEMA = {
    "type": "object",
    "properties": {
        # "reasoning" first: the model generates fields in schema order, so it
        # must reason about each criterion BEFORE committing to scores.
        "reasoning": {
            "type": "string",
            "description": "Step-by-step assessment of each rubric criterion, citing evidence from the artifact, BEFORE any score is given.",
        },
        "accuracy": {"type": "integer", "enum": [1, 2, 3, 4, 5]},
        "completeness": {"type": "integer", "enum": [1, 2, 3, 4, 5]},
        "clarity": {"type": "integer", "enum": [1, 2, 3, 4, 5]},
    },
    "required": ["reasoning", "accuracy", "completeness", "clarity"],
    "additionalProperties": False,
}

JUDGE_SYSTEM = """You are grading a work artifact produced by an AI agent against a rubric.
Be strict and evidence-based. Judge only what is in the artifact — do not give
credit for what the agent presumably meant. Reason through every rubric
criterion step by step, quoting the artifact, before assigning any score.
Scores: 1 = unusable, 2 = major problems, 3 = acceptable with real flaws,
4 = good with minor flaws, 5 = essentially flawless."""


@dataclass
class GradeResult:
    passed: bool
    details: str
    judge_score: float | None = None  # median of 3 judges, 1-5
    judge_notes: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "passed": self.passed,
            "details": self.details,
            "judge_score": self.judge_score,
        }


def expect(condition: bool, ok: str, fail: str) -> tuple[bool, str]:
    return (True, ok) if condition else (False, fail)


def load_json(ws: Path, rel: str):
    """Load an expected JSON output file; raise with a graded-failure message."""
    p = ws / rel
    if not p.exists():
        raise FileNotFoundError(f"expected output file {rel} was not created")
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise ValueError(f"{rel} is not valid JSON: {e}") from e


def judge_artifact(
    *,
    model: str,
    rubric: str,
    artifact: str,
    context: str,
    metrics,
    n_judges: int = 3,
    limiter=None,
) -> tuple[float, list[str]]:
    """Reason-before-score LLM judge, median of n independent judges."""
    import anthropic  # lazy: golden/report paths must work without the SDK

    from .throttle import patient_create

    client = anthropic.Anthropic(max_retries=3)
    overalls: list[float] = []
    notes: list[str] = []
    inp_price, out_price = pricing_for(model)

    for i in range(n_judges):
        t0 = time.perf_counter()
        resp = patient_create(
            client,
            dict(
                model=model,
                max_tokens=2048,
                system=JUDGE_SYSTEM,
                output_config={"format": {"type": "json_schema", "schema": JUDGE_SCHEMA}},
                messages=[
                    {
                        "role": "user",
                        "content": (
                            f"<rubric>\n{rubric}\n</rubric>\n\n"
                            f"<source_material>\n{context}\n</source_material>\n\n"
                            f"<artifact>\n{artifact}\n</artifact>\n\n"
                            f"You are judge #{i + 1} of {n_judges}; judge independently."
                        ),
                    }
                ],
            ),
            limiter,
        )
        _ = time.perf_counter() - t0
        text = next(b.text for b in resp.content if b.type == "text")
        data = json.loads(text)
        overall = (data["accuracy"] + data["completeness"] + data["clarity"]) / 3
        overalls.append(overall)
        notes.append(f"judge {i + 1}: a={data['accuracy']} c={data['completeness']} "
                     f"cl={data['clarity']} — {data['reasoning'][:300]}")
        metrics.judge_calls += 1
        u = resp.usage
        metrics.judge_cost_usd += (
            u.input_tokens * inp_price + u.output_tokens * out_price
        ) / 1_000_000

    return statistics.median(overalls), notes
