from magnetic_sandbox.solver.math import length, normalize
from magnetic_sandbox.diagnostic_geometry import build_rotation_arc


def assert_vec_close(actual, expected, tolerance=1.0e-12) -> None:
    for component, reference in zip(actual, expected, strict=True):
        assert abs(component - reference) <= tolerance


def test_rotation_arc_arrowhead_ends_at_reference_tip_and_follows_right_hand_rule() -> None:
    arc = build_rotation_arc(
        center=(0.0, 0.0, 0.0),
        axis_vector=(0.0, 0.0, 2.0),
        reference_vector=(1.0, 0.0, 0.0),
        size=(2.0, 2.0, 2.0),
        scale_value=0.5,
        sweep_degrees=90.0,
        point_count=5,
    )

    assert arc is not None
    assert_vec_close(normalize(arc.points[-1]), (1.0, 0.0, 0.0))
    assert_vec_close(arc.tangent_direction, (0.0, 1.0, 0.0))


def test_rotation_arc_falls_back_when_reference_is_parallel_to_axis() -> None:
    arc = build_rotation_arc(
        center=(0.0, 0.0, 0.0),
        axis_vector=(0.0, 0.0, 2.0),
        reference_vector=(0.0, 0.0, 4.0),
        size=(2.0, 2.0, 2.0),
        scale_value=0.5,
    )

    assert arc is not None
    assert len(arc.points) == 24
    assert abs(length(arc.tangent_direction) - 1.0) <= 1.0e-12
