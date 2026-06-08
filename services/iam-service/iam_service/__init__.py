"""OSINT Platform — iam-service.

Owns: users (profiles), organizations, memberships, roles & permissions,
invitations, audit logs.

Multi-tenant invariant: every domain row carries `organization_id`, and every
read enforces ownership (API1 BOLA).
"""

__version__ = "0.1.0"
