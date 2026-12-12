---
id: RB-05
type: runbook
service: ssh
title: SSH brute-force login attempts
---

# SSH brute-force login attempts

Use this runbook when a server receives a large number of failed SSH logins in a short time. This is almost always automated password guessing from the internet.

## Symptoms

- `Failed password for root from <*> port <*> ssh2` or `Failed password for invalid user <*> from <*> port <*> ssh2` jumps far above its usual count.
- `Invalid user <*> from <*>` and `input_userauth_request: invalid user <*> [preauth]` rise at the same time.
- `pam_unix(sshd:auth): authentication failure; ... rhost=<*>` and `Disconnecting: Too many authentication failures for <*> [preauth]`.
- `message repeated <*> times: [ Failed password for <*> ]`.

## Likely causes

- Bots scanning the internet and trying common user names (root, admin, test, oracle) and passwords.
- A single attacker trying many passwords for one account.
- Rarely, a real user or script with a wrong password, retrying in a loop.

## Diagnose

1. In IncidentIQ, open the incident and note the window and the templates.
2. Count failures per source address: `grep "Failed password" /var/log/auth.log | grep -oE "from [0-9.]+" | sort | uniq -c | sort -rn | head`.
3. Check whether any login succeeded from the same addresses: `grep "Accepted" /var/log/auth.log`. A success after many failures means the account may be compromised.
4. Check which user names were tried: real accounts are more worrying than random names.

## Mitigate

- Block the top source addresses at the firewall, or let fail2ban block them automatically.
- If a real account was targeted, lock it until its password is changed.

## Fix

- Disable password login for SSH and use keys only (`PasswordAuthentication no` in `sshd_config`), then reload sshd.
- Disable direct root login (`PermitRootLogin no`).
- Install or tune fail2ban so repeated failures are blocked within minutes (IncidentIQ action type `other`).

## Verify

- Failed-password lines drop back to their usual level.
- No `Accepted password` lines from the attacking addresses.

## Escalate

- Escalate to the security team at once (P1) if any login succeeded from an attacking address.
