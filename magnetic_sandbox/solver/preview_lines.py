"""Helpers for building a field-line preview trace request.

This module answers the question: "Given a set of magnet sources and some trace
settings, what line segments should we draw in the viewport right now?"

The current strategy is intentionally straightforward:

1. distribute seed points near each source's positive and negative poles
   - seeds can be spread across multiple concentric rings
2. build heuristic sinks on the opposite pole for each trace direction
3. submit one complete-trace job to a trace backend
4. flatten the completed polylines into GPU-friendly coordinates and line indices

This is a useful prototype path, but it is also the place where we expect to
revisit performance and clutter behavior later.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from itertools import cycle
from time import perf_counter

from ..constants import DEFAULT_FIELD_LINE_COLOR
from .field_lines import FieldLineTraceStopReason
from .math import Vec3, add, cross, dot, length, normalize, scale, subtract
from .models import FieldLineSettings, MagnetSource
from .backend import FieldEvaluationOptions
from .trace_backend import (
    DirectFieldLineTraceBackend,
    FieldLineSink,
    FieldLineTraceBackend,
    FieldLineTraceRecord,
    FieldLineTraceRequest,
    FieldLineTraceSeed,
    build_sink_terminator,
)


@dataclass(frozen=True)
class FieldLinePreviewGeometry:
    """GPU-friendly line geometry generated from traced field lines.

    ``coords`` and ``indices`` are shaped to match what Blender's
    ``batch_for_shader`` helper expects for line drawing.
    """

    coords: tuple[Vec3, ...]
    indices: tuple[tuple[int, int], ...]
    line_count: int
    seed_count: int


@dataclass(frozen=True)
class FieldLinePreviewRingStyle:
    """Display and allocation controls for one pole/ring combination."""

    pole: str
    ring_index: int
    color: tuple[float, float, float, float] = DEFAULT_FIELD_LINE_COLOR
    max_seed_count: int | None = None


@dataclass(frozen=True)
class FieldLinePreviewDrawGroup:
    """One uniform-color draw call built from a subset of trace segments."""

    color: tuple[float, float, float, float]
    indices: tuple[tuple[int, int], ...]


@dataclass(frozen=True)
class FieldLinePreviewParameters:
    """Heuristic controls for seed and sink placement in the preview.

    These values are not physical constants. They are viewport-oriented tuning
    knobs that control where lines start and where they are allowed to end.
    Seed rings can be determined either by an explicit ring count or by a
    max-seeds-per-ring rule, depending on ``seed_ring_mode``.
    """

    seed_count_mode: str = "TOTAL"
    trace_poles: str = "BOTH"
    seed_offset_scale: float = 0.35
    seed_radius_start_scale: float = 0.12
    seed_radius_end_scale: float = 0.24
    seed_ring_mode: str = "MAX_PER_RING"
    max_seeds_per_ring: int = 1
    seed_ring_count: int = 3
    north_seed_angle: float = 0.0
    south_seed_angle: float = 0.0
    ring_styles: tuple[FieldLinePreviewRingStyle, ...] = ()
    sink_offset_scale: float = 0.35
    sink_radius_scale: float = 0.35
    sink_min_step_scale: float = 1.10


@dataclass(frozen=True)
class FieldLineScenePreviewSettings:
    """Scene-global preview controls shared across all magnet preview sources."""

    global_seed_cap_enabled: bool = True
    global_seed_cap: int = 48
    default_max_steps: int = 96


@dataclass(frozen=True)
class FieldLineSourcePreviewSettings:
    """Per-source preview controls for seeds, sinks, rings, and max-step overrides."""

    seed_budget_mode: str = "RAW_COUNT"
    raw_seed_count: int = 48
    share_factor: int = 1
    trace_poles: str = "BOTH"
    use_max_steps_override: bool = False
    max_steps_override: int = 96
    seed_offset_scale: float = 0.35
    seed_radius_start_scale: float = 0.12
    seed_radius_end_scale: float = 0.24
    seed_ring_mode: str = "MAX_PER_RING"
    max_seeds_per_ring: int = 1
    seed_ring_count: int = 3
    north_seed_angle: float = 0.0
    south_seed_angle: float = 0.0
    ring_styles: tuple[FieldLinePreviewRingStyle, ...] = ()
    sink_offset_scale: float = 0.35
    sink_radius_scale: float = 0.35
    sink_min_step_scale: float = 1.10


@dataclass(frozen=True)
class FieldLinePreviewSource:
    """One solver source paired with the preview controls that belong to it."""

    source: MagnetSource
    preview: FieldLineSourcePreviewSettings


@dataclass(frozen=True)
class FieldLinePreviewBuildStats:
    """Counts that describe how much tracing work a preview build performed."""

    active_trace_count: int = 0
    reused_trace_count: int = 0
    new_trace_count: int = 0
    extended_trace_count: int = 0
    traced_seed_count: int = 0
    backend_request_count: int = 0


@dataclass(frozen=True)
class FieldLinePreviewBuildTimings:
    """Timing breakdown for one incremental preview build."""

    total_build_ms: float = 0.0
    seed_sink_generation_ms: float = 0.0
    pending_trace_construction_ms: float = 0.0
    trace_backend_ms: float = 0.0
    visibility_refresh_ms: float = 0.0
    geometry_build_ms: float = 0.0
    draw_group_build_ms: float = 0.0


@dataclass(frozen=True)
class FieldLinePreviewTraceStats:
    """Trace-shape summary for the currently active cached trace set."""

    total_raw_step_count: int = 0
    mean_raw_step_count: float = 0.0
    p50_raw_step_count: int = 0
    p95_raw_step_count: int = 0
    sink_hit_trace_count: int = 0
    stop_reason_counts: tuple[tuple[str, int], ...] = ()


@dataclass(frozen=True)
class FieldLinePreviewTraceId:
    """Stable identifier for one preview trace slot."""

    source_index: int
    pole: str
    seed_index: int


@dataclass(frozen=True)
class PendingFieldLineTrace:
    """Trace descriptor used while submitting new backend work."""

    trace_id: FieldLinePreviewTraceId
    request_trace: FieldLineTraceSeed
    ring_index: int
    effective_max_steps: int
    color: tuple[float, float, float, float] = DEFAULT_FIELD_LINE_COLOR


@dataclass(frozen=True)
class TraceGeometryRange:
    """Prefix geometry sizes after each trace in the current trace order."""

    coord_end: int = 0
    index_end: int = 0
    line_count: int = 0


@dataclass
class CachedFieldLineTrace:
    """Cached raw trace data for one stable preview trace id."""

    trace_id: FieldLinePreviewTraceId
    seed: Vec3
    direction: int
    ring_index: int
    effective_max_steps: int
    raw_points: tuple[Vec3, ...]
    stop_reason: FieldLineTraceStopReason
    sink_hit_point: Vec3 | None = None
    sink_hit_step_count: int | None = None

    @property
    def raw_step_count(self) -> int:
        """Return how many full integration steps are cached for this trace."""
        return max(0, len(self.raw_points) - 1)


@dataclass
class FieldLinePreviewTraceCache:
    """Reusable raw trace cache for one compatible preview configuration."""

    source_signatures: tuple[tuple[object, ...], ...]
    trajectory_signature: tuple[float, object]
    seed_layout_signature: tuple[object, ...]
    trace_options: FieldEvaluationOptions
    traces_by_id: dict[FieldLinePreviewTraceId, CachedFieldLineTrace] = field(default_factory=dict)
    trace_order: tuple[FieldLinePreviewTraceId, ...] = ()
    active_total_seed_count: int = 0
    sink_signature: tuple[tuple[Vec3, float, str], ...] | None = None
    visible_signature: tuple[tuple[int, ...], tuple[tuple[Vec3, float, str], ...]] | None = None
    visible_polylines: dict[FieldLinePreviewTraceId, tuple[Vec3, ...]] = field(default_factory=dict)
    geometry: FieldLinePreviewGeometry | None = None
    geometry_signature: tuple[object, ...] | None = None
    geometry_trace_ranges: tuple[TraceGeometryRange, ...] = ()


@dataclass(frozen=True)
class FieldLinePreviewBuildResult:
    """Incremental preview build output."""

    geometry: FieldLinePreviewGeometry
    draw_groups: tuple[FieldLinePreviewDrawGroup, ...]
    trace_cache: FieldLinePreviewTraceCache
    build_stats: FieldLinePreviewBuildStats
    build_timings: FieldLinePreviewBuildTimings = FieldLinePreviewBuildTimings()
    trace_stats: FieldLinePreviewTraceStats = FieldLinePreviewTraceStats()


@dataclass(frozen=True)
class PoleSeedPlacement:
    """One seed position plus the ring it belongs to."""

    seed: Vec3
    ring_index: int


def build_field_line_preview_geometry(
    sources: list[MagnetSource] | list[FieldLinePreviewSource],
    total_seed_count: int | None,
    settings: FieldLineSettings,
    preview_parameters: FieldLinePreviewParameters | None = None,
    scene_preview_settings: FieldLineScenePreviewSettings | None = None,
    trace_backend: FieldLineTraceBackend | None = None,
) -> FieldLinePreviewGeometry:
    """Generate field-line preview geometry from a complete trace job."""
    return build_cached_field_line_preview(
        sources,
        total_seed_count=total_seed_count,
        settings=settings,
        preview_parameters=preview_parameters,
        scene_preview_settings=scene_preview_settings,
        trace_backend=trace_backend,
        trace_cache=None,
    ).geometry


def _legacy_scene_preview_settings(
    *,
    total_seed_count: int | None,
    preview_parameters: FieldLinePreviewParameters,
    default_max_steps: int,
) -> FieldLineScenePreviewSettings:
    """Build scene-global preview settings from the older scene-wide parameters."""
    seed_budget = max(0, int(total_seed_count or 0))
    return FieldLineScenePreviewSettings(
        global_seed_cap_enabled=preview_parameters.seed_count_mode != "PER_MAGNET",
        global_seed_cap=seed_budget,
        default_max_steps=int(default_max_steps),
    )


def _legacy_source_preview_settings(
    *,
    preview_parameters: FieldLinePreviewParameters,
    scene_preview_settings: FieldLineScenePreviewSettings,
) -> FieldLineSourcePreviewSettings:
    """Build one per-source preview settings record from the older global blob."""
    return FieldLineSourcePreviewSettings(
        seed_budget_mode=(
            "RAW_COUNT" if preview_parameters.seed_count_mode == "PER_MAGNET" else "SHARE_FACTOR"
        ),
        raw_seed_count=int(scene_preview_settings.global_seed_cap),
        share_factor=1,
        trace_poles=preview_parameters.trace_poles,
        use_max_steps_override=False,
        max_steps_override=int(scene_preview_settings.default_max_steps),
        seed_offset_scale=float(preview_parameters.seed_offset_scale),
        seed_radius_start_scale=float(preview_parameters.seed_radius_start_scale),
        seed_radius_end_scale=float(preview_parameters.seed_radius_end_scale),
        seed_ring_mode=preview_parameters.seed_ring_mode,
        max_seeds_per_ring=int(preview_parameters.max_seeds_per_ring),
        seed_ring_count=int(preview_parameters.seed_ring_count),
        north_seed_angle=float(preview_parameters.north_seed_angle),
        south_seed_angle=float(preview_parameters.south_seed_angle),
        ring_styles=tuple(preview_parameters.ring_styles),
        sink_offset_scale=float(preview_parameters.sink_offset_scale),
        sink_radius_scale=float(preview_parameters.sink_radius_scale),
        sink_min_step_scale=float(preview_parameters.sink_min_step_scale),
    )


def _normalize_preview_sources(
    sources: list[MagnetSource] | list[FieldLinePreviewSource],
    *,
    total_seed_count: int | None,
    preview_parameters: FieldLinePreviewParameters,
    scene_preview_settings: FieldLineScenePreviewSettings | None,
    default_max_steps: int,
) -> tuple[list[FieldLinePreviewSource], FieldLineScenePreviewSettings]:
    """Return preview sources plus scene-global preview settings for one build."""
    if sources and isinstance(sources[0], FieldLinePreviewSource):
        effective_scene_settings = scene_preview_settings or FieldLineScenePreviewSettings(
            global_seed_cap_enabled=True,
            global_seed_cap=max(0, int(total_seed_count or 0)),
            default_max_steps=int(default_max_steps),
        )
        return list(sources), effective_scene_settings

    effective_scene_settings = scene_preview_settings or _legacy_scene_preview_settings(
        total_seed_count=total_seed_count,
        preview_parameters=preview_parameters,
        default_max_steps=default_max_steps,
    )
    source_preview = _legacy_source_preview_settings(
        preview_parameters=preview_parameters,
        scene_preview_settings=effective_scene_settings,
    )
    return (
        [FieldLinePreviewSource(source=source, preview=source_preview) for source in sources],
        effective_scene_settings,
    )


def _field_contributing_sources(
    sources: tuple[MagnetSource, ...],
) -> tuple[MagnetSource, ...]:
    """Return only the magnets that should contribute to field evaluation.

    Zero-strength magnets are still useful as seed-only tracer sources, but
    they should not participate in dipole-field summation.
    """
    return tuple(source for source in sources if abs(float(source.magnetization_strength)) > 0.0)


def build_cached_field_line_preview(
    sources: list[MagnetSource] | list[FieldLinePreviewSource],
    total_seed_count: int | None,
    settings: FieldLineSettings,
    preview_parameters: FieldLinePreviewParameters | None = None,
    scene_preview_settings: FieldLineScenePreviewSettings | None = None,
    trace_backend: FieldLineTraceBackend | None = None,
    trace_cache: FieldLinePreviewTraceCache | None = None,
) -> FieldLinePreviewBuildResult:
    """Generate field-line preview geometry while reusing compatible trace data.

    The preview builder owns seed and sink placement, but the actual line
    tracing now runs behind a separate complete-trace backend boundary. The
    default backend is still a direct Python reference implementation, while
    parallel backends can be supplied without changing the Blender-facing code.
    """
    build_start = perf_counter()
    seed_sink_generation_ms = 0.0
    pending_trace_construction_ms = 0.0
    trace_backend_ms = 0.0
    visibility_refresh_ms = 0.0
    geometry_build_ms = 0.0
    draw_group_build_ms = 0.0
    empty_geometry = FieldLinePreviewGeometry(coords=(), indices=(), line_count=0, seed_count=0)
    preview_parameters = preview_parameters or FieldLinePreviewParameters()
    trace_backend = trace_backend or DirectFieldLineTraceBackend()
    preview_sources, effective_scene_preview_settings = _normalize_preview_sources(
        sources,
        total_seed_count=total_seed_count,
        preview_parameters=preview_parameters,
        scene_preview_settings=scene_preview_settings,
        default_max_steps=settings.max_steps,
    )
    source_records = tuple(preview_source.source for preview_source in preview_sources)
    field_source_records = _field_contributing_sources(source_records)
    seed_layout_signature = _scene_seed_layout_signature(effective_scene_preview_settings)

    if not preview_sources:
        trace_cache = _prepare_trace_cache(
            trace_cache,
            source_signatures=(),
            trajectory_signature=_trajectory_signature(settings),
            seed_layout_signature=seed_layout_signature,
            trace_options=FieldEvaluationOptions(),
        )
        trace_cache.active_total_seed_count = 0
        trace_cache.seed_layout_signature = seed_layout_signature
        trace_cache.visible_signature = None
        trace_cache.geometry = empty_geometry
        trace_cache.geometry_signature = _geometry_signature(
            total_seed_count=0,
            effective_max_steps=(),
            sink_signature=(),
            seed_layout_signature=seed_layout_signature,
            source_seed_signatures=(),
        )
        trace_cache.geometry_trace_ranges = ()
        return FieldLinePreviewBuildResult(
            geometry=empty_geometry,
            draw_groups=(),
            trace_cache=trace_cache,
            build_stats=FieldLinePreviewBuildStats(),
            build_timings=FieldLinePreviewBuildTimings(
                total_build_ms=(perf_counter() - build_start) * 1000.0,
            ),
            trace_stats=FieldLinePreviewTraceStats(),
        )

    # The soften radius is a simple guard against singularities at the source.
    # Tying it loosely to source size makes it scale more naturally across very
    # small and very large magnets.
    soften_radius = max(max(source.size) for source in source_records) * 0.05
    soften_radius = max(soften_radius, 1.0e-4)
    trace_options = FieldEvaluationOptions(soften_radius=soften_radius)
    trace_cache = _prepare_trace_cache(
        trace_cache,
        source_signatures=tuple(_source_field_signature(source) for source in source_records),
        trajectory_signature=_trajectory_signature(settings),
        seed_layout_signature=seed_layout_signature,
        trace_options=trace_options,
    )
    seed_sink_start = perf_counter()
    south_sinks = tuple(
        build_negative_pole_sinks(
            preview_sources,
            step_size=settings.step_size,
        )
    )
    north_sinks = tuple(
        build_positive_pole_sinks(
            preview_sources,
            step_size=settings.step_size,
        )
    )
    all_sinks = south_sinks + north_sinks
    sink_signature = _sink_signature(all_sinks)
    south_sink_indices = tuple(range(len(south_sinks)))
    north_sink_indices = tuple(range(len(south_sinks), len(all_sinks)))
    seed_sink_generation_ms += (perf_counter() - seed_sink_start) * 1000.0
    pending_trace_start = perf_counter()
    desired_pending_traces = _build_pending_traces_for_total_seed_count(
        preview_sources,
        scene_preview_settings=effective_scene_preview_settings,
        south_sink_indices=south_sink_indices,
        north_sink_indices=north_sink_indices,
    )
    pending_trace_construction_ms += (perf_counter() - pending_trace_start) * 1000.0
    active_trace_ids = tuple(pending_trace.trace_id for pending_trace in desired_pending_traces)
    desired_trace_count = len(active_trace_ids)
    desired_effective_max_steps = tuple(
        int(pending_trace.effective_max_steps) for pending_trace in desired_pending_traces
    )
    desired_visible_signature = (desired_effective_max_steps, sink_signature)
    desired_geometry_signature = _geometry_signature(
        total_seed_count=desired_trace_count,
        effective_max_steps=desired_effective_max_steps,
        sink_signature=sink_signature,
        seed_layout_signature=seed_layout_signature,
        source_seed_signatures=tuple(
            _source_preview_seed_signature(
                preview_source,
                scene_preview_settings=effective_scene_preview_settings,
            )
            for preview_source in preview_sources
        ),
    )
    generated_trace_count = len(trace_cache.trace_order)
    desired_effective_max_steps_by_trace_id = {
        pending_trace.trace_id: int(pending_trace.effective_max_steps)
        for pending_trace in desired_pending_traces
    }

    trace_colors = _build_trace_colors(desired_pending_traces)

    if (
        generated_trace_count >= desired_trace_count
        and trace_cache.visible_signature == desired_visible_signature
        and trace_cache.geometry_signature == desired_geometry_signature
        and trace_cache.geometry is not None
    ):
        trace_cache.active_total_seed_count = desired_trace_count
        draw_group_start = perf_counter()
        draw_groups = _build_draw_groups(
            trace_cache.geometry,
            trace_cache.geometry_trace_ranges,
            trace_colors,
        )
        draw_group_build_ms += (perf_counter() - draw_group_start) * 1000.0
        return FieldLinePreviewBuildResult(
            geometry=trace_cache.geometry,
            draw_groups=draw_groups,
            trace_cache=trace_cache,
            build_stats=FieldLinePreviewBuildStats(
                active_trace_count=desired_trace_count,
                reused_trace_count=desired_trace_count,
            ),
            build_timings=FieldLinePreviewBuildTimings(
                total_build_ms=(perf_counter() - build_start) * 1000.0,
                seed_sink_generation_ms=seed_sink_generation_ms,
                pending_trace_construction_ms=pending_trace_construction_ms,
                draw_group_build_ms=draw_group_build_ms,
            ),
            trace_stats=_summarize_active_trace_statistics(trace_cache.traces_by_id, active_trace_ids),
        )

    backend_request_count = 0
    new_trace_count = 0
    traced_new_seed_count = 0
    extended_trace_count = 0
    sinks_changed = trace_cache.sink_signature != sink_signature
    active_trace_id_set = set(active_trace_ids)
    trace_cache.trace_order = active_trace_ids + tuple(
        trace_id for trace_id in trace_cache.trace_order if trace_id not in active_trace_id_set
    )

    active_entries: dict[FieldLinePreviewTraceId, CachedFieldLineTrace] = {}
    pending_traces_to_trace: list[PendingFieldLineTrace] = []
    traced_trace_ids: set[FieldLinePreviewTraceId] = set()
    reused_trace_count = 0

    for pending_trace in desired_pending_traces:
        cached_entry = trace_cache.traces_by_id.get(pending_trace.trace_id)
        if cached_entry is None:
            new_trace_count += 1
            pending_traces_to_trace.append(pending_trace)
            continue

        if (
            cached_entry.seed != pending_trace.request_trace.seed
            or cached_entry.direction != pending_trace.request_trace.direction
        ):
            pending_traces_to_trace.append(pending_trace)
            continue

        refreshed_entry = _refresh_cached_trace_metadata(cached_entry, pending_trace)
        if refreshed_entry is not cached_entry:
            trace_cache.traces_by_id[pending_trace.trace_id] = refreshed_entry
        active_entries[pending_trace.trace_id] = refreshed_entry
        reused_trace_count += 1

    traced_new_seed_count = len(pending_traces_to_trace)
    new_traces_by_max_steps: dict[int, list[PendingFieldLineTrace]] = {}
    for pending_trace in pending_traces_to_trace:
        new_traces_by_max_steps.setdefault(int(pending_trace.effective_max_steps), []).append(pending_trace)

    for effective_max_steps, grouped_pending_traces in new_traces_by_max_steps.items():
        backend_request_count += 1
        trace_backend_start = perf_counter()
        request_settings = _settings_with_max_steps(settings, effective_max_steps)
        for pending_trace, record in zip(
            grouped_pending_traces,
            _trace_records_for_request(
                tuple(pending_trace.request_trace for pending_trace in grouped_pending_traces),
                field_source_records,
                request_settings,
                trace_options,
                all_sinks,
                trace_backend,
            ),
            strict=True,
        ):
            cached_entry = _cache_entry_from_record(pending_trace, record)
            trace_cache.traces_by_id[pending_trace.trace_id] = cached_entry
            active_entries[pending_trace.trace_id] = cached_entry
            traced_trace_ids.add(pending_trace.trace_id)
        trace_backend_ms += (perf_counter() - trace_backend_start) * 1000.0

    if sinks_changed:
        for trace_id in active_trace_ids:
            if trace_id in traced_trace_ids:
                continue

            entry = active_entries[trace_id]
            reclipped_entry = _reclip_cached_trace(
                entry,
                sinks=_active_sinks_for_direction(
                    entry.direction,
                    south_sinks=south_sinks,
                    north_sinks=north_sinks,
                ),
            )
            trace_cache.traces_by_id[trace_id] = reclipped_entry
            active_entries[trace_id] = reclipped_entry

    extendable_trace_ids_by_step_count: dict[int, list[FieldLinePreviewTraceId]] = {}

    for trace_id in active_trace_ids:
        entry = active_entries[trace_id]
        effective_max_steps = desired_effective_max_steps_by_trace_id.get(
            trace_id,
            entry.effective_max_steps,
        )
        if entry.raw_step_count >= effective_max_steps:
            continue

        if entry.sink_hit_step_count is not None:
            continue

        additional_steps = effective_max_steps - entry.raw_step_count
        if additional_steps <= 0:
            continue

        extendable_trace_ids_by_step_count.setdefault(additional_steps, []).append(trace_id)

    for additional_steps, trace_ids_to_extend in extendable_trace_ids_by_step_count.items():
        backend_request_count += 1
        extended_trace_count += len(trace_ids_to_extend)
        extension_settings = _settings_with_max_steps(settings, additional_steps)
        extension_traces = tuple(
            FieldLineTraceSeed(
                seed=active_entries[trace_id].raw_points[-1],
                direction=active_entries[trace_id].direction,
                sink_indices=_sink_indices_for_direction(
                    active_entries[trace_id].direction,
                    south_sink_indices=south_sink_indices,
                    north_sink_indices=north_sink_indices,
                ),
                source_index=trace_id.source_index,
                pole=trace_id.pole,
                ring_index=active_entries[trace_id].ring_index,
                seed_index=trace_id.seed_index,
            )
            for trace_id in trace_ids_to_extend
        )
        trace_backend_start = perf_counter()
        for trace_id, record in zip(
            trace_ids_to_extend,
            _trace_records_for_request(
                extension_traces,
                field_source_records,
                extension_settings,
                trace_options,
                all_sinks,
                trace_backend,
            ),
            strict=True,
        ):
            merged_entry = _merge_cached_trace(active_entries[trace_id], record)
            trace_cache.traces_by_id[trace_id] = merged_entry
            active_entries[trace_id] = merged_entry
        trace_backend_ms += (perf_counter() - trace_backend_start) * 1000.0

    visibility_refresh_start = perf_counter()
    if trace_cache.visible_signature != desired_visible_signature:
        traces_to_refresh = list(active_trace_ids)
    else:
        traces_to_refresh = [
            trace_id for trace_id in active_trace_ids if trace_id not in trace_cache.visible_polylines
        ]
        traces_to_refresh.extend(trace_id for trace_id in traced_trace_ids if trace_id in active_trace_id_set)

    if trace_cache.visible_signature == desired_visible_signature and extended_trace_count:
        traces_to_refresh.extend(
            trace_id
            for trace_ids in extendable_trace_ids_by_step_count.values()
            for trace_id in trace_ids
        )

    for trace_id in dict.fromkeys(traces_to_refresh):
        trace_cache.visible_polylines[trace_id] = _visible_polyline_for_cached_trace(
            active_entries[trace_id],
            max_steps=desired_effective_max_steps_by_trace_id.get(
                trace_id,
                active_entries[trace_id].effective_max_steps,
            ),
        )
    visibility_refresh_ms += (perf_counter() - visibility_refresh_start) * 1000.0

    trace_cache.seed_layout_signature = seed_layout_signature
    trace_cache.visible_signature = desired_visible_signature
    trace_cache.sink_signature = sink_signature
    geometry_build_start = perf_counter()
    geometry = _build_geometry_for_active_traces(
        trace_cache=trace_cache,
        active_trace_ids=active_trace_ids,
        desired_visible_signature=desired_visible_signature,
        desired_geometry_signature=desired_geometry_signature,
    )
    geometry_build_ms += (perf_counter() - geometry_build_start) * 1000.0
    trace_cache.active_total_seed_count = desired_trace_count
    draw_group_start = perf_counter()
    draw_groups = _build_draw_groups(
        geometry,
        trace_cache.geometry_trace_ranges,
        trace_colors,
    )
    draw_group_build_ms += (perf_counter() - draw_group_start) * 1000.0
    return FieldLinePreviewBuildResult(
        geometry=geometry,
        draw_groups=draw_groups,
        trace_cache=trace_cache,
        build_stats=FieldLinePreviewBuildStats(
            active_trace_count=len(active_trace_ids),
            reused_trace_count=reused_trace_count,
            new_trace_count=new_trace_count,
            extended_trace_count=extended_trace_count,
            traced_seed_count=traced_new_seed_count + extended_trace_count,
            backend_request_count=backend_request_count,
        ),
        build_timings=FieldLinePreviewBuildTimings(
            total_build_ms=(perf_counter() - build_start) * 1000.0,
            seed_sink_generation_ms=seed_sink_generation_ms,
            pending_trace_construction_ms=pending_trace_construction_ms,
            trace_backend_ms=trace_backend_ms,
            visibility_refresh_ms=visibility_refresh_ms,
            geometry_build_ms=geometry_build_ms,
            draw_group_build_ms=draw_group_build_ms,
        ),
        trace_stats=_summarize_active_trace_statistics(active_entries, active_trace_ids),
    )


def build_all_positive_pole_seeds(
    sources: list[MagnetSource],
    total_seed_count: int,
    preview_parameters: FieldLinePreviewParameters,
) -> list[Vec3]:
    """Build the whole-scene positive-pole seed list used by the preview."""
    seeds: list[Vec3] = []
    preview_sources, scene_preview_settings = _normalize_preview_sources(
        sources,
        total_seed_count=total_seed_count,
        preview_parameters=preview_parameters,
        scene_preview_settings=None,
        default_max_steps=96,
    )

    for preview_source, seed_budget in zip(
        preview_sources,
        _allocate_source_seed_budgets(
            preview_sources,
            scene_preview_settings=scene_preview_settings,
        ),
        strict=True,
    ):
        source = preview_source.source
        source_preview = preview_source.preview
        seeds.extend(
            placement.seed
            for placement in build_positive_pole_seed_placements(
                source,
                seed_budget,
                offset_scale=source_preview.seed_offset_scale,
                radius_start_scale=source_preview.seed_radius_start_scale,
                radius_end_scale=source_preview.seed_radius_end_scale,
                ring_mode=source_preview.seed_ring_mode,
                max_seeds_per_ring=source_preview.max_seeds_per_ring,
                ring_count=source_preview.seed_ring_count,
                spawn_angle=source_preview.north_seed_angle,
                ring_seed_caps=_ring_seed_caps_for_pole(
                    source_preview,
                    pole="north",
                    ring_count=source_preview.seed_ring_count,
                ),
            )
        )

    return seeds


def _prepare_trace_cache(
    trace_cache: FieldLinePreviewTraceCache | None,
    source_signatures: tuple[tuple[object, ...], ...],
    trajectory_signature: tuple[float, object],
    seed_layout_signature: tuple[object, ...],
    trace_options: FieldEvaluationOptions,
) -> FieldLinePreviewTraceCache:
    """Return a compatible trace cache or replace it with a fresh one."""
    if (
        trace_cache is not None
        and trace_cache.source_signatures == source_signatures
        and trace_cache.trajectory_signature == trajectory_signature
        and trace_cache.trace_options == trace_options
    ):
        return trace_cache

    return FieldLinePreviewTraceCache(
        source_signatures=source_signatures,
        trajectory_signature=trajectory_signature,
        seed_layout_signature=seed_layout_signature,
        trace_options=trace_options,
    )


def _settings_with_max_steps(settings: FieldLineSettings, max_steps: int) -> FieldLineSettings:
    """Clone field-line settings while replacing only the active step budget."""
    return FieldLineSettings(
        step_size=settings.step_size,
        max_steps=max(0, int(max_steps)),
        integrator=settings.integrator,
    )


def _trajectory_signature(settings: FieldLineSettings) -> tuple[float, object]:
    """Return the subset of trace settings that change the actual field path."""
    return (
        float(settings.step_size),
        settings.integrator,
    )


def _source_field_signature(source: MagnetSource) -> tuple[object, ...]:
    """Return the source fields that affect tracing, excluding seed-frame-only data.

    The current preview field model is still a point dipole, so rotating a
    source around its own magnetization axis does not change the field itself
    even though it should rotate the source's seed rings.
    """
    return (
        source.shape,
        source.position,
        source.size,
        source.magnetization_axis,
        float(source.magnetization_strength),
    )


def _source_seed_signature(source: MagnetSource) -> tuple[object, ...]:
    """Return the source fields that affect seed placement and seed-frame orientation."""
    return (
        source.position,
        source.size,
        source.orientation,
        source.magnetization_axis,
    )


def effective_max_steps_for_source(
    preview_source: FieldLinePreviewSource,
    scene_preview_settings: FieldLineScenePreviewSettings,
) -> int:
    """Return the step budget used for traces seeded from one source."""
    if preview_source.preview.use_max_steps_override:
        return max(0, int(preview_source.preview.max_steps_override))
    return max(0, int(scene_preview_settings.default_max_steps))


def _scene_seed_layout_signature(
    scene_preview_settings: FieldLineScenePreviewSettings,
) -> tuple[object, ...]:
    """Return scene-global preview settings that change seed allocation."""
    return (
        bool(scene_preview_settings.global_seed_cap_enabled),
        int(scene_preview_settings.global_seed_cap),
        int(scene_preview_settings.default_max_steps),
    )


def _source_preview_seed_signature(
    preview_source: FieldLinePreviewSource,
    *,
    scene_preview_settings: FieldLineScenePreviewSettings,
) -> tuple[object, ...]:
    """Return one source's seed-layout and visibility signature."""
    preview = preview_source.preview
    return (
        _source_seed_signature(preview_source.source),
        preview.seed_budget_mode,
        int(preview.raw_seed_count),
        int(preview.share_factor),
        preview.trace_poles,
        bool(preview.use_max_steps_override),
        int(preview.max_steps_override),
        int(effective_max_steps_for_source(preview_source, scene_preview_settings)),
        float(preview.seed_offset_scale),
        float(preview.seed_radius_start_scale),
        float(preview.seed_radius_end_scale),
        preview.seed_ring_mode,
        int(preview.max_seeds_per_ring),
        int(preview.seed_ring_count),
        float(preview.north_seed_angle),
        float(preview.south_seed_angle),
        float(preview.sink_offset_scale),
        float(preview.sink_radius_scale),
        float(preview.sink_min_step_scale),
        _ring_cap_signature(preview),
    )


