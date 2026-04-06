from magnetic_sandbox.solver.models import FieldLineSettings, MagnetShape, MagnetSource, identity_matrix
from magnetic_sandbox.solver.preview_lines import (
    build_field_line_preview_geometry,
    build_positive_pole_seeds,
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


def test_orthonormal_basis_is_perpendicular_to_axis() -> None:
    tangent, bitangent = orthonormal_basis((0.0, 0.0, 1.0))

    assert abs(tangent[2]) < 1.0e-12
    assert abs(bitangent[2]) < 1.0e-12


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
