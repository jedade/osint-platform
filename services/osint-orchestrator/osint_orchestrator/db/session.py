"""Async engine + session factory — reuses request.state.db when present.

Same pattern as auth-service: the middleware opens ONE session per request and
stores it on `request.state.db`; the FastAPI dependency hands that session to
the repositories so the route's `await request.state.db.commit()` flushes the
same unit of work. Workers / scripts get a fresh session via the fallback path.
"""

from __future__ import annotations

from collections.abc import AsyncGenerator

from fastapi import Request
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from osint_orchestrator.config import get_settings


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
