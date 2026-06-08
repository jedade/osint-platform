"""Repositories — pure data access. NO business rules here."""

from iam_service.repositories.audit_logs import AuditLogRepository
from iam_service.repositories.invitations import InvitationRepository
from iam_service.repositories.memberships import MembershipRepository
from iam_service.repositories.organizations import OrganizationRepository
from iam_service.repositories.outbox import OutboxRepository
from iam_service.repositories.permissions import PermissionRepository
from iam_service.repositories.processed_events import ProcessedEventRepository
from iam_service.repositories.roles import RoleRepository
from iam_service.repositories.users import UserRepository

__all__ = [
    "AuditLogRepository",
    "InvitationRepository",
    "MembershipRepository",
    "OrganizationRepository",
    "OutboxRepository",
    "PermissionRepository",
    "ProcessedEventRepository",
    "RoleRepository",
    "UserRepository",
]
