import pytest

from magnetic_sandbox.solver.backend import FieldEvaluationOptions
from magnetic_sandbox.solver.dipole import aggregate_dipole_field_at_point
from magnetic_sandbox.solver.field_lines import FieldLineTraceStopReason, trace_field_line
from magnetic_sandbox.solver.models import FieldLineSettings, IntegratorMode, MagnetShape, MagnetSource, identity_matrix
from magnetic_sandbox.solver.preview_lines import FieldLinePreviewParameters, build_field_line_preview_geometry
from magnetic_sandbox.solver.trace_backend import (
    AdaptiveFieldLineTraceBackend,
    CuPyFieldLineTraceProvider,
    DirectFieldLineTraceBackend,
    DynamicOverlapFieldLineTraceBackend,
    EpochCompactionCuPyFieldLineTraceProvider,
    FieldLineSink,
    FieldLineTraceRecord,
    FieldLineTraceRequest,
    FieldLineTraceResult,
    FieldLineTraceSeed,
    HybridPrefixFieldLineTraceBackend,
    ParallelFieldLineTraceBackend,
    _DynamicOverlapTraceState,
    _limit_cpu_overlap_assignments,
    _OverlapTraceDescriptor,
    _bucket_overlap_descriptors,
    _build_overlap_descriptors,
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


class FakeCpuTraceBackend:
    def __init__(self) -> None:
        self.requests: list[FieldLineTraceRequest] = []

    def trace_field_lines(self, request: FieldLineTraceRequest) -> FieldLineTraceResult:
        self.requests.append(request)
        return FieldLineTraceResult(
            traces=tuple(
                FieldLineTraceRecord(
                    raw_points=(trace.seed,),
                    visible_points=(trace.seed,),
                    stop_reason=FieldLineTraceStopReason.MAX_STEPS,
                )
                for trace in request.traces
            )
        )

    def get_debug_stats(self):
        class _Stats:
            chunk_count = 0
            parallel_request_count = 0
            fallback_request_count = 0
            parallel_available = True

        return _Stats()


class FakeGpuTraceProvider:
    provider_name = "FakeGPU"

    def __init__(self, fail: bool = False) -> None:
        self.fail = fail
        self.requests: list[FieldLineTraceRequest] = []

    def is_available(self) -> bool:
        return True

    def trace_field_lines(self, request: FieldLineTraceRequest) -> FieldLineTraceResult:
        self.requests.append(request)
        if self.fail:
            raise RuntimeError("boom")
        return FieldLineTraceResult(
            traces=tuple(
                FieldLineTraceRecord(
                    raw_points=(trace.seed, (trace.seed[0] + 10.0, trace.seed[1], trace.seed[2])),
                    visible_points=(trace.seed, (trace.seed[0] + 10.0, trace.seed[1], trace.seed[2])),
                    stop_reason=FieldLineTraceStopReason.MAX_STEPS,
                )
                for trace in request.traces
            )
        )

    def get_last_trace_metrics(self):
        return {
            "provider_name": self.provider_name,
            "trace_count": len(self.requests[-1].traces) if self.requests else 0,
            "total_trace_time_ms": 1.25,
        }


class FakeGpuStrategyProvider(FakeGpuTraceProvider):
    def __init__(self, provider_name: str) -> None:
        super().__init__(fail=False)
        self.provider_name = provider_name


class FakeUnavailableGpuProvider:
    provider_name = "FakeUnavailableGPU"
    availability_error = "No module named 'cupy'"

    def is_available(self) -> bool:
        return False

    def trace_field_lines(self, request: FieldLineTraceRequest) -> FieldLineTraceResult:
        raise AssertionError("trace_field_lines should not be called when the provider is unavailable")


class FakeHybridCpuTailBackend(FakeCpuTraceBackend):
    def trace_field_lines(self, request: FieldLineTraceRequest) -> FieldLineTraceResult:
        self.requests.append(request)
        return FieldLineTraceResult(
            traces=tuple(
                FieldLineTraceRecord(
                    raw_points=(
                        trace.seed,
                        (trace.seed[0] + 1.0, trace.seed[1], trace.seed[2]),
                    ),
                    visible_points=(
                        trace.seed,
                        (trace.seed[0] + 1.0, trace.seed[1], trace.seed[2]),
                    ),
                    stop_reason=FieldLineTraceStopReason.MAX_STEPS,
                )
                for trace in request.traces
            )
        )


class FakeHybridPrefixProvider:
    provider_name = "FakeHybridPrefix"

    def __init__(self, fail: bool = False) -> None:
        self.fail = fail
        self.requests: list[tuple[FieldLineTraceRequest, int]] = []

    def is_available(self) -> bool:
        return True

    def trace_field_lines_prefix(self, request: FieldLineTraceRequest, prefix_step_count: int):
        self.requests.append((request, prefix_step_count))
        if self.fail:
            raise RuntimeError("hybrid-boom")

        prefix_records = []
        for trace_index, trace in enumerate(request.traces):
            if trace_index == 0:
                prefix_records.append(
                    _FakePartialRecord(
                        raw_points=(trace.seed, (trace.seed[0] + 0.5, trace.seed[1], trace.seed[2])),
                        visible_points=(trace.seed, (trace.seed[0] + 0.5, trace.seed[1], trace.seed[2])),
                        stop_reason=FieldLineTraceStopReason.SINK,
                        finished=True,
                    )
                )
            else:
                prefix_records.append(
                    _FakePartialRecord(
                        raw_points=(trace.seed, (trace.seed[0] + 0.25, trace.seed[1], trace.seed[2])),
                        visible_points=(trace.seed, (trace.seed[0] + 0.25, trace.seed[1], trace.seed[2])),
                        stop_reason=FieldLineTraceStopReason.MAX_STEPS,
                        finished=False,
                    )
                )
        return tuple(prefix_records)


class _FakePartialRecord:
    def __init__(self, raw_points, visible_points, stop_reason, finished) -> None:
        self.raw_points = raw_points
        self.visible_points = visible_points
        self.stop_reason = stop_reason
        self.finished = finished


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


def test_adaptive_trace_backend_uses_gpu_for_large_uncached_requests() -> None:
    cpu_backend = FakeCpuTraceBackend()
    gpu_provider = FakeGpuTraceProvider()
    backend = AdaptiveFieldLineTraceBackend(
        cpu_backend=cpu_backend,
        gpu_provider=gpu_provider,
        min_gpu_traces=4,
        min_gpu_step_samples=16,
    )
    request = FieldLineTraceRequest(
        traces=tuple(
            FieldLineTraceSeed(seed=(float(index), 0.0, 0.0), direction=1)
            for index in range(4)
        ),
        sources=(make_source(),),
        settings=FieldLineSettings(step_size=0.2, max_steps=4, min_field_strength=1.0e-9),
        options=FieldEvaluationOptions(soften_radius=0.1),
        sinks=(),
    )

    result = backend.trace_field_lines(request)
    stats = backend.get_debug_stats()

    assert len(gpu_provider.requests) == 1
    assert not cpu_backend.requests
    assert result.polylines[0][1][0] == 10.0
    assert stats.gpu_request_count == 1
    assert stats.cpu_request_count == 0
    assert stats.provider_name == "FakeGPU"
    assert stats.gpu_dispatch_reason == "GPU selected: FakeGPU."
    assert stats.gpu_trace_time_ms >= 0.0
    assert stats.provider_metrics["provider_name"] == "FakeGPU"
    assert stats.gpu_finished_trace_count == 4
    assert stats.cpu_finished_trace_count == 0
    assert stats.gpu_sink_trace_count == 0
    assert stats.cpu_sink_trace_count == 0


def test_adaptive_trace_backend_uses_cpu_when_request_is_too_small() -> None:
    cpu_backend = FakeCpuTraceBackend()
    gpu_provider = FakeGpuTraceProvider()
    backend = AdaptiveFieldLineTraceBackend(
        cpu_backend=cpu_backend,
        gpu_provider=gpu_provider,
        min_gpu_traces=4,
        min_gpu_step_samples=16,
    )
    small_request = FieldLineTraceRequest(
        traces=(
            FieldLineTraceSeed(seed=(0.0, 0.0, 0.0), direction=1),
            FieldLineTraceSeed(seed=(1.0, 0.0, 0.0), direction=1),
        ),
        sources=(make_source(),),
        settings=FieldLineSettings(step_size=0.2, max_steps=4, min_field_strength=1.0e-9),
        options=FieldEvaluationOptions(soften_radius=0.1),
        sinks=(),
    )
    backend.trace_field_lines(small_request)

    assert len(cpu_backend.requests) == 1
    assert not gpu_provider.requests
    assert (
        backend.get_debug_stats().gpu_dispatch_reason
        == "AUTO kept the request on CPU because only 2 traces were uncached."
    )


def test_adaptive_trace_backend_auto_mode_no_longer_rejects_high_magnet_counts() -> None:
    cpu_backend = FakeCpuTraceBackend()
    gpu_provider = FakeGpuTraceProvider()
    backend = AdaptiveFieldLineTraceBackend(
        cpu_backend=cpu_backend,
        gpu_provider=gpu_provider,
        min_gpu_traces=4,
        min_gpu_step_samples=16,
    )
    request = FieldLineTraceRequest(
        traces=tuple(
            FieldLineTraceSeed(seed=(float(index), 0.0, 0.0), direction=1)
            for index in range(4)
        ),
        sources=tuple(make_source(name=f"M{index}") for index in range(300)),
        settings=FieldLineSettings(step_size=0.2, max_steps=4, min_field_strength=1.0e-9),
        options=FieldEvaluationOptions(soften_radius=0.1),
        sinks=(),
    )

    result = backend.trace_field_lines(request)

    assert len(gpu_provider.requests) == 1
    assert not cpu_backend.requests
    assert result.polylines[0][1][0] == 10.0


def test_adaptive_trace_backend_falls_back_to_cpu_after_gpu_error() -> None:
    cpu_backend = FakeCpuTraceBackend()
    gpu_provider = FakeGpuTraceProvider(fail=True)
    backend = AdaptiveFieldLineTraceBackend(
        cpu_backend=cpu_backend,
        gpu_provider=gpu_provider,
        acceleration_mode="GPU_PREFERRED",
        min_gpu_traces=1,
        min_gpu_step_samples=1,
    )
    request = FieldLineTraceRequest(
        traces=(FieldLineTraceSeed(seed=(0.0, 0.0, 0.0), direction=1),),
        sources=(make_source(),),
        settings=FieldLineSettings(step_size=0.2, max_steps=4, min_field_strength=1.0e-9),
        options=FieldEvaluationOptions(soften_radius=0.1),
        sinks=(),
    )

    first = backend.trace_field_lines(request)
    second = backend.trace_field_lines(request)
    stats = backend.get_debug_stats()

    assert len(gpu_provider.requests) == 1
    assert len(cpu_backend.requests) == 2
    assert first.polylines == second.polylines
    assert stats.fallback_request_count == 1
    assert stats.gpu_request_count == 0
    assert stats.cpu_request_count == 2
    assert stats.gpu_dispatch_reason == "GPU provider disabled after earlier error. RuntimeError: boom"


def test_adaptive_trace_backend_reports_gpu_unavailable_reason() -> None:
    cpu_backend = FakeCpuTraceBackend()
    gpu_provider = FakeUnavailableGpuProvider()
    backend = AdaptiveFieldLineTraceBackend(
        cpu_backend=cpu_backend,
        gpu_provider=gpu_provider,
        acceleration_mode="GPU_PREFERRED",
        min_gpu_traces=1,
        min_gpu_step_samples=1,
    )
    request = FieldLineTraceRequest(
        traces=(FieldLineTraceSeed(seed=(0.0, 0.0, 0.0), direction=1),),
        sources=(make_source(),),
        settings=FieldLineSettings(step_size=0.2, max_steps=4, min_field_strength=1.0e-9),
        options=FieldEvaluationOptions(soften_radius=0.1),
        sinks=(),
    )

    backend.trace_field_lines(request)
    stats = backend.get_debug_stats()

    assert len(cpu_backend.requests) == 1
    assert stats.gpu_available is False
    assert stats.gpu_unavailable_reason == "No module named 'cupy'"
    assert stats.gpu_dispatch_reason == "GPU provider unavailable. No module named 'cupy'"


def test_hybrid_trace_backend_merges_gpu_prefix_and_cpu_tail() -> None:
    cpu_backend = FakeHybridCpuTailBackend()
    gpu_prefix_provider = FakeHybridPrefixProvider()
    backend = HybridPrefixFieldLineTraceBackend(
        cpu_backend=cpu_backend,
        gpu_prefix_provider=gpu_prefix_provider,
        acceleration_mode="GPU_PREFERRED",
        min_gpu_traces=1,
        min_gpu_step_samples=1,
        prefix_step_count=2,
    )
    request = FieldLineTraceRequest(
        traces=(
            FieldLineTraceSeed(seed=(0.0, 0.0, 0.0), direction=1),
            FieldLineTraceSeed(seed=(1.0, 0.0, 0.0), direction=1),
        ),
        sources=(make_source(),),
        settings=FieldLineSettings(step_size=0.2, max_steps=4, min_field_strength=1.0e-9),
        options=FieldEvaluationOptions(soften_radius=0.1),
        sinks=(),
    )

    result = backend.trace_field_lines(request)
    stats = backend.get_debug_stats()

    assert len(gpu_prefix_provider.requests) == 1
    assert len(cpu_backend.requests) == 1
    assert result.traces[0].raw_points == (
        (0.0, 0.0, 0.0),
        (0.5, 0.0, 0.0),
    )
    assert result.traces[1].raw_points == (
        (1.0, 0.0, 0.0),
        (1.25, 0.0, 0.0),
        (2.25, 0.0, 0.0),
    )
    assert stats.gpu_request_count == 1
    assert stats.cpu_request_count == 1
    assert "handed 1 survivors to the CPU tail" in (stats.gpu_dispatch_reason or "")
    assert stats.gpu_finished_trace_count == 1
    assert stats.cpu_finished_trace_count == 1
    assert stats.gpu_sink_trace_count == 1
    assert stats.cpu_sink_trace_count == 0
    assert stats.gpu_completed_trace_count == 1
    assert stats.cpu_survivor_trace_count == 1
    assert stats.gpu_prefix_time_ms >= 0.0
    assert stats.cpu_tail_time_ms >= 0.0


def test_hybrid_trace_backend_falls_back_to_cpu_after_prefix_error() -> None:
    cpu_backend = FakeHybridCpuTailBackend()
    gpu_prefix_provider = FakeHybridPrefixProvider(fail=True)
    backend = HybridPrefixFieldLineTraceBackend(
        cpu_backend=cpu_backend,
        gpu_prefix_provider=gpu_prefix_provider,
        acceleration_mode="GPU_PREFERRED",
        min_gpu_traces=1,
        min_gpu_step_samples=1,
        prefix_step_count=2,
    )
    request = FieldLineTraceRequest(
        traces=(FieldLineTraceSeed(seed=(0.0, 0.0, 0.0), direction=1),),
        sources=(make_source(),),
        settings=FieldLineSettings(step_size=0.2, max_steps=4, min_field_strength=1.0e-9),
        options=FieldEvaluationOptions(soften_radius=0.1),
        sinks=(),
    )

    result = backend.trace_field_lines(request)
    stats = backend.get_debug_stats()

    assert len(cpu_backend.requests) == 1
    assert result.traces[0].raw_points == (
        (0.0, 0.0, 0.0),
        (1.0, 0.0, 0.0),
    )
    assert stats.fallback_request_count == 1
    assert stats.cpu_request_count == 1
    assert "hybrid-boom" in (stats.gpu_dispatch_reason or "")


def test_cupy_provider_selector_prefers_trace_parallel_for_modest_magnet_counts() -> None:
    trace_parallel = FakeGpuStrategyProvider("TraceParallel")
    tiled = FakeGpuStrategyProvider("Tiled")
    provider = CuPyFieldLineTraceProvider(
        tiled_magnet_threshold=4,
        trace_parallel_provider=trace_parallel,
        tiled_provider=tiled,
    )
    request = FieldLineTraceRequest(
        traces=tuple(
            FieldLineTraceSeed(seed=(float(index), 0.0, 0.0), direction=1)
            for index in range(4)
        ),
        sources=(make_source(name="A"), make_source(name="B"), make_source(name="C")),
        settings=FieldLineSettings(step_size=0.2, max_steps=4, min_field_strength=1.0e-9),
        options=FieldEvaluationOptions(soften_radius=0.1),
        sinks=(),
    )

    result = provider.trace_field_lines(request)

    assert len(trace_parallel.requests) == 1
    assert not tiled.requests
    assert provider.provider_name == "CuPyCUDA.Auto[TraceParallel]"
    assert provider.get_last_trace_metrics()["provider_name"] == "TraceParallel"
    assert result.polylines[0][1][0] == 10.0


def test_cupy_provider_selector_prefers_tiled_strategy_for_high_magnet_counts() -> None:
    trace_parallel = FakeGpuStrategyProvider("TraceParallel")
    tiled = FakeGpuStrategyProvider("Tiled")
    provider = CuPyFieldLineTraceProvider(
        tiled_magnet_threshold=4,
        trace_parallel_provider=trace_parallel,
        tiled_provider=tiled,
    )
    request = FieldLineTraceRequest(
        traces=tuple(
            FieldLineTraceSeed(seed=(float(index), 0.0, 0.0), direction=1)
            for index in range(4)
        ),
        sources=(
            make_source(name="A"),
            make_source(name="B"),
            make_source(name="C"),
            make_source(name="D"),
        ),
        settings=FieldLineSettings(step_size=0.2, max_steps=4, min_field_strength=1.0e-9),
        options=FieldEvaluationOptions(soften_radius=0.1),
        sinks=(),
    )

    result = provider.trace_field_lines(request)

    assert not trace_parallel.requests
    assert len(tiled.requests) == 1
    assert provider.provider_name == "CuPyCUDA.Auto[Tiled]"
    assert provider.get_last_trace_metrics()["provider_name"] == "Tiled"
    assert result.polylines[0][1][0] == 10.0


def test_cupy_provider_selector_can_force_trace_parallel_strategy() -> None:
    trace_parallel = FakeGpuStrategyProvider("TraceParallel")
    tiled = FakeGpuStrategyProvider("Tiled")
    provider = CuPyFieldLineTraceProvider(
        strategy_mode="TRACE_PARALLEL",
        tiled_magnet_threshold=1,
        trace_parallel_provider=trace_parallel,
        tiled_provider=tiled,
    )
    request = FieldLineTraceRequest(
        traces=tuple(
            FieldLineTraceSeed(seed=(float(index), 0.0, 0.0), direction=1)
            for index in range(4)
        ),
        sources=(
            make_source(name="A"),
            make_source(name="B"),
            make_source(name="C"),
            make_source(name="D"),
        ),
        settings=FieldLineSettings(step_size=0.2, max_steps=4, min_field_strength=1.0e-9),
        options=FieldEvaluationOptions(soften_radius=0.1),
        sinks=(),
    )

    result = provider.trace_field_lines(request)

    assert len(trace_parallel.requests) == 1
    assert not tiled.requests
    assert provider.provider_name == "TraceParallel"
    assert provider.get_last_trace_metrics()["provider_name"] == "TraceParallel"
    assert result.polylines[0][1][0] == 10.0


def test_cupy_provider_selector_can_force_tiled_strategy() -> None:
    trace_parallel = FakeGpuStrategyProvider("TraceParallel")
    tiled = FakeGpuStrategyProvider("Tiled")
    provider = CuPyFieldLineTraceProvider(
        strategy_mode="TILED",
        tiled_magnet_threshold=999,
        trace_parallel_provider=trace_parallel,
        tiled_provider=tiled,
    )
    request = FieldLineTraceRequest(
        traces=tuple(
            FieldLineTraceSeed(seed=(float(index), 0.0, 0.0), direction=1)
            for index in range(4)
        ),
        sources=(make_source(name="A"),),
        settings=FieldLineSettings(step_size=0.2, max_steps=4, min_field_strength=1.0e-9),
        options=FieldEvaluationOptions(soften_radius=0.1),
        sinks=(),
    )

    result = provider.trace_field_lines(request)

    assert not trace_parallel.requests
    assert len(tiled.requests) == 1
    assert provider.provider_name == "Tiled"
    assert provider.get_last_trace_metrics()["provider_name"] == "Tiled"
    assert result.polylines[0][1][0] == 10.0


def test_cupy_provider_selector_can_force_epoch_strategy() -> None:
    trace_parallel = FakeGpuStrategyProvider("TraceParallel")
    tiled = FakeGpuStrategyProvider("Tiled")
    epoch = FakeGpuStrategyProvider("Epoch")
    provider = CuPyFieldLineTraceProvider(
        strategy_mode="EPOCH",
        trace_parallel_provider=trace_parallel,
        tiled_provider=tiled,
        epoch_provider=epoch,
    )
    request = FieldLineTraceRequest(
        traces=tuple(
            FieldLineTraceSeed(seed=(float(index), 0.0, 0.0), direction=1)
            for index in range(4)
        ),
        sources=(make_source(name="A"),),
        settings=FieldLineSettings(step_size=0.2, max_steps=4, min_field_strength=1.0e-9),
        options=FieldEvaluationOptions(soften_radius=0.1),
        sinks=(),
    )

    result = provider.trace_field_lines(request)

    assert not trace_parallel.requests
    assert not tiled.requests
    assert len(epoch.requests) == 1
    assert provider.provider_name == "Epoch"
    assert provider.get_last_trace_metrics()["provider_name"] == "Epoch"
    assert result.polylines[0][1][0] == 10.0


def test_cupy_provider_selector_auto_can_choose_epoch_for_large_requests() -> None:
    trace_parallel = FakeGpuStrategyProvider("TraceParallel")
    tiled = FakeGpuStrategyProvider("Tiled")
    epoch = FakeGpuStrategyProvider("Epoch")
    provider = CuPyFieldLineTraceProvider(
        epoch_trace_threshold=4,
        epoch_step_budget_threshold=16,
        trace_parallel_provider=trace_parallel,
        tiled_provider=tiled,
        epoch_provider=epoch,
    )
    request = FieldLineTraceRequest(
        traces=tuple(
            FieldLineTraceSeed(seed=(float(index), 0.0, 0.0), direction=1)
            for index in range(4)
        ),
        sources=(make_source(name="A"),),
        settings=FieldLineSettings(step_size=0.2, max_steps=4, min_field_strength=1.0e-9),
        options=FieldEvaluationOptions(soften_radius=0.1),
        sinks=(),
    )

    result = provider.trace_field_lines(request)

    assert not trace_parallel.requests
    assert not tiled.requests
    assert len(epoch.requests) == 1
    assert provider.provider_name == "CuPyCUDA.Auto[Epoch]"
    assert provider.get_last_trace_metrics()["provider_name"] == "Epoch"
    assert result.polylines[0][1][0] == 10.0


def test_cupy_provider_selector_auto_prefers_trace_parallel_for_high_magnet_wide_frontiers() -> None:
    trace_parallel = FakeGpuStrategyProvider("TraceParallel")
    tiled = FakeGpuStrategyProvider("Tiled")
    epoch = FakeGpuStrategyProvider("Epoch")
    provider = CuPyFieldLineTraceProvider(
        tiled_magnet_threshold=64,
        epoch_trace_threshold=512,
        epoch_step_budget_threshold=32_768,
        trace_parallel_provider=trace_parallel,
        tiled_provider=tiled,
        epoch_provider=epoch,
    )
    request = FieldLineTraceRequest(
        traces=tuple(
            FieldLineTraceSeed(seed=(float(index), 0.0, 0.0), direction=1)
            for index in range(2_400)
        ),
        sources=tuple(make_source(name=f"M{index}") for index in range(120)),
        settings=FieldLineSettings(step_size=0.25, max_steps=2_048, min_field_strength=1.0e-9),
        options=FieldEvaluationOptions(soften_radius=0.1),
        sinks=(),
    )

    result = provider.trace_field_lines(request)

    assert len(trace_parallel.requests) == 1
    assert not tiled.requests
    assert not epoch.requests
    assert provider.provider_name == "CuPyCUDA.Auto[TraceParallel]"
    assert provider.get_last_trace_metrics()["provider_name"] == "TraceParallel"
    assert result.polylines[0][1][0] == 10.0


def test_cupy_provider_selector_auto_can_choose_epoch_for_high_magnet_midband_deep_requests() -> None:
    trace_parallel = FakeGpuStrategyProvider("TraceParallel")
    tiled = FakeGpuStrategyProvider("Tiled")
    epoch = FakeGpuStrategyProvider("Epoch")
    provider = CuPyFieldLineTraceProvider(
        tiled_magnet_threshold=64,
        epoch_trace_threshold=512,
        epoch_step_budget_threshold=32_768,
        trace_parallel_provider=trace_parallel,
        tiled_provider=tiled,
        epoch_provider=epoch,
    )
    request = FieldLineTraceRequest(
        traces=tuple(
            FieldLineTraceSeed(seed=(float(index), 0.0, 0.0), direction=1)
            for index in range(1_600)
        ),
        sources=tuple(make_source(name=f"M{index}") for index in range(120)),
        settings=FieldLineSettings(step_size=0.25, max_steps=2_048, min_field_strength=1.0e-9),
        options=FieldEvaluationOptions(soften_radius=0.1),
        sinks=(),
    )

    result = provider.trace_field_lines(request)

    assert not trace_parallel.requests
    assert not tiled.requests
    assert len(epoch.requests) == 1
    assert provider.provider_name == "CuPyCUDA.Auto[Epoch]"
    assert provider.get_last_trace_metrics()["provider_name"] == "Epoch"
    assert result.polylines[0][1][0] == 10.0


def test_trace_parallel_cupy_provider_matches_direct_backend_when_available() -> None:
    provider = EpochCompactionCuPyFieldLineTraceProvider()
    if not provider.is_available():
        pytest.skip(getattr(provider, "availability_error", None) or "CuPy GPU provider unavailable on this host.")

    request = FieldLineTraceRequest(
        traces=(
            FieldLineTraceSeed(seed=(0.7, 0.18, 0.0), direction=1, sink_indices=(0,)),
            FieldLineTraceSeed(seed=(0.7, -0.18, 0.0), direction=1, sink_indices=(0,)),
        ),
        sources=(make_source(),),
        settings=FieldLineSettings(step_size=0.2, max_steps=12, min_field_strength=1.0e-9),
        options=FieldEvaluationOptions(soften_radius=0.1),
        sinks=(FieldLineSink(center=(-0.7, 0.0, 0.0), radius=0.35, source_name="south"),),
    )

    direct = DirectFieldLineTraceBackend().trace_field_lines(request)
    gpu = provider.trace_field_lines(request)

    assert len(gpu.traces) == len(direct.traces)
    for direct_trace, gpu_trace in zip(direct.traces, gpu.traces, strict=True):
        assert gpu_trace.stop_reason == direct_trace.stop_reason
        assert len(gpu_trace.raw_points) == len(direct_trace.raw_points)
        max_delta = max(
            abs(cpu_component - gpu_component)
            for cpu_point, gpu_point in zip(direct_trace.raw_points, gpu_trace.raw_points, strict=True)
            for cpu_component, gpu_component in zip(cpu_point, gpu_point, strict=True)
        )
        assert max_delta < 1.0e-4


def test_overlap_descriptor_uses_same_neighborhood_completed_traces_as_priors() -> None:
    request = FieldLineTraceRequest(
        traces=(
            FieldLineTraceSeed(seed=(0.0, 0.0, 0.0), direction=1, source_index=0, pole="north", ring_index=0, seed_index=0),
            FieldLineTraceSeed(seed=(0.2, 0.0, 0.0), direction=1, source_index=0, pole="north", ring_index=0, seed_index=1),
            FieldLineTraceSeed(seed=(0.4, 0.0, 0.0), direction=1, source_index=0, pole="north", ring_index=1, seed_index=2),
        ),
        sources=(make_source(),),
        settings=FieldLineSettings(step_size=0.2, max_steps=12, min_field_strength=1.0e-9),
        options=FieldEvaluationOptions(soften_radius=0.1),
        sinks=(FieldLineSink(center=(-0.7, 0.0, 0.0), radius=0.35, source_name="south"),),
    )
    states = [
        _DynamicOverlapTraceState(
            trace=request.traces[0],
            raw_points=((0.0, 0.0, 0.0), (-0.1, 0.0, 0.0), (-0.2, 0.0, 0.0), (-0.3, 0.0, 0.0), (-0.4, 0.0, 0.0)),
            visible_points=((0.0, 0.0, 0.0), (-0.1, 0.0, 0.0), (-0.2, 0.0, 0.0), (-0.3, 0.0, 0.0), (-0.4, 0.0, 0.0)),
            remaining_steps=0,
            stop_reason=FieldLineTraceStopReason.SINK,
            finished=True,
        ),
        _DynamicOverlapTraceState(
            trace=request.traces[1],
            raw_points=((0.2, 0.0, 0.0), (0.15, 0.05, 0.0), (0.1, 0.1, 0.0)),
            visible_points=((0.2, 0.0, 0.0), (0.15, 0.05, 0.0), (0.1, 0.1, 0.0)),
            remaining_steps=8,
        ),
        _DynamicOverlapTraceState(
            trace=request.traces[2],
            raw_points=((0.4, 0.0, 0.0), (0.35, 0.0, 0.0), (0.3, 0.0, 0.0), (0.25, 0.0, 0.0), (0.2, 0.0, 0.0), (0.15, 0.0, 0.0), (0.1, 0.0, 0.0)),
            visible_points=((0.4, 0.0, 0.0), (0.35, 0.0, 0.0), (0.3, 0.0, 0.0), (0.25, 0.0, 0.0), (0.2, 0.0, 0.0), (0.15, 0.0, 0.0), (0.1, 0.0, 0.0)),
            remaining_steps=0,
            stop_reason=FieldLineTraceStopReason.SINK,
            finished=True,
        ),
    ]

    descriptors = _build_overlap_descriptors(
        survivor_indices=(1,),
        states=states,
        request=request,
        use_neighbor_priors=True,
    )

    assert len(descriptors) == 1
    assert descriptors[0].neighborhood_span == 1
    assert descriptors[0].neighborhood_prior_steps == pytest.approx(4.0)


def test_overlap_bucket_assignment_separates_finishing_dense_and_cpu_long_tail() -> None:
    states = [
        _DynamicOverlapTraceState(trace=FieldLineTraceSeed(seed=(0.0, 0.0, 0.0), direction=1), raw_points=((0.0, 0.0, 0.0),), visible_points=((0.0, 0.0, 0.0),), remaining_steps=8),
        _DynamicOverlapTraceState(trace=FieldLineTraceSeed(seed=(1.0, 0.0, 0.0), direction=1), raw_points=((1.0, 0.0, 0.0),), visible_points=((1.0, 0.0, 0.0),), remaining_steps=64, poor_shrinkage_count=4),
        _DynamicOverlapTraceState(trace=FieldLineTraceSeed(seed=(2.0, 0.0, 0.0), direction=1), raw_points=((2.0, 0.0, 0.0),), visible_points=((2.0, 0.0, 0.0),), remaining_steps=32),
        _DynamicOverlapTraceState(trace=FieldLineTraceSeed(seed=(3.0, 0.0, 0.0), direction=1), raw_points=((3.0, 0.0, 0.0),), visible_points=((3.0, 0.0, 0.0),), remaining_steps=32),
    ]
    descriptors = (
        _OverlapTraceDescriptor(
            trace_index=0,
            current_step_count=8,
            remaining_step_budget=8,
            mean_turn_angle=0.3,
            turn_angle_variance=0.02,
            field_magnitude=1.0,
            field_magnitude_trend=0.1,
            curvature_estimate=0.6,
            sink_approach_score=0.9,
            current_sink_distance=0.2,
            predicted_remaining_steps=6.0,
            source_index=0,
            pole="north",
            ring_index=0,
            seed_index=0,
            neighborhood_prior_steps=None,
            neighborhood_span=0,
        ),
        _OverlapTraceDescriptor(
            trace_index=1,
            current_step_count=16,
            remaining_step_budget=64,
            mean_turn_angle=0.01,
            turn_angle_variance=0.25,
            field_magnitude=0.1,
            field_magnitude_trend=-0.05,
            curvature_estimate=0.02,
            sink_approach_score=-0.1,
            current_sink_distance=5.0,
            predicted_remaining_steps=80.0,
            source_index=0,
            pole="north",
            ring_index=0,
            seed_index=1,
            neighborhood_prior_steps=None,
            neighborhood_span=0,
        ),
        _OverlapTraceDescriptor(
            trace_index=2,
            current_step_count=12,
            remaining_step_budget=32,
            mean_turn_angle=0.08,
            turn_angle_variance=0.02,
            field_magnitude=0.4,
            field_magnitude_trend=0.0,
            curvature_estimate=0.08,
            sink_approach_score=0.1,
            current_sink_distance=2.0,
            predicted_remaining_steps=18.0,
            source_index=0,
            pole="north",
            ring_index=0,
            seed_index=2,
            neighborhood_prior_steps=None,
            neighborhood_span=0,
        ),
        _OverlapTraceDescriptor(
            trace_index=3,
            current_step_count=13,
            remaining_step_budget=32,
            mean_turn_angle=0.09,
            turn_angle_variance=0.02,
            field_magnitude=0.45,
            field_magnitude_trend=0.0,
            curvature_estimate=0.09,
            sink_approach_score=0.1,
            current_sink_distance=2.1,
            predicted_remaining_steps=19.0,
            source_index=0,
            pole="north",
            ring_index=0,
            seed_index=3,
            neighborhood_prior_steps=None,
            neighborhood_span=0,
        ),
    )

    assignments = _bucket_overlap_descriptors(
        descriptors=descriptors,
        states=states,
        min_bucket_traces=2,
        max_bucket_spread=0.2,
        sink_finish_score_threshold=0.75,
        checkpoint_step_count=16,
        long_tail_checkpoint_limit=4,
    )

    assert assignments.gpu_finishing == (0,)
    assert assignments.cpu_sparse_long_tail == (1,)
    assert assignments.gpu_dense == (2, 3)
    assert assignments.defer_rebucket == ()


def test_dynamic_overlap_backend_reserves_cpu_headroom_for_overlap_workers() -> None:
    cpu_backend = ParallelFieldLineTraceBackend(max_workers=6)
    backend = DynamicOverlapFieldLineTraceBackend(
        cpu_backend=cpu_backend,
        gpu_prefix_provider=FakeHybridPrefixProvider(),
        acceleration_mode="GPU_PREFERRED",
        min_gpu_traces=1,
        min_gpu_step_samples=1,
        gpu_overlap_cpu_reserve_threads=2,
    )
    try:
        assert getattr(backend.overlap_cpu_backend, "max_workers", None) == 4
    finally:
        backend.shutdown()

    small_cpu_backend = ParallelFieldLineTraceBackend(max_workers=2)
    small_backend = DynamicOverlapFieldLineTraceBackend(
        cpu_backend=small_cpu_backend,
        gpu_prefix_provider=FakeHybridPrefixProvider(),
        acceleration_mode="GPU_PREFERRED",
        min_gpu_traces=1,
        min_gpu_step_samples=1,
        gpu_overlap_cpu_reserve_threads=2,
    )
    try:
        assert getattr(small_backend.overlap_cpu_backend, "max_workers", None) == 1
    finally:
        small_backend.shutdown()


def test_dynamic_overlap_backend_executes_without_overlap_metric_name_errors() -> None:
    cpu_backend = FakeHybridCpuTailBackend()
    gpu_prefix_provider = FakeHybridPrefixProvider()
    backend = DynamicOverlapFieldLineTraceBackend(
        cpu_backend=cpu_backend,
        gpu_prefix_provider=gpu_prefix_provider,
        acceleration_mode="GPU_PREFERRED",
        min_gpu_traces=1,
        min_gpu_step_samples=1,
        warmup_prefix_steps=2,
        checkpoint_step_count=2,
    )
    request = FieldLineTraceRequest(
        traces=(
            FieldLineTraceSeed(seed=(0.0, 0.0, 0.0), direction=1),
            FieldLineTraceSeed(seed=(1.0, 0.0, 0.0), direction=1),
        ),
        sources=(make_source(),),
        settings=FieldLineSettings(step_size=0.2, max_steps=4, min_field_strength=1.0e-9),
        options=FieldEvaluationOptions(soften_radius=0.1),
        sinks=(),
    )

    try:
        result = backend.trace_field_lines(request)
        stats = backend.get_debug_stats()
    finally:
        backend.shutdown()

    assert len(result.traces) == 2
    assert len(gpu_prefix_provider.requests) >= 1
    assert stats.gpu_request_count >= 1
    assert stats.provider_metrics["overlap_warmup_trace_count"] == 2


def test_limit_cpu_overlap_assignments_caps_cpu_handoff_and_keeps_overflow_on_gpu() -> None:
    states = [
        _DynamicOverlapTraceState(
            trace=FieldLineTraceSeed(seed=(0.0, 0.0, 0.0), direction=1),
            raw_points=((0.0, 0.0, 0.0),),
            visible_points=((0.0, 0.0, 0.0),),
            remaining_steps=64,
            poor_shrinkage_count=4,
        ),
        _DynamicOverlapTraceState(
            trace=FieldLineTraceSeed(seed=(1.0, 0.0, 0.0), direction=1),
            raw_points=((1.0, 0.0, 0.0),),
            visible_points=((1.0, 0.0, 0.0),),
            remaining_steps=64,
            poor_shrinkage_count=3,
        ),
        _DynamicOverlapTraceState(
            trace=FieldLineTraceSeed(seed=(2.0, 0.0, 0.0), direction=1),
            raw_points=((2.0, 0.0, 0.0),),
            visible_points=((2.0, 0.0, 0.0),),
            remaining_steps=64,
            poor_shrinkage_count=2,
        ),
    ]
    descriptors = (
        _OverlapTraceDescriptor(
            trace_index=0,
            current_step_count=8,
            remaining_step_budget=64,
            mean_turn_angle=0.01,
            turn_angle_variance=0.25,
            field_magnitude=0.1,
            field_magnitude_trend=-0.05,
            curvature_estimate=0.02,
            sink_approach_score=-0.1,
            current_sink_distance=5.0,
            predicted_remaining_steps=80.0,
            source_index=0,
            pole="north",
            ring_index=0,
            seed_index=0,
            neighborhood_prior_steps=None,
            neighborhood_span=0,
        ),
        _OverlapTraceDescriptor(
            trace_index=1,
            current_step_count=8,
            remaining_step_budget=64,
            mean_turn_angle=0.01,
            turn_angle_variance=0.22,
            field_magnitude=0.1,
            field_magnitude_trend=-0.05,
            curvature_estimate=0.02,
            sink_approach_score=-0.1,
            current_sink_distance=5.0,
            predicted_remaining_steps=70.0,
            source_index=0,
            pole="north",
            ring_index=0,
            seed_index=1,
            neighborhood_prior_steps=None,
            neighborhood_span=0,
        ),
        _OverlapTraceDescriptor(
            trace_index=2,
            current_step_count=8,
            remaining_step_budget=64,
            mean_turn_angle=0.01,
            turn_angle_variance=0.2,
            field_magnitude=0.1,
            field_magnitude_trend=-0.05,
            curvature_estimate=0.02,
            sink_approach_score=-0.1,
            current_sink_distance=5.0,
            predicted_remaining_steps=65.0,
            source_index=0,
            pole="north",
            ring_index=0,
            seed_index=2,
            neighborhood_prior_steps=None,
            neighborhood_span=0,
        ),
    )
    assignments = _bucket_overlap_descriptors(
        descriptors=descriptors,
        states=states,
        min_bucket_traces=4,
        max_bucket_spread=0.2,
        sink_finish_score_threshold=0.75,
        checkpoint_step_count=16,
        long_tail_checkpoint_limit=4,
    )

    limited = _limit_cpu_overlap_assignments(
        assignments=assignments,
        descriptors=descriptors,
        states=states,
        cpu_assignment_cap=2,
    )

    assert limited.cpu_candidate_count == 3
    assert limited.cpu_indices == (0, 1)
    assert limited.cpu_overflow_to_gpu_count == 1
    assert limited.gpu_indices == (2,)
    assert limited.no_gpu_dense_bucket is True
