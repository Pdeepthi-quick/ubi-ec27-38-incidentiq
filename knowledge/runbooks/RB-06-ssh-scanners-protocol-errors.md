---
id: RB-06
type: runbook
service: ssh
title: SSH scanners and protocol errors
---

# SSH scanners and protocol errors

Use this runbook when the SSH server logs many broken or strange connections that never reach a login prompt. These come from port scanners and badly configured clients, and are usually low risk.

## Symptoms

- `Bad protocol version identification <*> from <*> port <*>`
- `Did not receive identification string from <*>`
- `reverse mapping checking getaddrinfo for <*> failed - POSSIBLE BREAK-IN ATTEMPT!`
- `Received disconnect from <*>: 11: Bye Bye [preauth]` and `Connection closed by <*> [preauth]`
- `error: Received disconnect from <*>: 3: com.jcraft.jsch.JSchException: Auth fail [preauth]`

## Likely causes

- Port scanners that connect, read the SSH banner and leave.
- Clients that speak another protocol (HTTP, TLS) to port 22.
- Automated tools (for example Java JSch based scripts) with a wrong key or password.
- Reverse DNS records missing for the client's address; "POSSIBLE BREAK-IN ATTEMPT" only means the DNS lookup did not match, not that an attack succeeded.

## Diagnose

1. Check whether these lines come with failed passwords. If yes, follow RB-05 (SSH brute-force login attempts).
2. Count connections per source address, as in RB-05.
3. For JSch "Auth fail" errors, find the internal script or service that uses JSch and check its credentials.

## Mitigate

- Rate-limit new connections to port 22 at the firewall.
- Block addresses that open hundreds of connections per minute.

## Fix

- Move SSH behind a VPN or allow it only from known address ranges.
- Fix the credentials of internal tools that cause JSch auth failures (IncidentIQ action type `other`).

## Verify

- The protocol-error templates return to their usual count.

## Escalate

- Escalate only if successful logins appear from the same addresses.
