---
id: RB-02
type: runbook
service: hdfs
title: Missing, orphaned or corrupt blocks
---

# Missing, orphaned or corrupt blocks

Use this runbook when HDFS reports blocks that it cannot find, blocks that belong to no file, or replication that times out. These are the strongest signs of real data problems in HDFS.

## Symptoms

- `Unexpected error trying to delete block <*>. BlockInfo not found in volumeMap.`
- `BLOCK* NameSystem.addStoredBlock: addStoredBlock request received for <*> on <*> size <*> But it does not belong to any file.`
- `PendingReplicationMonitor timed out block <*>`
- `BLOCK* ask <*> to replicate <*> to datanode(s) <*>` far above its usual count.
- Blocks that are missing a message every normal block logs (IncidentIQ's block detector flags these).

## Likely causes

- A DataNode was restarted or lost a disk while blocks were being written or deleted.
- The NameNode and a DataNode disagree about which blocks exist (stale block report).
- A file was deleted while one of its blocks was still being replicated.
- Replication cannot finish because target DataNodes are full or unreachable.

## Diagnose

1. Run `hdfs fsck / -list-corruptfileblocks` and `hdfs fsck / -files -blocks -locations` for the affected path.
2. In IncidentIQ, check which block IDs appear in the evidence and whether they share one DataNode.
3. Check free space on the DataNodes: replication stalls when targets are above 90% full.
4. Check the time of the last block report from each DataNode in the NameNode web page.

## Mitigate

- Ask the affected DataNode for a fresh block report so the NameNode and DataNode agree again.
- If target DataNodes are full, free space or add capacity so pending replication can finish.

## Fix

- Orphaned blocks ("does not belong to any file") are cleaned up by HDFS itself once block reports agree; no data is lost.
- Truly missing blocks: restore the files from the last good copy or backup, then delete the corrupt files with `hdfs fsck / -delete`.
- If a recent change caused it (a configuration or version rollout), roll it back (IncidentIQ action type `rollback`).

## Verify

- `hdfs fsck /` reports 0 missing and 0 corrupt blocks.
- "BlockInfo not found" and "PendingReplicationMonitor timed out" stop appearing.

## Escalate

- Escalate immediately (P1) if `hdfs fsck` reports missing blocks for files that have no backup.
