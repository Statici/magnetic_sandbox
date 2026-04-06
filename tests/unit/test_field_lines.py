from magnetic_sandbox.solver.field_lines import trace_bidirectional_field_line, trace_field_line
from magnetic_sandbox.solver.models import FieldLineSettings, IntegratorMode


def test_trace_field_line_advances_in_uniform_field() -> None:
    settings = FieldLineSettings(step_size=0.5, max_steps=4, min_field_strength=1.0e-9)

    points = trace_field_line(
        seed=(0.0, 0.0, 0.0),
        sample_field=lambda _point: (1.0, 0.0, 0.0),
        settings=settings,
    )

    assert len(points) == 5
    assert points[-1][0] > points[0][0]
    assert all(abs(point[1]) < 1.0e-12 and abs(point[2]) < 1.0e-12 for point in points)


def test_bidirectional_trace_extends_around_seed() -> None:
    settings = FieldLineSettings(
        step_size=1.0,
        max_steps=2,
        min_field_strength=1.0e-9,
        integrator=IntegratorMode.EULER,
    )

    points = trace_bidirectional_field_line(
        seed=(0.0, 0.0, 0.0),
        sample_field=lambda _point: (0.0, 1.0, 0.0),
        settings=settings,
    )

    assert points[0][1] < 0.0
    assert points[len(points) // 2] == (0.0, 0.0, 0.0)
    assert points[-1][1] > 0.0


def test_trace_field_line_can_stop_at_segment_terminator() -> None:
    settings = FieldLineSettings(
        step_size=1.0,
        max_steps=10,
        min_field_strength=1.0e-9,
        integrator=IntegratorMode.EULER,
    )

    points = trace_field_line(
        seed=(0.0, 0.0, 0.0),
        sample_field=lambda _point: (1.0, 0.0, 0.0),
        settings=settings,
        segment_terminator=lambda _start, end: (2.5, 0.0, 0.0) if end[0] >= 3.0 else None,
    )

    assert points[-1] == (2.5, 0.0, 0.0)
    assert len(points) == 4