def _sink_signature(sinks: tuple[FieldLineSink, ...]) -> tuple[tuple[Vec3, float, str], ...]:
    """Return a stable sink signature for visibility invalidation."""
    return tuple((sink.center, float(sink.radius), sink.source_name) for sink in sinks)


def _ring_style_lookup(preview_parameters) -> dict[tuple[str, int], FieldLinePreviewRingStyle]:
    """Return the current ring-style entries keyed by pole and ring index."""
    return {
        (style.pole.lower(), int(style.ring_index)): style
        for style in preview_parameters.ring_styles
    }


def _ring_cap_signature(preview_parameters) -> tuple[tuple[str, int, int], ...]:
    """Return the style caps that change seed placement."""
    if preview_parameters.seed_ring_mode != "RING_COUNT":
        return ()

    signature: list[tuple[str, int, int]] = []
    for pole in _active_poles(preview_parameters.trace_poles):
        for ring_index, cap in enumerate(
            _ring_seed_caps_for_pole(
                preview_parameters,
                pole=pole,
                ring_count=preview_parameters.seed_ring_count,
            )
            or ()
        ):
            signature.append((pole, ring_index, 0 if cap is None else int(cap)))

    return tuple(signature)


def _summarize_active_trace_statistics(
    trace_lookup: dict[FieldLinePreviewTraceId, CachedFieldLineTrace],
    active_trace_ids: tuple[FieldLinePreviewTraceId, ...],
) -> FieldLinePreviewTraceStats:
    """Summarize raw-step and stop-reason data for the active trace set."""
    if not active_trace_ids:
        return FieldLinePreviewTraceStats()

    entries = [trace_lookup[trace_id] for trace_id in active_trace_ids if trace_id in trace_lookup]
    if not entries:
        return FieldLinePreviewTraceStats()

    raw_step_counts = sorted(entry.raw_step_count for entry in entries)
    total_raw_step_count = sum(raw_step_counts)
    stop_reason_counts = {
        "max_steps": 0,
        "sink": 0,
    }
    sink_hit_trace_count = 0
    for entry in entries:
        if entry.stop_reason == FieldLineTraceStopReason.SINK:
            stop_reason_counts["sink"] += 1
        else:
            stop_reason_counts["max_steps"] += 1
        if entry.sink_hit_step_count is not None:
            sink_hit_trace_count += 1

    return FieldLinePreviewTraceStats(
        total_raw_step_count=total_raw_step_count,
        mean_raw_step_count=(total_raw_step_count / len(raw_step_counts)),
        p50_raw_step_count=_nearest_rank_step_count(raw_step_counts, 0.50),
        p95_raw_step_count=_nearest_rank_step_count(raw_step_counts, 0.95),
        sink_hit_trace_count=sink_hit_trace_count,
        stop_reason_counts=tuple(
            (name, stop_reason_counts[name])
            for name in ("max_steps", "sink")
        ),
    )


