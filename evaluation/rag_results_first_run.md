# RAG evaluation results

Run on 2026-12-13 06:23 UTC with qwen2.5:3b (answers) and nomic-embed-text (embeddings), similarity threshold 0.6.
Questions: evaluation/rag_questions.json. Command: cd backend && python3 -m app.rag.evaluate

| Measure | Result |
| --- | --- |
| Questions | 20 (16 answerable, 4 unanswerable) |
| Retrieval hit rate (expected document in top 5) | 100% |
| Answer correctness (all questions) | 75% |
| Answerable questions answered correctly | 11 of 16 |
| Unanswerable questions declined | 4 of 4 |
| Answerable questions wrongly declined | 4 |
| Average time per question | 1.0 s |

| ID | Question | Hit | Correct | Cited | Seconds | Why wrong |
| --- | --- | --- | --- | --- | --- | --- |
| Q01 | How do I find which addresses are behind an SSH brute-force attack? | yes | NO | – | 8.2 | declined, but the documents hold the answer |
| Q02 | What should I check when DataNodes log Broken pipe exceptions? | yes | yes | RB-01 | 0.8 | – |
| Q03 | What caused the missing blocks after two DataNodes restarted together? | yes | yes | PM-002 | 0.7 | – |
| Q04 | How can HDFS files be restored after they were deleted by mistake? | yes | NO | – | 0.3 | declined, but the documents hold the answer |
| Q05 | Is a burst of Received block and PacketResponder messages without any warnings a failure? | yes | NO | – | 0.3 | declined, but the documents hold the answer |
| Q06 | What does POSSIBLE BREAK-IN ATTEMPT in the SSH log mean? | yes | yes | RB-06 | 1.0 | – |
| Q07 | Why did HDFS replication stall and time out in April 2026? | yes | yes | PM-007 | 1.0 | – |
| Q08 | What should I do if an SSH login succeeded from an attacking address? | yes | yes | RB-05 | 0.4 | – |
| Q09 | How can SSH brute-force attacks be prevented in the long term? | yes | yes | RB-05 | 1.1 | – |
| Q10 | What does 'does not belong to any file' mean after a NameNode failover? | yes | yes | PM-010 | 1.4 | – |
| Q11 | Which alert would catch a logging gap early? | yes | yes | RB-07 | 0.5 | – |
| Q12 | What caused the JSch Auth fail errors from the backup script? | yes | NO | – | 0.3 | declined, but the documents hold the answer |
| Q13 | What happened when a configuration rollout set the HDFS replication factor to 1? | yes | yes | PM-012 | 1.5 | – |
| Q14 | Which IncidentIQ action type should I use to restart an overloaded DataNode? | yes | NO | PM-008 | 0.4 | the answer has none of the expected keywords |
| Q15 | Why did the planned staging clean-up job still cause an incident? | yes | yes | PM-005 | 0.6 | – |
| Q16 | What caused the connection resets between rack 3 and rack 5? | yes | yes | PM-004 | 0.4 | – |
| U01 | What is the capital of France? | – | yes | – | 0.0 | – |
| U02 | How do I reset a forgotten Windows administrator password? | – | yes | – | 0.2 | – |
| U03 | What was the company's revenue last quarter? | – | yes | – | 0.0 | – |
| U04 | How do I configure Kafka consumer group offsets? | – | yes | – | 0.0 | – |

## Answers

**Q01.** How do I find which addresses are behind an SSH brute-force attack?

> Not found in the available sources.

**Q02.** What should I check when DataNodes log Broken pipe exceptions?

> Check the disk for errors and SMART status [3]
Check the network for packet loss and errors on the switch port [3]
Check for long garbage-collection pauses or "too many open files" in the DataNode log [3]

**Q03.** What caused the missing blocks after two DataNodes restarted together?

> The missing blocks after two DataNodes restarted together were caused by a restart script that restarted nodes in parallel batches of two without checking that each block still had a live replica [1].

**Q04.** How can HDFS files be restored after they were deleted by mistake?

> Not found in the available sources.

**Q05.** Is a burst of Received block and PacketResponder messages without any warnings a failure?

> Not found in the available sources.

**Q06.** What does POSSIBLE BREAK-IN ATTEMPT in the SSH log mean?

> [2] POSSIBLE BREAK-IN ATTEMPT in the SSH log means a port scanner that connects, reads the SSH banner, and then leaves, or a client that uses another protocol to port 22, or an automated tool with a wrong key or password, or a missing reverse DNS record for the client's address.

**Q07.** Why did HDFS replication stall and time out in April 2026?

> [1] DataNodes were over 95% full, preventing new replicas from being placed.

[4] Capacity planning had not counted a new data source, leading to insufficient free space for new replicas.

[3] After a large data load, most DataNodes were above 95% full, causing replication to time out.

**Q08.** What should I do if an SSH login succeeded from an attacking address?

> Escalate to the security team at once (P1) [3]

**Q09.** How can SSH brute-force attacks be prevented in the long term?

> [3] Disable password login for SSH and use keys only (`PasswordAuthentication no` in `sshd_config`), then reload sshd. [3] Disable direct root login (`PermitRootLogin no`), then reload sshd. [3] Install or tune fail2ban so repeated failures are blocked within minutes (IncidentIQ action type `other`).

**Q10.** What does 'does not belong to any file' mean after a NameNode failover?

> 'Does not belong to any file' means that the blocks are in a stale state after a NameNode failover [1]. [2] [3] [4] [5]

**Q11.** Which alert would catch a logging gap early?

> Add an alert for "no logs from a service for 15 minutes", so gaps are noticed while they happen. [1]

**Q12.** What caused the JSch Auth fail errors from the backup script?

> Not found in the available sources.

**Q13.** What happened when a configuration rollout set the HDFS replication factor to 1?

> [1] A configuration rollout changed dfs.replication from 3 to 1 by mistake.
[2] After the rollback, all files written in those 9 hours were set to replication factor 3.
[3] Add an automatic check that refuses dfs.replication below 3 in production.
[4] A template variable for a test cluster was applied to production.
[5] The problem starts at 2026-10-08 23:50: the problem starts.

**Q14.** Which IncidentIQ action type should I use to restart an overloaded DataNode?

> The appropriate IncidentIQ action type to use for restarting an overloaded DataNode is [2].

**Q15.** Why did the planned staging clean-up job still cause an incident?

> [3] The planned staging clean-up job deleted the whole staging tree in one call instead of in smaller batches, which overloaded the NameNode.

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

