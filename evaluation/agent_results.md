# Diagnosis Agent evaluation results

Run on 2026-12-14 17:20 UTC with qwen2.5:3b, step limit 8 tool calls. Labels: evaluation/agent_labels.json. Command (inside the ingest container): python -m app.agent.evaluate

| Measure | Result |
| --- | --- |
| Runs | 79 (72 on labelled patterns) |
| Completed | 79 of 79 |
| At least one citation | 79 of 79 (100%) |
| At least one runbook citation (AC-03) | 79 of 79 |
| Expected runbook cited | 94% |
| Expected runbook cited first | 92% |
| Action type allowed by the label | 100% |
| Correct (all of the above) | 68 of 72 (94%) |
| Tool calls per run | 5.1 on average, 7 at most |
| Average time per run | 7.0 s |

## By log pattern

| Pattern | Runs | Expected | Correct |
| --- | --- | --- | --- |
| HDFS: unusual activity in 'BLOCK* NameSystem.delete: <*> is added to … | 16 | RB-03 | 16 of 16 |
| HDFS: unusual activity in '<*> Served block <*> to <*>' | 3 | RB-01 | 3 of 3 |
| SSH: unusual activity in 'error: Received disconnect from <*>: <*>: <… | 24 | RB-06 | 24 of 24 |
| SSH: unusual activity in 'fatal: Write failed: Connection reset by pe… | 3 | RB-06 | 0 of 3 |
| SSH: unusual activity in 'error: Received disconnect from <*>: <*>: U… | 2 | RB-06 | 2 of 2 |
| SSH: unusual activity in 'Disconnecting: Packet corrupt [preauth]' | 1 | RB-06 | 1 of 1 |
| SSH: unusual activity in 'Received disconnect from <*>: <*>: [preauth… | 1 | RB-06 | 1 of 1 |
| SSH: unusual activity in 'fatal: no hostkey alg [preauth]' | 3 | RB-06 | 2 of 3 |
| SSH: unusual activity in 'Did not receive identification string from … | 1 | RB-06 | 1 of 1 |
| SSH: unusual activity in 'Received disconnect from <*>: <*>:' | 1 | none | – |
| SSH: unusual activity in 'Address <*> maps to <*> but this does not m… | 2 | RB-06 | 2 of 2 |
| SSH: unusual activity in 'Received disconnect from <*>: <*>: <*> <*> … | 2 | RB-06 | 2 of 2 |
| SSH: unusual activity in 'error: Received disconnect from <*>: <*>: c… | 4 | RB-06 | 4 of 4 |
| SSH: unusual activity in 'Bad protocol version identification <*> fro… | 2 | RB-06 | 2 of 2 |
| SSH: unusual activity in 'Failed password for invalid user from <*> p… | 3 | RB-05 | 3 of 3 |
| SSH: unusual activity in 'Corrupted MAC on input. [preauth]' | 1 | RB-06 | 1 of 1 |
| SSH: unusual activity in 'Received disconnect from <*>: <*>: <*> <*> … | 4 | none | – |
| SSH: unusual activity in 'Received disconnect from <*>: <*>: disconne… | 3 | RB-06 | 3 of 3 |
| SSH: unusual activity in 'Server listening on <*> port <*>' | 1 | none | – |
| SSH: unusual activity in 'Received disconnect from <*>: <*>: Normal S… | 1 | RB-06 | 1 of 1 |
| SSH: unusual activity in 'syslogin_perform_logout: logout() returned … | 1 | none | – |

## Every run

