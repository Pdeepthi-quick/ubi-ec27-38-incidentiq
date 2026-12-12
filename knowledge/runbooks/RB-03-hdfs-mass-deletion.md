---
id: RB-03
type: runbook
service: hdfs
title: Block deletion storm
---

# Block deletion storm

Use this runbook when HDFS suddenly deletes a very large number of blocks in a few minutes. It can be a planned clean-up, or a job or person deleting data by mistake.

## Symptoms

- `BLOCK* NameSystem.delete: <*> is added to invalidSet of <*>` jumps to tens of thousands of lines per minute.
- `Deleting block <*> file <*>` follows on many DataNodes.
- IncidentIQ shows a very high score for the NameSystem.delete template, usually as an INFO-level incident (P3 or P4).

## Likely causes

- A scheduled clean-up job (temporary files, old partitions) that runs as planned.
- A job or user that deleted a large directory by mistake (for example a wrong path in `hdfs dfs -rm -r`).
- A retention setting that was changed and now removes more data than intended.

## Diagnose

1. Find out which paths were deleted: the NameNode audit log records every delete with user and path.
2. Check the job scheduler for clean-up jobs that ran at that time.
3. Compare the deleted paths with the retention policy: were they meant to go?

## Mitigate

- If the deletion is a mistake and still running, stop the job or the user session at once.
- Check the HDFS trash folder (`/user/<name>/.Trash`): files deleted without `-skipTrash` can be restored from there.

## Fix

- Restore wrongly deleted data from trash or backup.
- Fix the job or retention setting that caused it, and roll back the change if needed (IncidentIQ action type `rollback`).
- If the deletion was planned, close the incident and note the job, so the next run is expected.

## Verify

- The delete template returns to its usual count.
- Restored paths are readable, and `hdfs fsck` on them is healthy.

## Escalate

- Escalate to the data owners if business data was deleted and is not in trash.
