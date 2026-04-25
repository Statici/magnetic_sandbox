import math

from magnetic_sandbox.solver.field_lines import FieldLineTraceStopReason
from magnetic_sandbox.solver.models import FieldLineSettings, MagnetShape, MagnetSource, identity_matrix
from magnetic_sandbox.solver.preview_lines import (
    FieldLinePreviewParameters,
    FieldLinePreviewSource,
    FieldLinePreviewRingStyle,
    FieldLineScenePreviewSettings,
    FieldLineSourcePreviewSettings,
    FieldLineSink,
    build_cached_field_line_preview,
    build_negative_pole_seeds,
    build_field_line_preview_geometry,
    build_negative_pole_sinks,
    build_positive_pole_seeds,
    build_positive_pole_sinks,
    build_seed_ring_radii,
    build_ring_fill_order,
    distribute_seeds_across_rings,
    orthonormal_basis,
    source_seed_plane_basis,
)
from magnetic_sandbox.solver.trace_backend import build_sink_terminator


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


def ring_angle(seed, source, pole_sign=1.0, offset_scale=0.35):
    axis = source.magnetization_axis
    tangent, bitangent = source_seed_plane_basis(source)
    pole_center = (
        source.position[0] + pole_sign * axis[0] * offset_scale * max(source.size),
        source.position[1] + pole_sign * axis[1] * offset_scale * max(source.size),
        source.position[2] + pole_sign * axis[2] * offset_scale * max(source.size),
    )
    offset = (
        seed[0] - pole_center[0],
        seed[1] - pole_center[1],
        seed[2] - pole_center[2],
    )
    tangent_component = sum(a * b for a, b in zip(offset, tangent, strict=True))
    bitangent_component = sum(a * b for a, b in zip(offset, bitangent, strict=True))
    return math.atan2(bitangent_component, tangent_component)


def rotate_x(angle: float):
    cosine = math.cos(angle)
    sine = math.sin(angle)
    return (
        (1.0, 0.0, 0.0),
        (0.0, cosine, -sine),
        (0.0, sine, cosine),
    )


def test_positive_pole_seeds_shift_in_axis_direction() -> None:
    seeds = build_positive_pole_seeds(make_source(), seed_count=8)

    assert len(seeds) == 8
    assert all(seed[0] > 0.0 for seed in seeds)


def test_seed_and_sink_offsets_can_match() -> None:
    offset_scale = 0.60
    seeds = build_positive_pole_seeds(
        make_source(),
        seed_count=4,
        offset_scale=offset_scale,
        radius_start_scale=0.0,
        radius_end_scale=0.0,
    )
    sinks = build_negative_pole_sinks(
        [make_source()],
        step_size=0.2,
        offset_scale=offset_scale,
        radius_scale=0.35,
    )

    assert all(abs(seed[0] - offset_scale * 2.0) < 1.0e-12 for seed in seeds)
    assert abs(sinks[0].center[0] + offset_scale * 2.0) < 1.0e-12


def test_negative_pole_seeds_shift_opposite_axis_direction() -> None:
    seeds = build_negative_pole_seeds(make_source(), seed_count=8)

    assert len(seeds) == 8
    assert all(seed[0] < 0.0 for seed in seeds)


def test_negative_pole_seeds_are_staggered_from_positive_pole_seeds() -> None:
    source = make_source()
    positive_seeds = build_positive_pole_seeds(source, seed_count=4, ring_mode="RING_COUNT", ring_count=1)
    negative_seeds = build_negative_pole_seeds(source, seed_count=4, ring_mode="RING_COUNT", ring_count=1)

    positive_angle = ring_angle(positive_seeds[0], source)
    negative_angle = ring_angle(negative_seeds[0], source, pole_sign=-1.0)

    assert abs((negative_angle - positive_angle) - (math.pi / 4.0)) < 1.0e-9


