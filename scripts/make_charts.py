#!/usr/bin/env python3
"""Render the two blog charts from a run's results.jsonl.

Usage: python scripts/make_charts.py results/<run_id>
Requires matplotlib (pip install -e ".[charts]").
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib.pyplot as plt

COLORS = {"minimal": "#2a9d8f", "bloated": "#e9c46a", "crew": "#e76f51"}


def main() -> int:
    run_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else _latest()
    records = [
        json.loads(line)
        for line in (run_dir / "results.jsonl").read_text().splitlines()
        if line.strip()
    ]
    configs = [c for c in ("minimal", "bloated", "crew") if any(r["config"] == c for r in records)]

    def agg(c: str):
        rs = [r for r in records if r["config"] == c]
        passes = [r for r in rs if r["passed"]]
        total_cost = sum(r["cost_usd"] for r in rs)
        return {
            "pass_rate": 100 * len(passes) / len(rs),
            "cpso": total_cost / len(passes) if passes else None,
            "cost": sum(r["cost_usd"] for r in rs) / len(rs),
            "latency": sum(r["wall_seconds"] for r in rs) / len(rs),
        }

    stats = {c: agg(c) for c in configs}

    fig, axes = plt.subplots(1, 3, figsize=(13, 4.2))
    fig.suptitle("The Scaffolding Tax — same model, same tasks, three architectures", fontsize=13)

    panels = [
        ("Pass rate (%)", [stats[c]["pass_rate"] for c in configs], "%.0f%%"),
        ("Mean cost per run ($)", [stats[c]["cost"] for c in configs], "$%.3f"),
        ("Mean latency per run (s)", [stats[c]["latency"] for c in configs], "%.0fs"),
    ]
    for ax, (title, vals, fmt) in zip(axes, panels):
        bars = ax.bar(configs, vals, color=[COLORS[c] for c in configs])
        ax.set_title(title)
        ax.bar_label(bars, fmt=fmt, padding=2)
        ax.spines[["top", "right"]].set_visible(False)

    out1 = run_dir / "chart_overview.png"
    fig.tight_layout()
    fig.savefig(out1, dpi=160)

    fig2, ax = plt.subplots(figsize=(6.5, 4.2))
    cpso_vals = [stats[c]["cpso"] for c in configs]
    labels = [c for c in configs]
    bars = ax.bar(
        labels,
        [v if v is not None else 0 for v in cpso_vals],
        color=[COLORS[c] for c in configs],
    )
    ax.bar_label(
        bars,
        labels=[f"${v:.3f}" if v is not None else "∞" for v in cpso_vals],
        padding=2,
    )
    ax.set_title("Cost per successful outcome ($) — the metric that matters")
    ax.spines[["top", "right"]].set_visible(False)
    out2 = run_dir / "chart_cpso.png"
    fig2.tight_layout()
    fig2.savefig(out2, dpi=160)

    print(f"wrote {out1}\nwrote {out2}")
    return 0


def _latest() -> Path:
    runs = sorted(p for p in Path("results").iterdir() if p.is_dir())
    if not runs:
        raise SystemExit("no runs under results/")
    return runs[-1]


if __name__ == "__main__":
    raise SystemExit(main())
