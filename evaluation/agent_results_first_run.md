# Diagnosis Agent evaluation results

Run on 2026-12-13 16:03 UTC with qwen2.5:3b, step limit 8 tool calls. Labels: evaluation/agent_labels.json. Command (inside the ingest container): python -m app.agent.evaluate

| Measure | Result |
| --- | --- |
| Runs | 79 (72 on labelled patterns) |
| Completed | 64 of 79 |
| At least one citation (AC-03) | 64 of 79 (81%) |
| Expected runbook cited | 74% |
| Expected runbook cited first | 74% |
| Action type allowed by the label | 72% |
| Correct (all of the above) | 49 of 72 (68%) |
| Tool calls per run | 5.1 on average, 7 at most |
| Average time per run | 7.0 s |

## By log pattern

| Pattern | Runs | Expected | Correct |
| --- | --- | --- | --- |
| HDFS: unusual activity in 'BLOCK* NameSystem.delete: <*> is added to … | 16 | RB-03 | 10 of 16 |
| HDFS: unusual activity in '<*> Served block <*> to <*>' | 3 | RB-01 | 2 of 3 |
| SSH: unusual activity in 'error: Received disconnect from <*>: <*>: <… | 24 | RB-06 | 24 of 24 |
| SSH: unusual activity in 'fatal: Write failed: Connection reset by pe… | 3 | RB-06 | 0 of 3 |
| SSH: unusual activity in 'error: Received disconnect from <*>: <*>: U… | 2 | RB-06 | 2 of 2 |
| SSH: unusual activity in 'Disconnecting: Packet corrupt [preauth]' | 1 | RB-06 | 1 of 1 |
| SSH: unusual activity in 'Received disconnect from <*>: <*>: [preauth… | 1 | RB-06 | 0 of 1 |
| SSH: unusual activity in 'fatal: no hostkey alg [preauth]' | 3 | RB-06 | 0 of 3 |
| SSH: unusual activity in 'Did not receive identification string from … | 1 | RB-06 | 1 of 1 |
| SSH: unusual activity in 'Received disconnect from <*>: <*>:' | 1 | none | – |
| SSH: unusual activity in 'Address <*> maps to <*> but this does not m… | 2 | RB-06 | 0 of 2 |
| SSH: unusual activity in 'Received disconnect from <*>: <*>: <*> <*> … | 2 | RB-06 | 2 of 2 |
| SSH: unusual activity in 'error: Received disconnect from <*>: <*>: c… | 4 | RB-06 | 4 of 4 |
| SSH: unusual activity in 'Bad protocol version identification <*> fro… | 2 | RB-06 | 1 of 2 |
| SSH: unusual activity in 'Failed password for invalid user from <*> p… | 3 | RB-05 | 0 of 3 |
| SSH: unusual activity in 'Corrupted MAC on input. [preauth]' | 1 | RB-06 | 1 of 1 |
| SSH: unusual activity in 'Received disconnect from <*>: <*>: <*> <*> … | 4 | none | – |
| SSH: unusual activity in 'Received disconnect from <*>: <*>: disconne… | 3 | RB-06 | 0 of 3 |
| SSH: unusual activity in 'Server listening on <*> port <*>' | 1 | none | – |
| SSH: unusual activity in 'Received disconnect from <*>: <*>: Normal S… | 1 | RB-06 | 1 of 1 |
| SSH: unusual activity in 'syslogin_perform_logout: logout() returned … | 1 | none | – |

## Every run

