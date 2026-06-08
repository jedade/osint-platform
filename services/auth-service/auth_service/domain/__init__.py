"""Domain services — business rules + cross-repository orchestration.

Each service is small and focused; they collaborate via constructor injection,
not module-level state, so tests can swap implementations.
"""