def _nearest_rank_step_count(step_counts: list[int], percentile: float) -> int:
    """Return a nearest-rank percentile from an already sorted step-count list."""
    if not step_counts:
        return 0
    rank = max(1, math.ceil(float(percentile) * len(step_counts)))
    return int(step_counts[min(len(step_counts) - 1, rank - 1)])


def _ring_seed_caps_for_pole(
    preview_parameters,
    pole: str,
    ring_count: int,
) -> tuple[int | None, ...] | None:
    """Return the explicit per-ring caps for one pole when ring count is fixed."""
    if preview_parameters.seed_ring_mode != "RING_COUNT" or ring_count <= 0:
        return None

    style_lookup = _ring_style_lookup(preview_parameters)
    caps = tuple(
        (
            None
            if style_lookup.get((pole, ring_index)) is None
            or style_lookup[(pole, ring_index)].max_seed_count is None
            or style_lookup[(pole, ring_index)].max_seed_count <= 0
            else int(style_lookup[(pole, ring_index)].max_seed_count)
        )
        for ring_index in range(ring_count)
    )
    return caps


def _color_for_ring(
    style_lookup: dict[tuple[str, int], FieldLinePreviewRingStyle],
    pole: str,
    ring_index: int,
) -> tuple[float, float, float, float]:
    """Return the display color for one pole/ring pair."""
    style = style_lookup.get((pole, ring_index))
    return DEFAULT_FIELD_LINE_COLOR if style is None else style.color


