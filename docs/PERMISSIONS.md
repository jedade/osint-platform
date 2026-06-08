# Permissions & RBAC

> Phase 2 ships the seeded permission catalog. This doc is the source of truth
> for the design.

## Model

Three orthogonal scopes:

1. **Platform admin** (`is_platform_admin = true` on `users`):
   bypasses per-permission checks. Granted only via seed script with full audit
   trail. Cannot be granted via API.

2. **Organization role** (`organization_memberships.role_id`):
   one role per (user, org). Roles aggregate permissions. Built-in roles below.

3. **Team membership** (`team_memberships`):
   teams are scoping sets within an org (e.g. "Red team", "Auditors"). Team
   membership doesn't grant permissions on its own — it scopes which resources
   the user sees inside the org.

## Built-in roles

| Role slug | Description | Default permissions |
|---|---|---|
| `owner` | Creator of the org. Cannot be removed if last owner. | all `*` (within org) |
| `admin` | Org admin minus billing/destruction. | most things except `org:delete`, `org:billing:manage` |
| `analyst` | Day-to-day OSINT user. | `scans:*`, `reports:*`, `assets:read` |
| `auditor` | Read-only, including audit logs. | `*:read`, `audit:read` |
| `member` | Limited contributor. | `scans:read`, `reports:read` |

Custom roles (Phase 2+) can be created per-org.

## Permission catalog (Phase 1 seed)

Format: `<resource>:<action>` (snake_case).

### Identity & access
- `users:read` — list/view users in the org
- `users:invite` — send invitations
- `users:remove` — remove a member
- `roles:read` — list roles
- `roles:assign` — change a member's role
- `roles:manage` — create/edit custom roles

### Organization
- `org:read` — view org profile
- `org:update` — edit org profile
- `org:delete` — delete the org (requires re-auth + owner)
- `org:billing:read` — view billing
- `org:billing:manage` — manage billing (Phase 2+ Stripe)
- `org:assets:read` — view monitored assets
- `org:assets:manage` — add/remove monitored assets

### Audit & security
- `audit:read` — read audit logs
- `security:read` — view security events
- `security:manage` — manage security policies (e.g. enforce MFA)

### Future (Phase 2+ — OSINT)
- `scans:create`, `scans:read`, `scans:cancel`, `scans:delete`
- `reports:create`, `reports:read`, `reports:share`, `reports:delete`
- `findings:read`, `findings:annotate`, `findings:resolve`

## Checking permissions in code

```python
from osint_common.authz import assert_permission

async def update_org(org_id: UUID, ctx: AuthContext = Depends(current_user)):
    assert_org_member(ctx, org_id)        # API1 BOLA
    assert_permission(ctx, "org:update")  # API5 BFLA
    ...
```

### Sensitive actions (NIST §7.2 re-auth)

```python
async def delete_org(org_id: UUID, ctx: AuthContext = Depends(current_user)):
    assert_org_member(ctx, org_id)
    assert_permission(ctx, "org:delete")
    assert_recent_full_auth(ctx, max_age_hours=12)
    ...
```

### Step-up to AAL2

```python
async def manage_security_policy(...):
    assert_aal_sufficient(ctx, AAL.AAL2)
```

## BOPLA — field-level access

Same permission can return different shapes:

| Caller | DTO returned |
|---|---|
| Anyone in same org | `UserPublicDTO` (id, full_name, avatar) |
| The user themselves | `UserSelfDTO` (+ email, phone, locale, timezone) |
| Platform admin | `UserAdminDTO` (+ status, deleted_at, is_platform_admin) |

Services choose the DTO based on `ctx.user_id == requested_user_id` and
`ctx.is_platform_admin`.

## Anti-mass-assignment

Every PATCH/PUT input is a DTO with `extra='forbid'` listing ONLY the
user-modifiable fields. Even if a client sends `is_platform_admin=true`, it's
rejected with 422.
