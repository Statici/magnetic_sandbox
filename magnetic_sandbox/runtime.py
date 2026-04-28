"""Shared runtime state for viewport previews and cached data.

This state is intentionally transient. It should never be treated as the source
of truth for user data inside a blend file. Its job is simply to remember what
the viewport preview last built and whether it needs to be rebuilt again.
"""

from __future__ import annotations

import json
import platform
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Iterable, Sequence


FIELD_LINE_EXPORT_SCHEMA_VERSION = 1
Vec3Value = tuple[float, float, float]
MagneticSimulationVelocityState = tuple[Vec3Value, Vec3Value]


def _utc_now_isoformat() -> str:
    """Return the current UTC timestamp in ISO-8601 form."""
    return datetime.now(timezone.utc).isoformat()


def default_field_line_export_environment() -> dict[str, Any]:
    """Return baseline runtime metadata for exported performance files."""
    return {
        "platform": platform.platform(),
        "python_version": platform.python_version(),
        "python_implementation": platform.python_implementation(),
        "python_executable": sys.executable,
    }


def build_field_line_export_payload(
    records: Sequence["FieldLinePreviewBuildRecord"],
    *,
    export_scope: str,
    selected_build_id: int | None = None,
    history_size: int | None = None,
    environment: dict[str, Any] | None = None,
    exported_at_utc: str | None = None,
) -> dict[str, Any]:
    """Return the versioned JSON payload for one export operation."""
    payload_environment = default_field_line_export_environment()
    if environment:
        payload_environment.update(environment)

    export_records = list(records)
    return {
        "schema_version": FIELD_LINE_EXPORT_SCHEMA_VERSION,
        "exported_at_utc": exported_at_utc or _utc_now_isoformat(),
        "export_scope": export_scope,
        "history_size": int(history_size if history_size is not None else len(export_records)),
        "selected_build_id": selected_build_id,
        "environment": payload_environment,
        "builds": [record.as_dict() for record in export_records],
    }


def serialize_field_line_export_payload(payload: dict[str, Any]) -> str:
    """Return a stable JSON string for one field-line export payload."""
    return json.dumps(payload, indent=2, sort_keys=True) + "\n"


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
    overlap_stats: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        """Return a JSON-friendly view of this record."""
        return {
            "build_id": self.build_id,
            "revision": self.revision,
            "dirty_reasons": list(self.dirty_reasons),
            "timestamp_utc": self.timestamp_utc,
            "scene_summary": dict(self.scene_summary),
            "settings_summary": dict(self.settings_summary),
            "diagnostics": dict(self.diagnostics),
            "timings_ms": dict(self.timings_ms),
            "preview_build_stats": dict(self.preview_build_stats),
            "trace_backend_stats": dict(self.trace_backend_stats),
            "trace_stats": dict(self.trace_stats),
            "epoch_stats": dict(self.epoch_stats),
            "overlap_stats": dict(self.overlap_stats),
        }


@dataclass
class RuntimeState:
    """Mutable runtime state that should not be serialized into the blend file."""

    revision: int = 0
    dirty_reasons: list[str] = field(default_factory=list)
    field_line_preview_snapshot: dict[str, Any] | None = None
    field_line_preview_trace_cache: Any | None = None
    field_line_trace_backend: Any | None = None
    diagnostic_overlay_snapshot: dict[str, Any] | None = None
    diagnostic_overlay_signature: tuple[Any, ...] | None = None
    field_line_build_history: list[FieldLinePreviewBuildRecord] = field(default_factory=list)
    field_line_build_history_limit: int = 64
    field_line_selected_build_index: int = -1
    magnetic_simulation_velocities: dict[str, MagneticSimulationVelocityState] = field(default_factory=dict)
    magnetic_simulation_session: Any | None = None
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
        overlap_stats: dict[str, Any],
    ) -> FieldLinePreviewBuildRecord:
        """Append one build-history entry and select it."""
        record = FieldLinePreviewBuildRecord(
            build_id=self._next_field_line_build_id,
            revision=self.revision,
            dirty_reasons=tuple(self.dirty_reasons),
            timestamp_utc=_utc_now_isoformat(),
            scene_summary=dict(scene_summary),
            settings_summary=dict(settings_summary),
            diagnostics=dict(diagnostics),
            timings_ms=dict(timings_ms),
            preview_build_stats=dict(preview_build_stats),
            trace_backend_stats=dict(trace_backend_stats),
            trace_stats=dict(trace_stats),
            epoch_stats=dict(epoch_stats),
            overlap_stats=dict(overlap_stats),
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

    def magnetic_simulation_velocity(self, stable_id: str) -> MagneticSimulationVelocityState | None:
        """Return transient live velocity for one simulated body, if any."""
        return self.magnetic_simulation_velocities.get(str(stable_id))

    def set_magnetic_simulation_velocity(
        self,
        stable_id: str,
        *,
        linear_velocity: Sequence[float],
        angular_velocity: Sequence[float],
    ) -> None:
        """Store live simulation velocity without mutating serialized UI defaults."""
        self.magnetic_simulation_velocities[str(stable_id)] = (
            _vec3_tuple(linear_velocity),
            _vec3_tuple(angular_velocity),
        )

    def prune_magnetic_simulation_state(self, stable_ids: Iterable[str]) -> None:
        """Forget live body state for magnets that no longer participate."""
        keep = {str(stable_id) for stable_id in stable_ids}
        for stable_id in tuple(self.magnetic_simulation_velocities):
            if stable_id not in keep:
                del self.magnetic_simulation_velocities[stable_id]

    def clear_magnetic_simulation_session(self) -> None:
        """Forget the cached live-step object/backend session without clearing velocities."""
        self.magnetic_simulation_session = None

    def clear_magnetic_simulation_state(self) -> None:
        """Drop transient live velocities so the next run starts from UI defaults."""
        self.magnetic_simulation_velocities.clear()
        self.clear_magnetic_simulation_session()

    def build_field_line_export_payload(
        self,
        *,
        selected_only: bool,
        environment: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Return a versioned export payload for the selected build or full history."""
        selected_record = self.selected_field_line_build
        if selected_only:
            records = [selected_record] if selected_record is not None else []
            export_scope = "selected_build"
        else:
            records = list(self.field_line_build_history)
            export_scope = "full_history"
        return build_field_line_export_payload(
            records,
            export_scope=export_scope,
            selected_build_id=selected_record.build_id if selected_record is not None else None,
            history_size=len(self.field_line_build_history),
            environment=environment,
        )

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
        self.diagnostic_overlay_snapshot = None
        self.diagnostic_overlay_signature = None
        self.clear_field_line_build_history()
        self.clear_magnetic_simulation_state()


def _vec3_tuple(value: Sequence[float]) -> Vec3Value:
    return (float(value[0]), float(value[1]), float(value[2]))


_RUNTIME = RuntimeState()


def runtime_state() -> RuntimeState:
    """Return the shared runtime-state singleton."""
    return _RUNTIME
