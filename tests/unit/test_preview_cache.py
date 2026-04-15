import math

from magnetic_sandbox.solver.field_lines import FieldLineTraceStopReason
from magnetic_sandbox.solver.models import FieldLineSettings, MagnetShape, MagnetSource, identity_matrix
from magnetic_sandbox.solver.preview_lines import (
    FieldLinePreviewParameters,
    FieldLinePreviewRingStyle,
    build_cached_field_line_preview,
)
from magnetic_sandbox.solver.trace_backend import (
    FieldLineTraceRecord,
    FieldLineTraceRequest,
    FieldLineTraceResult,
    build_sink_terminator,
)


def make_source(**overrides):
    data = {
        "name": "bar",
        "shape": MagnetShape.CUBOID,
        "position": (0.0, 0.0, 0.0),
        "size": (2.0, 1.0, 1.0),
        "orientation": identity_matrix(),
        "magnetization_axis": (1.0, 0.0, 0.0),
        "magnetization_strength": 1.0,
    }
    data.update(overrides)
    return MagnetSource(**data)


def rotate_x(angle: float):
    cosine = math.cos(angle)
    sine = math.sin(angle)
    return (
        (1.0, 0.0, 0.0),
        (0.0, cosine, -sine),
        (0.0, sine, cosine),
    )


class SyntheticLinearTraceBackend:
    """Simple trace backend that walks straight along the magnet axis.

    This keeps the cache tests focused on preview reuse behavior instead of the
    dipole physics details.
    """

    def __init__(self) -> None:
        self.requests: list[FieldLineTraceRequest] = []

    def trace_field_lines(self, request: FieldLineTraceRequest) -> FieldLineTraceResult:
        self.requests.append(request)
        records: list[FieldLineTraceRecord] = []

        for trace in request.traces:
            current_point = trace.seed
            raw_points = [current_point]
            visible_points = [current_point]
            stop_reason = FieldLineTraceStopReason.MAX_STEPS
            step_delta = -request.settings.step_size if trace.direction >= 0 else request.settings.step_size
            active_sinks = (
                request.sinks
                if trace.sink_indices is None
                else tuple(request.sinks[index] for index in trace.sink_indices)
            )
            terminator = build_sink_terminator(active_sinks)

            for _ in range(request.settings.max_steps):
                next_point = (
                    current_point[0] + step_delta,
                    current_point[1],
                    current_point[2],
                )
                raw_points.append(next_point)
                hit_point = terminator(current_point, next_point) if terminator is not None else None
                if hit_point is not None:
                    visible_points.append(hit_point)
                    stop_reason = FieldLineTraceStopReason.SINK
                    break

                current_point = next_point
                visible_points.append(current_point)

            records.append(
                FieldLineTraceRecord(
                    raw_points=tuple(raw_points),
                    visible_points=tuple(visible_points),
                    stop_reason=stop_reason,
                )
            )

        return FieldLineTraceResult(traces=tuple(records))


def test_cached_preview_only_extends_when_max_steps_grow() -> None:
    backend = SyntheticLinearTraceBackend()
    preview_parameters = FieldLinePreviewParameters(
        seed_ring_mode="RING_COUNT",
        seed_ring_count=1,
        sink_offset_scale=5.0,
        sink_radius_scale=0.05,
    )

    initial = build_cached_field_line_preview(
        [make_source()],
        total_seed_count=6,
        settings=FieldLineSettings(step_size=0.25, max_steps=2, min_field_strength=0.0),
        preview_parameters=preview_parameters,
        trace_backend=backend,
    )
    extended = build_cached_field_line_preview(
        [make_source()],
        total_seed_count=6,
        settings=FieldLineSettings(step_size=0.25, max_steps=4, min_field_strength=0.0),
        preview_parameters=preview_parameters,
        trace_backend=backend,
        trace_cache=initial.trace_cache,
    )
    reduced = build_cached_field_line_preview(
        [make_source()],
        total_seed_count=6,
        settings=FieldLineSettings(step_size=0.25, max_steps=3, min_field_strength=0.0),
        preview_parameters=preview_parameters,
        trace_backend=backend,
        trace_cache=extended.trace_cache,
    )
    restored = build_cached_field_line_preview(
        [make_source()],
        total_seed_count=6,
        settings=FieldLineSettings(step_size=0.25, max_steps=4, min_field_strength=0.0),
        preview_parameters=preview_parameters,
        trace_backend=backend,
        trace_cache=reduced.trace_cache,
    )

    assert len(backend.requests) == 2
    assert len(backend.requests[0].traces) == 6
    assert len(backend.requests[1].traces) == 6
    assert backend.requests[1].settings.max_steps == 2
    assert extended.build_stats.extended_trace_count == 6
    assert reduced.build_stats.traced_seed_count == 0
    assert restored.build_stats.traced_seed_count == 0