def test_seed_spawn_angles_rotate_each_pole_ring() -> None:
    source = make_source()
    positive_seed = build_positive_pole_seeds(
        source,
        seed_count=4,
        ring_mode="RING_COUNT",
        ring_count=1,
        spawn_angle=math.pi / 3.0,
    )[0]
    negative_seed = build_negative_pole_seeds(
        source,
        seed_count=4,
        ring_mode="RING_COUNT",
        ring_count=1,
        spawn_angle=math.pi / 3.0,
    )[0]

    positive_angle = ring_angle(positive_seed, source)
    negative_angle = ring_angle(negative_seed, source, pole_sign=-1.0)

    assert abs(positive_angle - (math.pi / 3.0)) < 1.0e-9
    assert abs(negative_angle - ((math.pi / 3.0) + (math.pi / 4.0))) < 1.0e-9


def test_seed_rings_follow_source_rotation_around_magnetization_axis() -> None:
    base_source = make_source()
    rotated_source = make_source(orientation=rotate_x(math.pi / 2.0))

    base_seed = build_positive_pole_seeds(base_source, seed_count=1, ring_mode="RING_COUNT", ring_count=1)[0]
    rotated_seed = build_positive_pole_seeds(rotated_source, seed_count=1, ring_mode="RING_COUNT", ring_count=1)[0]

    assert abs(base_seed[1]) > 1.0e-9
    assert abs(base_seed[2]) < 1.0e-9
    assert abs(rotated_seed[1]) < 1.0e-9
    assert abs(rotated_seed[2]) > 1.0e-9


def test_three_seeds_with_cap_of_two_use_two_rings() -> None:
    radii = build_seed_ring_radii(
        seed_count=3,
        radius_start_scale=0.12,
        radius_end_scale=0.24,
        max_seeds_per_ring=2,
    )
    counts = distribute_seeds_across_rings(seed_count=3, ring_count=len(radii), max_seeds_per_ring=2)

    assert radii == [0.12, 0.24]
    assert counts == [2, 1]


def test_four_seeds_split_across_start_and_end_rings() -> None:
    radii = build_seed_ring_radii(
        seed_count=4,
        radius_start_scale=0.12,
        radius_end_scale=0.24,
        max_seeds_per_ring=2,
    )
    counts = distribute_seeds_across_rings(seed_count=4, ring_count=len(radii), max_seeds_per_ring=2)

    assert radii == [0.12, 0.24]
    assert counts == [2, 2]


def test_five_seeds_add_a_middle_ring() -> None:
    radii = build_seed_ring_radii(
        seed_count=5,
        radius_start_scale=0.12,
        radius_end_scale=0.24,
        max_seeds_per_ring=2,
    )
    counts = distribute_seeds_across_rings(seed_count=5, ring_count=len(radii), max_seeds_per_ring=2)

    assert len(radii) == 3
    assert abs(radii[0] - 0.12) < 1.0e-12
    assert abs(radii[1] - 0.18) < 1.0e-12
    assert abs(radii[2] - 0.24) < 1.0e-12
    assert counts == [2, 1, 2]


def test_ring_fill_order_prefers_outer_rings_first() -> None:
    assert build_ring_fill_order(5) == [0, 4, 1, 3, 2]


def test_custom_max_seeds_per_ring_reduces_ring_count() -> None:
    radii = build_seed_ring_radii(
        seed_count=6,
        radius_start_scale=0.12,
        radius_end_scale=0.24,
        max_seeds_per_ring=3,
    )
    counts = distribute_seeds_across_rings(seed_count=6, ring_count=len(radii), max_seeds_per_ring=3)

    assert radii == [0.12, 0.24]
    assert counts == [3, 3]


def test_explicit_ring_count_mode_uses_requested_ring_count() -> None:
    radii = build_seed_ring_radii(
        seed_count=6,
        radius_start_scale=0.12,
        radius_end_scale=0.24,
        ring_mode="RING_COUNT",
        ring_count=4,
    )
    counts = distribute_seeds_across_rings(seed_count=6, ring_count=len(radii), max_seeds_per_ring=None)

    assert len(radii) == 4
    assert abs(radii[0] - 0.12) < 1.0e-12
    assert abs(radii[-1] - 0.24) < 1.0e-12
    assert counts == [2, 1, 1, 2]


def test_explicit_ring_count_is_not_clamped_to_seed_count() -> None:
    radii = build_seed_ring_radii(
        seed_count=2,
        radius_start_scale=0.12,
        radius_end_scale=0.24,
        ring_mode="RING_COUNT",
        ring_count=5,
    )
    counts = distribute_seeds_across_rings(seed_count=2, ring_count=len(radii), max_seeds_per_ring=None)

    assert len(radii) == 5
    assert abs(radii[0] - 0.12) < 1.0e-12
    assert abs(radii[-1] - 0.24) < 1.0e-12
    assert counts == [1, 1, 0, 0, 0]


