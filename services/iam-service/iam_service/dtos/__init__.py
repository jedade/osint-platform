"""DTOs. Every model is `extra='forbid'` (anti-mass-assignment — API3).

BOPLA — Broken Object Property Level Authorization:
- `UserPublicDTO` — visible to anyone in the same org.
- `UserSelfDTO` — extends Public; visible to the user themselves.
- `UserAdminDTO` — extends Self; visible only to platform admins.

The choice of which DTO to return is made server-side (api/users.py).
"""

from iam_service.dtos.audit import AuditLogDTO
from iam_service.dtos.invitation import (
    InvitationAcceptRequest,
    InvitationCreateRequest,
    InvitationDTO,
)
from iam_service.dtos.membership import MembershipDTO, RoleAssignRequest
from iam_service.dtos.organization import (
    OrganizationCreateRequest,
    OrganizationDTO,
    OrganizationUpdateRequest,
)
from iam_service.dtos.role import PermissionDTO, RoleDTO
from iam_service.dtos.user import UserAdminDTO, UserPublicDTO, UserSelfDTO, UserUpdateRequest

__all__ = [
    "AuditLogDTO",
    "InvitationAcceptRequest",
    "InvitationCreateRequest",
    "InvitationDTO",
    "MembershipDTO",
    "OrganizationCreateRequest",
    "OrganizationDTO",
    "OrganizationUpdateRequest",
    "PermissionDTO",
    "RoleAssignRequest",
    "RoleDTO",
    "UserAdminDTO",
    "UserPublicDTO",
    "UserSelfDTO",
    "UserUpdateRequest",
]
