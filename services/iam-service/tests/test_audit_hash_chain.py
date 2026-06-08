"""Tests for the audit-log hash chain computation."""

from __future__ import annotations

from uuid import uuid4

from iam_service.repositories.audit_logs import compute_current_hash


def test_hash_is_deterministic_for_same_input() -> None:
    org = uuid4()
    actor = uuid4()
    h1 = compute_current_hash(
        previous_hash=None,
        organization_id=org,
        actor_user_id=actor,
        actor_type="user",
        action="user.deleted",
        target_type="user",
        target_id="abc",
        metadata={"key": "value"},
        severity="warning",
        created_at_iso="2026-05-25T12:00:00+00:00",
    )
    h2 = compute_current_hash(
        previous_hash=None,
        organization_id=org,
        actor_user_id=actor,
        actor_type="user",
        action="user.deleted",
        target_type="user",
        target_id="abc",
        metadata={"key": "value"},
        severity="warning",
        created_at_iso="2026-05-25T12:00:00+00:00",
    )
    assert h1 == h2
    assert len(h1) == 64  # SHA-256 hex


def test_hash_changes_when_previous_changes() -> None:
    args = {
        "organization_id": uuid4(),
        "actor_user_id": uuid4(),
        "actor_type": "user",
        "action": "user.deleted",
        "target_type": "user",
        "target_id": "abc",
        "metadata": {"key": "value"},
        "severity": "info",
        "created_at_iso": "2026-05-25T12:00:00+00:00",
    }
    h1 = compute_current_hash(previous_hash=None, **args)
    h2 = compute_current_hash(previous_hash="a" * 64, **args)
    h3 = compute_current_hash(previous_hash="b" * 64, **args)
    assert len({h1, h2, h3}) == 3
