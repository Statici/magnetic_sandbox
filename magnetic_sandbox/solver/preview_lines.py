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

from .field_lines import FieldLineTraceStopReason
from .math import Vec3, add, cross, length, normalize, scale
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
class FieldLinePreviewParameters:
    """Heuristic controls for seed and sink placement in the preview.

    These values are not physical constants. They are viewport-oriented tuning
    knobs that control where lines start and where they are allowed to end.
    Seed rings can be determined either by an explicit ring count or by a
    max-seeds-per-ring rule, depending on ``seed_ring_mode``.
    """

    seed_offset_scale: float = 0.35
    seed_radius_start_scale: float = 0.12
    seed_radius_end_scale: float = 0.24
    seed_ring_mode: str = "MAX_PER_RING"
    max_seeds_per_ring: int = 2
    seed_ring_count: int = 3
    north_seed_angle: float = 0.0
    south_seed_angle: float = 0.0
    sink_offset_scale: float = 0.35
    sink_radius_scale: float = 0.35
    sink_min_step_scale: float = 1.10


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
    trajectory_signature: tuple[float, float, object]
    seed_layout_signature: tuple[object, ...]
    trace_options: FieldEvaluationOptions
    traces_by_id: dict[FieldLinePreviewTraceId, CachedFieldLineTrace] = field(default_factory=dict)
    trace_order: tuple[FieldLinePreviewTraceId, ...] = ()
    active_total_seed_count: int = 0
    sink_signature: tuple[tuple[Vec3, float, str], ...] | None = None
    visible_signature: tuple[int, tuple[tuple[Vec3, float, str], ...]] | None = None
    visible_polylines: dict[FieldLinePreviewTraceId, tuple[Vec3, ...]] = field(default_factory=dict)
    geometry: FieldLinePreviewGeometry | None = None
    geometry_signature: tuple[object, ...] | None = None
    geometry_trace_ranges: tuple[TraceGeometryRange, ...] = ()


@dataclass(frozen=True)
class FieldLinePreviewBuildResult:
    """Incremental preview build output."""

    geometry: FieldLinePreviewGeometry
    trace_cache: FieldLinePreviewTraceCache
    build_stats: FieldLinePreviewBuildStats


def build_field_line_preview_geometry(
    sources: list[MagnetSource],
    total_seed_count: int,
    settings: FieldLineSettings,
    preview_parameters: FieldLinePreviewParameters | None = None,
    trace_backend: FieldLineTraceBackend | None = None,
) -> FieldLinePreviewGeometry:
    """Generate field-line preview geometry from a complete trace job."""
    return build_cached_field_line_preview(
        sources,
        total_seed_count=total_seed_count,
        settings=settings,
        preview_parameters=preview_parameters,
        trace_backend=trace_backend,
        trace_cache=None,
    ).geometry