| Incident | Status | Runbooks cited | Action type | Runbook | First | Action | Steps | Seconds | Why wrong |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | completed | RB-03, RB-02 | restart_service | yes | yes | NO | 5 | 16.6 | action type restart_service, expected rollback or other |
| 2 | completed | RB-03 | rollback | yes | yes | yes | 5 | 8.5 | – |
| 3 | completed | RB-01, RB-04 | restart_service | yes | yes | yes | 5 | 7.8 | – |
| 4 | completed | RB-01, RB-04 | restart_service | yes | yes | yes | 5 | 6.5 | – |
| 5 | error | – | – | NO | NO | NO | 0 | 0.0 | run error: Cannot reach Ollama at http://ollama:11434: timed out |
| 6 | completed | RB-03 | rollback | yes | yes | yes | 5 | 12.6 | – |
| 7 | error | – | – | NO | NO | NO | 0 | 0.0 | run error: Cannot reach Ollama at http://ollama:11434: timed out |
| 8 | completed | RB-03, RB-02 | rollback | yes | yes | yes | 5 | 7.4 | – |
| 9 | completed | RB-03 | rollback | yes | yes | yes | 5 | 5.9 | – |
| 10 | error | – | – | NO | NO | NO | 0 | 0.0 | run error: Cannot reach Ollama at http://ollama:11434: timed out |
| 11 | error | – | – | NO | NO | NO | 0 | 0.0 | run error: Cannot reach Ollama at http://ollama:11434: timed out |
| 12 | completed | RB-03, RB-02 | rollback | yes | yes | yes | 5 | 10.6 | – |
| 13 | completed | RB-03, RB-02 | rollback | yes | yes | yes | 5 | 14.9 | – |
| 14 | completed | RB-03 | rollback | yes | yes | yes | 5 | 8.7 | – |
| 15 | error | – | – | NO | NO | NO | 0 | 0.0 | run error: Cannot reach Ollama at http://ollama:11434: timed out |
| 16 | completed | RB-03 | restart_service | yes | yes | NO | 5 | 7.8 | action type restart_service, expected rollback or other |
| 17 | completed | RB-03 | rollback | yes | yes | yes | 5 | 6.7 | – |
| 18 | completed | RB-03 | rollback | yes | yes | yes | 5 | 5.8 | – |
| 19 | completed | RB-03 | rollback | yes | yes | yes | 5 | 6.9 | – |
| 20 | completed | RB-06, RB-05 | other | yes | yes | yes | 5 | 7.1 | – |
| 21 | completed | RB-05 | restart_service | NO | NO | NO | 5 | 6.1 | cited RB-05 instead of RB-06 |
| 22 | completed | RB-06, RB-05 | other | yes | yes | yes | 5 | 7.2 | – |
| 23 | completed | RB-06 | other | yes | yes | yes | 5 | 6.3 | – |
| 24 | failed | – | – | NO | NO | NO | 5 | 4.9 | run failed |
| 25 | completed | RB-06, RB-05 | other | yes | yes | yes | 5 | 6.3 | – |
| 26 | failed | – | – | NO | NO | NO | 5 | 5.0 | run failed |
| 27 | completed | RB-06, RB-05 | other | yes | yes | yes | 5 | 6.2 | – |
| 28 | completed | RB-06, RB-05 | other | yes | yes | yes | 5 | 6.6 | – |
| 29 | completed | RB-06, RB-05 | other | yes | yes | yes | 5 | 7.9 | – |
| 30 | completed | RB-06 | other | yes | yes | yes | 5 | 4.5 | – |
| 31 | failed | – | – | NO | NO | NO | 6 | 5.0 | run failed |
| 32 | completed | RB-06, RB-05 | other | yes | yes | yes | 5 | 5.7 | – |
| 33 | completed | RB-06 | other | – | – | – | 5 | 6.4 | no runbook covers this pattern |
| 34 | failed | – | – | NO | NO | NO | 5 | 5.0 | run failed |
| 35 | completed | RB-06, RB-05 | other | yes | yes | yes | 5 | 9.1 | – |
| 36 | completed | RB-06, RB-05 | other | yes | yes | yes | 5 | 7.2 | – |
| 37 | completed | RB-06, RB-05 | other | yes | yes | yes | 5 | 7.0 | – |
| 38 | completed | RB-06 | other | yes | yes | yes | 5 | 5.5 | – |
| 39 | completed | RB-06 | restart_service | yes | yes | NO | 5 | 5.8 | action type restart_service, expected other |
| 40 | completed | RB-06, RB-05 | other | yes | yes | yes | 5 | 6.8 | – |
| 41 | completed | RB-06, RB-05 | other | yes | yes | yes | 5 | 6.0 | – |
| 42 | completed | RB-06, RB-05 | other | yes | yes | yes | 5 | 6.9 | – |
| 43 | failed | – | – | NO | NO | NO | 5 | 6.3 | run failed |
| 44 | failed | – | – | NO | NO | NO | 5 | 6.4 | run failed |
| 45 | completed | RB-06 | other | yes | yes | yes | 5 | 6.2 | – |
| 46 | completed | RB-06 | other | yes | yes | yes | 5 | 7.5 | – |
| 47 | completed | RB-06 | other | – | – | – | 5 | 6.5 | no runbook covers this pattern |
| 48 | failed | – | – | NO | NO | NO | 5 | 6.1 | run failed |
| 49 | completed | RB-06, RB-05 | other | yes | yes | yes | 5 | 7.3 | – |
| 50 | completed | RB-06, RB-05 | other | yes | yes | yes | 5 | 5.4 | – |
| 51 | completed | RB-06, RB-05 | other | yes | yes | yes | 6 | 6.1 | – |
| 52 | failed | – | – | NO | NO | NO | 5 | 5.1 | run failed |
| 53 | completed | RB-06, RB-05 | other | yes | yes | yes | 5 | 6.8 | – |
| 54 | completed | RB-06, RB-05 | restart_service | yes | yes | NO | 5 | 7.6 | action type restart_service, expected other |
| 55 | completed | RB-05 | other | NO | NO | yes | 5 | 4.7 | cited RB-05 instead of RB-06 |
| 56 | completed | RB-06, RB-05 | other | yes | yes | yes | 5 | 6.8 | – |
| 57 | failed | – | – | NO | NO | NO | 5 | 5.1 | run failed |
| 58 | failed | – | – | NO | NO | NO | 5 | 5.1 | run failed |
| 59 | completed | RB-06 | other | – | – | – | 5 | 5.5 | no runbook covers this pattern |
| 60 | completed | RB-05 | other | NO | NO | yes | 5 | 8.1 | cited RB-05 instead of RB-06 |
| 61 | completed | RB-05 | other | NO | NO | yes | 5 | 6.9 | cited RB-05 instead of RB-06 |
| 62 | completed | RB-06 | other | yes | yes | yes | 5 | 6.1 | – |
| 63 | completed | RB-06, RB-05 | other | yes | yes | yes | 6 | 5.6 | – |
| 64 | completed | RB-06 | other | yes | yes | yes | 5 | 7.5 | – |
| 65 | completed | RB-06, RB-05 | other | yes | yes | yes | 5 | 6.5 | – |
| 66 | completed | RB-06, RB-05 | other | yes | yes | yes | 5 | 6.2 | – |
| 67 | completed | RB-06 | other | – | – | – | 5 | 5.9 | no runbook covers this pattern |
| 68 | completed | RB-06, RB-05 | other | yes | yes | yes | 5 | 5.3 | – |
| 69 | completed | RB-06, RB-05 | other | yes | yes | yes | 5 | 6.1 | – |
| 70 | completed | RB-06 | other | – | – | – | 5 | 5.0 | no runbook covers this pattern |
| 71 | completed | RB-06, RB-05 | other | yes | yes | yes | 5 | 6.2 | – |
| 72 | completed | RB-06 | restart_service | – | – | – | 7 | 7.6 | no runbook covers this pattern |
| 73 | completed | RB-06, RB-05 | other | yes | yes | yes | 5 | 5.9 | – |
| 74 | completed | RB-06 | other | yes | yes | yes | 5 | 7.0 | – |
| 75 | completed | RB-06 | other | yes | yes | yes | 6 | 5.8 | – |
| 76 | completed | RB-06 | other | yes | yes | yes | 5 | 4.9 | – |
| 77 | completed | RB-06, RB-05 | other | yes | yes | yes | 5 | 7.6 | – |
| 78 | completed | RB-05 | other | – | – | – | 5 | 5.7 | no runbook covers this pattern |
| 79 | completed | RB-06, RB-05 | other | yes | yes | yes | 5 | 7.5 | – |