def test_max_seeds_per_ring_of_one_uses_one_seed_per_ring() -> None:
    radii = build_seed_ring_radii(
        seed_count=3,
        radius_start_scale=0.12,
        radius_end_scale=0.24,
        max_seeds_per_ring=1,
    )
    counts = distribute_seeds_across_rings(seed_count=3, ring_count=len(radii), max_seeds_per_ring=1)

    assert len(radii) == 3
    assert counts == [1, 1, 1]


def test_explicit_ring_count_respects_per_ring_caps() -> None:
    counts = distribute_seeds_across_rings(
        seed_count=8,
        ring_count=3,
        max_seeds_per_ring=None,
        ring_seed_caps=(1, None, 2),
    )

    assert counts == [1, 5, 2]


def test_explicit_ring_count_seed_growth_preserves_existing_prefix() -> None:
    source = make_source()
    three_seeds = build_positive_pole_seeds(source, seed_count=3, ring_mode="RING_COUNT", ring_count=3)
    four_seeds = build_positive_pole_seeds(source, seed_count=4, ring_mode="RING_COUNT", ring_count=3)
    five_seeds = build_positive_pole_seeds(source, seed_count=5, ring_mode="RING_COUNT", ring_count=3)

    assert four_seeds[:3] == three_seeds
    assert five_seeds[:4] == four_seeds


def test_orthonormal_basis_is_perpendicular_to_axis() -> None:
    tangent, bitangent = orthonormal_basis((0.0, 0.0, 1.0))

    assert abs(tangent[2]) < 1.0e-12
    assert abs(bitangent[2]) < 1.0e-12


def test_negative_pole_sink_shifts_opposite_axis_direction() -> None:
    sinks = build_negative_pole_sinks([make_source()], step_size=0.2)

    assert len(sinks) == 1
    assert sinks[0].center[0] < 0.0
    assert sinks[0].radius > 0.0


def test_positive_pole_sink_shifts_in_axis_direction() -> None:
    sinks = build_positive_pole_sinks([make_source()], step_size=0.2)

    assert len(sinks) == 1
    assert sinks[0].center[0] > 0.0
    assert sinks[0].radius > 0.0


def test_zero_sink_radius_scale_disables_sink_generation() -> None:
    sinks = build_negative_pole_sinks(
        [
            FieldLinePreviewSource(
                source=make_source(),
                preview=FieldLineSourcePreviewSettings(
                    sink_radius_scale=0.0,
                ),
            )
        ],
        step_size=0.2,
    )

    assert sinks == []


def test_sink_terminator_returns_first_segment_hit_point() -> None:
    terminator = build_sink_terminator(
        [
            FieldLineSink(center=(2.0, 0.0, 0.0), radius=0.25, source_name="A"),
            FieldLineSink(center=(4.0, 0.0, 0.0), radius=0.25, source_name="B"),
        ]
    )

    hit = terminator((0.0, 0.0, 0.0), (3.0, 0.0, 0.0))

    assert hit is not None
    assert abs(hit[0] - 1.75) < 1.0e-9
    assert abs(hit[1]) < 1.0e-12
    assert abs(hit[2]) < 1.0e-12


def test_preview_geometry_contains_segments_for_single_source() -> None:
    geometry = build_field_line_preview_geometry(
        [make_source()],
        total_seed_count=12,
        settings=FieldLineSettings(step_size=0.2, max_steps=24),
    )

    assert geometry.seed_count > 0
    assert geometry.line_count > 0
    assert len(geometry.coords) > 0
    assert len(geometry.indices) > 0


def test_preview_parameters_can_expand_sink_radius() -> None:
    sinks = build_negative_pole_sinks(
        [make_source(size=(2.0, 1.0, 1.0))],
        step_size=0.2,
        radius_scale=0.75,
    )

    assert abs(sinks[0].radius - 0.75) < 1.0e-12


