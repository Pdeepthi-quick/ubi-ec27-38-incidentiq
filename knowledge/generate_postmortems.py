"""Write the 20 synthetic postmortems used by the RAG assistant.

The incidents below are invented for this project, but they follow the
failure patterns seen in the HDFS and SSH logs and point to the runbooks in
knowledge/runbooks. Each one becomes knowledge/postmortems/PM-0xx.md with
the same sections, so chunking and citations work the same for all of them.

Running the script again writes exactly the same files (idempotent).

Run from the project folder:
  python3 knowledge/generate_postmortems.py
"""

from datetime import datetime, timedelta
from pathlib import Path

OUTPUT_DIR = Path("knowledge/postmortems")

INCIDENTS = [
    {
        "id": "PM-001",
        "date": "2026-01-14 09:12",
        "service": "hdfs",
        "severity": "P2",
        "runbook": "RB-01",
        "title": "DataNode disk failure slowed writes on dn-07",
        "summary": "A failing data disk on DataNode dn-07 (10.250.11.53) made block "
        "writes time out. Clients retried, and writes to the cluster were slow "
        "for about two hours.",
        "impact": "Batch jobs writing to HDFS ran 40% slower. No data was lost, "
        "because every block kept at least two healthy replicas.",
        "detection": "IncidentIQ raised a P2 incident when the receiveBlock "
        "exception template rose to 30 times its usual count.",
        "evidence": [
            (
                "Exception in receiveBlock for block <*> java.io.IOException: "
                "Connection reset by peer"
            ),
            (
                "writeBlock <*> received exception java.io.IOException: "
                "Could not read from stream"
            ),
        ],
        "mitigation": "dn-07 decommissioned, so new writes went to healthy nodes",
        "root_cause": "Disk /data3 on dn-07 was failing. Its SMART status showed "
        "thousands of reallocated sectors, and reads took up to 20 seconds, so "
        "pipelines through dn-07 broke.",
        "resolution": "The disk was replaced and dn-07 was recommissioned after "
        "hdfs fsck reported all blocks healthy.",
        "action_items": [
            "Alert on SMART reallocated-sector counts for every data disk.",
            "Add a dashboard panel for receiveBlock exceptions per DataNode.",
        ],
        "lessons": "When the failing lines point at one DataNode address, the "
        "host is the problem. Checking the disk first saved time.",
        "minutes": (6, 25, 140),
    },
    {
        "id": "PM-002",
        "date": "2026-01-29 22:40",
        "service": "hdfs",
        "severity": "P1",
        "runbook": "RB-02",
        "title": "Missing blocks after two DataNodes restarted together",
        "summary": "A rolling-restart script restarted two DataNodes in the same "
        "rack at the same time. Files with replication factor 2 lost both "
        "replicas until the nodes came back.",
        "impact": "312 files were unreadable for 35 minutes. Two dashboards "
        "failed to load during that time.",
        "detection": "IncidentIQ's block detector flagged blocks missing their "
        "usual messages, and 'BlockInfo not found' rose sharply.",
        "evidence": [
            (
                "Unexpected error trying to delete block <*>. BlockInfo not found "
                "in volumeMap."
            ),
            "PendingReplicationMonitor timed out block <*>",
        ],
        "mitigation": "both DataNodes started again and asked for full block reports",
        "root_cause": "The restart script restarted nodes in parallel batches of "
        "two without checking that each block still had a live replica. The "
        "affected files used replication factor 2 instead of the default 3.",
        "resolution": "After the nodes returned, hdfs fsck showed 0 missing "
        "blocks. The 312 files were set back to replication factor 3.",
        "action_items": [
            (
                "Change the restart script to restart one node at a time and wait "
                "for zero under-replicated blocks."
            ),
            "Forbid replication factor below 3 for production paths.",
        ],
        "lessons": "Two replicas are not enough when maintenance can take two "
        "nodes down together.",
        "minutes": (4, 30, 35),
    },
    {
        "id": "PM-003",
        "date": "2026-02-11 03:05",
        "service": "hdfs",
        "severity": "P4",
        "runbook": "RB-04",
        "title": "Nightly ETL write burst flagged as an incident",
        "summary": "The nightly ETL load wrote 2.1 TB in 40 minutes. All normal "
        "write templates rose together, and IncidentIQ raised a P4 incident.",
        "impact": "None. The job finished on time and no warnings appeared.",
        "detection": "IncidentIQ raised a P4 incident for 'Received block' and "
        "'PacketResponder' templates scoring above 50.",
        "evidence": [
            "Received block <*> of size <*> from <*>",
            "PacketResponder <*> for block <*> <*>",
            (
                "BLOCK* NameSystem.addStoredBlock: blockMap updated: <*> is added "
                "to <*> size <*>"
            ),
        ],
        "mitigation": "none needed, because no warning templates rose",
        "root_cause": "Expected load: the ETL job writes most of the day's data in "
        "one burst. Busy is not broken.",
        "resolution": "The incident was closed as expected load, with a note "
        "naming the ETL job.",
        "action_items": [
            "Document the ETL window so on-call engineers recognise the burst.",
        ],
        "lessons": "Check for WARN templates first. If only INFO write templates "
        "rise together, it is almost always a job, not a failure.",
        "minutes": (3, 10, 20),
    },
    {
        "id": "PM-004",
        "date": "2026-02-23 14:20",
        "service": "hdfs",
        "severity": "P2",
        "runbook": "RB-01",
        "title": "Flapping switch port caused connection resets between racks",
        "summary": "A switch port between rack 3 and rack 5 kept going down and "
        "up. Block transfers across the two racks failed with connection resets.",
        "impact": "Writes that crossed the two racks failed and were retried, "
        "doubling write latency for 90 minutes.",
        "detection": "IncidentIQ raised a P2 incident for 'Connection reset by "
        "peer' and 'Broken pipe' exceptions on many DataNodes at once.",
        "evidence": [
            (
                "Exception in receiveBlock for block <*> java.io.IOException: "
                "Connection reset by peer"
            ),
            "PacketResponder <*> Exception java.io.IOException: Broken pipe",
        ],
        "mitigation": "traffic moved to the second uplink between the racks",
        "root_cause": "A damaged cable on the uplink port made the link flap "
        "every few seconds. The failures appeared on many DataNodes, not one, "
        "which pointed to the network.",
        "resolution": "The network team replaced the cable and the port. "
        "Exceptions returned to their usual count within 10 minutes.",
        "action_items": [
            "Alert on interface flaps on the rack switches.",
            "Add the rack of each DataNode to the evidence view.",
        ],
        "lessons": "Errors spread over many DataNodes point to the network; "
        "errors on one DataNode point to that host.",
        "minutes": (8, 45, 90),
    },
    {
        "id": "PM-005",
        "date": "2026-03-09 11:47",
        "service": "hdfs",
        "severity": "P3",
        "runbook": "RB-03",
        "title": "Clean-up job deleted 1.2 million blocks of staging data",
        "summary": "The monthly staging clean-up deleted 1.2 million blocks in "
        "15 minutes. The deletion was planned, but its speed overloaded the "
        "NameNode.",
        "impact": "NameNode response time rose from 5 ms to 900 ms for 15 "
        "minutes, slowing every client.",
        "detection": "IncidentIQ raised a P3 incident when 'NameSystem.delete ... "
        "is added to invalidSet' reached over 200,000 lines in one minute.",
        "evidence": [
            "BLOCK* NameSystem.delete: <*> is added to invalidSet of <*>",
            "Deleting block <*> file <*>",
        ],
        "mitigation": "none needed; the job finished by itself after 15 minutes",
        "root_cause": "The clean-up job deleted the whole staging tree in one "
        "call instead of in smaller batches.",
        "resolution": "The deletion was correct. The job was changed to delete "
        "in batches of 50,000 files with a pause between batches.",
        "action_items": [
            "Throttle large deletions in batches.",
            "Run the clean-up outside business hours.",
        ],
        "lessons": "Planned deletions can still cause incidents through load. "
        "The NameNode audit log showed the job's user and path in minutes.",
        "minutes": (2, 15, 60),
    },
    {
        "id": "PM-006",
        "date": "2026-03-27 16:02",
        "service": "hdfs",
        "severity": "P1",
        "runbook": "RB-03",
        "title": "Wrong path in a retention script deleted live partitions",
        "summary": "A retention script was edited and pointed at /data/events "
        "instead of /data/events_tmp. It deleted 14 days of live event "
        "partitions.",
        "impact": "Reports for the last 14 days were empty for 5 hours. 85% of "
        "the data came back from the HDFS trash, the rest from backup.",
        "detection": "IncidentIQ raised the incident 3 minutes after the delete "
        "template spiked; an analyst reported empty reports 20 minutes later.",
        "evidence": [
            "BLOCK* NameSystem.delete: <*> is added to invalidSet of <*>",
        ],
        "mitigation": "the retention job was stopped and its schedule disabled",
        "root_cause": "A one-word change in the script's path variable was "
        "merged without review. The script used -skipTrash for some paths, so "
        "15% of the data skipped the trash.",
        "resolution": "Data was restored from trash and backup. The script "
        "change was rolled back.",
        "action_items": [
            "Require review for every change to retention scripts.",
            "Forbid -skipTrash in scheduled jobs.",
            "Add a safety check that refuses to delete paths without '_tmp'.",
        ],
        "lessons": "A deletion spike at an unusual time is worth checking at "
        "once; the audit log showed the wrong path immediately.",
        "minutes": (3, 12, 300),
    },
    {
        "id": "PM-007",
        "date": "2026-04-15 08:30",
        "service": "hdfs",
        "severity": "P2",
        "runbook": "RB-02",
        "title": "Replication stalled because DataNodes were over 95% full",
        "summary": "After a large data load, most DataNodes were above 95% full. "
        "New replicas could not be placed, and replication timed out.",
        "impact": "4,800 blocks stayed under-replicated for 6 hours, so a single "
        "further failure could have lost data.",
        "detection": "IncidentIQ raised a P2 incident for 'PendingReplicationMonitor "
        "timed out block' and many 'ask ... to replicate' lines.",
        "evidence": [
            "PendingReplicationMonitor timed out block <*>",
            "BLOCK* ask <*> to replicate <*> to datanode(s) <*>",
        ],
        "mitigation": "old temporary data deleted to free 18% of capacity",
        "root_cause": "Capacity planning had not counted a new data source. "
        "DataNodes need free space to accept new replicas.",
        "resolution": "Three DataNodes were added and the balancer spread the "
        "blocks. Under-replicated blocks fell to 0.",
        "action_items": [
            "Alert when any DataNode is above 85% full.",
            "Review capacity monthly with the data owners.",
        ],
        "lessons": "Replication timeouts are often a capacity problem, not a "
        "network problem.",
        "minutes": (10, 120, 360),
    },
    {
        "id": "PM-008",
        "date": "2026-05-06 19:15",
        "service": "hdfs",
        "severity": "P2",
        "runbook": "RB-01",
        "title": "Long garbage-collection pauses on an overloaded DataNode",
        "summary": "After an upgrade, DataNode dn-12 kept the old, smaller Java "
        "heap. Long garbage-collection pauses broke write pipelines through it.",
        "impact": "Writes through dn-12 failed and were retried for 70 minutes.",
        "detection": "IncidentIQ raised a P2 incident for 'Broken pipe' "
        "exceptions, almost all involving 10.250.14.38 (dn-12).",
        "evidence": [
            "PacketResponder <*> Exception java.io.IOException: Broken pipe",
            "Got exception while serving <*> to <*>",
        ],
        "mitigation": "dn-12 removed from new write pipelines",
        "root_cause": "The upgrade replaced the configuration file, and the heap "
        "setting fell back to 1 GB. Pauses of up to 12 seconds made clients drop "
        "connections.",
        "resolution": "The heap was set back to 8 GB and the DataNode process was "
        "restarted.",
        "action_items": [
            "Keep DataNode settings in configuration management, not on the host.",
            "Alert on garbage-collection pauses longer than 2 seconds.",
        ],
        "lessons": "Check the DataNode's own log for long pauses before blaming "
        "the network.",
        "minutes": (5, 20, 70),
    },
    {
        "id": "PM-009",
        "date": "2026-06-02 02:10",
        "service": "hdfs",
        "severity": "P4",
        "runbook": "RB-04",
        "title": "Balancer run after adding three DataNodes",
        "summary": "The balancer moved blocks to three new DataNodes overnight. "
        "Transfer and write templates rose together for four hours.",
        "impact": "None. Client latency did not change.",
        "detection": "IncidentIQ raised P4 incidents for 'Receiving block' and "
        "'addStoredBlock: blockMap updated' templates.",
        "evidence": [
            "Receiving block <*> src: <*> dest: <*>",
            (
                "BLOCK* NameSystem.addStoredBlock: blockMap updated: <*> is added "
                "to <*> size <*>"
            ),
        ],
        "mitigation": "none needed",
        "root_cause": "Planned balancer run; only INFO templates rose.",
        "resolution": "Closed as expected load.",
        "action_items": [
            "Announce balancer runs in the on-call channel before they start.",
        ],
        "lessons": "Planned maintenance should be announced so its log bursts "
        "are recognised.",
        "minutes": (5, 5, 240),
    },
    {
        "id": "PM-010",
        "date": "2026-07-21 13:33",
        "service": "hdfs",
        "severity": "P2",
        "runbook": "RB-02",
        "title": "Orphaned blocks after a NameNode failover",
        "summary": "After a planned NameNode failover, DataNodes reported blocks "
        "the new active NameNode did not know about.",
        "impact": "No data was lost. The NameNode was busy handling the reports "
        "for 25 minutes, and some writes were slow.",
        "detection": "IncidentIQ raised a P2 incident when the 'does not belong "
        "to any file' template rose to 400 times its usual count.",
        "evidence": [
            (
                "BLOCK* NameSystem.addStoredBlock: addStoredBlock request received "
                "for <*> on <*> size <*> But it does not belong to any file."
            ),
        ],
        "mitigation": "DataNodes asked for fresh block reports one rack at a time",
        "root_cause": "The standby NameNode was 6 minutes behind on the edit log "
        "when it took over, so recently deleted files' blocks looked orphaned.",
        "resolution": "Once the block reports matched, HDFS removed the orphaned "
        "blocks by itself.",
        "action_items": [
            "Check edit-log lag before planned failovers.",
            "Alert when the standby is more than 1 minute behind.",
        ],
        "lessons": "'Does not belong to any file' after a failover usually means "
        "stale state, not lost data.",
        "minutes": (3, 15, 25),
    },
    {
        "id": "PM-011",
        "date": "2026-08-18 10:05",
        "service": "hdfs",
        "severity": "P3",
        "runbook": "RB-07",
        "title": "Log shipper crash hid four hours of DataNode logs",
        "summary": "The log partition on three DataNodes filled up, and the log "
        "shipper crashed. No DataNode logs arrived for four hours.",
        "impact": "Four hours without monitoring on three DataNodes. No incident "
        "is known to have happened in that time.",
        "detection": "An engineer noticed empty per-minute counts on the "
        "dashboard; no alert existed for missing logs.",
        "evidence": [
            "(no lines: the per-minute counts for the three hosts were zero)",
        ],
        "mitigation": "old compressed logs deleted and the shipper restarted",
        "root_cause": "Log rotation kept 60 days of uncompressed logs, and a "
        "noisy debug setting filled the partition faster than usual.",
        "resolution": "Rotation now keeps 14 days, compressed. The debug setting "
        "was turned off.",
        "action_items": [
            "Alert when a host sends no logs for 15 minutes.",
            "Alert when /var/log is above 80% full.",
        ],
        "lessons": "A gap in the logs is not a quiet period; it is missing evidence.",
        "minutes": (240, 255, 280),
    },
    {
        "id": "PM-012",
        "date": "2026-10-08 23:50",
        "service": "hdfs",
        "severity": "P1",
        "runbook": "RB-02",
        "title": "Configuration rollout set replication factor to 1",
        "summary": "A configuration rollout changed dfs.replication from 3 to 1 "
        "by mistake. New files were written with a single replica for 9 hours.",
        "impact": "37,000 new blocks had only one copy. When DataNode dn-03 "
        "rebooted, 210 of them were unavailable until it came back.",
        "detection": "IncidentIQ's block detector flagged blocks missing their "
        "usual replication messages, then 'BlockInfo not found' rose.",
        "evidence": [
            (
                "Unexpected error trying to delete block <*>. BlockInfo not found "
                "in volumeMap."
            ),
            "PendingReplicationMonitor timed out block <*>",
        ],
        "mitigation": "the configuration change was rolled back",
        "root_cause": "A template variable for a test cluster was applied to "
        "production. The rollout had no check on replication settings.",
        "resolution": "After the rollback, all files written in those 9 hours "
        "were set to replication factor 3.",
        "action_items": [
            (
                "Add an automatic check that refuses dfs.replication below 3 in "
                "production."
            ),
            "Separate test and production configuration templates.",
        ],
        "lessons": "Rolling back first and investigating second limited the damage.",
        "minutes": (530, 545, 620),
    },
    {
        "id": "PM-013",
        "date": "2026-01-05 04:22",
        "service": "ssh",
        "severity": "P2",
        "runbook": "RB-05",
        "title": "Brute-force attack on root from a botnet",
        "summary": "The SSH gateway received 38,000 failed root logins in 90 "
        "minutes from 640 addresses. No login succeeded.",
        "impact": "No access was gained. The gateway's CPU was high and real "
        "users' logins were slow.",
        "detection": "IncidentIQ raised a P2 incident when 'Failed password for "
        "root' rose to 50 times its usual count.",
        "evidence": [
            "Failed password for root from <*> port <*> ssh2",
            (
                "pam_unix(sshd:auth): authentication failure; logname= uid=0 "
                "euid=0 tty=ssh ruser= rhost=<*> user=root"
            ),
            "Disconnecting: Too many authentication failures for root [preauth]",
        ],
        "mitigation": "the 50 busiest addresses blocked at the firewall",
        "root_cause": "Password login and direct root login were enabled, and "
        "no tool blocked repeated failures.",
        "resolution": "Password login and root login were disabled; fail2ban "
        "was installed.",
        "action_items": [
            "Keep PasswordAuthentication no and PermitRootLogin no on all hosts.",
            "Monitor fail2ban bans per hour.",
        ],
        "lessons": "Checking for 'Accepted password' from the attacking "
        "addresses first answered the most important question quickly.",
        "minutes": (7, 30, 95),
    },
    {
        "id": "PM-014",
        "date": "2026-02-17 21:10",
        "service": "ssh",
        "severity": "P1",
        "runbook": "RB-05",
        "title": "Successful login after password guessing on a test account",
        "summary": "After 4,100 failed attempts, an attacker logged in to the "
        "forgotten account 'test', which had a weak password.",
        "impact": "The attacker had a shell on one build server for about 20 minutes "
        "and started a cryptocurrency miner. No other host was reached.",
        "detection": "IncidentIQ raised the failed-password incident; the "
        "engineer then found 'Accepted password for test' from the same address.",
        "evidence": [
            "Failed password for invalid user <*> from <*> port <*> ssh2",
            "Failed password for test from <*> port <*> ssh2",
            "Accepted password for test from <*> port <*> ssh2",
        ],
        "mitigation": "account 'test' locked, sessions killed, host isolated",
        "root_cause": "A test account created years ago still existed, with "
        "password login allowed and a dictionary password.",
        "resolution": "The build server was rebuilt from a clean image. All "
        "unused accounts on every host were removed.",
        "action_items": [
            "Review and remove unused accounts every quarter.",
            (
                "Alert on any successful login that follows failed logins from the "
                "same address."
            ),
        ],
        "lessons": "A success after many failures must be treated as a "
        "compromise until proven otherwise.",
        "minutes": (9, 25, 400),
    },
    {
        "id": "PM-015",
        "date": "2026-03-30 12:00",
        "service": "ssh",
        "severity": "P3",
        "runbook": "RB-06",
        "title": "Port scanner flood of bad protocol identifications",
        "summary": "A scanner opened about 9,000 connections to port 22 in one "
        "hour, sending HTTP requests instead of SSH.",
        "impact": "None beyond noisy logs.",
        "detection": "IncidentIQ raised a P3 incident for 'Bad protocol version "
        "identification' and 'Did not receive identification string'.",
        "evidence": [
            "Bad protocol version identification <*> from <*> port <*>",
            "Did not receive identification string from <*>",
        ],
        "mitigation": "connections to port 22 rate-limited at the firewall",
        "root_cause": "Internet-wide scanning; the server accepted SSH from any "
        "address.",
        "resolution": "SSH was limited to the VPN and office address ranges.",
        "action_items": [
            "Allow SSH only from known address ranges.",
        ],
        "lessons": "Protocol errors without failed passwords are low risk.",
        "minutes": (4, 20, 60),
    },
    {
        "id": "PM-016",
        "date": "2026-05-17 01:00",
        "service": "ssh",
        "severity": "P3",
        "runbook": "RB-06",
        "title": "Internal JSch backup script failing authentication",
        "summary": "A nightly backup script using the Java JSch library kept "
        "failing to log in after its SSH key was rotated.",
        "impact": "Backups of two servers were missing for three nights.",
        "detection": "IncidentIQ raised a P3 incident 15 minutes after the first "
        "'JSchException: Auth fail' line, but P3 incidents were not reviewed "
        "until the third morning.",
        "evidence": [
            (
                "error: Received disconnect from <*>: 3: "
                "com.jcraft.jsch.JSchException: Auth fail [preauth]"
            ),
        ],
        "mitigation": "a manual backup was taken the same morning",
        "root_cause": "The key rotation updated the servers but not the backup "
        "script's configuration.",
        "resolution": "The script was given the new key and the backups ran again.",
        "action_items": [
            "List every consumer of a key before rotating it.",
            "Alert when a backup job fails twice in a row.",
        ],
        "lessons": "Repeated auth failures from an internal address usually mean "
        "a broken tool, not an attacker. P3 incidents still need a daily look.",
        "minutes": (15, 3240, 3300),
    },
    {
        "id": "PM-017",
        "date": "2026-06-24 15:25",
        "service": "ssh",
        "severity": "P2",
        "runbook": "RB-05",
        "title": "fail2ban stopped after an operating-system update",
        "summary": "An operating-system update disabled the fail2ban service. "
        "The next password-guessing attack was not blocked automatically.",
        "impact": "No login succeeded, because password login was off. Logs "
        "grew by 300 MB in 45 minutes.",
        "detection": "IncidentIQ raised a P2 incident when 'Invalid user' and "
        "'Failed password for invalid user' rose sharply.",
        "evidence": [
            "Invalid user <*> from <*>",
            "input_userauth_request: invalid user <*> [preauth]",
            "Failed password for invalid user <*> from <*> port <*> ssh2",
        ],
        "mitigation": "fail2ban restarted and enabled at boot",
        "root_cause": "The update replaced the fail2ban unit file and left the "
        "service disabled.",
        "resolution": "fail2ban was re-enabled, and a check was added after every "
        "update.",
        "action_items": [
            "Monitor that fail2ban is running on every host.",
            "Add a post-update checklist for security services.",
        ],
        "lessons": "Keys-only login is what kept this attack harmless.",
        "minutes": (11, 20, 45),
    },
    {
        "id": "PM-018",
        "date": "2026-08-03 07:55",
        "service": "ssh",
        "severity": "P4",
        "runbook": "RB-06",
        "title": "Reverse DNS warnings after an internet provider change",
        "summary": "After the office changed internet provider, every SSH login "
        "from the office logged 'POSSIBLE BREAK-IN ATTEMPT'.",
        "impact": "None; the warnings only meant the reverse DNS lookup failed.",
        "detection": "IncidentIQ raised a P4 incident for the 'reverse mapping "
        "checking getaddrinfo' template.",
        "evidence": [
            (
                "reverse mapping checking getaddrinfo for <*> failed - POSSIBLE "
                "BREAK-IN ATTEMPT!"
            ),
        ],
        "mitigation": "none needed",
        "root_cause": "The new provider had not created reverse DNS (PTR) "
        "records for the office addresses.",
        "resolution": "The provider added the PTR records, and the warnings stopped.",
        "action_items": [
            "Include reverse DNS in the checklist for network changes.",
        ],
        "lessons": "'POSSIBLE BREAK-IN ATTEMPT' sounds alarming but is a DNS "
        "warning; check for failed or successful logins instead.",
        "minutes": (5, 5, 2880),
    },
    {
        "id": "PM-019",
        "date": "2026-09-14 18:05",
        "service": "ssh",
        "severity": "P2",
        "runbook": "RB-07",
        "title": "auth.log not collected after a log rotation change",
        "summary": "A change to log rotation renamed the active SSH log, and the "
        "collector kept reading the old file. No SSH logs arrived for two days.",
        "impact": "Two days without SSH monitoring on the gateway.",
        "detection": "An engineer saw that the SSH per-minute counts were zero "
        "for two days.",
        "evidence": [
            "(no lines: the SSH per-minute counts were zero for two days)",
        ],
        "mitigation": "the collector pointed at the new file name and restarted",
        "root_cause": "The rotation change was not tested with the log collector.",
        "resolution": "The collector now follows the file by name, and the two "
        "missing days were loaded from the host.",
        "action_items": [
            "Alert when a service sends no logs for 15 minutes.",
            "Test log rotation changes with the collector before release.",
        ],
        "lessons": "Silence from a busy service should itself be an alert.",
        "minutes": (2880, 2900, 2960),
    },
    {
        "id": "PM-020",
        "date": "2026-11-02 01:30",
        "service": "ssh",
        "severity": "P2",
        "runbook": "RB-05",
        "title": "Credential stuffing with real employee user names",
        "summary": "An attacker tried passwords for 120 real employee user "
        "names, taken from a leaked list. No login succeeded.",
        "impact": "None, because all employee accounts use keys only.",
        "detection": "IncidentIQ raised a P2 incident when 'Failed password for' "
        "rose with real user names instead of random ones.",
        "evidence": [
            "Failed password for <*> from <*> port <*> ssh2",
            "message repeated <*> times: [ Failed password for <*> ]",
        ],
        "mitigation": "attacking addresses blocked; affected users informed",
        "root_cause": "Employee user names had leaked through a third-party breach.",
        "resolution": "SSH was moved behind the VPN, which requires two-factor login.",
        "action_items": [
            "Require the VPN with two-factor login for all SSH access.",
            "Tell users when their user names appear in a known leak.",
        ],
        "lessons": "Real user names in failed logins mean a targeted attack and "
        "deserve a higher priority than random names.",
        "minutes": (6, 18, 120),
    },
]


