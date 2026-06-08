"""Shared testing utilities reused by service-level integration tests.

Kept under `tests/` (not `libs/osint-common`) because they are test-time
dependencies (testcontainers, pytest fixtures) and we don't want production
code to drag them in.
"""