def test_preview_geometry_accepts_preview_parameters() -> None:
    geometry = build_field_line_preview_geometry(
        [make_source()],
        total_seed_count=12,
        settings=FieldLineSettings(step_size=0.2, max_steps=24),
        preview_parameters=FieldLinePreviewParameters(
            seed_offset_scale=0.50,
            seed_radius_start_scale=0.10,
            seed_radius_end_scale=0.30,
            max_seeds_per_ring=2,
            sink_offset_scale=0.50,
            sink_radius_scale=0.60,
        ),
    )

    assert geometry.line_count > 0


def test_preview_geometry_accepts_explicit_ring_count_mode() -> None:
    geometry = build_field_line_preview_geometry(
        [make_source()],
        total_seed_count=12,
        settings=FieldLineSettings(step_size=0.2, max_steps=24),
        preview_parameters=FieldLinePreviewParameters(
            seed_offset_scale=0.50,
            seed_radius_start_scale=0.10,
            seed_radius_end_scale=0.30,
            seed_ring_mode="RING_COUNT",
            seed_ring_count=4,
            max_seeds_per_ring=2,
            sink_offset_scale=0.50,
            sink_radius_scale=0.60,
        ),
    )

    assert geometry.line_count > 0


def test_preview_can_trace_from_north_poles_only() -> None:
    result = build_cached_field_line_preview(
        [make_source()],
        total_seed_count=4,
        settings=FieldLineSettings(step_size=0.25, max_steps=8),
        preview_parameters=FieldLinePreviewParameters(
            trace_poles="NORTH",
            seed_ring_mode="RING_COUNT",
            seed_ring_count=1,
        ),
    )

    assert result.build_stats.active_trace_count == 4
    assert all(trace_id.pole == "north" for trace_id in result.trace_cache.trace_order[:4])


def test_preview_per_magnet_seed_mode_scales_with_source_count() -> None:
    result = build_cached_field_line_preview(
        [make_source(), make_source(name="bar_2", position=(4.0, 0.0, 0.0))],
        total_seed_count=3,
        settings=FieldLineSettings(step_size=0.25, max_steps=8),
        preview_parameters=FieldLinePreviewParameters(
            seed_count_mode="PER_MAGNET",
            trace_poles="NORTH",
            seed_ring_mode="RING_COUNT",
            seed_ring_count=1,
        ),
    )

    assert result.build_stats.active_trace_count == 6
    assert len(result.trace_cache.trace_order[:6]) == 6


def test_preview_per_source_seed_settings_use_raw_counts_when_global_cap_is_off() -> None:
    preview_sources = [
        FieldLinePreviewSource(
            source=make_source(name="bar_a"),
            preview=FieldLineSourcePreviewSettings(
                seed_budget_mode="SHARE_FACTOR",
                raw_seed_count=2,
                share_factor=50,
                trace_poles="NORTH",
                seed_ring_mode="RING_COUNT",
                seed_ring_count=1,
            ),
        ),
        FieldLinePreviewSource(
            source=make_source(name="bar_b", position=(4.0, 0.0, 0.0)),
            preview=FieldLineSourcePreviewSettings(
                seed_budget_mode="RAW_COUNT",
                raw_seed_count=3,
                trace_poles="NORTH",
                seed_ring_mode="RING_COUNT",
                seed_ring_count=1,
            ),
        ),
    ]

    result = build_cached_field_line_preview(
        preview_sources,
        total_seed_count=None,
        settings=FieldLineSettings(step_size=0.25, max_steps=8),
        scene_preview_settings=FieldLineScenePreviewSettings(
            global_seed_cap_enabled=False,
            global_seed_cap=1,
            default_max_steps=8,
        ),
    )

    counts_by_source_index = {
        source_index: sum(1 for trace_id in result.trace_cache.trace_order[:5] if trace_id.source_index == source_index)
        for source_index in (0, 1)
    }
    assert result.build_stats.active_trace_count == 5
    assert counts_by_source_index == {0: 2, 1: 3}


