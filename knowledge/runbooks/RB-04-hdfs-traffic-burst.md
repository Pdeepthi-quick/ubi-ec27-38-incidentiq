---
id: RB-04
type: runbook
service: hdfs
title: Heavy write burst (busy, not broken)
---

# Heavy write burst (busy, not broken)

Use this runbook when normal HDFS write messages all jump together, without warnings or errors. This is usually a large job writing data, not a failure. The goal is to confirm that quickly and close the incident.

## Symptoms

- `Receiving block <*> src: <*> dest: <*>`, `Received block <*> of size <*> from <*>` and `PacketResponder <*> for block <*> <*>` all spike in the same minutes.
- `BLOCK* NameSystem.addStoredBlock: blockMap updated: <*> is added to <*> size <*>` rises by the same amount.
- No WARN templates rise at the same time. IncidentIQ marks these incidents P3 or P4 because only INFO templates are involved.

## Likely causes

- A large batch job (an ETL load, a backup, a data copy with `distcp`).
- The HDFS balancer moving blocks between DataNodes.
- The first run of a new job that writes more data than older jobs.

## Diagnose

1. Check whether the write templates rose together: the same minutes and a similar factor. Busy clusters write all of them together.
2. Check that no WARN template (exceptions, broken pipes, timeouts) rose in the same window.
3. Look in the job scheduler for large jobs, `distcp` or the balancer at that time.

## Mitigate

- Nothing to mitigate if no warnings appear. If clients complain about slow writes, lower the job's parallelism or move it to a quieter time.

## Fix

- Close the incident as expected load, and note which job caused it.
- If the same job causes incidents every day, ask for it to be scheduled and treated as expected.

## Verify

- The write templates fall back to their usual count when the job ends.

## Escalate

- Escalate only if warnings start to appear during the burst; then follow RB-01 (DataNode write and transfer failures).
