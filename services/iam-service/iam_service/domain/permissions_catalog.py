"""Closed catalogue of permission slugs + the seed configuration for system roles.

This is the single source of truth — `scripts/seed_permissions.py` and
`scripts/seed_roles.py` read from here so adding a permission requires only
one edit.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class PermissionDef:
    slug: str
    category: str
    description: str


# ---------------------------------------------------------------------------
# Catalogue
# ---------------------------------------------------------------------------
PERMISSIONS: tuple[PermissionDef, ...] = (
    # Users
    PermissionDef("users:read",      "users", "List and view members of the organization."),
    PermissionDef("users:invite",    "users", "Send invitations to join the organization."),
    PermissionDef("users:remove",    "users", "Remove members from the organization."),

    # Roles
    PermissionDef("roles:read",      "roles", "List the roles available in the organization."),
    PermissionDef("roles:assign",    "roles", "Change a member's role."),
    PermissionDef("roles:manage",    "roles", "Create / edit / delete custom roles."),

    # Organization
    PermissionDef("org:read",        "org", "View the organization profile."),
    PermissionDef("org:update",      "org", "Edit the organization profile."),
    PermissionDef("org:delete",      "org", "Delete the organization (requires re-auth)."),

    # Billing (Phase 2+)
    PermissionDef("org:billing:read",   "billing", "View invoices and current plan."),
    PermissionDef("org:billing:manage", "billing", "Change the plan and update payment methods."),

    # Assets (Phase 5 — OSINT)
    PermissionDef("org:assets:read",   "assets", "View monitored assets (domains, IPs, ASNs, socials)."),
    PermissionDef("org:assets:manage", "assets", "Add, edit, remove monitored assets."),

    # Audit & security
    PermissionDef("audit:read",        "audit", "Read the audit log of the organization."),
    PermissionDef("security:read",     "security", "View security events."),
    PermissionDef("security:manage",   "security", "Manage security policies (e.g. enforce MFA)."),

    # OSINT (Phase 5 placeholder, seeded but unused until then)
    PermissionDef("scans:create",      "scans", "Launch new OSINT scans."),
    PermissionDef("scans:read",        "scans", "View scan results."),
    PermissionDef("scans:cancel",      "scans", "Cancel a running scan."),
    PermissionDef("scans:delete",      "scans", "Delete a scan."),
    PermissionDef("reports:create",    "reports", "Create reports from scan findings."),
    PermissionDef("reports:read",      "reports", "Read existing reports."),
    PermissionDef("reports:share",     "reports", "Share reports with people outside the org."),
    PermissionDef("reports:delete",    "reports", "Delete reports."),
)


# ---------------------------------------------------------------------------
# System roles
# ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class RoleDef:
    slug: str
    name: str
    description: str
    permissions: tuple[str, ...]


_ALL_PERMS = tuple(p.slug for p in PERMISSIONS)
_READ_ONLY = tuple(p.slug for p in PERMISSIONS if p.slug.endswith(":read")) + ("audit:read",)

ROLES: tuple[RoleDef, ...] = (
    RoleDef(
        slug="owner",
        name="Owner",
        description="Full control over the organization. Cannot be removed if last owner.",
        permissions=_ALL_PERMS,
    ),
    RoleDef(
        slug="admin",
        name="Administrator",
        description="Org admin: everything except destruction and billing management.",
        permissions=tuple(p for p in _ALL_PERMS if p not in {"org:delete", "org:billing:manage"}),
    ),
    RoleDef(
        slug="analyst",
        name="Analyst",
        description="Day-to-day OSINT user.",
        permissions=(
            "org:read",
            "org:assets:read",
            "users:read",
            "scans:create", "scans:read", "scans:cancel",
            "reports:create", "reports:read", "reports:share",
        ),
    ),
    RoleDef(
        slug="auditor",
        name="Auditor",
        description="Read-only across the whole organization, including audit logs.",
        permissions=_READ_ONLY,
    ),
    RoleDef(
        slug="member",
        name="Member",
        description="Limited contributor.",
        permissions=("org:read", "scans:read", "reports:read"),
    ),
)