def _build_trace_colors(
    pending_traces: tuple[PendingFieldLineTrace, ...],
) -> tuple[tuple[float, float, float, float], ...]:
    """Return the draw color for every active trace."""
    return tuple(pending_trace.color for pending_trace in pending_traces)


def _geometry_signature(
    total_seed_count: int,
    effective_max_steps: tuple[int, ...],
    sink_signature: tuple[tuple[Vec3, float, str], ...],
    seed_layout_signature: tuple[object, ...],
    source_seed_signatures: tuple[tuple[object, ...], ...],
) -> tuple[object, ...]:
    """Return the cached geometry signature for the current visible state."""
    return (
        int(total_seed_count),
        tuple(int(step_count) for step_count in effective_max_steps),
        sink_signature,
        seed_layout_signature,
        source_seed_signatures,
    )


def _build_pending_traces_for_total_seed_count(
    preview_sources: list[FieldLinePreviewSource],
    scene_preview_settings: FieldLineScenePreviewSettings,
    south_sink_indices: tuple[int, ...],
    north_sink_indices: tuple[int, ...],
) -> tuple[PendingFieldLineTrace, ...]:
    """Build the full logical trace order for the current seed budget."""
    if not preview_sources:
        return ()

    seed_budgets = _allocate_source_seed_budgets(
        preview_sources,
        scene_preview_settings=scene_preview_settings,
    )
    traces_by_source = [
        _build_source_pending_traces(
            preview_source=preview_source,
            source_index=source_index,
            seed_budget=seed_budget,
            scene_preview_settings=scene_preview_settings,
            south_sink_indices=south_sink_indices,
            north_sink_indices=north_sink_indices,
        )
        for source_index, (preview_source, seed_budget) in enumerate(
            zip(preview_sources, seed_budgets, strict=True)
        )
    ]
    return _interleave_source_trace_sequences(traces_by_source)