def test_cached_preview_only_traces_new_seeds_when_seed_count_increases() -> None:
    backend = SyntheticLinearTraceBackend()
    preview_parameters = FieldLinePreviewParameters(
        seed_ring_mode="RING_COUNT",
        seed_ring_count=1,
        sink_offset_scale=5.0,
        sink_radius_scale=0.05,
    )

    first = build_cached_field_line_preview(
        [make_source()],
        total_seed_count=4,
        settings=FieldLineSettings(step_size=0.25, max_steps=3, min_field_strength=0.0),
        preview_parameters=preview_parameters,
        trace_backend=backend,
    )
    grown = build_cached_field_line_preview(
        [make_source()],
        total_seed_count=6,
        settings=FieldLineSettings(step_size=0.25, max_steps=3, min_field_strength=0.0),
        preview_parameters=preview_parameters,
        trace_backend=backend,
        trace_cache=first.trace_cache,
    )
    shrunk = build_cached_field_line_preview(
        [make_source()],
        total_seed_count=4,
        settings=FieldLineSettings(step_size=0.25, max_steps=3, min_field_strength=0.0),
        preview_parameters=preview_parameters,
        trace_backend=backend,
        trace_cache=grown.trace_cache,
    )
    regrown = build_cached_field_line_preview(
        [make_source()],
        total_seed_count=6,
        settings=FieldLineSettings(step_size=0.25, max_steps=3, min_field_strength=0.0),
        preview_parameters=preview_parameters,
        trace_backend=backend,
        trace_cache=shrunk.trace_cache,
    )

    assert len(backend.requests) == 2
    assert len(backend.requests[0].traces) == 4
    assert len(backend.requests[1].traces) == 2
    assert grown.build_stats.new_trace_count == 2
    assert shrunk.build_stats.traced_seed_count == 0
    assert regrown.build_stats.traced_seed_count == 0
    assert regrown.build_stats.reused_trace_count == 6


def test_cold_build_trace_order_matches_incremental_growth_order() -> None:
    backend = SyntheticLinearTraceBackend()
    preview_parameters = FieldLinePreviewParameters(
        seed_ring_mode="RING_COUNT",
        seed_ring_count=1,
        sink_offset_scale=5.0,
        sink_radius_scale=0.05,
    )
    settings = FieldLineSettings(step_size=0.25, max_steps=3, min_field_strength=0.0)

    cold = build_cached_field_line_preview(
        [make_source(), make_source(name="bar_2", position=(4.0, 0.0, 0.0))],
        total_seed_count=8,
        settings=settings,
        preview_parameters=preview_parameters,
        trace_backend=backend,
    )

    grown = None
    trace_cache = None
    for total_seed_count in range(1, 9):
        grown = build_cached_field_line_preview(
            [make_source(), make_source(name="bar_2", position=(4.0, 0.0, 0.0))],
            total_seed_count=total_seed_count,
            settings=settings,
            preview_parameters=preview_parameters,
            trace_backend=backend,
            trace_cache=trace_cache,
        )
        trace_cache = grown.trace_cache

    assert grown is not None
    assert cold.trace_cache.trace_order == grown.trace_cache.trace_order
    assert cold.geometry == grown.geometry


