"""Engine / tool exception hierarchy.

The runner distinguishes three failure modes:

- `ToolError`: a single tool failed (HTTP 5xx, timeout, parse error). The
  runner SHOULD record it on the result and keep going — other tools may still
  yield enough data for the engine to produce an output.
- `EngineError`: the run cannot continue — typically because the target type
  is unsupported or fewer than `requires_at_least` tools succeeded.
- `ActiveScanAttemptError`: a tool tried to contact the target itself. This is
  a HARD invariant breach of OSINTIA's passive-only contract — the runner
  raises this and does NOT swallow it.
"""

from __future__ import annotations


class ToolError(Exception):
    """Soft-fail from a tool (timeout, 5xx, malformed response)."""


class EngineError(Exception):
    """Hard-fail at the engine level (bad target, not enough tool successes)."""


class ActiveScanAttemptError(EngineError):
    """A tool resolved to / declared a host equal to the target.

    Never caught by the runner. Surfaces all the way up so callers can audit
    the offending tool out of the registry.
    """
