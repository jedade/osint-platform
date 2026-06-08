"""Async engine + session factory."""

from __future__ import annotations

from collections.abc import AsyncGenerator

from fastapi import Request
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from iam_service.config import get_settings


def _build_engine() -> AsyncEngine:
    s = get_settings()
    return create_async_engine(
        s.database_url,
        pool_size=s.DB_POOL_SIZE,
        max_overflow=s.DB_POOL_MAX_OVERFLOW,
        pool_pre_ping=True,
        echo=False,
        connect_args={
            "server_settings": {
                "application_name": s.SERVICE_NAME,
                "statement_timeout": str(s.DB_STATEMENT_TIMEOUT_MS),
            },
        },
    )


engine: AsyncEngine = _build_engine()

SessionFactory: async_sessionmaker[AsyncSession] = async_sessionmaker(
    bind=engine,
    expire_on_commit=False,
    autoflush=False,
    autocommit=False,
)


async def get_session(request: Request) -> AsyncGenerator[AsyncSession, None]:
    """Reuse the per-request session attached by RequestContextMiddleware so
    repositories and the route's `request.state.db.commit()` flush the SAME
    unit of work. See auth-service/db/session.py for the longer rationale."""
    session = getattr(request.state, "db", None)
    if session is not None:
        yield session
        return
    async with SessionFactory() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
