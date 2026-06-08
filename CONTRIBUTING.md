# Contributing

Thanks for considering a contribution.

## Ground rules

1. **Security-first** — every change is reviewed against [ASVS 5.0 L2](docs/COMPLIANCE.md), NIST 800-63B-4 (auth changes), and OWASP API Top 10 (API changes).
2. **No custom crypto** — use `cryptography`, `passlib`, `PyJWT`.
3. **Tests required** — unit + integration + security regression for any auth/authz change.
4. **No mock for security tests** — auth/session tests run against a real Postgres + Redis (testcontainers).
5. **DCO sign-off** — every commit must be signed: `git commit -s`.

## Dev setup

```bash
# Install uv (https://github.com/astral-sh/uv)
curl -LsSf https://astral.sh/uv/install.sh | sh

# Bootstrap workspace
uv sync

# Install pre-commit hooks
uv run pre-commit install
uv run pre-commit install --hook-type commit-msg

# Boot dev stack
make up
```

## Pull request checklist

- [ ] Branch follows `<type>/<scope>/<slug>` (e.g., `feat/auth/mfa-email`)
- [ ] Commit messages follow [Conventional Commits](https://www.conventionalcommits.org)
- [ ] All pre-commit hooks pass (`uv run pre-commit run --all-files`)
- [ ] Tests added/updated and passing (`make test`)
- [ ] Security tests pass (`make test-security`)
- [ ] If touching auth: ASVS/NIST traceability updated in [docs/COMPLIANCE.md](docs/COMPLIANCE.md)
- [ ] If touching API: OpenAPI re-exported (`make export-openapi`)
- [ ] If new endpoint: Bruno collection updated
- [ ] No secrets in code, logs, or test fixtures (`gitleaks` clean)
- [ ] DCO sign-off present on all commits

## Code style

- **Python**: ruff (format + lint), mypy strict, max line 100
- **SQL**: lowercase keywords, snake_case identifiers
- **Bash**: shellcheck clean, `set -euo pipefail`
- **YAML**: 2-space indent

## Commit message format

```
<type>(<scope>): <subject>

<body>

Refs: CWE-XXX, OWASP-API-X  (for security-relevant commits)
Signed-off-by: Your Name <you@example.com>
```

Types: `feat`, `fix`, `refactor`, `test`, `docs`, `chore`, `security`, `perf`.

## Reporting security issues

See [SECURITY.md](SECURITY.md). **Do not file public issues for security bugs.**
