from magnetic_sandbox.solver.models import FieldLineSettings, MagnetShape, MagnetSource, identity_matrix
from magnetic_sandbox.solver.preview_lines import (
    FieldLinePreviewParameters,
    FieldLineSink,
    build_field_line_preview_geometry,
    build_negative_pole_sinks,
    build_positive_pole_seeds,
    build_sink_terminator,
    orthonormal_basis,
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
        ring_radius_scale=0.0,
    )
    sinks = build_negative_pole_sinks(
        [make_source()],
        step_size=0.2,
        offset_scale=offset_scale,
        radius_scale=0.35,
    )

    assert all(abs(seed[0] - offset_scale * 2.0) < 1.0e-12 for seed in seeds)
    assert abs(sinks[0].center[0] + offset_scale * 2.0) < 1.0e-12


def test_orthonormal_basis_is_perpendicular_to_axis() -> None:
    tangent, bitangent = orthonormal_basis((0.0, 0.0, 1.0))

    assert abs(tangent[2]) < 1.0e-12
    assert abs(bitangent[2]) < 1.0e-12


def test_negative_pole_sink_shifts_opposite_axis_direction() -> None:
    sinks = build_negative_pole_sinks([make_source()], step_size=0.2)

    assert len(sinks) == 1
    assert sinks[0].center[0] < 0.0
    assert sinks[0].radius > 0.0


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
        settings=FieldLineSettings(step_size=0.2, max_steps=24, min_field_strength=1.0e-9),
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
        settings=FieldLineSettings(step_size=0.2, max_steps=24, min_field_strength=1.0e-9),
        preview_parameters=FieldLinePreviewParameters(
            seed_offset_scale=0.50,
            sink_offset_scale=0.50,
            sink_radius_scale=0.60,
        ),
    )

    assert geometry.line_count > 0