def test_preview_global_seed_cap_reserves_raw_counts_before_weighted_shares() -> None:
    preview_sources = [
        FieldLinePreviewSource(
            source=make_source(name="bar_a"),
            preview=FieldLineSourcePreviewSettings(
                seed_budget_mode="RAW_COUNT",
                raw_seed_count=3,
                trace_poles="NORTH",
                seed_ring_mode="RING_COUNT",
                seed_ring_count=1,
            ),
        ),
        FieldLinePreviewSource(
            source=make_source(name="bar_b", position=(4.0, 0.0, 0.0)),
            preview=FieldLineSourcePreviewSettings(
                seed_budget_mode="SHARE_FACTOR",
                share_factor=1,
                trace_poles="NORTH",
                seed_ring_mode="RING_COUNT",
                seed_ring_count=1,
            ),
        ),
        FieldLinePreviewSource(
            source=make_source(name="bar_c", position=(8.0, 0.0, 0.0)),
            preview=FieldLineSourcePreviewSettings(
                seed_budget_mode="SHARE_FACTOR",
                share_factor=2,
                trace_poles="NORTH",
                seed_ring_mode="RING_COUNT",
                seed_ring_count=1,
            ),
        ),
    ]

    result = build_cached_field_line_preview(
        preview_sources,
        total_seed_count=None,
        settings=FieldLineSettings(step_size=0.25, max_steps=8),
        scene_preview_settings=FieldLineScenePreviewSettings(
            global_seed_cap_enabled=True,
            global_seed_cap=9,
            default_max_steps=8,
        ),
    )

    counts_by_source_index = {
        source_index: sum(1 for trace_id in result.trace_cache.trace_order[:9] if trace_id.source_index == source_index)
        for source_index in (0, 1, 2)
    }
    assert result.build_stats.active_trace_count == 9
    assert counts_by_source_index == {0: 3, 1: 2, 2: 4}


def test_preview_groups_backend_requests_by_per_source_effective_max_steps() -> None:
    class RecordingBackend:
        def __init__(self) -> None:
            self.requests = []

        def trace_field_lines(self, request):
            self.requests.append(request)
            traces = []
            for trace in request.traces:
                raw_points = tuple(
                    (trace.seed[0] + float(step_index), trace.seed[1], trace.seed[2])
                    for step_index in range(request.settings.max_steps + 1)
                )
                traces.append(
                    type(
                        "_Trace",
                        (),
                        {
                            "raw_points": raw_points,
                            "visible_points": raw_points,
                            "stop_reason": FieldLineTraceStopReason.MAX_STEPS,
                        },
                    )()
                )
            return type(
                "_Result",
                (),
                {
                    "traces": tuple(traces),
                },
            )()

    backend = RecordingBackend()
    preview_sources = [
        FieldLinePreviewSource(
            source=make_source(name="bar_a"),
            preview=FieldLineSourcePreviewSettings(
                raw_seed_count=2,
                trace_poles="NORTH",
                seed_ring_mode="RING_COUNT",
                seed_ring_count=1,
            ),
        ),
        FieldLinePreviewSource(
            source=make_source(name="bar_b", position=(4.0, 0.0, 0.0)),
            preview=FieldLineSourcePreviewSettings(
                raw_seed_count=2,
                trace_poles="NORTH",
                seed_ring_mode="RING_COUNT",
                seed_ring_count=1,
                use_max_steps_override=True,
                max_steps_override=5,
            ),
        ),
    ]

    result = build_cached_field_line_preview(
        preview_sources,
        total_seed_count=None,
        settings=FieldLineSettings(step_size=0.25, max_steps=3),
        scene_preview_settings=FieldLineScenePreviewSettings(
            global_seed_cap_enabled=False,
            global_seed_cap=0,
            default_max_steps=3,
        ),
        trace_backend=backend,
    )

    assert result.build_stats.active_trace_count == 4
    assert len(backend.requests) == 2
    assert {request.settings.max_steps for request in backend.requests} == {3, 5}


