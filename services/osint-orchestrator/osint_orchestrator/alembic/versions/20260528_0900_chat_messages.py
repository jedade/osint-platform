"""chat_messages — persistent conversation history per scan

One row per message (user or assistant). Scoped to scan + org so the chat
context never bleeds across orgs. Tenant-owned, hard-deleted with the scan.

Revision ID: 20260528_0900
Revises: 20260527_1800
Create Date: 2026-05-28 09:00:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20260528_0900"
down_revision: str | None = "20260527_1800"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "chat_messages",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("scan_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        # null when role='assistant' (the LLM has no user_id)
        sa.Column("user_id", postgresql.UUID(as_uuid=True)),
        sa.Column("role", sa.String(16), nullable=False),  # 'user' | 'assistant'
        sa.Column("content_md", sa.Text(), nullable=False),
        # null when role='user' — only the assistant has provider/model/tokens
        sa.Column("provider", sa.String(32)),
        sa.Column("model", sa.String(96)),
        sa.Column("prompt_version", sa.String(32)),
        sa.Column("latency_ms", sa.Integer()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.ForeignKeyConstraint(
            ["scan_id"], ["scans.id"], name="fk_chat_messages_scan_id_scans", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_chat_messages"),
    )
    op.create_index(
        "ix_chat_messages_scan_id_created_at",
        "chat_messages",
        ["scan_id", "created_at"],
    )
    op.create_index("ix_chat_messages_org_id", "chat_messages", ["org_id"])


def downgrade() -> None:
    op.drop_index("ix_chat_messages_org_id", table_name="chat_messages")
    op.drop_index("ix_chat_messages_scan_id_created_at", table_name="chat_messages")
    op.drop_table("chat_messages")
