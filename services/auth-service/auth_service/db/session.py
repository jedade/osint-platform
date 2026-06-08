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

from auth_service.config import get_settings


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
    """FastAPI dependency — returns the per-request session set by
    `RequestContextMiddleware`. Critically, it must NOT open a fresh session
    here: the route handlers call `await request.state.db.commit()` to persist
    the work done through repositories, and that only flushes the right unit
    of work if the repositories and the commit point share the same session.

    Fallback `async with SessionFactory()` is kept for code paths that run
    outside the HTTP request lifecycle (background workers, scripts) and
    therefore have no `request.state.db`.
    """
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
