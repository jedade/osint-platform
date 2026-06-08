# Testing strategy

## Pyramid

```
              ┌──────────────────┐
              │   Compliance     │  ASVS / NIST / OWASP assertions
              │   ~ 20 tests     │
              └──────────────────┘
            ┌────────────────────┐
            │      E2E           │  full stack via docker compose
            │    ~ 30 tests      │
            └────────────────────┘
          ┌──────────────────────┐
          │     Security         │  BOLA / BOPLA / SSRF / injection
          │    ~ 80 tests        │
          └──────────────────────┘
        ┌──────────────────────────┐
        │     Integration          │  service + real Postgres + Redis
        │     ~ 200 tests          │
        └──────────────────────────┘
      ┌──────────────────────────────┐
      │            Unit              │  pure functions, no IO
      │         ~ 500 tests          │
      └──────────────────────────────┘
```

## Categories

### Unit (`@pytest` no marker)
- Pure functions.
- No DB, no network.
- Run on every save (`pytest-watch` recommended).

### Integration (`@pytest.mark.integration`)
- Real Postgres + Redis (testcontainers spins them per test session).
- Test repositories, services, event publication.
- **Never** mock the DB when testing auth, session, audit — past incidents
  proved that mocks hide migration / index / constraint bugs.

### Security (`@pytest.mark.security`)
- For EVERY endpoint:
  - BOLA: cross-org access → 404
  - BFLA: insufficient role → 403
  - BOPLA: mass-assignment with forbidden fields → 422 or silently ignored
  - Rate limit hit → 429
- SSRF tests against the SafeHTTPClient.
- Timing-safe checks (login vs. unknown email response time).
- JWT validation: refuse `alg=none`, HS256-with-public-key, expired, wrong aud.

### Compliance (`@pytest.mark.compliance`)
- Direct assertions against ASVS / NIST / OWASP requirements.
- File names map to the standard (`test_asvs_v6_auth.py`,
  `test_nist_800_63b.py`, `test_owasp_api_top10.py`).
- Each test docstring cites the section it verifies.

### E2E (`tests/e2e/`)
- Boot the full stack via docker compose.
- Drive Bruno scenarios or pytest-httpx flows.
- Run on PRs touching multiple services.

## Conventions

- File: `test_<unit_under_test>.py`.
- Class-per-feature when grouping fixtures; otherwise top-level functions.
- Use `pytest.mark.parametrize` for input matrices.
- Each security test must comment WHICH attack it prevents:
  ```python
  def test_cross_org_get_returns_404(...):
      """API1 BOLA — accessing another org's asset must NOT reveal existence."""
  ```

## Coverage target

| Layer | Coverage |
|---|---|
| `libs/osint-common` | ≥ 95% (it's leverage) |
| `services/*/domain` | ≥ 90% |
| `services/*/api` | ≥ 85% |
| `services/*/infrastructure` | ≥ 70% |

## Running

```bash
make test           # everything
make test-fast      # unit only — no docker
make test-security  # security regression
make test-compliance
```

## Mutation testing

Run before major releases:
```bash
uv run mutmut run --paths-to-mutate=libs/osint-common/osint_common
```

Target ≥ 70% killed mutants. Survivors are reviewed manually.
