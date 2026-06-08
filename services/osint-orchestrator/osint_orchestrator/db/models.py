"""ORM models for `osint_db`.

Domain shape (10 tables) — see the validated phase-2 prompt for the full spec:

  families         registry of OSINT families (recon, socmint, …)
  engines          one row per concrete Engine implementation
  targets          assets the org investigates (domain, IP, email, …)
  scans            one row per "go" — orchestrates N engines on a target
  scan_runs        one row per (scan × engine) — the actual unit of work
  raw_blobs        citable evidence captured by tools (small JSON / DNS msg)
  findings         deterministic-confidence facts emitted by the aggregator
  ai_aggregations  per-engine LLM call record (provider, prompt v, cost)
  recommendations  remediation steps generated from verified findings
  reports          final narrative + exec summary, with citation map

Indexes:
  - `scans(org_id, status, requested_at desc)` powers the dashboard list.
  - `scan_runs(scan_id, status)` powers the SSE progress stream.
  - `findings(scan_id, confidence_tier, severity)` for the verify page.

Multi-tenant strictness:
  - Every tenant-owned row carries `org_id` directly (denormalised on purpose
    to short-circuit joins in BOLA checks — see API1/Top 10).
  - `engines` and `families` are GLOBAL (no org_id) — they're product metadata,
    not user data.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from osint_orchestrator.db.base import Base


# ---------------------------------------------------------------------------
# Enums (kept as Python StrEnum + raw VARCHAR — postgres ENUM type adds friction
# for migrations and isn't worth it at this stage)
# ---------------------------------------------------------------------------
class TargetType(StrEnum):
    DOMAIN = "domain"
    IP = "ip"
    EMAIL = "email"
    ORG = "org"
    PERSON = "person"


class ScanProfile(StrEnum):
    QUICK = "quick"
    STANDARD = "standard"
    DEEP = "deep"


class ScanStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    AGGREGATING = "aggregating"
    VERIFYING = "verifying"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class ScanRunStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"
    SKIPPED = "skipped"


class Severity(StrEnum):
    CRITICAL = "critical"
    WARNING = "warning"
    INFO = "info"
    SUCCESS = "success"
    NEUTRAL = "neutral"


class ConfidenceTier(StrEnum):
    HIGH = "high"  # ≥2 sources agree
    MEDIUM = "medium"  # 1 source
    CONFLICTING = "conflicting"  # ≥2 sources disagree
    LOW = "low"


class EngineStatus(StrEnum):
    STABLE = "stable"
    BETA = "beta"
    PLANNED = "planned"


# ---------------------------------------------------------------------------
# Registry — families + engines (global, no org_id)
# ---------------------------------------------------------------------------
class Family(Base):
    __tablename__ = "families"

    slug: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    engines: Mapped[list[Engine]] = relationship(back_populates="family")


class Engine(Base):
    __tablename__ = "engines"

    # Composite-aware: slug is "{family}.{engine}", unique globally.
    slug: Mapped[str] = mapped_column(String(96), primary_key=True)
    family_slug: Mapped[str] = mapped_column(
        ForeignKey("families.slug", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    version: Mapped[str] = mapped_column(String(16), nullable=False, default="1.0")
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default=EngineStatus.STABLE.value
    )
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    passive_only: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    # JSONB blobs (not user-mutable — populated by seed from the SDK metadata)
    output_schema_json: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    tools_json: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    target_types: Mapped[list[str]] = mapped_column(ARRAY(String(16)), nullable=False, default=list)
    rate_limit_per_tenant_per_hour: Mapped[int] = mapped_column(Integer, nullable=False, default=60)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    family: Mapped[Family] = relationship(back_populates="engines")


# ---------------------------------------------------------------------------
# Tenant-owned data
# ---------------------------------------------------------------------------
class Target(Base):
    __tablename__ = "targets"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    org_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False, index=True)
    type: Mapped[str] = mapped_column(String(16), nullable=False)
    value: Mapped[str] = mapped_column(String(512), nullable=False)
    tags: Mapped[list[str]] = mapped_column(ARRAY(String(64)), nullable=False, default=list)
    created_by: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        # Tenant can't have the same (type, value) twice.
        UniqueConstraint("org_id", "type", "value", name="uq_targets_org_id_type_value"),
        Index("ix_targets_org_id_created_at", "org_id", "created_at"),
    )


class Scan(Base):
    __tablename__ = "scans"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    org_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False, index=True)
    target_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("targets.id", ondelete="CASCADE"),
        nullable=False,
    )
    profile: Mapped[str] = mapped_column(
        String(16), nullable=False, default=ScanProfile.STANDARD.value
    )
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default=ScanStatus.QUEUED.value, index=True
    )
    requested_engine_slugs: Mapped[list[str]] = mapped_column(
        ARRAY(String(96)),
        nullable=False,
        default=list,
    )
    requested_by: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    requested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error_summary: Mapped[str | None] = mapped_column(Text)

    runs: Mapped[list[ScanRun]] = relationship(back_populates="scan", cascade="all, delete-orphan")
    findings: Mapped[list[Finding]] = relationship(
        back_populates="scan", cascade="all, delete-orphan"
    )

    __table_args__ = (
        Index("ix_scans_org_id_status_requested_at", "org_id", "status", "requested_at"),
    )


class ScanRun(Base):
    __tablename__ = "scan_runs"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    scan_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("scans.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    engine_slug: Mapped[str] = mapped_column(
        String(96),
        ForeignKey("engines.slug", ondelete="RESTRICT"),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default=ScanRunStatus.QUEUED.value
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # JSONB output (matches Engine.output_schema). Indexable later if needed.
    normalized_output_json: Mapped[dict | None] = mapped_column(JSONB)
    tools_called_json: Mapped[list | None] = mapped_column(JSONB)
    error_msg: Mapped[str | None] = mapped_column(Text)

    scan: Mapped[Scan] = relationship(back_populates="runs")
    raw_blobs: Mapped[list[RawBlob]] = relationship(
        back_populates="scan_run", cascade="all, delete-orphan"
    )

    __table_args__ = (Index("ix_scan_runs_scan_id_status", "scan_id", "status"),)


class RawBlob(Base):
    """Citable raw evidence — a tool's HTTP response, a DNS message, etc.
    Stored in Postgres BYTEA for dev; production swaps to MinIO ref via a
    `storage_url` field (added in a later migration when the volume warrants).
    """

    __tablename__ = "raw_blobs"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    scan_run_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("scan_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    tool_slug: Mapped[str] = mapped_column(String(64), nullable=False)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    content_type: Mapped[str] = mapped_column(String(128), nullable=False)
    content_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    content_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    content: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    citation_label: Mapped[str] = mapped_column(String(64), nullable=False)

    scan_run: Mapped[ScanRun] = relationship(back_populates="raw_blobs")


class Finding(Base):
    __tablename__ = "findings"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    scan_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("scans.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    engine_slug: Mapped[str] = mapped_column(String(96), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False, default=Severity.INFO.value)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description_md: Mapped[str] = mapped_column(Text, nullable=False)
    confidence_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.5)
    confidence_tier: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default=ConfidenceTier.MEDIUM.value,
        index=True,
    )
    source_blob_ids: Mapped[list[UUID]] = mapped_column(
        ARRAY(PGUUID(as_uuid=True)),
        nullable=False,
        default=list,
    )
    ai_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    user_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    user_verified_by: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True))
    user_notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    scan: Mapped[Scan] = relationship(back_populates="findings")


# ---------------------------------------------------------------------------
# AI artefacts (per-engine aggregation + recommendations + final report)
# ---------------------------------------------------------------------------
class AiAggregation(Base):
    __tablename__ = "ai_aggregations"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    scan_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("scans.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    engine_slug: Mapped[str] = mapped_column(String(96), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(32), nullable=False)
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    model: Mapped[str] = mapped_column(String(96), nullable=False)
    input_run_ids: Mapped[list[UUID]] = mapped_column(
        ARRAY(PGUUID(as_uuid=True)),
        nullable=False,
        default=list,
    )
    output_finding_ids: Mapped[list[UUID]] = mapped_column(
        ARRAY(PGUUID(as_uuid=True)),
        nullable=False,
        default=list,
    )
    summary_md: Mapped[str | None] = mapped_column(Text)
    confidence_breakdown_json: Mapped[dict | None] = mapped_column(JSONB)
    cost_usd: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class Recommendation(Base):
    __tablename__ = "recommendations"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    finding_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("findings.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    recommendation_md: Mapped[str] = mapped_column(Text, nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False, default=Severity.INFO.value)
    effort: Mapped[str] = mapped_column(
        String(16), nullable=False, default="medium"
    )  # low|medium|high
    # references_json: list of {title, url, publisher, framework}
    references_json: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    provider: Mapped[str | None] = mapped_column(String(32))
    model: Mapped[str | None] = mapped_column(String(96))
    prompt_version: Mapped[str | None] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class Report(Base):
    __tablename__ = "reports"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    scan_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("scans.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    format: Mapped[str] = mapped_column(
        String(16), nullable=False, default="narrative"
    )  # narrative|exec|technical
    body_md: Mapped[str] = mapped_column(Text, nullable=False)
    exec_summary_md: Mapped[str | None] = mapped_column(Text)
    citations_json: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    provider: Mapped[str | None] = mapped_column(String(32))
    model: Mapped[str | None] = mapped_column(String(96))
    prompt_version: Mapped[str | None] = mapped_column(String(32))
    generated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    regenerated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


# ---------------------------------------------------------------------------
# Security score — deterministic 0-100 per scan
# ---------------------------------------------------------------------------
class ScanScore(Base):
    __tablename__ = "scan_scores"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    scan_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("scans.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    org_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    target_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("targets.id", ondelete="CASCADE"),
        nullable=False,
    )
    total: Mapped[int] = mapped_column(Integer, nullable=False)
    grade: Mapped[str] = mapped_column(String(2), nullable=False)
    breakdown_json: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    penalties_json: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    rubric_version: Mapped[str] = mapped_column(String(16), nullable=False, default="v1")
    computed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    __table_args__ = (
        Index("ix_scan_scores_target_id_computed_at", "target_id", "computed_at"),
        Index("ix_scan_scores_org_id_computed_at", "org_id", "computed_at"),
    )


# ---------------------------------------------------------------------------
# Chat — conversation between a user and the LLM, scoped to one scan
# ---------------------------------------------------------------------------
class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    scan_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("scans.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # Denormalised tenant id for fast BOLA checks (no scans → org_id join).
    org_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False, index=True)
    # NULL when role='assistant' — the LLM has no user identity.
    user_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True))
    role: Mapped[str] = mapped_column(String(16), nullable=False)  # 'user' | 'assistant'
    content_md: Mapped[str] = mapped_column(Text, nullable=False)
    # Provenance — populated only for assistant messages.
    provider: Mapped[str | None] = mapped_column(String(32))
    model: Mapped[str | None] = mapped_column(String(96))
    prompt_version: Mapped[str | None] = mapped_column(String(32))
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
