"""Sanity tests on the static permissions/roles catalogue."""

from __future__ import annotations

from iam_service.domain.permissions_catalog import PERMISSIONS, ROLES


def test_permission_slugs_unique() -> None:
    slugs = [p.slug for p in PERMISSIONS]
    assert len(slugs) == len(set(slugs))


def test_role_slugs_unique() -> None:
    slugs = [r.slug for r in ROLES]
    assert len(slugs) == len(set(slugs))


def test_owner_role_has_all_permissions() -> None:
    owner = next(r for r in ROLES if r.slug == "owner")
    perm_slugs = {p.slug for p in PERMISSIONS}
    assert set(owner.permissions) == perm_slugs


def test_admin_lacks_destructive_perms() -> None:
    admin = next(r for r in ROLES if r.slug == "admin")
    assert "org:delete" not in admin.permissions
    assert "org:billing:manage" not in admin.permissions


def test_all_role_permissions_exist_in_catalogue() -> None:
    catalog = {p.slug for p in PERMISSIONS}
    for role in ROLES:
        missing = set(role.permissions) - catalog
        assert not missing, f"role {role.slug} references unknown perms: {missing}"


def test_auditor_is_read_only() -> None:
    auditor = next(r for r in ROLES if r.slug == "auditor")
    write_perms = [p for p in auditor.permissions if not p.endswith(":read")]
    assert write_perms == []
