# The Scaffolding Tax

**An eval-driven benchmark of agent over-engineering.** Same model, same
tasks, same tool capability — three architectures:

| config | architecture | system prompt | tools |
|---|---|---|---|
| `minimal` | one loop — what [Anthropic's agent guidance](https://www.anthropic.com/engineering/building-effective-agents) actually recommends | 8 lines | 3 primitives: `bash`, `read_file`, `write_file` |
| `bloated` | identical loop & tools | **367 lines** of "prompt-engineered" persona, protocols, checklists, exhortations | same 3 primitives |
| `crew` | "expert agents": a Project Manager that can only delegate + 4 persona specialists (Planner / Analyst / Engineer / Reviewer), each in a fresh context | 5 role prompts (~500 lines total) | 15 purpose-built tools spread across specialists |

Each configuration runs the same 10 code-graded ops tasks (data wrangling,
log triage, config merging, bug fixing, extraction, validation, an incident
postmortem). The harness records, per run:

- **pass rate** — deterministic code graders, no vibes
- **tokens** — input/output, plus prompt-cache reads & writes
- **cost** — from current API pricing, cache-aware
- **latency** — wall clock
- and the headline: **cost per successful outcome** — because a cheap run
  that fails isn't cheap, and per-token pricing isn't the metric that matters.

## The hypothesis (falsifiable, and the numbers win)

Popular agent frameworks and 100k-star prompt repos push two ideas: that long
"engineered" prompts add capability, and that splitting work across role-play
"expert agents" improves quality. Anthropic's own guidance says the opposite:
start with a single agent loop, give capability through tools not prose, and
add complexity only when measurements demand it.

**H1:** `bloated` matches `minimal` on pass rate at best, while paying more
tokens/cost/latency. Instructions don't add capability — tools do.

**H2:** `crew` pays a large multiple in cost and latency, and *loses* accuracy
through context fragmentation (the manager-to-specialist telephone game),
despite having strictly more purpose-built tooling.

If the data comes out the other way, that gets published too. The entire
point of this repo is that architecture opinions should be settled by
transcripts and numbers, not by GitHub stars.

## Quickstart

```bash
git clone <this repo> && cd scaffolding-tax
uv sync                                  # or: pip install -e .

# 1. Validate the harness itself — zero API calls.
#    Every grader must pass its reference solution and fail a no-op.
uv run scaffolding-tax golden

# 2. Smoke test the live path (1 task, 1 config, 1 trial)
export ANTHROPIC_API_KEY=sk-ant-...
uv run scaffolding-tax run --configs minimal --tasks t07_endpoints --trials 1

# 3. The full benchmark (3 configs x 10 tasks x 3 trials = 90 runs)
uv run scaffolding-tax run --trials 3

# 4. Re-render the report / charts for a finished run
uv run scaffolding-tax report
uv run python scripts/make_charts.py results/<run_id>   # needs: pip install -e ".[charts]"
```

Useful flags on `run`:

- `--model` — default `claude-opus-4-8`. Architecture differences, not model
  choice, are the experiment; whatever you pick applies to all configs.
- `--thinking` — enable adaptive thinking (applied to every config equally).
- `--trials N`, `--tasks t01_revenue,t05_fix_the_bug`, `--configs minimal,crew`
- `--parallel N` — concurrent runs (per-run latency is still measured
  individually).
- `--rpm N` — **client-side requests-per-minute throttle. Set this to just
  under your org's rate limit** (check
  [console.anthropic.com/settings/limits](https://console.anthropic.com/settings/limits);
  low-tier orgs get 5 rpm → use `--rpm 4 --parallel 1`). Without it, parallel
  runs against a small org limit turn the benchmark into a 429 generator and
  the results measure your billing tier, not the architectures. A patient
  retry (honoring `retry-after`) additionally absorbs stray 429s, e.g. from
  output-token-per-minute limits. Note: with `--rpm` set, wall-clock latency
  is throttle-polluted — compare cost/tokens/calls instead.
- `--max-calls` — model-call budget per run (default 80); a run that exceeds
  it is recorded as a failure with reason `budget_exceeded`. Runaway loops are
  a result, not an accident.

Runs that die on API-infrastructure errors anyway (rate limits, credit
exhaustion) are recorded with `error_kind: "api"` and **excluded from pass
rates** — a 429 says nothing about the architecture. The report lists them
separately and warns when their count makes the run untrustworthy. Budget
exhaustion (`error_kind: "budget"`) does count as failure: runaway loops are
a property of the architecture.

### What a full run costs

Rough expectation at default settings (Opus 4.8, 90 runs): on the order of
**$15–40**, dominated by the `crew` configuration — which is, of course, the
point. For a cheaper pass, `--model claude-sonnet-4-6` (~3x cheaper) or
`--model claude-haiku-4-5` (~10x cheaper, also interesting: weaker models
should suffer *more* under scaffolding overhead). Every run writes
`results/<run_id>/results.jsonl` incrementally, so you can stop early and
still report.

## Methodology & fairness

A teardown is only worth publishing if the strawman accusation doesn't stick:

1. **Same model, same loop code, same API settings** for every configuration
   (`agents/base.py` is shared; configs differ only in prompts, tool surface,
   topology).
2. **The crew is not handicapped.** Its Engineer has `run_python` (full
   computational power) plus file tools; its Analyst has purpose-built CSV
   aggregation that handles `$`/thousands separators; its combined capability
   is a superset of `minimal`'s. The pattern is reproduced from how
   hierarchical "expert crews" are actually built (role personas, delegation
   briefs, fresh specialist contexts), not a caricature.
3. **The bloated prompt is noise, not poison.** Nothing in its 367 lines
   contradicts a task instruction; it's assembled from real-world prompt
   anti-patterns (persona inflation, mandatory reasoning rituals, 25-point
   checklists, $200 tips). It isolates exactly one variable vs `minimal`:
   instruction mass.
4. **Task prompts are explicit** about output files, schemas, types, rounding
   and ordering. We're measuring execution, not mind-reading; no config gets
   to blame ambiguity.
5. **Graders are code, and the graders are themselves tested** (`golden`
   mode: reference solutions must pass, untouched workspaces must fail).
   The one writing-quality task additionally uses an LLM judge with
   reason-before-score and a 3-judge median — but pass/fail stays code-graded;
   the judge only produces a secondary quality score.
6. **Best-practice prompt caching for everyone**: a breakpoint on tools+system
   and an incremental breakpoint on the conversation. Cache behavior under
   each architecture (the crew resets context per delegation; the minimal
   agent accumulates one cacheable conversation) is part of the measured
   result.
7. **Full transcripts** (`results/<run_id>/transcripts/`, JSONL + rendered
   markdown) and final sandboxes are kept for every run. Read them — that's
   the ethos. Headline numbers you can't audit are marketing.

## Results

**Run 2026-06-10 · `claude-opus-4-8` · thinking off · 4 rpm client throttle.**
Crew is n=3 on tasks t01–t03 and n=1 on t04–t10 (budget cap); minimal and
bloated are n=3 everywhere. The full dataset is committed in [`data/`](data/):
`results.jsonl` (every run's metrics) and all 76 rendered run transcripts —
don't take the table's word for it.

| config | pass rate | cost/run = **cost/success** | latency/run | calls/run | in-tokens/run | out-tokens/run | cache hit |
|---|---|---|---|---|---|---|---|
| minimal | **30/30 (100%)** | **$0.030** | 51s | 3.5 | 5,910 | 610 | 62% |
| bloated | **30/30 (100%)** | **$0.094** (3.2x) | 82s (1.6x) | 5.4 | 49,986 (8.5x) | 2,042 | 93% |
| crew | **16/16 (100%)** | **$0.540** (18.3x) | 316s (6.2x) | 18.6 | 80,388 (13.6x) | 14,622 (24x) | 70% |

On the LLM-judged postmortem task, all three configurations scored an
identical **5.0/5.0** (3-judge median). Worst single run: the crew spent
**$1.05, 39 model calls, and 10.4 minutes** on the revenue-report task the
minimal agent solves for ~$0.03 in 4 calls.

### The verdict, honestly

- **H1 confirmed.** The 367-line prompt added zero accuracy (100% → 100%) and
  zero judged quality, while costing **3.2x per outcome** and 1.6x latency.
  Instructions didn't add capability; they added tokens. Note the bloated
  config's *93% cache hit rate* — prompt caching is doing heroic work and it
  still costs 3.2x.
- **H2 half-confirmed — and the half that failed is the interesting part.**
  The cost prediction held emphatically: **18.3x per successful outcome**.
  The *accuracy-loss* prediction did NOT reproduce on this task family:
  Opus 4.8 muscled through the manager→specialist telephone game and the
  crew passed everything it ran. On 2026 frontier models, the scaffolding
  tax on simple ops tasks is purely economic. (A 62%→92% accuracy gap from
  deleting scaffolding was reported on earlier-generation setups at the
  Code with Claude conference — consistent with the capability curve
  absorbing architectural sins over time.)
- **Cross-model footnote** (partial Sonnet 4.6 data, same harness: minimal
  28/28 at $0.024, bloated 6/6 at $0.064, crew 2/2 at $0.25): the minimal
  agent cost nearly the same on Opus as on Sonnet ($0.030 vs $0.024) because
  the smarter model used *fewer* calls (3.5 vs 4.4) and fewer tokens. The
  scaffolded configs got relatively *more* expensive on the better model —
  the leaner your agent, the cheaper model upgrades become.

![overview](results-charts/chart_overview.png)
![cost per successful outcome](results-charts/chart_cpso.png)

## Why these three configurations

This benchmark operationalizes guidance that's public and specific:

- **"Find the simplest solution possible, and only increase complexity when
  needed"** — the opening principle of *Building Effective Agents*. `minimal`
  is that recommendation, literally.
- **Capability comes from tools, not instructions.** Telling a model to "be
  precise" doesn't make it precise; giving it `bash` makes it able to compute.
  `bloated` tests what the instruction-mass approach actually buys.
- **Multi-agent splits hurt when the work doesn't parallelize.** Fresh
  contexts forget; orchestrators compress lossy briefs; every hop costs a
  full prompt. `crew` measures the popular "expert agents" remedy under
  controlled conditions.
- **"Cheapest per successful outcome"** — the cost metric reported here is
  cost-per-success, not cost-per-token, for the reason eval-minded teams keep
  repeating: failed runs aren't discounts, they're waste.

## Repo layout

```
src/scaffolding_tax/
  agents/
    base.py        # shared loop machinery: API wrapper, caching, tool dispatch
    prompts.py     # the 8-line prompt, the 367-line monster, the 5 crew personas
    minimal.py / bloated.py / crew.py
  tasks/           # 10 tasks: files + explicit prompt + code grader + reference solution
  grading.py       # GradeResult + reason-before-score LLM judge (3-judge median)
  metrics.py       # usage accounting, cache-aware cost model
  sandbox.py       # per-run workspace, confined tool execution
  runner.py        # benchmark loop, results.jsonl, report generation
  transcript.py    # full per-run transcripts (JSONL + markdown)
scripts/make_charts.py
```

## Caveats, honestly

- 10 tasks x 3 trials is a benchmark, not a proof. Conclusions are scoped to
  this task family (file-workspace ops/data jobs — i.e., bread-and-butter
  agent work), one model family, and these three specific architectures.
- Agents execute model-generated shell commands locally (cwd-confined, 30s
  timeouts, API key stripped from the env). The tasks are benign; run in a
  container if you'd rather not trust that.
- The judge task's quality score has all the usual LLM-judge caveats — which
  is why it never decides pass/fail.
- Latency depends on API load and caching warmth; cost and tokens are the
  stable comparison.

## License

MIT — see [LICENSE](LICENSE).