| Incident | Status | Runbooks cited | Action type | Runbook | First | Action | Steps | Seconds | Why wrong |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | completed | RB-03, RB-02 | other | yes | yes | yes | 5 | 7.3 | – |
| 2 | completed | RB-03 | other | yes | yes | yes | 5 | 9.1 | – |
| 3 | completed | RB-01, RB-04 | restart_service | yes | yes | yes | 5 | 4.3 | – |
| 4 | completed | RB-01, RB-04 | restart_service | yes | yes | yes | 5 | 4.5 | – |
| 5 | completed | RB-01, RB-02 | restart_service | yes | yes | yes | 5 | 12.2 | – |
| 6 | completed | RB-03 | other | yes | yes | yes | 5 | 7.6 | – |
| 7 | completed | RB-03 | other | yes | yes | yes | 5 | 5.7 | – |
| 8 | completed | RB-03, RB-02 | other | yes | yes | yes | 5 | 9.7 | – |
| 9 | completed | RB-03 | other | yes | yes | yes | 5 | 7.1 | – |
| 10 | completed | RB-03 | other | yes | yes | yes | 5 | 7.1 | – |
| 11 | completed | RB-03 | other | yes | yes | yes | 5 | 5.5 | – |
| 12 | completed | RB-03, RB-02 | other | yes | yes | yes | 5 | 5.8 | – |
| 13 | completed | RB-03 | other | yes | yes | yes | 5 | 4.5 | – |
| 14 | completed | RB-03 | other | yes | yes | yes | 5 | 6.9 | – |
| 15 | completed | RB-03 | rollback | yes | yes | yes | 5 | 8.5 | – |
| 16 | completed | RB-03, RB-02 | other | yes | yes | yes | 5 | 8.0 | – |
| 17 | completed | RB-03 | other | yes | yes | yes | 5 | 5.2 | – |
| 18 | completed | RB-03 | other | yes | yes | yes | 5 | 6.4 | – |
| 19 | completed | RB-03 | other | yes | yes | yes | 5 | 6.5 | – |
| 20 | completed | RB-06, RB-05 | other | yes | yes | yes | 5 | 7.5 | – |
| 21 | completed | RB-05 | other | NO | NO | yes | 5 | 6.3 | cited RB-05 instead of RB-06 |
| 22 | completed | RB-06 | other | yes | yes | yes | 5 | 6.2 | – |
| 23 | completed | RB-06 | other | yes | yes | yes | 5 | 5.0 | – |
| 24 | completed | RB-06 | other | yes | yes | yes | 5 | 5.4 | – |
| 25 | completed | RB-06, RB-05 | other | yes | yes | yes | 5 | 7.1 | – |
| 26 | completed | RB-05 | other | NO | NO | yes | 5 | 5.5 | cited RB-05 instead of RB-06 |
| 27 | completed | RB-06, RB-05 | other | yes | yes | yes | 5 | 7.0 | – |
| 28 | completed | RB-06, RB-05 | other | yes | yes | yes | 5 | 7.4 | – |
| 29 | completed | RB-06, RB-05 | other | yes | yes | yes | 5 | 7.5 | – |
| 30 | completed | RB-06 | other | yes | yes | yes | 5 | 4.2 | – |
| 31 | completed | RB-06, RB-05 | other | yes | yes | yes | 6 | 5.4 | – |
| 32 | completed | RB-06, RB-05 | other | yes | yes | yes | 5 | 5.1 | – |
| 33 | completed | RB-06 | other | – | – | – | 5 | 6.5 | no runbook covers this pattern |
| 34 | completed | RB-05, RB-06 | other | yes | NO | yes | 5 | 5.4 | – |
| 35 | completed | RB-06, RB-05 | other | yes | yes | yes | 5 | 9.7 | – |
| 36 | completed | RB-06, RB-05 | other | yes | yes | yes | 5 | 7.5 | – |
| 37 | completed | RB-06, RB-05 | other | yes | yes | yes | 5 | 7.8 | – |
| 38 | completed | RB-06 | other | yes | yes | yes | 5 | 7.4 | – |
| 39 | completed | RB-06 | other | yes | yes | yes | 5 | 7.6 | – |
| 40 | completed | RB-06, RB-05 | other | yes | yes | yes | 5 | 7.6 | – |
| 41 | completed | RB-06, RB-05 | other | yes | yes | yes | 5 | 8.6 | – |
| 42 | completed | RB-06, RB-05 | other | yes | yes | yes | 5 | 6.5 | – |
| 43 | completed | RB-05 | other | yes | yes | yes | 5 | 6.0 | – |
| 44 | completed | RB-05 | other | yes | yes | yes | 5 | 6.6 | – |
| 45 | completed | RB-06 | other | yes | yes | yes | 5 | 7.9 | – |
| 46 | completed | RB-06, RB-05 | other | yes | yes | yes | 5 | 7.5 | – |
| 47 | completed | RB-06 | other | – | – | – | 5 | 6.4 | no runbook covers this pattern |
| 48 | completed | RB-05 | other | yes | yes | yes | 5 | 6.1 | – |
| 49 | completed | RB-06, RB-05 | other | yes | yes | yes | 5 | 7.5 | – |
| 50 | completed | RB-06, RB-05 | other | yes | yes | yes | 5 | 6.1 | – |
| 51 | completed | RB-06, RB-05 | other | yes | yes | yes | 6 | 6.2 | – |
| 52 | completed | RB-06, RB-05 | other | yes | yes | yes | 5 | 6.2 | – |
| 53 | completed | RB-06, RB-05 | other | yes | yes | yes | 5 | 7.8 | – |
| 54 | completed | RB-06, RB-05 | other | yes | yes | yes | 5 | 12.8 | – |
| 55 | completed | RB-05, RB-06 | other | yes | NO | yes | 5 | 8.1 | – |
| 56 | completed | RB-06, RB-05 | other | yes | yes | yes | 5 | 7.4 | – |
| 57 | completed | RB-06, RB-05 | other | yes | yes | yes | 5 | 4.9 | – |
| 58 | completed | RB-06, RB-05 | other | yes | yes | yes | 5 | 5.4 | – |
| 59 | completed | RB-06 | other | – | – | – | 5 | 6.6 | no runbook covers this pattern |
| 60 | completed | RB-05 | other | NO | NO | yes | 5 | 6.6 | cited RB-05 instead of RB-06 |
| 61 | completed | RB-05 | other | NO | NO | yes | 5 | 6.4 | cited RB-05 instead of RB-06 |
| 62 | completed | RB-06 | other | yes | yes | yes | 5 | 6.4 | – |
| 63 | completed | RB-06, RB-05 | other | yes | yes | yes | 6 | 6.3 | – |
| 64 | completed | RB-06 | other | yes | yes | yes | 5 | 7.6 | – |
| 65 | completed | RB-06, RB-05 | other | yes | yes | yes | 5 | 6.0 | – |
| 66 | completed | RB-06, RB-05 | other | yes | yes | yes | 5 | 6.0 | – |
| 67 | completed | RB-06 | other | – | – | – | 5 | 5.2 | no runbook covers this pattern |
| 68 | completed | RB-06 | other | yes | yes | yes | 5 | 6.3 | – |
| 69 | completed | RB-06, RB-05 | other | yes | yes | yes | 5 | 5.9 | – |
| 70 | completed | RB-06 | other | – | – | – | 5 | 5.0 | no runbook covers this pattern |
| 71 | completed | RB-06, RB-05 | other | yes | yes | yes | 5 | 7.1 | – |
| 72 | completed | RB-06 | other | – | – | – | 7 | 17.8 | no runbook covers this pattern |
| 73 | completed | RB-06, RB-05 | other | yes | yes | yes | 5 | 6.1 | – |
| 74 | completed | RB-06 | other | yes | yes | yes | 5 | 7.5 | – |
| 75 | completed | RB-06, RB-05 | other | yes | yes | yes | 6 | 8.2 | – |
| 76 | completed | RB-06 | other | yes | yes | yes | 5 | 7.6 | – |
| 77 | completed | RB-06, RB-05 | other | yes | yes | yes | 5 | 8.2 | – |
| 78 | completed | RB-05, RB-06 | other | – | – | – | 5 | 5.7 | no runbook covers this pattern |
| 79 | completed | RB-06, RB-05 | other | yes | yes | yes | 5 | 7.5 | – |
