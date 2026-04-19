"""Shared runtime state for viewport previews and cached data.

This state is intentionally transient. It should never be treated as the source
of truth for user data inside a blend file. Its job is simply to remember what
the viewport preview last built and whether it needs to be rebuilt again.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any


@dataclass(frozen=True)
class FieldLinePreviewBuildRecord:
    """Structured runtime record for one field-line preview build.

    The current Blender panel still renders only a compact subset of this
    information, but later phases will use the same record for history
    navigation, export, and analysis.
    """

    build_id: int
    revision: int
    dirty_reasons: tuple[str, ...]
    timestamp_utc: str
    scene_summary: dict[str, Any] = field(default_factory=dict)
    settings_summary: dict[str, Any] = field(default_factory=dict)
    diagnostics: dict[str, Any] = field(default_factory=dict)
    timings_ms: dict[str, float] = field(default_factory=dict)
    preview_build_stats: dict[str, Any] = field(default_factory=dict)
    trace_backend_stats: dict[str, Any] = field(default_factory=dict)
    trace_stats: dict[str, Any] = field(default_factory=dict)
    epoch_stats: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        """Return a JSON-friendly view of this record."""
        return {
            "build_id": self.build_id,
            "revision": self.revision,
            "dirty_reasons": self.dirty_reasons,
            "timestamp_utc": self.timestamp_utc,
            "scene_summary": dict(self.scene_summary),
            "settings_summary": dict(self.settings_summary),
            "diagnostics": dict(self.diagnostics),
            "timings_ms": dict(self.timings_ms),
            "preview_build_stats": dict(self.preview_build_stats),
            "trace_backend_stats": dict(self.trace_backend_stats),
            "trace_stats": dict(self.trace_stats),
            "epoch_stats": dict(self.epoch_stats),
        }


@dataclass
class RuntimeState:
    """Mutable runtime state that should not be serialized into the blend file."""

    revision: int = 0
    dirty_reasons: list[str] = field(default_factory=list)
    field_line_preview_snapshot: dict[str, Any] | None = None
    field_line_preview_trace_cache: Any | None = None
    field_line_trace_backend: Any | None = None
    field_line_build_history: list[FieldLinePreviewBuildRecord] = field(default_factory=list)
    field_line_build_history_limit: int = 64
    field_line_selected_build_index: int = -1
    _next_field_line_build_id: int = 1

    @property
    def is_dirty(self) -> bool:
        return bool(self.dirty_reasons)

    @property
    def selected_field_line_build(self) -> FieldLinePreviewBuildRecord | None:
        """Return the currently selected build-history entry, if any."""
        if not self.field_line_build_history:
            return None
        if self.field_line_selected_build_index < 0:
            return self.field_line_build_history[-1]
        if self.field_line_selected_build_index >= len(self.field_line_build_history):
            self.field_line_selected_build_index = len(self.field_line_build_history) - 1
        return self.field_line_build_history[self.field_line_selected_build_index]

    def mark_dirty(self, reason: str) -> None:
        """Record that something changed and the preview may be stale."""
        self.revision += 1
        self.dirty_reasons.append(reason)

    def clear_dirty(self) -> None:
        self.dirty_reasons.clear()

    def invalidate_field_line_preview_cache(self) -> None:
        """Drop reusable preview data so the next rebuild starts cold.

        This intentionally preserves build history and the selected-history
        cursor. Its job is only to clear the transient preview/snapshot state
        that can otherwise cause a manual rebuild to reuse cached trace work.
        """
        self.field_line_preview_snapshot = None
        self.field_line_preview_trace_cache = None

    def select_previous_field_line_build(self) -> FieldLinePreviewBuildRecord | None:
        """Move the build-history cursor backward toward older records."""
        if not self.field_line_build_history:
            return None
        if self.field_line_selected_build_index < 0:
            self.field_line_selected_build_index = len(self.field_line_build_history) - 1
        self.field_line_selected_build_index = max(0, self.field_line_selected_build_index - 1)
        return self.selected_field_line_build

    def select_next_field_line_build(self) -> FieldLinePreviewBuildRecord | None:
        """Move the build-history cursor forward toward newer records."""
        if not self.field_line_build_history:
            return None
        if self.field_line_selected_build_index < 0:
            self.field_line_selected_build_index = len(self.field_line_build_history) - 1
            return self.selected_field_line_build
        self.field_line_selected_build_index = min(
            len(self.field_line_build_history) - 1,
            self.field_line_selected_build_index + 1,
        )
        return self.selected_field_line_build

    def append_field_line_build_record(
        self,
        *,
        scene_summary: dict[str, Any],
        settings_summary: dict[str, Any],
        diagnostics: dict[str, Any],
        timings_ms: dict[str, float],
        preview_build_stats: dict[str, Any],
        trace_backend_stats: dict[str, Any],
        trace_stats: dict[str, Any],
        epoch_stats: dict[str, Any],
    ) -> FieldLinePreviewBuildRecord:
        """Append one build-history entry and select it."""
        record = FieldLinePreviewBuildRecord(
            build_id=self._next_field_line_build_id,
            revision=self.revision,
            dirty_reasons=tuple(self.dirty_reasons),
            timestamp_utc=datetime.now(timezone.utc).isoformat(),
            scene_summary=dict(scene_summary),
            settings_summary=dict(settings_summary),
            diagnostics=dict(diagnostics),
            timings_ms=dict(timings_ms),
            preview_build_stats=dict(preview_build_stats),
            trace_backend_stats=dict(trace_backend_stats),
            trace_stats=dict(trace_stats),
            epoch_stats=dict(epoch_stats),
        )
        self._next_field_line_build_id += 1
        self.field_line_build_history.append(record)
        overflow = len(self.field_line_build_history) - max(1, int(self.field_line_build_history_limit))
        if overflow > 0:
            del self.field_line_build_history[:overflow]
        self.field_line_selected_build_index = len(self.field_line_build_history) - 1
        return record

    def clear_field_line_build_history(self) -> None:
        """Drop all recorded build-history entries."""
        self.field_line_build_history.clear()
        self.field_line_selected_build_index = -1
        self._next_field_line_build_id = 1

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
        self.clear_field_line_build_history()


_RUNTIME = RuntimeState()


def runtime_state() -> RuntimeState:
    """Return the shared runtime-state singleton."""
    return _RUNTIME
