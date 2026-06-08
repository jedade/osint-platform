"""policy signing — orgs.policy_* columns + policy_signing_challenges table

Revision ID: 0002_policy
Revises: 0001_initial
Create Date: 2026-05-26 00:00:00

Adds:
- onboarding state columns on `organizations` (plan_chosen_at, policy_*,
  tour_completed_at)
- `policy_signing_challenges` table — OTP issued when an org owner adheres to
  the security charter (RGPD + Bénin Code du numérique).
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002_policy"
down_revision: str | None = "0001_initial"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Onboarding state columns on `organizations`
    with op.batch_alter_table("organizations") as batch:
        batch.add_column(sa.Column("plan_chosen_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("policy_signed_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("policy_version", sa.String(16), nullable=True))
        batch.add_column(sa.Column("policy_locale", sa.String(8), nullable=True))
        batch.add_column(
            sa.Column("policy_signed_by_user_id", postgresql.UUID(as_uuid=True), nullable=True)
        )
        batch.add_column(sa.Column("policy_signed_via", sa.String(16), nullable=True))
        batch.add_column(sa.Column("tour_completed_at", sa.DateTime(timezone=True), nullable=True))

    # policy_signing_challenges
    op.create_table(
        "policy_signing_challenges",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("code_hash", sa.String(128), nullable=False),
        sa.Column("policy_version", sa.String(16), nullable=False),
        sa.Column("policy_locale", sa.String(8), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="5"),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ip_address", postgresql.INET(), nullable=True),
        sa.Column("user_agent", sa.Text(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name="fk_policy_signing_challenges_organization_id_organizations",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_policy_signing_challenges_user_id_users",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_policy_signing_challenges"),
    )
    op.create_index(
        "ix_policy_chal_org_user",
        "policy_signing_challenges",
        ["organization_id", "user_id"],
        postgresql_where=sa.text("consumed_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_table("policy_signing_challenges")
    with op.batch_alter_table("organizations") as batch:
        batch.drop_column("tour_completed_at")
        batch.drop_column("policy_signed_via")
        batch.drop_column("policy_signed_by_user_id")
        batch.drop_column("policy_locale")
        batch.drop_column("policy_version")
        batch.drop_column("policy_signed_at")
        batch.drop_column("plan_chosen_at")
