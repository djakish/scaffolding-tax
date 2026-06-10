# The Scaffolding Tax — results

model `claude-opus-4-8` · thinking=off · 10 tasks x 3 trials · client-side throttle 4 rpm

| config | pass rate (valid runs) | excluded (infra) | cost / run | **cost / successful outcome** | latency / run | model calls | total in-tokens | out-tokens | cache hit |
|---|---|---|---|---|---|---|---|---|---|
| bloated | 30/30 (100%) | 0 | $0.0944 | **$0.0944** | 82.1s | 5.4 | 49,986 | 2,042 | 93% |
| crew | 16/16 (100%) | 0 | $0.5395 | **$0.5395** | 315.8s | 18.6 | 80,388 | 14,622 | 70% |
| minimal | 30/30 (100%) | 0 | $0.0295 | **$0.0295** | 50.7s | 3.5 | 5,910 | 610 | 62% |

**LLM-judge quality (judged tasks only, 1-5, 3-judge median):**

- bloated: 5.00
- crew: 5.00
- minimal: 5.00

## Per-task pass rate (passed / valid runs)

| task | bloated | crew | minimal |
|---|---|---|---|
| t01_revenue | 3/3 | 3/3 | 3/3 |
| t02_log_triage | 3/3 | 3/3 | 3/3 |
| t03_config_merge | 3/3 | 3/3 | 3/3 |
| t04_dedupe_contacts | 3/3 | 1/1 | 3/3 |
| t05_fix_the_bug | 3/3 | 1/1 | 3/3 |
| t06_inventory | 3/3 | 1/1 | 3/3 |
| t07_endpoints | 3/3 | 1/1 | 3/3 |
| t08_invoices | 3/3 | 1/1 | 3/3 |
| t09_validation | 3/3 | 1/1 | 3/3 |
| t10_incident | 3/3 | 1/1 | 3/3 |
