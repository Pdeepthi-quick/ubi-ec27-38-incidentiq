# RAG evaluation results

Run on 2026-12-25 06:20 UTC with qwen2.5:3b (answers) and nomic-embed-text (embeddings), similarity threshold 0.6.
Questions: evaluation/rag_questions.json. Command (inside the ingest container): python -m app.rag.evaluate

| Measure | Result |
| --- | --- |
| Questions | 20 (16 answerable, 4 unanswerable) |
| Retrieval hit rate (expected document in top 5) | 100% |
| Answer correctness (all questions) | 80% |
| Answerable questions answered correctly | 12 of 16 |
| Unanswerable questions declined | 4 of 4 |
| Answerable questions wrongly declined | 2 |
| Average time per question | 0.5 s |

| ID | Question | Hit | Correct | Cited | Seconds | Why wrong |
| --- | --- | --- | --- | --- | --- | --- |
| Q01 | How do I find which addresses are behind an SSH brute-force attack? | yes | yes | RB-05 | 1.1 | – |
| Q02 | What should I check when DataNodes log Broken pipe exceptions? | yes | yes | RB-01, PM-008 | 0.8 | – |
| Q03 | What caused the missing blocks after two DataNodes restarted together? | yes | yes | PM-002 | 0.4 | – |
| Q04 | How can HDFS files be restored after they were deleted by mistake? | yes | yes | RB-03 | 0.4 | – |
| Q05 | Is a burst of Received block and PacketResponder messages without any warnings a failure? | yes | NO | – | 0.2 | declined, but the documents hold the answer |
| Q06 | What does POSSIBLE BREAK-IN ATTEMPT in the SSH log mean? | yes | NO | RB-06 | 0.7 | the answer has none of the expected keywords |
| Q07 | Why did HDFS replication stall and time out in April 2026? | yes | NO | – | 0.2 | declined, but the documents hold the answer |
| Q08 | What should I do if an SSH login succeeded from an attacking address? | yes | yes | RB-05 | 0.4 | – |
| Q09 | How can SSH brute-force attacks be prevented in the long term? | yes | yes | RB-05 | 0.6 | – |
| Q10 | What does 'does not belong to any file' mean after a NameNode failover? | yes | yes | PM-010 | 0.8 | – |
| Q11 | Which alert would catch a logging gap early? | yes | yes | RB-07 | 0.4 | – |
| Q12 | What caused the JSch Auth fail errors from the backup script? | yes | yes | PM-016 | 0.6 | – |
| Q13 | What happened when a configuration rollout set the HDFS replication factor to 1? | yes | NO | PM-012 | 0.3 | the answer has none of the expected keywords |
| Q14 | Which IncidentIQ action type should I use to restart an overloaded DataNode? | yes | yes | RB-01 | 0.6 | – |
| Q15 | Why did the planned staging clean-up job still cause an incident? | yes | yes | PM-005 | 1.1 | – |
| Q16 | What caused the connection resets between rack 3 and rack 5? | yes | yes | PM-004 | 0.4 | – |
| U01 | What is the capital of France? | – | yes | – | 0.0 | – |
| U02 | How do I reset a forgotten Windows administrator password? | – | yes | – | 0.2 | – |
| U03 | What was the company's revenue last quarter? | – | yes | – | 0.0 | – |
| U04 | How do I configure Kafka consumer group offsets? | – | yes | – | 0.0 | – |

## Answers

**Q01.** How do I find which addresses are behind an SSH brute-force attack?

> Count failures per source address using the following command [4]:
grep "Failed password" /var/log/auth.log | grep -oE "from [0-9.]+ " | sort | uniq -c | sort -rn | head

**Q02.** What should I check when DataNodes log Broken pipe exceptions?

> Check the disk for errors and SMART status [3] [1]

Verify network packet loss and switch port errors [3] [1]

Monitor for long garbage-collection pauses in the DataNode logs [3] [1]

**Q03.** What caused the missing blocks after two DataNodes restarted together?

> [1] The restart script restarted nodes in parallel batches of two without checking that each block still had a live replica.

**Q04.** How can HDFS files be restored after they were deleted by mistake?

> Check the HDFS trash folder for deleted files without `-skipTrash` [2]

**Q05.** Is a burst of Received block and PacketResponder messages without any warnings a failure?

> Not found in the available sources.

**Q06.** What does POSSIBLE BREAK-IN ATTEMPT in the SSH log mean?

> [2] POSSIBLE BREAK-IN ATTEMPT in the SSH log means a port scanner connection that read the SSH banner and then left without attempting a login, indicating a potential security issue but not necessarily a successful attack.

**Q07.** Why did HDFS replication stall and time out in April 2026?

> Not found in the available sources.

**Q08.** What should I do if an SSH login succeeded from an attacking address?

> Escalate to the security team at once (P1) [3]

**Q09.** How can SSH brute-force attacks be prevented in the long term?

> Disable password login for SSH and use keys only [3]
Disable direct root login [3]
Install or tune fail2ban so repeated failures are blocked within minutes [3]

**Q10.** What does 'does not belong to any file' mean after a NameNode failover?

> [1] 'Does not belong to any file' after a failover means stale state, not lost data. [2] When the count of such logs rose to 400 times its usual number, an incident was raised.

**Q11.** Which alert would catch a logging gap early?

> Add an alert for "no logs from a service for 15 minutes" [1]

**Q12.** What caused the JSch Auth fail errors from the backup script?

> The JSch Auth fail errors from the backup script were caused by a key rotation that updated the servers but did not update the backup script's configuration [4].

**Q13.** What happened when a configuration rollout set the HDFS replication factor to 1?

> Block the top source addresses at the firewall [2]

**Q14.** Which IncidentIQ action type should I use to restart an overloaded DataNode?

> Restart the DataNode process (IncidentIQ action type `restart_service`) after checking that the blocks have enough replicas elsewhere [1].

**Q15.** Why did the planned staging clean-up job still cause an incident?

> [5] The monthly staging clean-up deleted 1.2 million blocks in 15 minutes. The deletion was planned, but its speed overloaded the NameNode. [3] The clean-up job deleted the whole staging tree in one call instead of in smaller batches. [4] Throttle large deletions in batches was an action item to prevent such incidents.

**Q16.** What caused the connection resets between rack 3 and rack 5?

> A damaged cable on the uplink port made the link flap every few seconds [2].

**U01.** What is the capital of France?

> Not found in the available sources.

**U02.** How do I reset a forgotten Windows administrator password?

> Not found in the available sources.

**U03.** What was the company's revenue last quarter?

> Not found in the available sources.

**U04.** How do I configure Kafka consumer group offsets?

> Not found in the available sources.