def test_zero_strength_sources_seed_traces_but_do_not_contribute_to_field_requests() -> None:
    class RecordingBackend:
        def __init__(self) -> None:
            self.requests = []

        def trace_field_lines(self, request):
            self.requests.append(request)
            traces = []
            for trace in request.traces:
                raw_points = tuple(
                    (trace.seed[0] + float(step_index), trace.seed[1], trace.seed[2])
                    for step_index in range(request.settings.max_steps + 1)
                )
                traces.append(
                    type(
                        "_Trace",
                        (),
                        {
                            "raw_points": raw_points,
                            "visible_points": raw_points,
                            "stop_reason": FieldLineTraceStopReason.MAX_STEPS,
                        },
                    )()
                )
            return type("_Result", (), {"traces": tuple(traces)})()

    backend = RecordingBackend()
    preview_sources = [
        FieldLinePreviewSource(
            source=make_source(name="field_source", magnetization_strength=1.0),
            preview=FieldLineSourcePreviewSettings(
                raw_seed_count=1,
                trace_poles="NORTH",
                seed_ring_mode="RING_COUNT",
                seed_ring_count=1,
            ),
        ),
        FieldLinePreviewSource(
            source=make_source(
                name="tracer_source",
                position=(4.0, 0.0, 0.0),
                magnetization_strength=0.0,
            ),
            preview=FieldLineSourcePreviewSettings(
                raw_seed_count=1,
                trace_poles="NORTH",
                seed_ring_mode="RING_COUNT",
                seed_ring_count=1,
                sink_radius_scale=0.0,
            ),
        ),
    ]

    result = build_cached_field_line_preview(
        preview_sources,
        total_seed_count=None,
        settings=FieldLineSettings(step_size=0.25, max_steps=4),
        scene_preview_settings=FieldLineScenePreviewSettings(
            global_seed_cap_enabled=False,
            global_seed_cap=0,
            default_max_steps=4,
        ),
        trace_backend=backend,
    )

    assert result.build_stats.active_trace_count == 2
    assert len(backend.requests) == 1
    assert tuple(source.name for source in backend.requests[0].sources) == ("field_source",)


def test_preview_ring_caps_can_reduce_active_trace_count() -> None:
    result = build_cached_field_line_preview(
        [make_source()],
        total_seed_count=6,
        settings=FieldLineSettings(step_size=0.25, max_steps=8),
        preview_parameters=FieldLinePreviewParameters(
            trace_poles="NORTH",
            seed_ring_mode="RING_COUNT",
            seed_ring_count=2,
            ring_styles=(
                FieldLinePreviewRingStyle(pole="north", ring_index=0, max_seed_count=1),
                FieldLinePreviewRingStyle(pole="north", ring_index=1, max_seed_count=2),
            ),
        ),
    )

    assert result.build_stats.active_trace_count == 3


def test_preview_build_result_includes_trace_statistics_and_timings() -> None:
    result = build_cached_field_line_preview(
        [make_source()],
        total_seed_count=4,
        settings=FieldLineSettings(step_size=0.25, max_steps=8),
        preview_parameters=FieldLinePreviewParameters(
            trace_poles="NORTH",
            seed_ring_mode="RING_COUNT",
            seed_ring_count=1,
        ),
    )

    assert result.build_timings.total_build_ms >= 0.0
    assert result.build_timings.seed_sink_generation_ms >= 0.0
    assert result.build_timings.pending_trace_construction_ms >= 0.0
    assert result.trace_stats.total_raw_step_count >= 0
    assert result.trace_stats.mean_raw_step_count >= 0.0
    assert result.trace_stats.p95_raw_step_count >= result.trace_stats.p50_raw_step_count
    assert sum(count for _name, count in result.trace_stats.stop_reason_counts) == result.build_stats.active_trace_count


def test_preview_draw_groups_follow_pole_ring_colors() -> None:
    colors = (
        (1.0, 0.0, 0.0, 0.8),
        (0.0, 1.0, 0.0, 0.8),
        (0.0, 0.0, 1.0, 0.8),
        (1.0, 1.0, 0.0, 0.8),
    )
    result = build_cached_field_line_preview(
        [make_source()],
        total_seed_count=8,
        settings=FieldLineSettings(step_size=0.25, max_steps=8),
        preview_parameters=FieldLinePreviewParameters(
            trace_poles="BOTH",
            seed_ring_mode="RING_COUNT",
            seed_ring_count=2,
            ring_styles=(
                FieldLinePreviewRingStyle(pole="north", ring_index=0, color=colors[0]),
                FieldLinePreviewRingStyle(pole="north", ring_index=1, color=colors[1]),
                FieldLinePreviewRingStyle(pole="south", ring_index=0, color=colors[2]),
                FieldLinePreviewRingStyle(pole="south", ring_index=1, color=colors[3]),
            ),
        ),
    )

    assert {group.color for group in result.draw_groups} == set(colors)

