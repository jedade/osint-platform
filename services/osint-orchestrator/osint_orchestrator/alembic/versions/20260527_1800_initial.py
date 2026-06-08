"""initial schema — 10 tables of the OSINT engine domain

Revision ID: 20260527_1800
Revises:
Create Date: 2026-05-27 18:00:00.000000

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20260527_1800"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # ---- Registry (global) ----------------------------------------------
    op.create_table(
        "families",
        sa.Column("slug", sa.String(32), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.PrimaryKeyConstraint("slug", name="pk_families"),
    )

    op.create_table(
        "engines",
        sa.Column("slug", sa.String(96), nullable=False),
        sa.Column("family_slug", sa.String(32), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("version", sa.String(16), nullable=False, server_default=sa.text("'1.0'")),
        sa.Column("status", sa.String(16), nullable=False, server_default=sa.text("'stable'")),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("passive_only", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column(
            "output_schema_json",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "tools_json", postgresql.JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")
        ),
        sa.Column(
            "target_types",
            postgresql.ARRAY(sa.String(16)),
            nullable=False,
            server_default=sa.text("'{}'::varchar[]"),
        ),
        sa.Column(
            "rate_limit_per_tenant_per_hour",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("60"),
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.ForeignKeyConstraint(
            ["family_slug"],
            ["families.slug"],
            name="fk_engines_family_slug_families",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("slug", name="pk_engines"),
    )
    op.create_index("ix_engines_family_slug", "engines", ["family_slug"])

    # ---- Tenant-owned ---------------------------------------------------
    op.create_table(
        "targets",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("type", sa.String(16), nullable=False),
        sa.Column("value", sa.String(512), nullable=False),
        sa.Column(
            "tags",
            postgresql.ARRAY(sa.String(64)),
            nullable=False,
            server_default=sa.text("'{}'::varchar[]"),
        ),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("archived_at", sa.DateTime(timezone=True)),
        sa.PrimaryKeyConstraint("id", name="pk_targets"),
        sa.UniqueConstraint("org_id", "type", "value", name="uq_targets_org_id_type_value"),
    )
    op.create_index("ix_targets_org_id", "targets", ["org_id"])
    op.create_index("ix_targets_org_id_created_at", "targets", ["org_id", "created_at"])

    op.create_table(
        "scans",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("target_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("profile", sa.String(16), nullable=False, server_default=sa.text("'standard'")),
        sa.Column("status", sa.String(16), nullable=False, server_default=sa.text("'queued'")),
        sa.Column(
            "requested_engine_slugs",
            postgresql.ARRAY(sa.String(96)),
            nullable=False,
            server_default=sa.text("'{}'::varchar[]"),
        ),
        sa.Column("requested_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "requested_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.Column("error_summary", sa.Text()),
        sa.ForeignKeyConstraint(
            ["target_id"], ["targets.id"], name="fk_scans_target_id_targets", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_scans"),
    )
    op.create_index("ix_scans_org_id", "scans", ["org_id"])
    op.create_index("ix_scans_status", "scans", ["status"])
    op.create_index(
        "ix_scans_org_id_status_requested_at", "scans", ["org_id", "status", "requested_at"]
    )

    op.create_table(
        "scan_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("scan_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("engine_slug", sa.String(96), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default=sa.text("'queued'")),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.Column("duration_ms", sa.Integer()),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("normalized_output_json", postgresql.JSONB()),
        sa.Column("tools_called_json", postgresql.JSONB()),
        sa.Column("error_msg", sa.Text()),
        sa.ForeignKeyConstraint(
            ["scan_id"], ["scans.id"], name="fk_scan_runs_scan_id_scans", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["engine_slug"],
            ["engines.slug"],
            name="fk_scan_runs_engine_slug_engines",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_scan_runs"),
    )
    op.create_index("ix_scan_runs_scan_id", "scan_runs", ["scan_id"])
    op.create_index("ix_scan_runs_scan_id_status", "scan_runs", ["scan_id", "status"])

    op.create_table(
        "raw_blobs",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("scan_run_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tool_slug", sa.String(64), nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("content_type", sa.String(128), nullable=False),
        sa.Column("content_sha256", sa.String(64), nullable=False),
        sa.Column("content_bytes", sa.BigInteger(), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        sa.Column("citation_label", sa.String(64), nullable=False),
        sa.ForeignKeyConstraint(
            ["scan_run_id"],
            ["scan_runs.id"],
            name="fk_raw_blobs_scan_run_id_scan_runs",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_raw_blobs"),
    )
    op.create_index("ix_raw_blobs_scan_run_id", "raw_blobs", ["scan_run_id"])

    op.create_table(
        "findings",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("scan_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("engine_slug", sa.String(96), nullable=False),
        sa.Column("severity", sa.String(16), nullable=False, server_default=sa.text("'info'")),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("description_md", sa.Text(), nullable=False),
        sa.Column("confidence_score", sa.Float(), nullable=False, server_default=sa.text("0.5")),
        sa.Column(
            "confidence_tier", sa.String(16), nullable=False, server_default=sa.text("'medium'")
        ),
        sa.Column(
            "source_blob_ids",
            postgresql.ARRAY(postgresql.UUID(as_uuid=True)),
            nullable=False,
            server_default=sa.text("'{}'::uuid[]"),
        ),
        sa.Column("ai_verified", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("user_verified_at", sa.DateTime(timezone=True)),
        sa.Column("user_verified_by", postgresql.UUID(as_uuid=True)),
        sa.Column("user_notes", sa.Text()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.ForeignKeyConstraint(
            ["scan_id"], ["scans.id"], name="fk_findings_scan_id_scans", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_findings"),
    )
    op.create_index("ix_findings_scan_id", "findings", ["scan_id"])
    op.create_index("ix_findings_confidence_tier", "findings", ["confidence_tier"])

    op.create_table(
        "ai_aggregations",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("scan_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("engine_slug", sa.String(96), nullable=False),
        sa.Column("prompt_version", sa.String(32), nullable=False),
        sa.Column("provider", sa.String(32), nullable=False),
        sa.Column("model", sa.String(96), nullable=False),
        sa.Column(
            "input_run_ids",
            postgresql.ARRAY(postgresql.UUID(as_uuid=True)),
            nullable=False,
            server_default=sa.text("'{}'::uuid[]"),
        ),
        sa.Column(
            "output_finding_ids",
            postgresql.ARRAY(postgresql.UUID(as_uuid=True)),
            nullable=False,
            server_default=sa.text("'{}'::uuid[]"),
        ),
        sa.Column("summary_md", sa.Text()),
        sa.Column("confidence_breakdown_json", postgresql.JSONB()),
        sa.Column("cost_usd", sa.Float(), nullable=False, server_default=sa.text("0.0")),
        sa.Column("latency_ms", sa.Integer()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.ForeignKeyConstraint(
            ["scan_id"], ["scans.id"], name="fk_ai_aggregations_scan_id_scans", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_ai_aggregations"),
    )
    op.create_index("ix_ai_aggregations_scan_id", "ai_aggregations", ["scan_id"])

    op.create_table(
        "recommendations",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("finding_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("recommendation_md", sa.Text(), nullable=False),
        sa.Column("severity", sa.String(16), nullable=False, server_default=sa.text("'info'")),
        sa.Column("effort", sa.String(16), nullable=False, server_default=sa.text("'medium'")),
        sa.Column(
            "references_json",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("provider", sa.String(32)),
        sa.Column("model", sa.String(96)),
        sa.Column("prompt_version", sa.String(32)),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.ForeignKeyConstraint(
            ["finding_id"],
            ["findings.id"],
            name="fk_recommendations_finding_id_findings",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_recommendations"),
    )
    op.create_index("ix_recommendations_finding_id", "recommendations", ["finding_id"])

    op.create_table(
        "reports",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("scan_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("format", sa.String(16), nullable=False, server_default=sa.text("'narrative'")),
        sa.Column("body_md", sa.Text(), nullable=False),
        sa.Column("exec_summary_md", sa.Text()),
        sa.Column(
            "citations_json",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("provider", sa.String(32)),
        sa.Column("model", sa.String(96)),
        sa.Column("prompt_version", sa.String(32)),
        sa.Column(
            "generated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("regenerated_at", sa.DateTime(timezone=True)),
        sa.ForeignKeyConstraint(
            ["scan_id"], ["scans.id"], name="fk_reports_scan_id_scans", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_reports"),
    )
    op.create_index("ix_reports_scan_id", "reports", ["scan_id"])


def downgrade() -> None:
    op.drop_table("reports")
    op.drop_table("recommendations")
    op.drop_table("ai_aggregations")
    op.drop_table("findings")
    op.drop_table("raw_blobs")
    op.drop_table("scan_runs")
    op.drop_table("scans")
    op.drop_table("targets")
    op.drop_table("engines")
    op.drop_table("families")
