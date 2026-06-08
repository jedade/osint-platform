"""scan_scores — deterministic security score per scan

One row per scan. Total ∈ [0, 100] with a per-category breakdown.
Tenant-scoped via org_id (denormalised for fast trend queries by target).

Revision ID: 20260528_1500
Revises: 20260528_0900
Create Date: 2026-05-28 15:00:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20260528_1500"
down_revision: str | None = "20260528_0900"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "scan_scores",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("scan_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("target_id", postgresql.UUID(as_uuid=True), nullable=False),
        # Total ∈ [0, 100]. Stored as integer to avoid float drift.
        sa.Column("total", sa.Integer(), nullable=False),
        # 'A+' | 'A' | 'B' | 'C' | 'D' | 'F'
        sa.Column("grade", sa.String(2), nullable=False),
        # Per-category breakdown: { "mail": {score: 75, signals: [...]}, ... }
        sa.Column(
            "breakdown_json",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        # Signals deducted from: [{"id":"dmarc.p_none","severity":"high","penalty":15,"topic":"dmarc"}]
        sa.Column(
            "penalties_json",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("rubric_version", sa.String(16), nullable=False, server_default=sa.text("'v1'")),
        sa.Column(
            "computed_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.ForeignKeyConstraint(
            ["scan_id"], ["scans.id"], name="fk_scan_scores_scan_id_scans", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["target_id"],
            ["targets.id"],
            name="fk_scan_scores_target_id_targets",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_scan_scores"),
        sa.UniqueConstraint("scan_id", name="uq_scan_scores_scan_id"),
    )
    # The trend chart per target — most-recent N for one target_id.
    op.create_index(
        "ix_scan_scores_target_id_computed_at",
        "scan_scores",
        ["target_id", "computed_at"],
    )
    # Org-level dashboard view.
    op.create_index(
        "ix_scan_scores_org_id_computed_at",
        "scan_scores",
        ["org_id", "computed_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_scan_scores_org_id_computed_at", table_name="scan_scores")
    op.drop_index("ix_scan_scores_target_id_computed_at", table_name="scan_scores")
    op.drop_table("scan_scores")
