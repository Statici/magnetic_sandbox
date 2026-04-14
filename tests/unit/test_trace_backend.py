from magnetic_sandbox.solver.backend import FieldEvaluationOptions
from magnetic_sandbox.solver.dipole import aggregate_dipole_field_at_point
from magnetic_sandbox.solver.field_lines import trace_field_line
from magnetic_sandbox.solver.models import FieldLineSettings, IntegratorMode, MagnetShape, MagnetSource, identity_matrix
from magnetic_sandbox.solver.preview_lines import FieldLinePreviewParameters, build_field_line_preview_geometry
from magnetic_sandbox.solver.trace_backend import (
    DirectFieldLineTraceBackend,
    FieldLineSink,
    FieldLineTraceRequest,
    FieldLineTraceSeed,
    ParallelFieldLineTraceBackend,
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


def test_direct_trace_backend_matches_reference_trace_function() -> None:
    source = make_source()
    settings = FieldLineSettings(
        step_size=0.2,
        max_steps=12,
        min_field_strength=1.0e-9,
        integrator=IntegratorMode.RK2,
    )
    trace = FieldLineTraceSeed(seed=(0.7, 0.1, 0.0), direction=1)
    request = FieldLineTraceRequest(
        traces=(trace,),
        sources=(source,),
        settings=settings,
        options=FieldEvaluationOptions(soften_radius=0.1),
        sinks=(),
    )

    backend = DirectFieldLineTraceBackend()
    result = backend.trace_field_lines(request)

    expected = tuple(
        trace_field_line(
            trace.seed,
            lambda point: aggregate_dipole_field_at_point(point, request.sources, soften_radius=0.1),
            settings,
            direction=trace.direction,
        )
    )
    assert result.polylines == (expected,)


def test_parallel_trace_backend_matches_direct_backend() -> None:
    source_a = make_source(name="A")
    source_b = make_source(name="B", position=(3.0, 0.0, 0.0), magnetization_axis=(-1.0, 0.0, 0.0))
    request = FieldLineTraceRequest(
        traces=(
            FieldLineTraceSeed(seed=(0.7, 0.1, 0.0), direction=1, sink_indices=(0,)),
            FieldLineTraceSeed(seed=(0.7, -0.1, 0.0), direction=1, sink_indices=(0,)),
            FieldLineTraceSeed(seed=(3.7, 0.0, 0.1), direction=-1, sink_indices=(1,)),
            FieldLineTraceSeed(seed=(3.7, 0.1, 0.0), direction=-1, sink_indices=(1,)),
        ),
        sources=(source_a, source_b),
        settings=FieldLineSettings(step_size=0.2, max_steps=18, min_field_strength=1.0e-9),
        options=FieldEvaluationOptions(soften_radius=0.1),
        sinks=(
            FieldLineSink(center=(2.3, 0.0, 0.0), radius=0.3, source_name="south"),
            FieldLineSink(center=(0.7, 0.0, 0.0), radius=0.3, source_name="north"),
        ),
    )

    direct = DirectFieldLineTraceBackend().trace_field_lines(request)
    backend = ParallelFieldLineTraceBackend(max_workers=2)
    try:
        parallel = backend.trace_field_lines(request)
    finally:
        backend.shutdown()

    assert parallel.polylines == direct.polylines


class RecordingTraceBackend:
    def __init__(self) -> None:
        self.requests: list[FieldLineTraceRequest] = []

    def trace_field_lines(self, request: FieldLineTraceRequest):
        self.requests.append(request)
        polylines = tuple(
            (
                seed,
                (seed[0] + 1.0, seed[1], seed[2]),
            )
            for seed in request.seeds
        )

        class _Result:
            def __init__(self, lines):
                self.polylines = lines

        return _Result(polylines)


def test_preview_geometry_routes_tracing_through_trace_backend() -> None:
    backend = RecordingTraceBackend()
    geometry = build_field_line_preview_geometry(
        [make_source()],
        total_seed_count=6,
        settings=FieldLineSettings(step_size=0.2, max_steps=12, min_field_strength=1.0e-9),
        preview_parameters=FieldLinePreviewParameters(seed_ring_mode="RING_COUNT", seed_ring_count=1),
        trace_backend=backend,
    )

    assert len(backend.requests) == 1
    request = backend.requests[0]
    assert len(request.traces) == 6
    assert {trace.direction for trace in request.traces} == {-1, 1}
    assert geometry.line_count == 6
    assert geometry.seed_count == 6
    assert geometry.coords[0] == request.seeds[0]
