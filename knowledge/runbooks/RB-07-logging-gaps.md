---
id: RB-07
type: runbook
service: all
title: Logging gaps (no logs from a service)
---

# Logging gaps (no logs from a service)

Use this runbook when a service stops sending logs for a period. A gap is not "everything is fine": problems that happen during a gap cannot be detected.

## Symptoms

- The dashboard or the per-minute counts show minutes or days with no lines at all for a service.
- Log volume drops to almost zero and then comes back suddenly.

## Likely causes

- The log shipper or collector on the host stopped or crashed.
- The disk holding the logs filled up, so the service could not write.
- Log rotation misconfigured, so lines went to a file that is not collected.
- The host itself was down (planned maintenance or an outage).

## Diagnose

1. Find the exact start and end of the gap in the per-minute counts.
2. Check whether the host was up: monitoring, uptime, or the last boot time (`uptime`, `last reboot`).
3. Check the log shipper's status and its own logs on the host.
4. Check free disk space on the log partition (`df -h /var/log`).

## Mitigate

- Restart the log shipper (IncidentIQ action type `restart_service`) and confirm lines arrive again.
- Free disk space if the log partition is full.

## Fix

- Add an alert for "no logs from a service for 15 minutes", so gaps are noticed while they happen.
- Fix log rotation so the collected file is always the active one.

## Verify

- New lines arrive every minute, and the gap does not grow.

## Escalate

- Escalate if the gap overlaps a known incident, because evidence for that incident may be missing.