def clock(start: datetime, minutes: int) -> str:
    """Time of day (and the date if it is another day) after some minutes."""
    moment = start + timedelta(minutes=minutes)
    if moment.date() == start.date():
        return moment.strftime("%H:%M")
    return moment.strftime("%Y-%m-%d %H:%M")


def render(incident: dict) -> str:
    """One postmortem as Markdown, with metadata at the top for retrieval."""
    start = datetime.strptime(incident["date"], "%Y-%m-%d %H:%M")
    detect, mitigate, resolve = incident["minutes"]
    evidence = "\n".join(f"- `{line}`" for line in incident["evidence"])
    actions = "\n".join(f"- {item}" for item in incident["action_items"])
    return f"""---
id: {incident["id"]}
type: postmortem
service: {incident["service"]}
severity: {incident["severity"]}
date: {start:%Y-%m-%d}
runbook: {incident["runbook"]}
title: {incident["title"]}
---

# {incident["id"]}: {incident["title"]}

> Synthetic postmortem written for the IncidentIQ project.

## Summary

{incident["summary"]}

## Impact

{incident["impact"]} Duration: {resolve} minutes. Severity: {incident["severity"]}.

## Detection

{incident["detection"]}

Log evidence:

{evidence}

## Timeline (UTC)

- {start:%Y-%m-%d %H:%M}: the problem starts.
- {clock(start, detect)}: the incident is detected.
- {clock(start, mitigate)}: mitigation in place: {incident["mitigation"]}.
- {clock(start, resolve)}: resolved.

## Root cause

{incident["root_cause"]}

## Resolution

{incident["resolution"]} Runbook used: {incident["runbook"]}.

## Action items

{actions}

## Lessons learned

{incident["lessons"]}
"""


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    for incident in INCIDENTS:
        path = OUTPUT_DIR / f"{incident['id']}.md"
        path.write_text(render(incident), encoding="utf-8")
    print(f"Wrote {len(INCIDENTS)} postmortems to {OUTPUT_DIR}/")


if __name__ == "__main__":
    main()
