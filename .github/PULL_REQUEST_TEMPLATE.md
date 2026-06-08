<!--
PR title: follow Conventional Commits, e.g.
  feat(auth): add MFA email challenge
  fix(api-gateway): reject JWT with alg=none
  security(iam): patch BOLA on /orgs/{id}/assets/{id}
-->

## Summary
<!-- 1-3 sentences: WHAT changed and WHY. Not how. -->

## Type of change
- [ ] Bug fix (non-breaking)
- [ ] New feature (non-breaking)
- [ ] Breaking change
- [ ] Refactor (no behavior change)
- [ ] Documentation
- [ ] **Security** — affects authn / authz / crypto / data handling

## Security impact
<!-- Mandatory for security PRs. -->

- ASVS controls touched: <!-- e.g., V6.2.4, V8.3.2 -->
- NIST 800-63B-4 sections touched: <!-- e.g., §5.2.2, §7.2 -->
- OWASP API Top 10 risks addressed: <!-- e.g., API1 BOLA, API7 SSRF -->
- CWE refs: <!-- e.g., CWE-918 SSRF -->
- Threat model updated: yes / no / N/A

## Test plan
- [ ] Unit tests added/updated
- [ ] Integration tests added/updated
- [ ] Security regression test added (for any security PR)
- [ ] Manual test steps documented below

```
1.
2.
3.
```

## Checklist
- [ ] Pre-commit hooks pass (`uv run pre-commit run --all-files`)
- [ ] Tests pass (`make test`)
- [ ] Security scans clean (`make security-scan`)
- [ ] OpenAPI re-exported if endpoints changed (`make export-openapi`)
- [ ] Bruno collection updated if endpoints changed
- [ ] `docs/COMPLIANCE.md` updated if compliance posture changed
- [ ] No secrets, passwords, tokens, or PII in code/tests/logs
- [ ] All commits signed off (DCO: `git commit -s`)

## Related
<!-- Link issues, RFCs, threat-model docs. -->
- Closes #
- Refs #