def test_incremental_growth_matches_cold_rebuild_for_multi_ring_distribution() -> None:
    backend = SyntheticLinearTraceBackend()
    preview_parameters = FieldLinePreviewParameters(
        seed_ring_mode="RING_COUNT",
        seed_ring_count=3,
        sink_offset_scale=5.0,
        sink_radius_scale=0.05,
    )
    settings = FieldLineSettings(step_size=0.25, max_steps=3, min_field_strength=0.0)
    source = make_source()

    initial = build_cached_field_line_preview(
        [source],
        total_seed_count=6,
        settings=settings,
        preview_parameters=preview_parameters,
        trace_backend=backend,
    )
    grown = build_cached_field_line_preview(
        [source],
        total_seed_count=8,
        settings=settings,
        preview_parameters=preview_parameters,
        trace_backend=backend,
        trace_cache=initial.trace_cache,
    )
    cold = build_cached_field_line_preview(
        [source],
        total_seed_count=8,
        settings=settings,
        preview_parameters=preview_parameters,
        trace_backend=SyntheticLinearTraceBackend(),
    )

    assert grown.geometry == cold.geometry


def test_preview_keeps_adding_seeds_past_ten_with_one_seed_per_ring() -> None:
    backend = SyntheticLinearTraceBackend()
    preview_parameters = FieldLinePreviewParameters(
        seed_ring_mode="MAX_PER_RING",
        max_seeds_per_ring=1,
        sink_offset_scale=5.0,
        sink_radius_scale=0.05,
    )
    settings = FieldLineSettings(step_size=0.25, max_steps=3, min_field_strength=0.0)

    first = build_cached_field_line_preview(
        [make_source()],
        total_seed_count=10,
        settings=settings,
        preview_parameters=preview_parameters,
        trace_backend=backend,
    )
    grown = build_cached_field_line_preview(
        [make_source()],
        total_seed_count=12,
        settings=settings,
        preview_parameters=preview_parameters,
        trace_backend=backend,
        trace_cache=first.trace_cache,
    )

    assert first.geometry.seed_count == 10
    assert grown.geometry.seed_count == 12


def test_sink_changes_only_extend_from_cached_raw_endpoints() -> None:
    backend = SyntheticLinearTraceBackend()
    initial_preview_parameters = FieldLinePreviewParameters(
        seed_ring_mode="RING_COUNT",
        seed_ring_count=1,
        seed_radius_start_scale=0.0,
        seed_radius_end_scale=0.0,
        sink_offset_scale=0.35,
        sink_radius_scale=0.35,
    )
    relaxed_preview_parameters = FieldLinePreviewParameters(
        seed_ring_mode="RING_COUNT",
        seed_ring_count=1,
        seed_radius_start_scale=0.0,
        seed_radius_end_scale=0.0,
        sink_offset_scale=5.0,
        sink_radius_scale=0.01,
    )
    settings = FieldLineSettings(step_size=2.0, max_steps=4, min_field_strength=0.0)

    initial = build_cached_field_line_preview(
        [make_source()],
        total_seed_count=4,
        settings=settings,
        preview_parameters=initial_preview_parameters,
        trace_backend=backend,
    )
    initial_step_count = next(iter(initial.trace_cache.traces_by_id.values())).raw_step_count
    relaxed = build_cached_field_line_preview(
        [make_source()],
        total_seed_count=4,
        settings=settings,
        preview_parameters=relaxed_preview_parameters,
        trace_backend=backend,
        trace_cache=initial.trace_cache,
    )

    assert len(backend.requests) == 2
    assert len(backend.requests[0].traces) == 4
    assert len(backend.requests[1].traces) == 4
    assert backend.requests[1].settings.max_steps == settings.max_steps - initial_step_count
    assert relaxed.build_stats.extended_trace_count == 4