def _allocate_source_seed_budgets(
    preview_sources: list[FieldLinePreviewSource],
    *,
    scene_preview_settings: FieldLineScenePreviewSettings,
) -> tuple[int, ...]:
    """Return the per-source seed budgets after global-cap allocation rules."""
    if not preview_sources:
        return ()

    if not scene_preview_settings.global_seed_cap_enabled:
        return tuple(
            max(0, int(preview_source.preview.raw_seed_count))
            for preview_source in preview_sources
        )

    global_seed_cap = max(0, int(scene_preview_settings.global_seed_cap))
    raw_budgets = [
        max(0, int(preview_source.preview.raw_seed_count))
        if preview_source.preview.seed_budget_mode == "RAW_COUNT"
        else 0
        for preview_source in preview_sources
    ]
    share_weights = [
        max(0, int(preview_source.preview.share_factor))
        if preview_source.preview.seed_budget_mode == "SHARE_FACTOR"
        else 0
        for preview_source in preview_sources
    ]
    raw_total = sum(raw_budgets)
    if raw_total >= global_seed_cap:
        return tuple(raw_budgets)

    remaining_budget = global_seed_cap - raw_total
    total_share_weight = sum(share_weights)
    if remaining_budget <= 0 or total_share_weight <= 0:
        return tuple(raw_budgets)

    share_allocations = [0] * len(preview_sources)
    share_remainders: list[tuple[float, int]] = []
    assigned_share_total = 0
    for source_index, share_weight in enumerate(share_weights):
        if share_weight <= 0:
            continue
        exact_share = remaining_budget * (share_weight / total_share_weight)
        floor_share = int(math.floor(exact_share))
        share_allocations[source_index] = floor_share
        assigned_share_total += floor_share
        share_remainders.append((exact_share - floor_share, source_index))

    remaining_slots = remaining_budget - assigned_share_total
    for _, source_index in sorted(
        share_remainders,
        key=lambda item: (-item[0], item[1]),
    )[:remaining_slots]:
        share_allocations[source_index] += 1

    return tuple(
        raw_budgets[source_index] + share_allocations[source_index]
        for source_index in range(len(preview_sources))
    )


def _active_poles(trace_poles: str) -> tuple[str, ...]:
    """Return the pole names that should launch traces."""
    if trace_poles == "NORTH":
        return ("north",)
    if trace_poles == "SOUTH":
        return ("south",)
    return ("north", "south")


def _preferred_pole_sequence(source_index: int, trace_poles: str) -> tuple[str, ...]:
    """Return the stable local pole order for one source."""
    active_poles = _active_poles(trace_poles)
    if len(active_poles) <= 1:
        return active_poles

    return ("north", "south") if source_index % 2 == 0 else ("south", "north")


def _build_source_pending_traces(
    preview_source: FieldLinePreviewSource,
    source_index: int,
    seed_budget: int,
    scene_preview_settings: FieldLineScenePreviewSettings,
    south_sink_indices: tuple[int, ...],
    north_sink_indices: tuple[int, ...],
) -> tuple[PendingFieldLineTrace, ...]:
    """Build one source's local trace sequence before scene-wide interleaving."""
    if seed_budget <= 0:
        return ()

    source = preview_source.source
    preview_parameters = preview_source.preview
    style_lookup = _ring_style_lookup(preview_parameters)
    preferred_poles = _preferred_pole_sequence(source_index, preview_parameters.trace_poles)
    capacities = {
        "north": _pole_seed_capacity(preview_parameters, pole="north", seed_budget=seed_budget),
        "south": _pole_seed_capacity(preview_parameters, pole="south", seed_budget=seed_budget),
    }
    assigned_poles: list[str] = []
    seed_counts = {"north": 0, "south": 0}

    for local_slot in range(seed_budget):
        preferred_pole = preferred_poles[local_slot % len(preferred_poles)]
        candidate_poles = (preferred_pole,) + tuple(
            pole_name for pole_name in preferred_poles if pole_name != preferred_pole
        )
        chosen_pole = next(
            (
                pole_name
                for pole_name in candidate_poles
                if seed_counts[pole_name] < capacities[pole_name]
            ),
            None,
        )
        if chosen_pole is None:
            break

        assigned_poles.append(chosen_pole)
        seed_counts[chosen_pole] += 1

    north_layout = tuple(
        build_positive_pole_seed_placements(
            source,
            seed_counts["north"],
            offset_scale=preview_parameters.seed_offset_scale,
            radius_start_scale=preview_parameters.seed_radius_start_scale,
            radius_end_scale=preview_parameters.seed_radius_end_scale,
            ring_mode=preview_parameters.seed_ring_mode,
            max_seeds_per_ring=preview_parameters.max_seeds_per_ring,
            ring_count=preview_parameters.seed_ring_count,
            spawn_angle=preview_parameters.north_seed_angle,
            ring_seed_caps=_ring_seed_caps_for_pole(
                preview_parameters,
                pole="north",
                ring_count=preview_parameters.seed_ring_count,
            ),
        )
        if seed_counts["north"] > 0
        else ()
    )
    south_layout = tuple(
        build_negative_pole_seed_placements(
            source,
            seed_counts["south"],
            offset_scale=preview_parameters.seed_offset_scale,
            radius_start_scale=preview_parameters.seed_radius_start_scale,
            radius_end_scale=preview_parameters.seed_radius_end_scale,
            ring_mode=preview_parameters.seed_ring_mode,
            max_seeds_per_ring=preview_parameters.max_seeds_per_ring,
            ring_count=preview_parameters.seed_ring_count,
            spawn_angle=preview_parameters.south_seed_angle,
            ring_seed_caps=_ring_seed_caps_for_pole(
                preview_parameters,
                pole="south",
                ring_count=preview_parameters.seed_ring_count,
            ),
        )
        if seed_counts["south"] > 0
        else ()
    )

    next_seed_index = {"north": 0, "south": 0}
    local_traces: list[PendingFieldLineTrace] = []
    for chosen_pole in assigned_poles:
        seed_index = next_seed_index[chosen_pole]
        placement = north_layout[seed_index] if chosen_pole == "north" else south_layout[seed_index]
        local_traces.append(
            PendingFieldLineTrace(
                trace_id=FieldLinePreviewTraceId(
                    source_index=source_index,
                    pole=chosen_pole,
                    seed_index=seed_index,
                ),
                request_trace=FieldLineTraceSeed(
                    seed=placement.seed,
                    direction=1 if chosen_pole == "north" else -1,
                    sink_indices=south_sink_indices if chosen_pole == "north" else north_sink_indices,
                    source_index=source_index,
                    pole=chosen_pole,
                    ring_index=placement.ring_index,
                    seed_index=seed_index,
                ),
                ring_index=placement.ring_index,
                effective_max_steps=effective_max_steps_for_source(
                    preview_source,
                    scene_preview_settings,
                ),
                color=_color_for_ring(style_lookup, chosen_pole, placement.ring_index),
            )
        )
        next_seed_index[chosen_pole] += 1

    return tuple(local_traces)


def _pole_seed_capacity(
    preview_parameters: FieldLinePreviewParameters,
    pole: str,
    seed_budget: int,
) -> int:
    """Return how many seeds one pole can contribute under the current rules."""
    if preview_parameters.trace_poles == "NORTH" and pole != "north":
        return 0
    if preview_parameters.trace_poles == "SOUTH" and pole != "south":
        return 0
    if seed_budget <= 0:
        return 0
    if preview_parameters.seed_ring_mode != "RING_COUNT":
        return seed_budget

    ring_caps = _ring_seed_caps_for_pole(
        preview_parameters,
        pole=pole,
        ring_count=preview_parameters.seed_ring_count,
    )
    if ring_caps is None:
        return seed_budget

    normalized_caps = _normalize_ring_seed_caps(ring_caps, preview_parameters.seed_ring_count)
    if any(cap is None for cap in normalized_caps):
        return seed_budget

    return min(seed_budget, sum(cap for cap in normalized_caps if cap is not None))


def _interleave_source_trace_sequences(
    traces_by_source: list[tuple[PendingFieldLineTrace, ...]],
) -> tuple[PendingFieldLineTrace, ...]:
    """Interleave each source's local trace sequence in a stable round-robin order."""
    if not traces_by_source:
        return ()

    pending_traces: list[PendingFieldLineTrace] = []
    longest_sequence = max((len(traces) for traces in traces_by_source), default=0)
    for local_index in range(longest_sequence):
        for traces in traces_by_source:
            if local_index < len(traces):
                pending_traces.append(traces[local_index])

    return tuple(pending_traces)


def _trace_records_for_request(
    traces: tuple[FieldLineTraceSeed, ...],
    sources: tuple[MagnetSource, ...],
    settings: FieldLineSettings,
    options: FieldEvaluationOptions,
    sinks: tuple[FieldLineSink, ...],
    trace_backend: FieldLineTraceBackend,
) -> tuple[FieldLineTraceRecord, ...]:
    """Submit one backend request and normalize the returned trace record shape."""
    if not traces:
        return ()

    result = trace_backend.trace_field_lines(
        FieldLineTraceRequest(
            traces=traces,
            sources=sources,
            settings=settings,
            options=options,
            sinks=sinks,
        )
    )
    trace_records = getattr(result, "traces", None)
    if trace_records is not None:
        return tuple(trace_records)

    # Fallback for simple test doubles that only return visible polylines.
    return tuple(
        FieldLineTraceRecord(
            raw_points=tuple(polyline),
            visible_points=tuple(polyline),
            # Simple test doubles only expose the currently visible polyline,
            # not full raw-step data, so treat them as terminal to avoid a
            # bogus "extend this cached trace" follow-up request.
            stop_reason=FieldLineTraceStopReason.SINK,
        )
        for polyline in result.polylines
    )


