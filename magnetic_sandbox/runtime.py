"""Shared runtime state for viewport previews and cached data.

This state is intentionally transient. It should never be treated as the source
of truth for user data inside a blend file. Its job is simply to remember what
the viewport preview last built and whether it needs to be rebuilt again.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class RuntimeState:
    """Mutable runtime state that should not be serialized into the blend file."""

    revision: int = 0
    dirty_reasons: list[str] = field(default_factory=list)
    field_line_preview_snapshot: dict[str, Any] | None = None
    field_line_preview_trace_cache: Any | None = None
    field_line_trace_backend: Any | None = None

    @property
    def is_dirty(self) -> bool:
        return bool(self.dirty_reasons)

    def mark_dirty(self, reason: str) -> None:
        """Record that something changed and the preview may be stale."""
        self.revision += 1
        self.dirty_reasons.append(reason)

    def clear_dirty(self) -> None:
        self.dirty_reasons.clear()

    def clear_all(self) -> None:
        backend = self.field_line_trace_backend
        self.field_line_trace_backend = None
        if backend is not None:
            shutdown = getattr(backend, "shutdown", None)
            if callable(shutdown):
                shutdown()
        self.revision = 0
        self.dirty_reasons.clear()
        self.field_line_preview_snapshot = None
        self.field_line_preview_trace_cache = None


_RUNTIME = RuntimeState()


def runtime_state() -> RuntimeState:
    """Return the shared runtime-state singleton."""
    return _RUNTIME