def test_sink_tightening_reclips_cached_paths_without_retracing() -> None:
    backend = SyntheticLinearTraceBackend()
    relaxed_preview_parameters = FieldLinePreviewParameters(
        seed_ring_mode="RING_COUNT",
        seed_ring_count=1,
        seed_radius_start_scale=0.0,
        seed_radius_end_scale=0.0,
        sink_offset_scale=5.0,
        sink_radius_scale=0.01,
    )
    tighter_preview_parameters = FieldLinePreviewParameters(
        seed_ring_mode="RING_COUNT",
        seed_ring_count=1,
        seed_radius_start_scale=0.0,
        seed_radius_end_scale=0.0,
        sink_offset_scale=0.35,
        sink_radius_scale=0.35,
    )
    settings = FieldLineSettings(step_size=2.0, max_steps=4, min_field_strength=0.0)

    relaxed = build_cached_field_line_preview(
        [make_source()],
        total_seed_count=4,
        settings=settings,
        preview_parameters=relaxed_preview_parameters,
        trace_backend=backend,
    )
    tightened = build_cached_field_line_preview(
        [make_source()],
        total_seed_count=4,
        settings=settings,
        preview_parameters=tighter_preview_parameters,
        trace_backend=backend,
        trace_cache=relaxed.trace_cache,
    )

    assert len(backend.requests) == 1
    assert tightened.build_stats.traced_seed_count == 0
    assert len(tightened.geometry.coords) < len(relaxed.geometry.coords)


def test_ring_cap_change_only_retraces_moved_traces() -> None:
    backend = SyntheticLinearTraceBackend()
    initial_preview_parameters = FieldLinePreviewParameters(
        trace_poles="NORTH",
        seed_ring_mode="RING_COUNT",
        seed_ring_count=2,
        sink_offset_scale=5.0,
        sink_radius_scale=0.05,
    )
    capped_preview_parameters = FieldLinePreviewParameters(
        trace_poles="NORTH",
        seed_ring_mode="RING_COUNT",
        seed_ring_count=2,
        ring_styles=(
            FieldLinePreviewRingStyle(pole="north", ring_index=0, max_seed_count=1),
        ),
        sink_offset_scale=5.0,
        sink_radius_scale=0.05,
    )
    settings = FieldLineSettings(step_size=0.25, max_steps=3, min_field_strength=0.0)

    initial = build_cached_field_line_preview(
        [make_source()],
        total_seed_count=8,
        settings=settings,
        preview_parameters=initial_preview_parameters,
        trace_backend=backend,
    )
    capped = build_cached_field_line_preview(
        [make_source()],
        total_seed_count=8,
        settings=settings,
        preview_parameters=capped_preview_parameters,
        trace_backend=backend,
        trace_cache=initial.trace_cache,
    )

    assert len(backend.requests) == 2
    assert len(backend.requests[0].traces) == 8
    assert len(backend.requests[1].traces) == 6
    assert capped.build_stats.reused_trace_count == 2
    assert capped.build_stats.new_trace_count == 0
    assert capped.build_stats.traced_seed_count == 6


def test_rotation_around_magnetization_axis_only_retraces_rotated_source_seeds() -> None:
    backend = SyntheticLinearTraceBackend()
    preview_parameters = FieldLinePreviewParameters(
        trace_poles="NORTH",
        seed_ring_mode="RING_COUNT",
        seed_ring_count=1,
        sink_offset_scale=5.0,
        sink_radius_scale=0.05,
    )
    settings = FieldLineSettings(step_size=0.25, max_steps=3, min_field_strength=0.0)
    sources = [
        make_source(name="bar_a"),
        make_source(name="bar_b", position=(4.0, 0.0, 0.0)),
    ]

    initial = build_cached_field_line_preview(
        sources,
        total_seed_count=8,
        settings=settings,
        preview_parameters=preview_parameters,
        trace_backend=backend,
    )
    rotated = build_cached_field_line_preview(
        [
            make_source(name="bar_a"),
            make_source(name="bar_b", position=(4.0, 0.0, 0.0), orientation=rotate_x(math.pi / 2.0)),
        ],
        total_seed_count=8,
        settings=settings,
        preview_parameters=preview_parameters,
        trace_backend=backend,
        trace_cache=initial.trace_cache,
    )

    assert len(backend.requests) == 2
    assert len(backend.requests[0].traces) == 8
    assert len(backend.requests[1].traces) == 4
    assert rotated.build_stats.reused_trace_count == 4
    assert rotated.build_stats.new_trace_count == 0
    assert rotated.build_stats.traced_seed_count == 4