def _cache_entry_from_record(
    pending_trace: PendingFieldLineTrace,
    record: FieldLineTraceRecord,
) -> CachedFieldLineTrace:
    """Convert one backend record into a reusable cached trace entry."""
    sink_hit_point = None
    sink_hit_step_count = None
    if record.stop_reason == FieldLineTraceStopReason.SINK and record.visible_points:
        sink_hit_point = record.visible_points[-1]
        sink_hit_step_count = len(record.visible_points) - 1

    return CachedFieldLineTrace(
        trace_id=pending_trace.trace_id,
        seed=pending_trace.request_trace.seed,
        direction=pending_trace.request_trace.direction,
        ring_index=pending_trace.ring_index,
        effective_max_steps=pending_trace.effective_max_steps,
        raw_points=record.raw_points,
        stop_reason=record.stop_reason,
        sink_hit_point=sink_hit_point,
        sink_hit_step_count=sink_hit_step_count,
    )


def _refresh_cached_trace_metadata(
    cached_trace: CachedFieldLineTrace,
    pending_trace: PendingFieldLineTrace,
) -> CachedFieldLineTrace:
    """Return a cached trace with updated per-build ring and max-step metadata."""
    if (
        cached_trace.ring_index == pending_trace.ring_index
        and cached_trace.effective_max_steps == pending_trace.effective_max_steps
    ):
        return cached_trace

    return CachedFieldLineTrace(
        trace_id=cached_trace.trace_id,
        seed=cached_trace.seed,
        direction=cached_trace.direction,
        ring_index=pending_trace.ring_index,
        effective_max_steps=pending_trace.effective_max_steps,
        raw_points=cached_trace.raw_points,
        stop_reason=cached_trace.stop_reason,
        sink_hit_point=cached_trace.sink_hit_point,
        sink_hit_step_count=cached_trace.sink_hit_step_count,
    )


def _merge_cached_trace(
    cached_trace: CachedFieldLineTrace,
    extension_record: FieldLineTraceRecord,
) -> CachedFieldLineTrace:
    """Append newly traced raw points onto an existing cached trace."""
    new_raw_points = (
        cached_trace.raw_points + extension_record.raw_points[1:]
        if len(extension_record.raw_points) > 1
        else cached_trace.raw_points
    )
    return CachedFieldLineTrace(
        trace_id=cached_trace.trace_id,
        seed=cached_trace.seed,
        direction=cached_trace.direction,
        ring_index=cached_trace.ring_index,
        effective_max_steps=cached_trace.effective_max_steps,
        raw_points=new_raw_points,
        stop_reason=extension_record.stop_reason,
        sink_hit_point=(
            extension_record.visible_points[-1]
            if extension_record.stop_reason == FieldLineTraceStopReason.SINK and extension_record.visible_points
            else None
        ),
        sink_hit_step_count=(
            cached_trace.raw_step_count + len(extension_record.visible_points) - 1
            if extension_record.stop_reason == FieldLineTraceStopReason.SINK and extension_record.visible_points
            else None
        ),
    )


def _reclip_cached_trace(
    cached_trace: CachedFieldLineTrace,
    sinks: tuple[FieldLineSink, ...],
) -> CachedFieldLineTrace:
    """Refresh sink-hit metadata for the current sink layout."""
    visible_points, sink_clipped = _build_visible_polyline(
        cached_trace.raw_points,
        max_steps=cached_trace.raw_step_count,
        sinks=sinks,
    )
    return CachedFieldLineTrace(
        trace_id=cached_trace.trace_id,
        seed=cached_trace.seed,
        direction=cached_trace.direction,
        ring_index=cached_trace.ring_index,
        effective_max_steps=cached_trace.effective_max_steps,
        raw_points=cached_trace.raw_points,
        stop_reason=cached_trace.stop_reason,
        sink_hit_point=visible_points[-1] if sink_clipped and visible_points else None,
        sink_hit_step_count=(len(visible_points) - 1) if sink_clipped and visible_points else None,
    )


def _visible_polyline_for_cached_trace(
    cached_trace: CachedFieldLineTrace,
    max_steps: int,
) -> tuple[Vec3, ...]:
    """Return the visible polyline for a cached trace without redoing sink math."""
    if not cached_trace.raw_points:
        return ()

    allowed_step_count = min(cached_trace.raw_step_count, max(0, max_steps))
    if (
        cached_trace.sink_hit_step_count is not None
        and cached_trace.sink_hit_point is not None
        and allowed_step_count >= cached_trace.sink_hit_step_count
    ):
        return cached_trace.raw_points[: cached_trace.sink_hit_step_count] + (cached_trace.sink_hit_point,)

    return cached_trace.raw_points[: allowed_step_count + 1]


def _build_visible_polyline(
    raw_points: tuple[Vec3, ...],
    max_steps: int,
    sinks: tuple[FieldLineSink, ...],
) -> tuple[tuple[Vec3, ...], bool]:
    """Return the current visible polyline after step truncation and sink clipping."""
    if not raw_points:
        return (), False

    allowed_point_count = min(len(raw_points), max(0, max_steps) + 1)
    clipped_points = raw_points[:allowed_point_count]
    if len(clipped_points) < 2 or not sinks:
        return clipped_points, False

    visible_points = [clipped_points[0]]
    terminator = build_sink_terminator(sinks)
    for start, end in zip(clipped_points, clipped_points[1:]):
        hit_point = terminator(start, end) if terminator is not None else None
        if hit_point is not None:
            visible_points.append(hit_point)
            return tuple(visible_points), True

        visible_points.append(end)

    return tuple(visible_points), False


def _build_geometry_for_active_traces(
    trace_cache: FieldLinePreviewTraceCache,
    active_trace_ids: tuple[FieldLinePreviewTraceId, ...],
    desired_visible_signature: tuple[tuple[int, ...], tuple[tuple[Vec3, float, str], ...]],
    desired_geometry_signature: tuple[object, ...],
) -> FieldLinePreviewGeometry:
    """Return geometry for the active trace prefix using incremental reuse."""
    if trace_cache.geometry is not None and trace_cache.geometry_signature == desired_geometry_signature:
        return trace_cache.geometry

    current_geometry = trace_cache.geometry
    current_ranges = trace_cache.geometry_trace_ranges
    current_signature = trace_cache.geometry_signature
    current_visible_signature = None
    current_active_trace_count = 0
    if current_signature is not None and len(current_signature) >= 3:
        current_active_trace_count = int(current_signature[0])
        current_visible_signature = (
            tuple(int(step_count) for step_count in current_signature[1]),
            current_signature[2],
        )

    if (
        current_geometry is not None
        and current_visible_signature == desired_visible_signature
        and len(current_ranges) == current_active_trace_count
        and current_active_trace_count >= len(active_trace_ids)
    ):
        geometry, ranges = _truncate_geometry(
            current_geometry,
            current_ranges,
            target_trace_count=len(active_trace_ids),
        )
        trace_cache.geometry = geometry
        trace_cache.geometry_signature = desired_geometry_signature
        trace_cache.geometry_trace_ranges = ranges
        return geometry

    if (
        current_geometry is not None
        and current_visible_signature == desired_visible_signature
        and len(current_ranges) == current_active_trace_count
        and current_active_trace_count < len(active_trace_ids)
    ):
        geometry, ranges = _append_geometry(
            current_geometry,
            current_ranges,
            tuple(
                trace_cache.visible_polylines.get(trace_id, ())
                for trace_id in active_trace_ids[current_active_trace_count:]
            ),
        )
        trace_cache.geometry = geometry
        trace_cache.geometry_signature = desired_geometry_signature
        trace_cache.geometry_trace_ranges = ranges
        return geometry

    geometry, ranges = _flatten_polylines(
        tuple(trace_cache.visible_polylines.get(trace_id, ()) for trace_id in active_trace_ids)
    )
    trace_cache.geometry = geometry
    trace_cache.geometry_signature = desired_geometry_signature
    trace_cache.geometry_trace_ranges = ranges
    return geometry


def _truncate_geometry(
    geometry: FieldLinePreviewGeometry,
    trace_ranges: tuple[TraceGeometryRange, ...],
    target_trace_count: int,
) -> tuple[FieldLinePreviewGeometry, tuple[TraceGeometryRange, ...]]:
    """Return the geometry prefix that covers the requested trace count."""
    target_trace_count = max(0, min(target_trace_count, len(trace_ranges)))
    if target_trace_count <= 0:
        return (
            FieldLinePreviewGeometry(coords=(), indices=(), line_count=0, seed_count=0),
            (),
        )

    prefix = trace_ranges[target_trace_count - 1]
    return (
        FieldLinePreviewGeometry(
            coords=geometry.coords[: prefix.coord_end],
            indices=geometry.indices[: prefix.index_end],
            line_count=prefix.line_count,
            seed_count=prefix.line_count,
        ),
        trace_ranges[:target_trace_count],
    )


def _append_geometry(
    geometry: FieldLinePreviewGeometry,
    trace_ranges: tuple[TraceGeometryRange, ...],
    appended_polylines: tuple[tuple[Vec3, ...], ...],
) -> tuple[FieldLinePreviewGeometry, tuple[TraceGeometryRange, ...]]:
    """Append new trace blocks onto existing flattened geometry."""
    coords: list[Vec3] = []
    indices: list[tuple[int, int]] = []
    coords.extend(geometry.coords)
    indices.extend(geometry.indices)
    line_count = geometry.line_count
    ranges = list(trace_ranges)

    for polyline in appended_polylines:
        if len(polyline) < 2:
            ranges.append(
                TraceGeometryRange(
                    coord_end=len(coords),
                    index_end=len(indices),
                    line_count=line_count,
                )
            )
            continue

        base_index = len(coords)
        coords.extend(polyline)
        indices.extend(
            (base_index + point_index, base_index + point_index + 1)
            for point_index in range(len(polyline) - 1)
        )
        line_count += 1
        ranges.append(
            TraceGeometryRange(
                coord_end=len(coords),
                index_end=len(indices),
                line_count=line_count,
            )
        )

    return (
        FieldLinePreviewGeometry(
            coords=tuple(coords),
            indices=tuple(indices),
            line_count=line_count,
            seed_count=line_count,
        ),
        tuple(ranges),
    )


