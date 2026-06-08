"""Redis Streams consumer that drains `osint:events:user`.

Uses a consumer group so multiple iam-service replicas share the load. Each
message is processed by `UserProvisioningService.handle_user_registered`
inside a single DB transaction.

Failure modes:
- Domain-level failure (e.g. constraint violation): we leave the message
  unacked so it's retried on the next iteration. After N attempts, we move
  it to a DLQ stream (Phase 5+).
- Redis disconnect: the outer loop reconnects with backoff.
"""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass
from typing import Any, cast
from uuid import UUID

import structlog
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import async_sessionmaker

from iam_service.config import Settings
from iam_service.domain.audit_service import AuditService
from iam_service.domain.user_provisioning import UserProvisioningService
from iam_service.repositories.audit_logs import AuditLogRepository
from iam_service.repositories.invitations import InvitationRepository
from iam_service.repositories.memberships import MembershipRepository
from iam_service.repositories.organizations import OrganizationRepository
from iam_service.repositories.processed_events import ProcessedEventRepository
from iam_service.repositories.roles import RoleRepository
from iam_service.repositories.users import UserRepository
from osint_common.events import EventEnvelope, EventType

logger = structlog.get_logger(__name__)


@dataclass(slots=True)
class EventConsumer:
    settings: Settings
    session_factory: async_sessionmaker
    redis: Redis
    block_ms: int = 5_000

    async def run_forever(self) -> None:
        await self._ensure_consumer_group()
        logger.info("event_consumer_started", stream=self.settings.EVENT_STREAM_USER)
        while True:
            try:
                await self._consume_once()
            except asyncio.CancelledError:
                logger.info("event_consumer_stopping")
                raise
            except Exception as e:
                logger.error("event_consumer_loop_error", error=str(e))
                await asyncio.sleep(2)

    async def _ensure_consumer_group(self) -> None:
        stream = self.settings.EVENT_STREAM_USER
        try:
            await self.redis.xgroup_create(
                stream,
                self.settings.EVENT_CONSUMER_GROUP,
                id="0",
                mkstream=True,
            )
        except Exception as e:
            # BUSYGROUP means already exists — fine.
            if "BUSYGROUP" not in str(e):
                logger.warning("consumer_group_create_warning", error=str(e))

    async def _consume_once(self) -> None:
        # redis-py types xreadgroup's result loosely ; on le typed explicitement
        # (liste de (stream, liste de (msg_id, champs))).
        messages = cast(
            "list[tuple[Any, list[tuple[Any, dict[str, Any]]]]]",
            await self.redis.xreadgroup(
                groupname=self.settings.EVENT_CONSUMER_GROUP,
                consumername=self.settings.EVENT_CONSUMER_NAME,
                streams={self.settings.EVENT_STREAM_USER: ">"},
                count=20,
                block=self.block_ms,
            ),
        )
        if not messages:
            return
        for stream_name, entries in messages:
            for msg_id, fields in entries:
                ok = await self._process_message(fields)
                if ok:
                    await self.redis.xack(stream_name, self.settings.EVENT_CONSUMER_GROUP, msg_id)
                else:
                    # Leave un-acked; next loop will redeliver via PEL.
                    logger.warning("event_processing_failed_will_retry", msg_id=msg_id)

    async def _process_message(self, fields: dict) -> bool:
        try:
            raw = fields.get("envelope") if isinstance(fields, dict) else None
            if raw is None:
                # `xreadgroup` returns bytes keys when decode_responses=False
                for k, v in fields.items():
                    if k in ("envelope", b"envelope"):
                        raw = v.decode() if isinstance(v, bytes) else v
                        break
            if raw is None:
                logger.error("event_parse_failed", error="no envelope field")
                return True  # malformed message — drop it (ack to skip)
            envelope = EventEnvelope.model_validate(json.loads(raw))
        except Exception as e:
            logger.error("event_parse_failed", error=str(e))
            return True  # malformed message — drop it (ack to skip)

        if envelope.event_type is EventType.USER_PURGED_UNVERIFIED:
            # Janitor signal from auth-service: the credential has been hard-
            # deleted because the email was never verified within
            # UNVERIFIED_TTL_DAYS. Drop the matching iam-side user row + any
            # personal organisation auto-created at register time.
            async with self.session_factory() as session:
                try:
                    user_id = UUID(envelope.aggregate_id)
                    users = UserRepository(session)
                    user = await users.get(user_id)
                    if user is not None and user.deleted_at is None:
                        await users.hard_delete(user_id)
                        await session.commit()
                        logger.info("user_purged_unverified_consumed", user_id=str(user_id))
                except Exception:
                    logger.exception("user_purged_unverified_failed", user_id=envelope.aggregate_id)
                    await session.rollback()
                    return False
            return True

        if envelope.event_type is not EventType.USER_REGISTERED:
            logger.info("event_type_not_handled", event_type=envelope.event_type.value)
            return True

        async with self.session_factory() as session:
            try:
                service = UserProvisioningService(
                    settings=self.settings,
                    users=UserRepository(session),
                    orgs=OrganizationRepository(session),
                    roles=RoleRepository(session),
                    memberships=MembershipRepository(session),
                    processed=ProcessedEventRepository(session),
                    audit=AuditService(AuditLogRepository(session)),
                    invitations=InvitationRepository(session),
                )
                await service.handle_user_registered(
                    event_id=envelope.event_id,
                    user_id=UUID(envelope.aggregate_id),
                    email=envelope.payload.get("email", ""),
                    full_name=envelope.payload.get("full_name", ""),
                    organization_name=envelope.payload.get("organization_name"),
                )
                await session.commit()
                return True
            except Exception as e:
                await session.rollback()
                logger.error("event_handler_failed", event_id=str(envelope.event_id), error=str(e))
                return False
