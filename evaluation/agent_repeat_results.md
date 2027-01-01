# Diagnosis Agent evaluation results

Run on 2026-12-25 14:24 UTC with qwen2.5:3b, step limit 8 tool calls. Labels: evaluation/agent_labels.json. Command (inside the ingest container): python -m app.agent.evaluate --incident 1 --repeats 10 --output agent_repeat_results.md

| Measure | Result |
| --- | --- |
| Runs | 10 (10 on labelled patterns) |
| Completed | 10 of 10 |
| At least one citation | 10 of 10 (100%) |
| At least one runbook citation (AC-03) | 10 of 10 |
| Expected runbook cited | 100% |
| Expected runbook cited first | 100% |
| Action type allowed by the label | 100% |
| Correct (all of the above) | 10 of 10 (100%) |
| Tool calls per run | 5.0 on average, 5 at most |
| Average time per run | 10.8 s |
| Same first runbook and action type in every run | yes |

## By log pattern

| Pattern | Runs | Expected | Correct |
| --- | --- | --- | --- |
| HDFS: unusual activity in 'BLOCK* NameSystem.delete: <*> is added to … | 10 | RB-03 | 10 of 10 |

## Every run

| Incident | Status | Runbooks cited | Action type | Runbook | First | Action | Steps | Seconds | Why wrong |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | completed | RB-03, RB-02 | other | yes | yes | yes | 5 | 11.9 | – |
| 1 | completed | RB-03, RB-02 | other | yes | yes | yes | 5 | 10.7 | – |
| 1 | completed | RB-03, RB-02 | other | yes | yes | yes | 5 | 10.1 | – |
| 1 | completed | RB-03, RB-02 | other | yes | yes | yes | 5 | 10.9 | – |
| 1 | completed | RB-03, RB-02 | other | yes | yes | yes | 5 | 11.1 | – |
| 1 | completed | RB-03, RB-02 | other | yes | yes | yes | 5 | 10.3 | – |
| 1 | completed | RB-03, RB-02 | other | yes | yes | yes | 5 | 10.8 | – |
| 1 | completed | RB-03, RB-02 | other | yes | yes | yes | 5 | 11.0 | – |
| 1 | completed | RB-03, RB-02 | other | yes | yes | yes | 5 | 10.4 | – |
| 1 | completed | RB-03, RB-02 | other | yes | yes | yes | 5 | 11.1 | – |
