# Incident response runbook

## Severity matrix

| Sev | Examples | Initial response |
|---|---|---|
| **SEV1** | Active data exfiltration, full RCE, mass account compromise | Page on-call immediately; declare incident on Slack `#incident`; freeze deploys |
| **SEV2** | Privilege escalation, single-tenant data leak, working SSRF, broken auth in production | Page on-call within 1h; declare incident |
| **SEV3** | Security-relevant bug without confirmed exploit, important misconfig | File ticket, fix within 7 days |
| **SEV4** | Hardening gap, minor info disclosure (e.g. version banner) | Backlog |

## On-call playbook

### Step 1 — Triage (first 15 min)
1. Confirm the incident is real (reproduce or get a second pair of eyes).
2. Determine scope: which orgs/users affected? what data? what timeframe?
3. Set severity. Update Slack `#incident` channel.
4. Start an incident doc (one per incident — keep all communication there).

### Step 2 — Contain (first 60 min)
Choose the most-disruptive-acceptable action that stops the bleeding:
- Compromised JWT key → `make rotate-jwt-keys` (forces full re-login fleet-wide).
- Compromised inter-service HMAC → rotate secret, restart services.
- Compromised admin account → revoke ALL their sessions and refresh tokens; lock account.
- Active exploitation of an endpoint → temporarily block the route at Caddy.
- Data-exfil in progress → block the source IP / API key, then disable the user.

### Step 3 — Eradicate
1. Find root cause (don't stop at "we rolled back").
2. Patch in code + tests for the regression.
3. Re-deploy via standard pipeline (do NOT skip CI).

### Step 4 — Recover
1. Confirm patched build is healthy.
2. Force re-login if creds may have been exposed.
3. Re-enable any blocked routes.

### Step 5 — Post-mortem
Within 5 business days, publish a blameless post-mortem covering:
- Timeline (with timestamps).
- Detection method (how did we find out?).
- Impact (orgs, users, data).
- Root cause(s).
- Action items (with owners and dates).
- What worked / what didn't / what we'd do differently.

## Common runbooks

### Suspicious refresh-token replay
- Symptom: family-revoke counter spiking in Prometheus.
- Action:
  ```sql
  UPDATE refresh_tokens SET revoked_at = NOW(), revoked_reason = 'incident:<id>'
  WHERE family_id IN (SELECT family_id FROM refresh_tokens WHERE token_hash = '<hash>');
  ```
- Force user re-auth.
- Investigate device fingerprint history.

### Audit-log chain break
- Daily integrity job alerts.
- Action:
  ```bash
  uv run python -m scripts.audit_chain_verify --org <org_id> --since <date>
  ```
- If break is real (not a job restart artifact): SEV1, suspect insider/RCE.

### MFA bypass attempt
- Symptom: `auth.mfa_failed` rate > baseline.
- Action: identify the user(s); examine `login_attempts.ip_address` for new ASNs.
- If consistent attacker: lock account; alert user.

### SSRF block hit
- Symptom: `SSRF_BLOCKED` log entries.
- Action: check the URL; if attacker-controlled input, identify the endpoint
  that accepted it and verify the validator was applied.

## Contacts

| Role | Channel |
|---|---|
| Security lead | `@security-lead` (Slack) |
| On-call (24/7) | PagerDuty schedule `osint-oncall` |
| Legal / DPO | dpo@osint-platform.com |
| Press / comms | (escalate via security lead first) |

## Disclosure

For incidents that affect users, the security lead drafts:
1. Internal incident report (this template).
2. Customer-facing notification (within GDPR 72h if PII involved).
3. Public post-mortem (if appropriate — coordinate with comms).