def _flatten_polylines(
    polylines: tuple[tuple[Vec3, ...], ...],
) -> tuple[FieldLinePreviewGeometry, tuple[TraceGeometryRange, ...]]:
    """Flatten completed polylines into Blender batch coordinates and indices."""
    geometry, trace_ranges = _append_geometry(
        FieldLinePreviewGeometry(coords=(), indices=(), line_count=0, seed_count=0),
        (),
        polylines,
    )
    return geometry, trace_ranges


def _build_draw_groups(
    geometry: FieldLinePreviewGeometry,
    trace_ranges: tuple[TraceGeometryRange, ...],
    trace_colors: tuple[tuple[float, float, float, float], ...],
) -> tuple[FieldLinePreviewDrawGroup, ...]:
    """Group traced line segments by color so the viewport can draw them efficiently."""
    if not geometry.indices or not trace_ranges or not trace_colors:
        return ()

    grouped_indices: dict[tuple[float, float, float, float], list[tuple[int, int]]] = {}
    ordered_colors: list[tuple[float, float, float, float]] = []
    previous_index_end = 0

    for trace_range, color in zip(trace_ranges, trace_colors, strict=False):
        index_slice = geometry.indices[previous_index_end : trace_range.index_end]
        previous_index_end = trace_range.index_end
        if not index_slice:
            continue

        if color not in grouped_indices:
            grouped_indices[color] = []
            ordered_colors.append(color)
        grouped_indices[color].extend(index_slice)

    return tuple(
        FieldLinePreviewDrawGroup(color=color, indices=tuple(grouped_indices[color]))
        for color in ordered_colors
        if grouped_indices[color]
    )


def _active_sinks_for_direction(
    direction: int,
    south_sinks: tuple[FieldLineSink, ...],
    north_sinks: tuple[FieldLineSink, ...],
) -> tuple[FieldLineSink, ...]:
    """Return the sinks used by traces with the given direction."""
    return south_sinks if direction >= 0 else north_sinks


def _sink_indices_for_direction(
    direction: int,
    south_sink_indices: tuple[int, ...],
    north_sink_indices: tuple[int, ...],
) -> tuple[int, ...]:
    """Return the request-level sink indices used by one trace direction."""
    return south_sink_indices if direction >= 0 else north_sink_indices


def build_positive_pole_seeds(
    source: MagnetSource,
    seed_count: int,
    offset_scale: float = 0.35,
    radius_start_scale: float = 0.12,
    radius_end_scale: float = 0.24,
    ring_mode: str = "MAX_PER_RING",
    max_seeds_per_ring: int = 1,
    ring_count: int = 3,
    spawn_angle: float = 0.0,
) -> list[Vec3]:
    """Distribute seed points in a ring around the source's positive pole.

    The offset keeps seeds away from the singular center of the dipole field.
    Seeds can be distributed across multiple concentric rings to keep larger
    seed counts more evenly spread without resorting to one very crowded ring.
    """
    return [
        placement.seed
        for placement in build_positive_pole_seed_placements(
            source,
            seed_count=seed_count,
            offset_scale=offset_scale,
            radius_start_scale=radius_start_scale,
            radius_end_scale=radius_end_scale,
            ring_mode=ring_mode,
            max_seeds_per_ring=max_seeds_per_ring,
            ring_count=ring_count,
            spawn_angle=spawn_angle,
        )
    ]


def build_positive_pole_seed_placements(
    source: MagnetSource,
    seed_count: int,
    offset_scale: float = 0.35,
    radius_start_scale: float = 0.12,
    radius_end_scale: float = 0.24,
    ring_mode: str = "MAX_PER_RING",
    max_seeds_per_ring: int = 1,
    ring_count: int = 3,
    spawn_angle: float = 0.0,
    ring_seed_caps: tuple[int | None, ...] | None = None,
) -> list[PoleSeedPlacement]:
    """Build positive-pole seed positions together with their ring indices."""
    return _build_pole_seed_placements(
        source,
        seed_count=seed_count,
        pole_sign=1.0,
        offset_scale=offset_scale,
        radius_start_scale=radius_start_scale,
        radius_end_scale=radius_end_scale,
        ring_mode=ring_mode,
        max_seeds_per_ring=max_seeds_per_ring,
        ring_count=ring_count,
        spawn_angle=spawn_angle,
        apply_opposite_side_phase_offset=False,
        ring_seed_caps=ring_seed_caps,
    )


def build_negative_pole_seeds(
    source: MagnetSource,
    seed_count: int,
    offset_scale: float = 0.35,
    radius_start_scale: float = 0.12,
    radius_end_scale: float = 0.24,
    ring_mode: str = "MAX_PER_RING",
    max_seeds_per_ring: int = 1,
    ring_count: int = 3,
    spawn_angle: float = 0.0,
) -> list[Vec3]:
    """Distribute seed points around the source's negative pole.

    Negative-pole traces run against the local field direction, so the seed
    rings receive a built-in half-step phase offset. That keeps them staggered
    from the positive-pole rings instead of stacking directly on top of them.
    """
    return [
        placement.seed
        for placement in build_negative_pole_seed_placements(
            source,
            seed_count=seed_count,
            offset_scale=offset_scale,
            radius_start_scale=radius_start_scale,
            radius_end_scale=radius_end_scale,
            ring_mode=ring_mode,
            max_seeds_per_ring=max_seeds_per_ring,
            ring_count=ring_count,
            spawn_angle=spawn_angle,
        )
    ]


def build_negative_pole_seed_placements(
    source: MagnetSource,
    seed_count: int,
    offset_scale: float = 0.35,
    radius_start_scale: float = 0.12,
    radius_end_scale: float = 0.24,
    ring_mode: str = "MAX_PER_RING",
    max_seeds_per_ring: int = 1,
    ring_count: int = 3,
    spawn_angle: float = 0.0,
    ring_seed_caps: tuple[int | None, ...] | None = None,
) -> list[PoleSeedPlacement]:
    """Build negative-pole seed positions together with their ring indices."""
    return _build_pole_seed_placements(
        source,
        seed_count=seed_count,
        pole_sign=-1.0,
        offset_scale=offset_scale,
        radius_start_scale=radius_start_scale,
        radius_end_scale=radius_end_scale,
        ring_mode=ring_mode,
        max_seeds_per_ring=max_seeds_per_ring,
        ring_count=ring_count,
        spawn_angle=spawn_angle,
        apply_opposite_side_phase_offset=True,
        ring_seed_caps=ring_seed_caps,
    )


def _build_pole_seed_placements(
    source: MagnetSource,
    seed_count: int,
    pole_sign: float,
    offset_scale: float,
    radius_start_scale: float,
    radius_end_scale: float,
    ring_mode: str,
    max_seeds_per_ring: int,
    ring_count: int,
    spawn_angle: float,
    apply_opposite_side_phase_offset: bool,
    ring_seed_caps: tuple[int | None, ...] | None,
) -> list[PoleSeedPlacement]:
    """Build one pole's seed rings with optional opposite-side phase staggering."""
    if seed_count <= 0:
        return []

    axis = _resolve_axis(source)
    pole_axis = axis if pole_sign >= 0.0 else scale(axis, -1.0)
    largest_extent = max(source.size)
    smallest_extent = max(min(source.size), 1.0e-4)
    pole_center = add(source.position, scale(pole_axis, offset_scale * largest_extent))
    ring_radii = build_seed_ring_radii(
        seed_count,
        radius_start_scale=radius_start_scale,
        radius_end_scale=radius_end_scale,
        ring_mode=ring_mode,
        max_seeds_per_ring=max_seeds_per_ring,
        ring_count=ring_count,
    )
    tangent, bitangent = source_seed_plane_basis(source)
    seeds: list[PoleSeedPlacement] = []
    assignments = _build_ring_seed_assignment_order(
        seed_count,
        ring_count=len(ring_radii),
        max_seeds_per_ring=max_seeds_per_ring if ring_mode == "MAX_PER_RING" else None,
        ring_seed_caps=ring_seed_caps,
    )

    for ring_index, ring_seed_index in assignments:
        ring_radius = ring_radii[ring_index] * smallest_extent
        ring_phase = 0.0 if ring_index % 2 == 0 else (math.pi / 8.0)
        opposite_side_phase = (math.pi / 4.0) if apply_opposite_side_phase_offset else 0.0
        phase = spawn_angle + ring_phase + opposite_side_phase
        angle = phase + (math.tau * _stable_ring_fraction(ring_seed_index))
        ring_offset = add(
            scale(tangent, math.cos(angle) * ring_radius),
            scale(bitangent, math.sin(angle) * ring_radius),
        )
        seeds.append(PoleSeedPlacement(seed=add(pole_center, ring_offset), ring_index=ring_index))

    return seeds


def _stable_ring_fraction(seed_index: int) -> float:
    """Return a deterministic angle fraction whose prefixes stay stable.

    The sequence is a base-2 radical inverse:

    - 0 -> 0.0
    - 1 -> 0.5
    - 2 -> 0.25
    - 3 -> 0.75

    That lets seed-count increases append new points without moving the
    positions of earlier seeds on the same ring.
    """
    if seed_index <= 0:
        return 0.0

    index = seed_index
    fraction = 0.0
    scale_factor = 0.5
    while index > 0:
        fraction += (index & 1) * scale_factor
        index >>= 1
        scale_factor *= 0.5

    return fraction