def build_cached_field_line_preview(
    sources: list[MagnetSource],
    total_seed_count: int,
    settings: FieldLineSettings,
    preview_parameters: FieldLinePreviewParameters | None = None,
    trace_backend: FieldLineTraceBackend | None = None,
    trace_cache: FieldLinePreviewTraceCache | None = None,
) -> FieldLinePreviewBuildResult:
    """Generate field-line preview geometry while reusing compatible trace data.

    The preview builder owns seed and sink placement, but the actual line
    tracing now runs behind a separate complete-trace backend boundary. The
    default backend is still a direct Python reference implementation, while
    parallel backends can be supplied without changing the Blender-facing code.
    """
    empty_geometry = FieldLinePreviewGeometry(coords=(), indices=(), line_count=0, seed_count=0)
    preview_parameters = preview_parameters or FieldLinePreviewParameters()
    trace_backend = trace_backend or DirectFieldLineTraceBackend()
    seed_layout_signature = _seed_layout_signature(preview_parameters)

    if not sources or total_seed_count <= 0:
        trace_cache = _prepare_trace_cache(
            trace_cache,
            source_signatures=(),
            trajectory_signature=_trajectory_signature(settings),
            seed_layout_signature=seed_layout_signature,
            trace_options=FieldEvaluationOptions(),
        )
        trace_cache.active_total_seed_count = 0
        trace_cache.visible_signature = None
        trace_cache.geometry = empty_geometry
        trace_cache.geometry_signature = _geometry_signature(
            total_seed_count=0,
            max_steps=settings.max_steps,
            sink_signature=(),
        )
        trace_cache.geometry_trace_ranges = ()
        return FieldLinePreviewBuildResult(
            geometry=empty_geometry,
            trace_cache=trace_cache,
            build_stats=FieldLinePreviewBuildStats(),
        )

    # The soften radius is a simple guard against singularities at the source.
    # Tying it loosely to source size makes it scale more naturally across very
    # small and very large magnets.
    soften_radius = max(max(source.size) for source in sources) * 0.05
    soften_radius = max(soften_radius, 1.0e-4)
    trace_options = FieldEvaluationOptions(soften_radius=soften_radius)
    trace_cache = _prepare_trace_cache(
        trace_cache,
        source_signatures=tuple(_source_field_signature(source) for source in sources),
        trajectory_signature=_trajectory_signature(settings),
        seed_layout_signature=seed_layout_signature,
        trace_options=trace_options,
    )
    south_sinks = tuple(
        build_negative_pole_sinks(
            sources,
            step_size=settings.step_size,
            offset_scale=preview_parameters.sink_offset_scale,
            radius_scale=preview_parameters.sink_radius_scale,
            min_step_scale=preview_parameters.sink_min_step_scale,
        )
    )
    north_sinks = tuple(
        build_positive_pole_sinks(
            sources,
            step_size=settings.step_size,
            offset_scale=preview_parameters.sink_offset_scale,
            radius_scale=preview_parameters.sink_radius_scale,
            min_step_scale=preview_parameters.sink_min_step_scale,
        )
    )
    all_sinks = south_sinks + north_sinks
    sink_signature = _sink_signature(all_sinks)
    south_sink_indices = tuple(range(len(south_sinks)))
    north_sink_indices = tuple(range(len(south_sinks), len(all_sinks)))
    desired_visible_signature = (settings.max_steps, sink_signature)
    desired_geometry_signature = _geometry_signature(
        total_seed_count=total_seed_count,
        max_steps=settings.max_steps,
        sink_signature=sink_signature,
    )
    generated_trace_count = len(trace_cache.trace_order)

    if (
        generated_trace_count >= total_seed_count
        and trace_cache.visible_signature == desired_visible_signature
        and trace_cache.geometry_signature == desired_geometry_signature
        and trace_cache.geometry is not None
    ):
        trace_cache.active_total_seed_count = total_seed_count
        return FieldLinePreviewBuildResult(
            geometry=trace_cache.geometry,
            trace_cache=trace_cache,
            build_stats=FieldLinePreviewBuildStats(
                active_trace_count=total_seed_count,
                reused_trace_count=total_seed_count,
            ),
        )

    backend_request_count = 0
    new_trace_count = 0
    traced_new_seed_count = 0
    extended_trace_count = 0
    sinks_changed = trace_cache.sink_signature != sink_signature
    desired_pending_traces = _build_pending_traces_for_total_seed_count(
        sources,
        total_seed_count=total_seed_count,
        preview_parameters=preview_parameters,
        south_sink_indices=south_sink_indices,
        north_sink_indices=north_sink_indices,
    )
    active_trace_ids = tuple(pending_trace.trace_id for pending_trace in desired_pending_traces)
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

        active_entries[pending_trace.trace_id] = cached_entry
        reused_trace_count += 1

    traced_new_seed_count = len(pending_traces_to_trace)
    if pending_traces_to_trace:
        backend_request_count += 1
        for pending_trace, record in zip(
            pending_traces_to_trace,
            _trace_records_for_request(
                tuple(pending_trace.request_trace for pending_trace in pending_traces_to_trace),
                tuple(sources),
                settings,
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
        if entry.raw_step_count >= settings.max_steps:
            continue

        if entry.stop_reason == FieldLineTraceStopReason.WEAK_FIELD:
            continue

        if entry.sink_hit_step_count is not None:
            continue

        additional_steps = settings.max_steps - entry.raw_step_count
        if additional_steps <= 0:
            continue

        extendable_trace_ids_by_step_count.setdefault(additional_steps, []).append(trace_id)

    for additional_steps, trace_ids_to_extend in extendable_trace_ids_by_step_count.items():
        backend_request_count += 1
        extended_trace_count += len(trace_ids_to_extend)
        extension_settings = FieldLineSettings(
            step_size=settings.step_size,
            max_steps=additional_steps,
            min_field_strength=settings.min_field_strength,
            integrator=settings.integrator,
        )
        extension_traces = tuple(
            FieldLineTraceSeed(
                seed=active_entries[trace_id].raw_points[-1],
                direction=active_entries[trace_id].direction,
                sink_indices=_sink_indices_for_direction(
                    active_entries[trace_id].direction,
                    south_sink_indices=south_sink_indices,
                    north_sink_indices=north_sink_indices,
                ),
            )
            for trace_id in trace_ids_to_extend
        )
        for trace_id, record in zip(
            trace_ids_to_extend,
            _trace_records_for_request(
                extension_traces,
                tuple(sources),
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

    if trace_cache.visible_signature != desired_visible_signature:
        traces_to_refresh = list(active_trace_ids)
    else:
        traces_to_refresh = [
            trace_id for trace_id in active_trace_ids if trace_id not in trace_cache.visible_polylines
        ]

    if trace_cache.visible_signature == desired_visible_signature and extended_trace_count:
        traces_to_refresh.extend(
            trace_id
            for trace_ids in extendable_trace_ids_by_step_count.values()
            for trace_id in trace_ids
        )

    for trace_id in traces_to_refresh:
        trace_cache.visible_polylines[trace_id] = _visible_polyline_for_cached_trace(
            active_entries[trace_id],
            max_steps=settings.max_steps,
        )

    trace_cache.visible_signature = desired_visible_signature
    trace_cache.sink_signature = sink_signature
    geometry = _build_geometry_for_active_traces(
        trace_cache=trace_cache,
        active_trace_ids=active_trace_ids,
        desired_visible_signature=desired_visible_signature,
        desired_geometry_signature=desired_geometry_signature,
    )
    trace_cache.active_total_seed_count = total_seed_count
    return FieldLinePreviewBuildResult(
        geometry=geometry,
        trace_cache=trace_cache,
        build_stats=FieldLinePreviewBuildStats(
            active_trace_count=len(active_trace_ids),
            reused_trace_count=reused_trace_count,
            new_trace_count=new_trace_count,
            extended_trace_count=extended_trace_count,
            traced_seed_count=traced_new_seed_count + extended_trace_count,
            backend_request_count=backend_request_count,
        ),
    )


def build_all_positive_pole_seeds(
    sources: list[MagnetSource],
    total_seed_count: int,
    preview_parameters: FieldLinePreviewParameters,
) -> list[Vec3]:
    """Build the whole-scene positive-pole seed list used by the preview."""
    seeds: list[Vec3] = []

    for source, seed_budget in zip(sources, _allocate_seed_counts(len(sources), total_seed_count), strict=True):
        seeds.extend(
            build_positive_pole_seeds(
                source,
                seed_budget,
                offset_scale=preview_parameters.seed_offset_scale,
                radius_start_scale=preview_parameters.seed_radius_start_scale,
                radius_end_scale=preview_parameters.seed_radius_end_scale,
                ring_mode=preview_parameters.seed_ring_mode,
                max_seeds_per_ring=preview_parameters.max_seeds_per_ring,
                ring_count=preview_parameters.seed_ring_count,
                spawn_angle=preview_parameters.north_seed_angle,
            )
        )

    return seeds


def _prepare_trace_cache(
    trace_cache: FieldLinePreviewTraceCache | None,
    source_signatures: tuple[tuple[object, ...], ...],
    trajectory_signature: tuple[float, float, object],
    seed_layout_signature: tuple[object, ...],
    trace_options: FieldEvaluationOptions,
) -> FieldLinePreviewTraceCache:
    """Return a compatible trace cache or replace it with a fresh one."""
    if (
        trace_cache is not None
        and trace_cache.source_signatures == source_signatures
        and trace_cache.trajectory_signature == trajectory_signature
        and trace_cache.seed_layout_signature == seed_layout_signature
        and trace_cache.trace_options == trace_options
    ):
        return trace_cache

    return FieldLinePreviewTraceCache(
        source_signatures=source_signatures,
        trajectory_signature=trajectory_signature,
        seed_layout_signature=seed_layout_signature,
        trace_options=trace_options,
    )


def _trajectory_signature(settings: FieldLineSettings) -> tuple[float, float, object]:
    """Return the subset of trace settings that change the actual field path."""
    return (
        float(settings.step_size),
        float(settings.min_field_strength),
        settings.integrator,
    )


def _source_field_signature(source: MagnetSource) -> tuple[object, ...]:
    """Return the source fields that affect tracing, excluding display-only data."""
    return (
        source.shape,
        source.position,
        source.size,
        source.orientation,
        source.magnetization_axis,
        float(source.magnetization_strength),
    )


def _seed_layout_signature(preview_parameters: FieldLinePreviewParameters) -> tuple[object, ...]:
    """Return the preview parameters that change seed placement."""
    return (
        float(preview_parameters.seed_offset_scale),
        float(preview_parameters.seed_radius_start_scale),
        float(preview_parameters.seed_radius_end_scale),
        preview_parameters.seed_ring_mode,
        int(preview_parameters.max_seeds_per_ring),
        int(preview_parameters.seed_ring_count),
        float(preview_parameters.north_seed_angle),
        float(preview_parameters.south_seed_angle),
    )


def _sink_signature(sinks: tuple[FieldLineSink, ...]) -> tuple[tuple[Vec3, float, str], ...]:
    """Return a stable sink signature for visibility invalidation."""
    return tuple((sink.center, float(sink.radius), sink.source_name) for sink in sinks)


def _geometry_signature(
    total_seed_count: int,
    max_steps: int,
    sink_signature: tuple[tuple[Vec3, float, str], ...],
) -> tuple[object, ...]:
    """Return the cached geometry signature for the current visible state."""
    return (
        int(total_seed_count),
        int(max_steps),
        sink_signature,
    )


def _source_pole_seed_counts(source_count: int, total_seed_count: int) -> tuple[tuple[int, int], ...]:
    """Return the north/south seed counts for every source."""
    if source_count <= 0 or total_seed_count <= 0:
        return tuple((0, 0) for _ in range(source_count))

    return tuple(
        _allocate_pole_seed_counts(seed_budget, source_index)
        for source_index, seed_budget in enumerate(_allocate_seed_counts(source_count, total_seed_count))
    )


def _build_incremental_pending_trace(
    sources: list[MagnetSource],
    new_total_seed_count: int,
    preview_parameters: FieldLinePreviewParameters,
    south_sink_indices: tuple[int, ...],
    north_sink_indices: tuple[int, ...],
) -> PendingFieldLineTrace:
    """Return the one new logical trace introduced at this seed count."""
    previous_counts = _source_pole_seed_counts(len(sources), new_total_seed_count - 1)
    next_counts = _source_pole_seed_counts(len(sources), new_total_seed_count)

    for source_index, (previous, current) in enumerate(zip(previous_counts, next_counts, strict=True)):
        previous_north, previous_south = previous
        current_north, current_south = current
        if current_north > previous_north:
            trace_id = FieldLinePreviewTraceId(
                source_index=source_index,
                pole="north",
                seed_index=current_north - 1,
            )
            return PendingFieldLineTrace(
                trace_id=trace_id,
                request_trace=FieldLineTraceSeed(
                    seed=_build_single_pole_seed(
                        sources[source_index],
                        seed_count=current_north,
                        seed_index=current_north - 1,
                        pole_sign=1.0,
                        offset_scale=preview_parameters.seed_offset_scale,
                        radius_start_scale=preview_parameters.seed_radius_start_scale,
                        radius_end_scale=preview_parameters.seed_radius_end_scale,
                        ring_mode=preview_parameters.seed_ring_mode,
                        max_seeds_per_ring=preview_parameters.max_seeds_per_ring,
                        ring_count=preview_parameters.seed_ring_count,
                        spawn_angle=preview_parameters.north_seed_angle,
                        apply_opposite_side_phase_offset=False,
                    ),
                    direction=1,
                    sink_indices=south_sink_indices,
                ),
            )

        if current_south > previous_south:
            trace_id = FieldLinePreviewTraceId(
                source_index=source_index,
                pole="south",
                seed_index=current_south - 1,
            )
            return PendingFieldLineTrace(
                trace_id=trace_id,
                request_trace=FieldLineTraceSeed(
                    seed=_build_single_pole_seed(
                        sources[source_index],
                        seed_count=current_south,
                        seed_index=current_south - 1,
                        pole_sign=-1.0,
                        offset_scale=preview_parameters.seed_offset_scale,
                        radius_start_scale=preview_parameters.seed_radius_start_scale,
                        radius_end_scale=preview_parameters.seed_radius_end_scale,
                        ring_mode=preview_parameters.seed_ring_mode,
                        max_seeds_per_ring=preview_parameters.max_seeds_per_ring,
                        ring_count=preview_parameters.seed_ring_count,
                        spawn_angle=preview_parameters.south_seed_angle,
                        apply_opposite_side_phase_offset=True,
                    ),
                    direction=-1,
                    sink_indices=north_sink_indices,
                ),
            )

    raise RuntimeError("Expected one new preview trace when increasing the seed count")


def _build_pending_traces_for_total_seed_count(
    sources: list[MagnetSource],
    total_seed_count: int,
    preview_parameters: FieldLinePreviewParameters,
    south_sink_indices: tuple[int, ...],
    north_sink_indices: tuple[int, ...],
) -> tuple[PendingFieldLineTrace, ...]:
    """Build the full logical trace order for a cold rebuild in bulk."""
    if total_seed_count <= 0 or not sources:
        return ()

    seeds_by_source: list[tuple[tuple[Vec3, ...], tuple[Vec3, ...]]] = []
    for source_index, (source, seed_budget) in enumerate(
        zip(sources, _allocate_seed_counts(len(sources), total_seed_count), strict=True)
    ):
        north_seed_count, south_seed_count = _allocate_pole_seed_counts(seed_budget, source_index)
        north_seeds = tuple(
            build_positive_pole_seeds(
                source,
                north_seed_count,
                offset_scale=preview_parameters.seed_offset_scale,
                radius_start_scale=preview_parameters.seed_radius_start_scale,
                radius_end_scale=preview_parameters.seed_radius_end_scale,
                ring_mode=preview_parameters.seed_ring_mode,
                max_seeds_per_ring=preview_parameters.max_seeds_per_ring,
                ring_count=preview_parameters.seed_ring_count,
                spawn_angle=preview_parameters.north_seed_angle,
            )
        )
        south_seeds = tuple(
            build_negative_pole_seeds(
                source,
                south_seed_count,
                offset_scale=preview_parameters.seed_offset_scale,
                radius_start_scale=preview_parameters.seed_radius_start_scale,
                radius_end_scale=preview_parameters.seed_radius_end_scale,
                ring_mode=preview_parameters.seed_ring_mode,
                max_seeds_per_ring=preview_parameters.max_seeds_per_ring,
                ring_count=preview_parameters.seed_ring_count,
                spawn_angle=preview_parameters.south_seed_angle,
            )
        )
        seeds_by_source.append((north_seeds, south_seeds))

    pending_traces: list[PendingFieldLineTrace] = []
    source_count = len(sources)
    for seed_ordinal in range(total_seed_count):
        trace_id = _trace_id_for_seed_ordinal(seed_ordinal, source_count)
        north_seeds, south_seeds = seeds_by_source[trace_id.source_index]
        if trace_id.pole == "north":
            seed = north_seeds[trace_id.seed_index]
            pending_traces.append(
                PendingFieldLineTrace(
                    trace_id=trace_id,
                    request_trace=FieldLineTraceSeed(
                        seed=seed,
                        direction=1,
                        sink_indices=south_sink_indices,
                    ),
                )
            )
            continue

        seed = south_seeds[trace_id.seed_index]
        pending_traces.append(
            PendingFieldLineTrace(
                trace_id=trace_id,
                request_trace=FieldLineTraceSeed(
                    seed=seed,
                    direction=-1,
                    sink_indices=north_sink_indices,
                ),
            )
        )

    return tuple(pending_traces)


def _trace_id_for_seed_ordinal(seed_ordinal: int, source_count: int) -> FieldLinePreviewTraceId:
    """Return the stable logical trace id for one global seed slot."""
    if seed_ordinal < 0 or source_count <= 0:
        raise ValueError("Seed ordinal and source count must be positive")

    source_index = seed_ordinal % source_count
    local_budget = (seed_ordinal // source_count) + 1
    north_first = source_index % 2 == 0
    is_first_pole_step = local_budget % 2 == 1
    pole = "north" if north_first == is_first_pole_step else "south"
    seed_index = local_budget // 2 if is_first_pole_step else (local_budget // 2) - 1
    return FieldLinePreviewTraceId(
        source_index=source_index,
        pole=pole,
        seed_index=seed_index,
    )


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
            stop_reason=FieldLineTraceStopReason.WEAK_FIELD,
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
        raw_points=record.raw_points,
        stop_reason=record.stop_reason,
        sink_hit_point=sink_hit_point,
        sink_hit_step_count=sink_hit_step_count,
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


def _resolve_active_sinks(
    sinks: tuple[FieldLineSink, ...],
    sink_indices: tuple[int, ...] | None,
) -> tuple[FieldLineSink, ...]:
    """Return the sinks that apply to one trace."""
    if sink_indices is None:
        return sinks

    return tuple(sinks[index] for index in sink_indices)


def _build_geometry_for_active_traces(
    trace_cache: FieldLinePreviewTraceCache,
    active_trace_ids: tuple[FieldLinePreviewTraceId, ...],
    desired_visible_signature: tuple[int, tuple[tuple[Vec3, float, str], ...]],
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
            int(current_signature[1]),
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


def _build_single_pole_seed(
    source: MagnetSource,
    seed_count: int,
    seed_index: int,
    pole_sign: float,
    offset_scale: float,
    radius_start_scale: float,
    radius_end_scale: float,
    ring_mode: str,
    max_seeds_per_ring: int,
    ring_count: int,
    spawn_angle: float,
    apply_opposite_side_phase_offset: bool,
) -> Vec3:
    """Return one deterministic pole seed without rebuilding the whole batch."""
    if seed_count <= 0 or seed_index < 0 or seed_index >= seed_count:
        raise ValueError("Requested seed index is outside the current pole seed range")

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
    tangent, bitangent = orthonormal_basis(axis)
    assignments = _build_ring_seed_assignment_order(
        seed_count,
        ring_count=len(ring_radii),
        max_seeds_per_ring=max_seeds_per_ring if ring_mode == "MAX_PER_RING" else None,
    )
    ring_index, ring_seed_index = assignments[seed_index]
    ring_radius = ring_radii[ring_index] * smallest_extent
    ring_phase = 0.0 if ring_index % 2 == 0 else (math.pi / 8.0)
    opposite_side_phase = (math.pi / 4.0) if apply_opposite_side_phase_offset else 0.0
    angle = spawn_angle + ring_phase + opposite_side_phase + (math.tau * _stable_ring_fraction(ring_seed_index))
    ring_offset = add(
        scale(tangent, math.cos(angle) * ring_radius),
        scale(bitangent, math.sin(angle) * ring_radius),
    )
    return add(pole_center, ring_offset)


def build_positive_pole_seeds(
    source: MagnetSource,
    seed_count: int,
    offset_scale: float = 0.35,
    radius_start_scale: float = 0.12,
    radius_end_scale: float = 0.24,
    ring_mode: str = "MAX_PER_RING",
    max_seeds_per_ring: int = 2,
    ring_count: int = 3,
    spawn_angle: float = 0.0,
) -> list[Vec3]:
    """Distribute seed points in a ring around the source's positive pole.

    The offset keeps seeds away from the singular center of the dipole field.
    Seeds can be distributed across multiple concentric rings to keep larger
    seed counts more evenly spread without resorting to one very crowded ring.
    """
    return _build_pole_seeds(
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
    )


def build_negative_pole_seeds(
    source: MagnetSource,
    seed_count: int,
    offset_scale: float = 0.35,
    radius_start_scale: float = 0.12,
    radius_end_scale: float = 0.24,
    ring_mode: str = "MAX_PER_RING",
    max_seeds_per_ring: int = 2,
    ring_count: int = 3,
    spawn_angle: float = 0.0,
) -> list[Vec3]:
    """Distribute seed points around the source's negative pole.

    Negative-pole traces run against the local field direction, so the seed
    rings receive a built-in half-step phase offset. That keeps them staggered
    from the positive-pole rings instead of stacking directly on top of them.
    """
    return _build_pole_seeds(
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
    )


def _build_pole_seeds(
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
) -> list[Vec3]:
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
    tangent, bitangent = orthonormal_basis(axis)
    seeds: list[Vec3] = []
    assignments = _build_ring_seed_assignment_order(
        seed_count,
        ring_count=len(ring_radii),
        max_seeds_per_ring=max_seeds_per_ring if ring_mode == "MAX_PER_RING" else None,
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
        seeds.append(add(pole_center, ring_offset))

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
    max_seeds_per_ring: int = 2,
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
    max_seeds_per_ring: int | None = 2,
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
    )
    counts = [0] * max(ring_count, 0)
    for ring_index, _ in assignments:
        counts[ring_index] += 1

    return counts


def _build_ring_seed_assignment_order(
    seed_count: int,
    ring_count: int,
    max_seeds_per_ring: int | None,
) -> list[tuple[int, int]]:
    """Return ring/slot assignments in the order seeds are added."""
    if ring_count <= 0 or seed_count <= 0:
        return []

    assignments: list[tuple[int, int]] = []
    counts = [0] * ring_count

    for ring_index in range(ring_count):
        if len(assignments) >= seed_count:
            return assignments

        assignments.append((ring_index, 0))
        counts[ring_index] = 1

    fill_order = build_ring_fill_order(ring_count)
    while len(assignments) < seed_count:
        progress_made = False
        for ring_index in fill_order:
            if len(assignments) >= seed_count:
                break

            if max_seeds_per_ring is not None and counts[ring_index] >= max_seeds_per_ring:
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


def build_negative_pole_sinks(
    sources: list[MagnetSource],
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
    sources: list[MagnetSource],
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
    sources: list[MagnetSource],
    step_size: float,
    pole_sign: float,
    offset_scale: float,
    radius_scale: float,
    min_step_scale: float,
) -> list[FieldLineSink]:
    """Build heuristic sink spheres near one side of each source."""
    sinks: list[FieldLineSink] = []

    for source in sources:
        axis = _resolve_axis(source)
        pole_axis = axis if pole_sign >= 0.0 else scale(axis, -1.0)
        largest_extent = max(source.size)
        smallest_extent = max(min(source.size), 1.0e-4)
        sink_center = add(source.position, scale(pole_axis, offset_scale * largest_extent))
        sink_radius = max(radius_scale * smallest_extent, step_size * min_step_scale)
        sinks.append(FieldLineSink(center=sink_center, radius=sink_radius, source_name=source.name))

    return sinks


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


def _allocate_seed_counts(source_count: int, total_seed_count: int) -> list[int]:
    """Distribute the total seed budget evenly across all sources."""
    if source_count <= 0 or total_seed_count <= 0:
        return []

    counts = [total_seed_count // source_count] * source_count
    remainder_indices = cycle(range(source_count))
    for _ in range(total_seed_count % source_count):
        counts[next(remainder_indices)] += 1

    return counts


def _build_all_pole_seed_batches(
    sources: list[MagnetSource],
    total_seed_count: int,
    preview_parameters: FieldLinePreviewParameters,
) -> tuple[list[Vec3], list[Vec3]]:
    """Split the preview seed budget between positive and negative poles."""
    north_seeds: list[Vec3] = []
    south_seeds: list[Vec3] = []

    for source_index, (source, seed_budget) in enumerate(
        zip(sources, _allocate_seed_counts(len(sources), total_seed_count), strict=True)
    ):
        north_seed_count, south_seed_count = _allocate_pole_seed_counts(seed_budget, source_index)
        north_seeds.extend(
            build_positive_pole_seeds(
                source,
                north_seed_count,
                offset_scale=preview_parameters.seed_offset_scale,
                radius_start_scale=preview_parameters.seed_radius_start_scale,
                radius_end_scale=preview_parameters.seed_radius_end_scale,
                ring_mode=preview_parameters.seed_ring_mode,
                max_seeds_per_ring=preview_parameters.max_seeds_per_ring,
                ring_count=preview_parameters.seed_ring_count,
                spawn_angle=preview_parameters.north_seed_angle,
            )
        )
        south_seeds.extend(
            build_negative_pole_seeds(
                source,
                south_seed_count,
                offset_scale=preview_parameters.seed_offset_scale,
                radius_start_scale=preview_parameters.seed_radius_start_scale,
                radius_end_scale=preview_parameters.seed_radius_end_scale,
                ring_mode=preview_parameters.seed_ring_mode,
                max_seeds_per_ring=preview_parameters.max_seeds_per_ring,
                ring_count=preview_parameters.seed_ring_count,
                spawn_angle=preview_parameters.south_seed_angle,
            )
        )

    return north_seeds, south_seeds


def _allocate_pole_seed_counts(seed_count: int, source_index: int) -> tuple[int, int]:
    """Split one source's seed budget across both poles while alternating extras."""
    if seed_count <= 0:
        return 0, 0

    ordered_poles = ("north", "south") if source_index % 2 == 0 else ("south", "north")
    ordered_counts = _allocate_seed_counts(2, seed_count)
    pole_counts = {"north": 0, "south": 0}
    for pole_name, pole_count in zip(ordered_poles, ordered_counts, strict=True):
        pole_counts[pole_name] = pole_count

    return pole_counts["north"], pole_counts["south"]


def _resolve_axis(source: MagnetSource) -> Vec3:
    """Return a normalized source axis with a stable fallback."""
    axis = normalize(source.magnetization_axis)
    if length(axis) <= 1.0e-9:
        return (0.0, 0.0, 1.0)
    return axis
