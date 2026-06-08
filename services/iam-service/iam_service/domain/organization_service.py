"""Organization CRUD orchestration (with audit)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from osint_common.errors import ConflictError, NotFoundError

from iam_service.db.models import Organization
from iam_service.domain.audit_service import AuditService
from iam_service.domain.slugger import make_slug, with_suffix
from iam_service.repositories.organizations import OrganizationRepository


@dataclass(slots=True)
class OrganizationService:
    orgs: OrganizationRepository
    audit: AuditService

    async def get(self, org_id: UUID) -> Organization:
        row = await self.orgs.get(org_id)
        if row is None or row.deleted_at is not None:
            raise NotFoundError("organization", org_id)
        return row

    async def create(
        self,
        *,
        name: str,
        org_type: str,
        actor_user_id: UUID,
        ip: str | None,
        user_agent: str | None,
        **profile: Any,
    ) -> Organization:
        slug = make_slug(name)
        if await self.orgs.get_by_slug(slug) is not None:
            slug = with_suffix(slug)
        org = await self.orgs.create(name=name, slug=slug, org_type=org_type, **profile)
        await self.audit.record(
            action="organization.created",
            organization_id=org.id,
            actor_user_id=actor_user_id,
            target_type="organization",
            target_id=str(org.id),
            metadata={"name": name, "type": org_type},
            ip=ip,
            user_agent=user_agent,
        )
        return org

    async def update(
        self,
        *,
        org_id: UUID,
        patch: dict[str, Any],
        actor_user_id: UUID,
        ip: str | None,
        user_agent: str | None,
    ) -> Organization:
        org = await self.get(org_id)
        if "slug" in patch and patch["slug"] and patch["slug"] != org.slug:
            existing = await self.orgs.get_by_slug(patch["slug"])
            if existing is not None and existing.id != org.id:
                raise ConflictError("slug already taken")
        updated = await self.orgs.update(org_id, patch=patch)
        assert updated is not None
        await self.audit.record(
            action="organization.updated",
            organization_id=org_id,
            actor_user_id=actor_user_id,
            target_type="organization",
            target_id=str(org_id),
            metadata={"changed_keys": list(patch.keys())},
            ip=ip,
            user_agent=user_agent,
        )
        return updated

    async def delete(
        self,
        *,
        org_id: UUID,
        actor_user_id: UUID,
        ip: str | None,
        user_agent: str | None,
    ) -> None:
        org = await self.get(org_id)
        await self.orgs.soft_delete(org_id)
        await self.audit.record(
            action="organization.deleted",
            organization_id=org_id,
            actor_user_id=actor_user_id,
            target_type="organization",
            target_id=str(org_id),
            metadata={"name": org.name},
            severity="warning",
            ip=ip,
            user_agent=user_agent,
        )
