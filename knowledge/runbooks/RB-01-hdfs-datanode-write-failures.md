---
id: RB-01
type: runbook
service: hdfs
title: DataNode write and transfer failures
---

# DataNode write and transfer failures

Use this runbook when HDFS DataNodes fail while receiving, writing or sending blocks. Clients see slow or failed writes, and the cluster has to re-replicate the affected blocks.

## Symptoms

- `Exception in receiveBlock for block <*> java.io.IOException: Connection reset by peer`
- `writeBlock <*> received exception java.io.IOException: Could not read from stream`
- `PacketResponder <*> Exception java.io.IOException: Broken pipe`
- `Got exception while serving <*> to <*>`
- IncidentIQ shows these WARN templates far above their usual count, often on one or two DataNode IP addresses.

## Likely causes

- A DataNode host with a failing disk, so writes time out.
- A network problem between DataNodes (a flapping switch port, packet loss, a saturated link).
- A DataNode process that is overloaded (too many transfer threads, long garbage-collection pauses).
- A client that disconnects in the middle of a write; this alone is usually harmless if it is rare.

## Diagnose

1. Open the incident in IncidentIQ and read the log evidence: which templates spiked, and when.
2. Find the IP addresses in the failing lines. If one DataNode appears in most of them, the problem is that host.
3. On that host, check the disk: `dmesg | grep -i error` and the SMART status of the data disks.
4. Check the network: packet loss between the DataNode and two others (`ping -c 100`), and errors on the switch port.
5. Check the DataNode log for long garbage-collection pauses or "too many open files".

## Mitigate

- If one DataNode is the source, stop new writes to it by decommissioning it in the NameNode. HDFS re-replicates its blocks to healthy nodes.
- If the network is the cause, move traffic away from the faulty link or switch port.

## Fix

- Failing disk: replace the disk, then recommission the DataNode.
- Overloaded DataNode: restart the DataNode process (IncidentIQ action type `restart_service`) after checking that the blocks have enough replicas elsewhere.
- Network: repair the link or port with the network team.

## Verify

- The WARN templates go back to their usual count within 15 minutes.
- `hdfs fsck /` reports no under-replicated or missing blocks.

## Escalate

- Escalate to the storage team if more than one DataNode fails at the same time, or if `hdfs fsck` reports missing blocks.