def build_seed_ring_radii(
    seed_count: int,
    radius_start_scale: float = 0.12,
    radius_end_scale: float = 0.24,
    ring_mode: str = "MAX_PER_RING",
    max_seeds_per_ring: int = 1,
    ring_count: int = 3,
) -> list[float]:
    """Return evenly spaced seed-ring radii for the requested seed count.

    The logic is intentionally simple:

    - in ``MAX_PER_RING`` mode, the ring count is derived directly from the cap
    - in ``RING_COUNT`` mode, the requested ring count is used directly
    - ring radii are evenly spaced between the configured start and end values
    """
    if seed_count <= 0:
        return []

    if ring_mode == "RING_COUNT":
        resolved_ring_count = max(1, ring_count)
    else:
        resolved_ring_count = max(1, math.ceil(seed_count / max(max_seeds_per_ring, 1)))

    if resolved_ring_count == 1:
        return [0.5 * (radius_start_scale + radius_end_scale)]

    if resolved_ring_count == 2:
        return [radius_start_scale, radius_end_scale]

    return [
        radius_start_scale + (radius_end_scale - radius_start_scale) * ring_index / (resolved_ring_count - 1)
        for ring_index in range(resolved_ring_count)
    ]


def distribute_seeds_across_rings(
    seed_count: int,
    ring_count: int,
    max_seeds_per_ring: int | None = 1,
    ring_seed_caps: tuple[int | None, ...] | None = None,
) -> list[int]:
    """Distribute seeds across rings while preserving append order.

    The assignment order is:

    - give one seed to each ring from start to end
    - then add extras in the stable outer-to-inner fill order
    """
    assignments = _build_ring_seed_assignment_order(
        seed_count,
        ring_count=ring_count,
        max_seeds_per_ring=max_seeds_per_ring,
        ring_seed_caps=ring_seed_caps,
    )
    counts = [0] * max(ring_count, 0)
    for ring_index, _ in assignments:
        counts[ring_index] += 1

    return counts


def _build_ring_seed_assignment_order(
    seed_count: int,
    ring_count: int,
    max_seeds_per_ring: int | None,
    ring_seed_caps: tuple[int | None, ...] | None = None,
) -> list[tuple[int, int]]:
    """Return ring/slot assignments in the order seeds are added."""
    if ring_count <= 0 or seed_count <= 0:
        return []

    normalized_ring_caps = _normalize_ring_seed_caps(ring_seed_caps, ring_count)
    assignments: list[tuple[int, int]] = []
    counts = [0] * ring_count

    for ring_index in range(ring_count):
        if len(assignments) >= seed_count:
            return assignments

        ring_cap = normalized_ring_caps[ring_index]
        if ring_cap is not None and ring_cap <= 0:
            continue

        assignments.append((ring_index, 0))
        counts[ring_index] = 1

    fill_order = build_ring_fill_order(ring_count)
    while len(assignments) < seed_count:
        progress_made = False
        for ring_index in fill_order:
            if len(assignments) >= seed_count:
                break

            ring_cap = normalized_ring_caps[ring_index]
            if max_seeds_per_ring is not None and counts[ring_index] >= max_seeds_per_ring:
                continue

            if ring_cap is not None and counts[ring_index] >= ring_cap:
                continue

            assignments.append((ring_index, counts[ring_index]))
            counts[ring_index] += 1
            progress_made = True

        if not progress_made:
            break

    return assignments


def build_ring_fill_order(ring_count: int) -> list[int]:
    """Return a stable outer-to-inner order for filling seed rings.

    This order is used when extra seeds need to be assigned after each ring has
    received one initial seed.
    """
    order: list[int] = []
    low = 0
    high = ring_count - 1

    while low < high:
        order.extend((low, high))
        low += 1
        high -= 1

    if low == high:
        order.append(low)

    return order


def _normalize_ring_seed_caps(
    ring_seed_caps: tuple[int | None, ...] | None,
    ring_count: int,
) -> tuple[int | None, ...]:
    """Normalize per-ring caps so missing entries behave as unlimited."""
    if ring_count <= 0:
        return ()

    caps = list(ring_seed_caps or ())
    normalized: list[int | None] = []
    for ring_index in range(ring_count):
        cap = caps[ring_index] if ring_index < len(caps) else None
        normalized.append(None if cap is None or cap <= 0 else int(cap))

    return tuple(normalized)


def build_negative_pole_sinks(
    sources: list[MagnetSource] | list[FieldLinePreviewSource],
    step_size: float,
    offset_scale: float = 0.35,
    radius_scale: float = 0.35,
    min_step_scale: float = 1.10,
) -> list[FieldLineSink]:
    """Build heuristic sink spheres near each source's negative pole.

    The sink size is tied both to source size and step size. That keeps sinks
    large enough to be hit by traced segments without making them so large that
    lines terminate far away from the magnet.
    """
    return _build_pole_sinks(
        sources,
        step_size=step_size,
        pole_sign=-1.0,
        offset_scale=offset_scale,
        radius_scale=radius_scale,
        min_step_scale=min_step_scale,
    )


def build_positive_pole_sinks(
    sources: list[MagnetSource] | list[FieldLinePreviewSource],
    step_size: float,
    offset_scale: float = 0.35,
    radius_scale: float = 0.35,
    min_step_scale: float = 1.10,
) -> list[FieldLineSink]:
    """Build heuristic sink spheres near each source's positive pole."""
    return _build_pole_sinks(
        sources,
        step_size=step_size,
        pole_sign=1.0,
        offset_scale=offset_scale,
        radius_scale=radius_scale,
        min_step_scale=min_step_scale,
    )


def _build_pole_sinks(
    sources: list[MagnetSource] | list[FieldLinePreviewSource],
    step_size: float,
    pole_sign: float,
    offset_scale: float,
    radius_scale: float,
    min_step_scale: float,
) -> list[FieldLineSink]:
    """Build heuristic sink spheres near one side of each source."""
    sinks: list[FieldLineSink] = []

    for source_item in sources:
        source, preview_settings = _resolve_source_preview_components(source_item)
        axis = _resolve_axis(source)
        pole_axis = axis if pole_sign >= 0.0 else scale(axis, -1.0)
        largest_extent = max(source.size)
        smallest_extent = max(min(source.size), 1.0e-4)
        resolved_offset_scale = (
            preview_settings.sink_offset_scale if preview_settings is not None else offset_scale
        )
        resolved_radius_scale = (
            preview_settings.sink_radius_scale if preview_settings is not None else radius_scale
        )
        if resolved_radius_scale <= 0.0:
            continue
        resolved_min_step_scale = (
            preview_settings.sink_min_step_scale if preview_settings is not None else min_step_scale
        )
        sink_center = add(source.position, scale(pole_axis, resolved_offset_scale * largest_extent))
        sink_radius = max(resolved_radius_scale * smallest_extent, step_size * resolved_min_step_scale)
        sinks.append(FieldLineSink(center=sink_center, radius=sink_radius, source_name=source.name))

    return sinks


def _resolve_source_preview_components(
    source_item: MagnetSource | FieldLinePreviewSource,
) -> tuple[MagnetSource, FieldLineSourcePreviewSettings | None]:
    """Return a plain source plus optional per-source preview settings."""
    if isinstance(source_item, FieldLinePreviewSource):
        return source_item.source, source_item.preview
    return source_item, None


def orthonormal_basis(axis: Vec3) -> tuple[Vec3, Vec3]:
    """Return two unit vectors perpendicular to the given unit axis.

    This is used to build the local ring plane for seed placement.
    """
    reference = (0.0, 0.0, 1.0)
    if abs(axis[2]) > 0.9:
        reference = (0.0, 1.0, 0.0)

    tangent = normalize(cross(axis, reference))
    if length(tangent) <= 1.0e-9:
        tangent = (1.0, 0.0, 0.0)

    bitangent = normalize(cross(axis, tangent))
    return tangent, bitangent


def source_seed_plane_basis(source: MagnetSource) -> tuple[Vec3, Vec3]:
    """Return the pole-ring basis aligned to the source's object rotation.

    Unlike :func:`orthonormal_basis`, this basis follows the source's stored
    orientation around its magnetization axis. That keeps seed rings attached to
    the rotated magnet instead of snapping back to an arbitrary axis-only frame.
    """
    axis = _resolve_axis(source)
    orientation_basis = tuple(
        _apply_orientation_matrix(source.orientation, local_axis)
        for local_axis in ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))
    )
    source_axis_index = max(
        range(len(orientation_basis)),
        key=lambda axis_index: abs(dot(normalize(orientation_basis[axis_index]), axis)),
    )

    candidate_indices = (
        (source_axis_index + 1) % 3,
        (source_axis_index + 2) % 3,
    )
    for candidate_index in candidate_indices:
        candidate = orientation_basis[candidate_index]
        projected = subtract(candidate, scale(axis, dot(candidate, axis)))
        if length(projected) <= 1.0e-9:
            continue

        tangent = normalize(projected)
        bitangent = normalize(cross(axis, tangent))
        if length(bitangent) > 1.0e-9:
            return tangent, bitangent

    return orthonormal_basis(axis)


def _apply_orientation_matrix(matrix, vector: Vec3) -> Vec3:
    """Apply a row-major 3x3 rotation matrix to a vector."""
    return tuple(
        float(row[0] * vector[0] + row[1] * vector[1] + row[2] * vector[2])
        for row in matrix
    )


def _allocate_seed_counts(source_count: int, total_seed_count: int) -> list[int]:
    """Distribute the total seed budget evenly across all sources."""
    if source_count <= 0 or total_seed_count <= 0:
        return []

    counts = [total_seed_count // source_count] * source_count
    remainder_indices = cycle(range(source_count))
    for _ in range(total_seed_count % source_count):
        counts[next(remainder_indices)] += 1

    return counts


def _resolve_axis(source: MagnetSource) -> Vec3:
    """Return a normalized source axis with a stable fallback."""
    axis = normalize(source.magnetization_axis)
    if length(axis) <= 1.0e-9:
        return (0.0, 0.0, 1.0)
    return axis
