# RAG evaluation results

Run on 2026-12-13 09:21 UTC with qwen2.5:7b (answers) and nomic-embed-text (embeddings), similarity threshold 0.6.
Questions: evaluation/rag_questions.json. Command (inside the ingest container): python -m app.rag.evaluate --output rag_results_7b.md

| Measure | Result |
| --- | --- |
| Questions | 20 (16 answerable, 4 unanswerable) |
| Retrieval hit rate (expected document in top 5) | 100% |
| Answer correctness (all questions) | 95% |
| Answerable questions answered correctly | 15 of 16 |
| Unanswerable questions declined | 4 of 4 |
| Answerable questions wrongly declined | 0 |
| Average time per question | 3.1 s |

| ID | Question | Hit | Correct | Cited | Seconds | Why wrong |
| --- | --- | --- | --- | --- | --- | --- |
| Q01 | How do I find which addresses are behind an SSH brute-force attack? | yes | yes | RB-05 | 24.8 | – |
| Q02 | What should I check when DataNodes log Broken pipe exceptions? | yes | yes | RB-01 | 6.3 | – |
| Q03 | What caused the missing blocks after two DataNodes restarted together? | yes | yes | PM-002 | 2.4 | – |
| Q04 | How can HDFS files be restored after they were deleted by mistake? | yes | yes | RB-03 | 2.3 | – |
| Q05 | Is a burst of Received block and PacketResponder messages without any warnings a failure? | yes | NO | RB-04, PM-003, PM-002 | 3.2 | the answer has none of the expected keywords |
| Q06 | What does POSSIBLE BREAK-IN ATTEMPT in the SSH log mean? | yes | yes | RB-06 | 2.6 | – |
| Q07 | Why did HDFS replication stall and time out in April 2026? | yes | yes | PM-007 | 2.9 | – |
| Q08 | What should I do if an SSH login succeeded from an attacking address? | yes | yes | RB-05 | 2.0 | – |
| Q09 | How can SSH brute-force attacks be prevented in the long term? | yes | yes | RB-05 | 3.7 | – |
| Q10 | What does 'does not belong to any file' mean after a NameNode failover? | yes | yes | PM-010 | 1.7 | – |
| Q11 | Which alert would catch a logging gap early? | yes | yes | RB-07 | 1.9 | – |
| Q12 | What caused the JSch Auth fail errors from the backup script? | yes | yes | PM-016 | 1.3 | – |
| Q13 | What happened when a configuration rollout set the HDFS replication factor to 1? | yes | yes | PM-012 | 2.2 | – |
| Q14 | Which IncidentIQ action type should I use to restart an overloaded DataNode? | yes | yes | RB-01 | 1.5 | – |
| Q15 | Why did the planned staging clean-up job still cause an incident? | yes | yes | PM-005 | 2.0 | – |
| Q16 | What caused the connection resets between rack 3 and rack 5? | yes | yes | PM-004 | 1.3 | – |
| U01 | What is the capital of France? | – | yes | – | 0.0 | – |
| U02 | How do I reset a forgotten Windows administrator password? | – | yes | – | 0.7 | – |
| U03 | What was the company's revenue last quarter? | – | yes | – | 0.0 | – |
| U04 | How do I configure Kafka consumer group offsets? | – | yes | – | 0.0 | – |

## Answers

**Q01.** How do I find which addresses are behind an SSH brute-force attack?

> Count failures per source address using the command: `grep "Failed password" /var/log/auth.log | grep -oE "from [0-9.]+" | sort | uniq -c | sort -rn | head` [4]

**Q02.** What should I check when DataNodes log Broken pipe exceptions?

> Check the disk for errors and the SMART status of the data disks on the affected host [3]. Also, verify the network between the DataNode and two others by pinging and checking switch port errors [3]. Additionally, look for long garbage-collection pauses or "too many open files" in the DataNode logs [3].

**Q03.** What caused the missing blocks after two DataNodes restarted together?

> The restart script restarted nodes in parallel batches of two without checking that each block still had a live replica. The affected files used replication factor 2 instead of the default 3 [1].

**Q04.** How can HDFS files be restored after they were deleted by mistake?

> - Check the HDFS trash folder (`/user/<name>/.Trash`): files deleted without `-skipTrash` can be restored from there. [2]

**Q05.** Is a burst of Received block and PacketResponder messages without any warnings a failure?

> No, a burst of Received block and PacketResponder messages without any warnings is not considered a failure. IncidentIQ marks these incidents as P3 or P4 because only INFO templates are involved, and no WARN templates rise during the burst [1, 2].

**Q06.** What does POSSIBLE BREAK-IN ATTEMPT in the SSH log mean?

> POSSIBLE BREAK-IN ATTEMPT in the SSH log means that the DNS lookup for the client's address did not match, but it does not necessarily indicate that an attack succeeded [2].

**Q07.** Why did HDFS replication stall and time out in April 2026?

> Replication stalled because DataNodes were over 95% full [4]. This led to a capacity problem, not a network issue [2]. As a result, new replicas could not be placed, causing replication timeouts [3].

**Q08.** What should I do if an SSH login succeeded from an attacking address?

> Escalate to the security team at once (P1) if any login succeeded from an attacking address. [3]

**Q09.** How can SSH brute-force attacks be prevented in the long term?

> - Disable password login for SSH and use keys only (`PasswordAuthentication no` in `sshd_config`), then reload sshd [3].
- Disable direct root login (`PermitRootLogin no`).
- Install or tune fail2ban so repeated failures are blocked within minutes [3].

**Q10.** What does 'does not belong to any file' mean after a NameNode failover?

> 'Does not belong to any file' after a failover usually means stale state, not lost data. [1]

**Q11.** Which alert would catch a logging gap early?

> Add an alert for "no logs from a service for 15 minutes", so gaps are noticed while they happen. [1]

**Q12.** What caused the JSch Auth fail errors from the backup script?

> The key rotation updated the servers but not the backup script's configuration [5].

**Q13.** What happened when a configuration rollout set the HDFS replication factor to 1?

> The configuration rollout mistakenly changed the dfs.replication setting from 3 to 1, resulting in new files being written with a single replica for 9 hours [1].

**Q14.** Which IncidentIQ action type should I use to restart an overloaded DataNode?

> Use the IncidentIQ action type `restart_service` to restart the overloaded DataNode [1].

**Q15.** Why did the planned staging clean-up job still cause an incident?

> The clean-up job deleted the whole staging tree in one call instead of in smaller batches [3]. This caused the deletion to overload the NameNode [2].

**Q16.** What caused the connection resets between rack 3 and rack 5?

> A damaged cable on the uplink port made the link flap every few seconds. [2]

**U01.** What is the capital of France?

> Not found in the available sources.

**U02.** How do I reset a forgotten Windows administrator password?

> Not found in the available sources.

**U03.** What was the company's revenue last quarter?

> Not found in the available sources.

**U04.** How do I configure Kafka consumer group offsets?

> Not found in the available sources.

