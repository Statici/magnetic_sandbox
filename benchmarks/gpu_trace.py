"""Benchmark helpers for uncached CPU and GPU field-line trace requests."""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from pathlib import Path
from statistics import median
from time import perf_counter

from magnetic_sandbox.solver.backend import FieldEvaluationOptions
from magnetic_sandbox.solver.models import FieldLineSettings, MagnetShape, MagnetSource, identity_matrix
from magnetic_sandbox.solver.preview_lines import (
    FieldLinePreviewParameters,
    _build_pending_traces_for_total_seed_count,
    build_negative_pole_sinks,
    build_positive_pole_sinks,
)
from magnetic_sandbox.solver.trace_backend import (
    CooperativeEpochCompactionCuPyFieldLineTraceProvider,
    CuPyFieldLineTraceProvider,
    DynamicOverlapFieldLineTraceBackend,
    EpochCompactionCuPyFieldLineTraceProvider,
    FieldLineTraceRequest,
    HybridPrefixFieldLineTraceBackend,
    ParallelFieldLineTraceBackend,
    TiledCuPyFieldLineTraceProvider,
    TraceParallelCuPyFieldLineTraceProvider,
)

MAGNET_COUNTS = (4, 8, 20, 32)
SEEDS_PER_MAGNET_COUNTS = (1, 4, 20, 32)
CIRCLE_RADIUS = 20.0
CPU_WORKER_COUNT = 20
MEASURED_RUNS = 2
WARMUP_RUNS = 1
TRACE_STRATEGY_CPU = "CPU multicore"
TRACE_STRATEGY_GPU_TRACE_PARALLEL = "GPU trace-parallel"
TRACE_STRATEGY_GPU_TILED = "GPU tiled"
TRACE_STRATEGY_GPU_EPOCH = "GPU epoch"
TRACE_STRATEGY_GPU_HYBRID = "GPU hybrid"
TRACE_STRATEGY_GPU_OVERLAP = "GPU overlap dynamic"
TRACE_STRATEGY_ORDER = (
    TRACE_STRATEGY_CPU,
    TRACE_STRATEGY_GPU_TRACE_PARALLEL,
    TRACE_STRATEGY_GPU_TILED,
    TRACE_STRATEGY_GPU_EPOCH,
    TRACE_STRATEGY_GPU_HYBRID,
    TRACE_STRATEGY_GPU_OVERLAP,
)
DEFAULT_SETTINGS = FieldLineSettings(step_size=0.25, max_steps=96, min_field_strength=0.0)
DEFAULT_PREVIEW_PARAMETERS = FieldLinePreviewParameters(
    seed_count_mode="PER_MAGNET",
    seed_ring_mode="RING_COUNT",
    seed_ring_count=3,
)


@dataclass(frozen=True)
class GPUTraceBenchmarkResult:
    """One measured uncached trace-backend benchmark case."""

    strategy: str
    magnet_count: int
    seeds_per_magnet: int
    runtime_seconds: float
    trace_count: int
    total_segment_count: int
    speedup_vs_cpu: float
    notes: str = "None."


def run_gpu_trace_benchmarks(
    report_path: Path | None = None,
    measured_runs: int = MEASURED_RUNS,
    warmup_runs: int = WARMUP_RUNS,
) -> list[GPUTraceBenchmarkResult]:
    """Run the CPU vs GPU uncached trace benchmark matrix."""
    measured_runs = max(1, measured_runs)
    warmup_runs = max(0, warmup_runs)

    availability = gpu_trace_benchmarks_available()
    if availability is not None:
        raise RuntimeError(availability)

    cpu_backend = ParallelFieldLineTraceBackend(max_workers=CPU_WORKER_COUNT)
    trace_parallel_provider = TraceParallelCuPyFieldLineTraceProvider()
    tiled_provider = TiledCuPyFieldLineTraceProvider()
    epoch_provider = EpochCompactionCuPyFieldLineTraceProvider()
    hybrid_backend = HybridPrefixFieldLineTraceBackend(
        cpu_backend=ParallelFieldLineTraceBackend(max_workers=CPU_WORKER_COUNT),
        gpu_prefix_provider=EpochCompactionCuPyFieldLineTraceProvider(),
        acceleration_mode="GPU_PREFERRED",
        min_gpu_traces=1,
        min_gpu_step_samples=1,
    )
    overlap_backend = DynamicOverlapFieldLineTraceBackend(
        cpu_backend=ParallelFieldLineTraceBackend(max_workers=CPU_WORKER_COUNT),
        gpu_prefix_provider=CooperativeEpochCompactionCuPyFieldLineTraceProvider(),
        acceleration_mode="GPU_PREFERRED",
        min_gpu_traces=1,
        min_gpu_step_samples=1,
    )
    overlap_backend = DynamicOverlapFieldLineTraceBackend(
        cpu_backend=ParallelFieldLineTraceBackend(max_workers=CPU_WORKER_COUNT),
        gpu_prefix_provider=CooperativeEpochCompactionCuPyFieldLineTraceProvider(),
        acceleration_mode="GPU_PREFERRED",
        min_gpu_traces=1,
        min_gpu_step_samples=1,
    )
    overlap_backend = DynamicOverlapFieldLineTraceBackend(
        cpu_backend=ParallelFieldLineTraceBackend(max_workers=CPU_WORKER_COUNT),
        gpu_prefix_provider=CooperativeEpochCompactionCuPyFieldLineTraceProvider(),
        acceleration_mode="GPU_PREFERRED",
        min_gpu_traces=1,
        min_gpu_step_samples=1,
    )
    strategy_runners = (
        (TRACE_STRATEGY_CPU, cpu_backend),
        (TRACE_STRATEGY_GPU_TRACE_PARALLEL, trace_parallel_provider),
        (TRACE_STRATEGY_GPU_TILED, tiled_provider),
        (TRACE_STRATEGY_GPU_EPOCH, epoch_provider),
        (TRACE_STRATEGY_GPU_HYBRID, hybrid_backend),
        (TRACE_STRATEGY_GPU_OVERLAP, overlap_backend),
    )
    results: list[GPUTraceBenchmarkResult] = []

    try:
        for magnet_count in MAGNET_COUNTS:
            sources = _build_circular_magnet_sources(magnet_count)
            for seeds_per_magnet in SEEDS_PER_MAGNET_COUNTS:
                request = _build_uncached_trace_request(
                    sources=sources,
                    seeds_per_magnet=seeds_per_magnet,
                    settings=DEFAULT_SETTINGS,
                    preview_parameters=DEFAULT_PREVIEW_PARAMETERS,
                )
                scenario_results: list[GPUTraceBenchmarkResult] = []

                for strategy_name, runner in strategy_runners:
                    for _ in range(warmup_runs):
                        runner.trace_field_lines(request)

                    runtimes: list[float] = []
                    trace_count = 0
                    total_segment_count = 0
                    for _ in range(measured_runs):
                        start_time = perf_counter()
                        result = runner.trace_field_lines(request)
                        runtimes.append(perf_counter() - start_time)
                        trace_count = len(result.traces)
                        total_segment_count = sum(
                            max(0, len(trace.visible_points) - 1)
                            for trace in result.traces
                        )

                    scenario_results.append(
                        GPUTraceBenchmarkResult(
                            strategy=strategy_name,
                            magnet_count=magnet_count,
                            seeds_per_magnet=seeds_per_magnet,
                            runtime_seconds=median(runtimes),
                            trace_count=trace_count,
                            total_segment_count=total_segment_count,
                            speedup_vs_cpu=1.0,
                        )
                    )

                results.extend(_annotate_gpu_trace_scenario(scenario_results))
    finally:
        hybrid_backend.shutdown()
        overlap_backend.shutdown()
        cpu_backend.shutdown()

    if report_path is not None:
        write_gpu_trace_report(
            report_path,
            results,
            measured_runs=measured_runs,
            warmup_runs=warmup_runs,
        )

    return results


def write_gpu_trace_report(
    report_path: Path,
    results: list[GPUTraceBenchmarkResult],
    measured_runs: int,
    warmup_runs: int,
) -> None:
    """Write a markdown report for the GPU trace benchmark run."""
    report_path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Magnetic Sandbox GPU Trace Performance Tests",
        "",
        "## Configuration",
        "",
        "- Benchmark scope: uncached complete-trace requests only (seed generation, geometry flattening, and viewport batch reuse are intentionally excluded).",
        f"- Magnet counts: {', '.join(str(count) for count in MAGNET_COUNTS)}",
        f"- Seeds per magnet: {', '.join(str(count) for count in SEEDS_PER_MAGNET_COUNTS)}",
        f"- Circular arrangement radius: {CIRCLE_RADIUS}",
        f"- CPU worker count: {CPU_WORKER_COUNT}",
        f"- Warmup runs per case: {warmup_runs}",
        f"- Measured runs per case: {measured_runs}",
        f"- GPU strategy selector threshold in product code: {CuPyFieldLineTraceProvider().tiled_magnet_threshold} magnets",
        "",
        "## Breakpoint Summary",
        "",
    ]
    lines.extend(_breakpoint_summary_lines(results))
    lines.append("")

    for magnet_count in MAGNET_COUNTS:
        lines.extend(
            [
                f"## {magnet_count} Magnets",
                "",
                "| Seeds / Magnet | CPU Multicore (s) | GPU Trace-Parallel (s) | GPU Tiled (s) | GPU Epoch (s) | GPU Hybrid (s) | GPU Overlap Dynamic (s) | Fastest | Best Speedup vs CPU | Notes |",
                "| ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: | --- |",
            ]
        )
        for seeds_per_magnet in SEEDS_PER_MAGNET_COUNTS:
            scenario = {
                result.strategy: result
                for result in results
                if result.magnet_count == magnet_count and result.seeds_per_magnet == seeds_per_magnet
            }
            cpu_result = scenario[TRACE_STRATEGY_CPU]
            trace_parallel_result = scenario[TRACE_STRATEGY_GPU_TRACE_PARALLEL]
            tiled_result = scenario[TRACE_STRATEGY_GPU_TILED]
            epoch_result = scenario[TRACE_STRATEGY_GPU_EPOCH]
            hybrid_result = scenario[TRACE_STRATEGY_GPU_HYBRID]
            overlap_result = scenario[TRACE_STRATEGY_GPU_OVERLAP]
            fastest_result = min(scenario.values(), key=lambda result: result.runtime_seconds)
            lines.append(
                "| "
                f"{seeds_per_magnet} | "
                f"{cpu_result.runtime_seconds:.6f} | "
                f"{trace_parallel_result.runtime_seconds:.6f} | "
                f"{tiled_result.runtime_seconds:.6f} | "
                f"{epoch_result.runtime_seconds:.6f} | "
                f"{hybrid_result.runtime_seconds:.6f} | "
                f"{overlap_result.runtime_seconds:.6f} | "
                f"{fastest_result.strategy} | "
                f"{fastest_result.speedup_vs_cpu:.3f}x | "
                f"{fastest_result.notes} |"
            )
        lines.append("")

    report_path.write_text("\n".join(lines), encoding="utf-8")


def gpu_trace_benchmarks_available() -> str | None:
    """Return ``None`` when GPU trace benchmarks can run, else a skip reason."""
    trace_parallel_provider = TraceParallelCuPyFieldLineTraceProvider()
    tiled_provider = TiledCuPyFieldLineTraceProvider()
    epoch_provider = EpochCompactionCuPyFieldLineTraceProvider()
    hybrid_backend = HybridPrefixFieldLineTraceBackend(
        cpu_backend=ParallelFieldLineTraceBackend(max_workers=CPU_WORKER_COUNT),
        gpu_prefix_provider=EpochCompactionCuPyFieldLineTraceProvider(),
        acceleration_mode="GPU_PREFERRED",
        min_gpu_traces=1,
        min_gpu_step_samples=1,
    )
    overlap_backend = DynamicOverlapFieldLineTraceBackend(
        cpu_backend=ParallelFieldLineTraceBackend(max_workers=CPU_WORKER_COUNT),
        gpu_prefix_provider=CooperativeEpochCompactionCuPyFieldLineTraceProvider(),
        acceleration_mode="GPU_PREFERRED",
        min_gpu_traces=1,
        min_gpu_step_samples=1,
    )
    if not trace_parallel_provider.is_available():
        return "CuPy GPU trace provider is unavailable on this host."
    try:
        request = _build_uncached_trace_request(
            sources=_build_circular_magnet_sources(1),
            seeds_per_magnet=1,
            settings=FieldLineSettings(step_size=0.25, max_steps=4, min_field_strength=0.0),
            preview_parameters=DEFAULT_PREVIEW_PARAMETERS,
        )
        trace_parallel_provider.trace_field_lines(request)
        tiled_provider.trace_field_lines(request)
        epoch_provider.trace_field_lines(request)
        hybrid_backend.trace_field_lines(request)
        overlap_backend.trace_field_lines(request)
    except Exception as exc:
        return f"CuPy GPU trace benchmark smoke test failed: {exc}"
    finally:
        hybrid_backend.shutdown()
        overlap_backend.shutdown()
    return None


def _annotate_gpu_trace_scenario(
    results: list[GPUTraceBenchmarkResult],
) -> list[GPUTraceBenchmarkResult]:
    scenario = {result.strategy: result for result in results}
    cpu_result = scenario[TRACE_STRATEGY_CPU]
    trace_parallel_result = scenario[TRACE_STRATEGY_GPU_TRACE_PARALLEL]
    tiled_result = scenario[TRACE_STRATEGY_GPU_TILED]
    epoch_result = scenario[TRACE_STRATEGY_GPU_EPOCH]
    hybrid_result = scenario[TRACE_STRATEGY_GPU_HYBRID]
    overlap_result = scenario[TRACE_STRATEGY_GPU_OVERLAP]
    fastest_strategy = min(results, key=lambda result: result.runtime_seconds).strategy
    annotated_results: list[GPUTraceBenchmarkResult] = []

    for result in results:
        notes: list[str] = []
        if result.strategy == TRACE_STRATEGY_CPU:
            if fastest_strategy == TRACE_STRATEGY_CPU:
                notes.append("CPU remained best; GPU launch and transfer overhead still outweighed uncached trace work.")
        elif result.strategy == TRACE_STRATEGY_GPU_TRACE_PARALLEL:
            if result.runtime_seconds < cpu_result.runtime_seconds:
                notes.append("GPU beat the CPU once uncached trace parallelism outweighed dispatch overhead.")
            else:
                notes.append("GPU trace-parallel did not yet amortize launch overhead on this scenario.")
            if tiled_result.runtime_seconds < result.runtime_seconds * 0.95:
                notes.append("Tiled summation pulled ahead once magnet accumulation reuse became worthwhile.")
        elif result.strategy == TRACE_STRATEGY_GPU_TILED:
            if result.runtime_seconds < cpu_result.runtime_seconds:
                notes.append("Tiled GPU beat the CPU after magnet reuse outweighed launch overhead.")
            else:
                notes.append("Tiled GPU overhead still outweighed reuse on this scenario.")
            if trace_parallel_result.runtime_seconds < result.runtime_seconds * 0.95:
                notes.append("Trace-parallel stayed faster here; the extra tiling work did not pay for itself yet.")
            if epoch_result.runtime_seconds < result.runtime_seconds * 0.95:
                notes.append("Epoch compaction pulled ahead once early terminations were common enough to reward survivor shrinking.")
        elif result.strategy == TRACE_STRATEGY_GPU_EPOCH:
            if result.runtime_seconds < cpu_result.runtime_seconds:
                notes.append("GPU epoch tracing beat the CPU once survivor compaction outweighed launch overhead.")
            else:
                notes.append("GPU epoch tracing did not yet amortize launch overhead on this scenario.")
            best_non_epoch_gpu = min(trace_parallel_result.runtime_seconds, tiled_result.runtime_seconds)
            if result.runtime_seconds < best_non_epoch_gpu * 0.95:
                notes.append("Epoch compaction improved on the non-compacting GPU strategies for this workload.")
            if hybrid_result.runtime_seconds < result.runtime_seconds * 0.95:
                notes.append("The hybrid CPU tail still won here once the survivor set got sparse enough.")
        elif result.strategy == TRACE_STRATEGY_GPU_HYBRID:
            if result.runtime_seconds < cpu_result.runtime_seconds:
                notes.append("Hybrid tracing beat the CPU once the GPU prefix shrank the survivor set before the CPU tail finished it.")
            else:
                notes.append("Hybrid tracing did not yet amortize the GPU prefix overhead on this scenario.")
            if result.runtime_seconds < epoch_result.runtime_seconds * 0.95:
                notes.append("The CPU tail paid off here by finishing the sparse long tail faster than pure GPU epoch tracing.")
        elif result.strategy == TRACE_STRATEGY_GPU_OVERLAP:
            if result.runtime_seconds < cpu_result.runtime_seconds:
                notes.append("Dynamic overlap beat the CPU once GPU checkpoints and CPU long-tail completion overlapped effectively.")
            else:
                notes.append("Dynamic overlap still did not amortize mixed-device rebucketing overhead on this scenario.")
            if result.runtime_seconds < hybrid_result.runtime_seconds * 0.95:
                notes.append("Dynamic rebucketing improved on the earlier one-shot hybrid split.")
            if result.runtime_seconds < epoch_result.runtime_seconds * 0.95:
                notes.append("Concurrent CPU long-tail completion paid off relative to pure GPU epoch tracing.")

        annotated_results.append(
            replace(
                result,
                speedup_vs_cpu=(
                    cpu_result.runtime_seconds / result.runtime_seconds
                    if result.runtime_seconds > 0.0
                    else 0.0
                ),
                notes=" ".join(notes) if notes else "None.",
            )
        )

    return annotated_results


def _breakpoint_summary_lines(results: list[GPUTraceBenchmarkResult]) -> list[str]:
    lines: list[str] = []
    for magnet_count in MAGNET_COUNTS:
        gpu_breakpoint = _first_breakpoint(
            results=results,
            strategy=TRACE_STRATEGY_GPU_TRACE_PARALLEL,
            magnet_count=magnet_count,
            baseline_strategy=TRACE_STRATEGY_CPU,
        )
        tiled_breakpoint = _first_breakpoint(
            results=results,
            strategy=TRACE_STRATEGY_GPU_TILED,
            magnet_count=magnet_count,
            baseline_strategy=TRACE_STRATEGY_GPU_TRACE_PARALLEL,
        )
        epoch_breakpoint = _first_breakpoint(
            results=results,
            strategy=TRACE_STRATEGY_GPU_EPOCH,
            magnet_count=magnet_count,
            baseline_strategy=TRACE_STRATEGY_CPU,
        )
        hybrid_breakpoint = _first_breakpoint(
            results=results,
            strategy=TRACE_STRATEGY_GPU_HYBRID,
            magnet_count=magnet_count,
            baseline_strategy=TRACE_STRATEGY_CPU,
        )
        overlap_breakpoint = _first_breakpoint(
            results=results,
            strategy=TRACE_STRATEGY_GPU_OVERLAP,
            magnet_count=magnet_count,
            baseline_strategy=TRACE_STRATEGY_CPU,
        )
        gpu_summary = (
            f"GPU trace-parallel first beat CPU multicore at {gpu_breakpoint} seeds/magnet."
            if gpu_breakpoint is not None
            else "GPU trace-parallel never beat CPU multicore in the measured seed-count range."
        )
        tiled_summary = (
            f"GPU tiled first beat GPU trace-parallel at {tiled_breakpoint} seeds/magnet."
            if tiled_breakpoint is not None
            else "GPU tiled never beat GPU trace-parallel in the measured seed-count range."
        )
        epoch_summary = (
            f"GPU epoch first beat CPU multicore at {epoch_breakpoint} seeds/magnet."
            if epoch_breakpoint is not None
            else "GPU epoch never beat CPU multicore in the measured seed-count range."
        )
        hybrid_summary = (
            f"GPU hybrid first beat CPU multicore at {hybrid_breakpoint} seeds/magnet."
            if hybrid_breakpoint is not None
            else "GPU hybrid never beat CPU multicore in the measured seed-count range."
        )
        overlap_summary = (
            f"GPU overlap dynamic first beat CPU multicore at {overlap_breakpoint} seeds/magnet."
            if overlap_breakpoint is not None
            else "GPU overlap dynamic never beat CPU multicore in the measured seed-count range."
        )
        lines.append(
            f"- {magnet_count} magnets: {gpu_summary} {tiled_summary} {epoch_summary} {hybrid_summary} {overlap_summary}"
        )
    return lines


def _first_breakpoint(
    results: list[GPUTraceBenchmarkResult],
    strategy: str,
    magnet_count: int,
    baseline_strategy: str,
) -> int | None:
    for seeds_per_magnet in SEEDS_PER_MAGNET_COUNTS:
        scenario = {
            result.strategy: result
            for result in results
            if result.magnet_count == magnet_count and result.seeds_per_magnet == seeds_per_magnet
        }
        if scenario[strategy].runtime_seconds < scenario[baseline_strategy].runtime_seconds:
            return seeds_per_magnet
    return None


def _build_uncached_trace_request(
    sources: list[MagnetSource],
    seeds_per_magnet: int,
    settings: FieldLineSettings,
    preview_parameters: FieldLinePreviewParameters,
) -> FieldLineTraceRequest:
    soften_radius = max((max(source.size) for source in sources), default=0.0) * 0.05
    soften_radius = max(soften_radius, 1.0e-4)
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
    south_sink_indices = tuple(range(len(south_sinks)))
    north_sink_indices = tuple(range(len(south_sinks), len(all_sinks)))
    pending_traces = _build_pending_traces_for_total_seed_count(
        sources=sources,
        total_seed_count=seeds_per_magnet,
        preview_parameters=preview_parameters,
        south_sink_indices=south_sink_indices,
        north_sink_indices=north_sink_indices,
    )
    return FieldLineTraceRequest(
        traces=tuple(pending_trace.request_trace for pending_trace in pending_traces),
        sources=tuple(sources),
        settings=settings,
        options=FieldEvaluationOptions(soften_radius=soften_radius),
        sinks=all_sinks,
    )


def _build_circular_magnet_sources(magnet_count: int) -> list[MagnetSource]:
    sources: list[MagnetSource] = []

    for magnet_index in range(magnet_count):
        angle = 0.0 if magnet_count == 1 else (math.tau * magnet_index / magnet_count)
        position = (
            CIRCLE_RADIUS * math.cos(angle),
            CIRCLE_RADIUS * math.sin(angle),
            0.0,
        )
        radial_axis = _normalize_axis((-position[0], -position[1], 0.0))
        sources.append(
            MagnetSource(
                name=f"CircleMagnet{magnet_index + 1:02d}",
                shape=MagnetShape.CUBOID,
                position=position,
                size=(2.0, 1.0, 1.0),
                orientation=identity_matrix(),
                magnetization_axis=radial_axis,
                magnetization_strength=1.0,
            )
        )

    return sources


def _normalize_axis(axis: tuple[float, float, float]) -> tuple[float, float, float]:
    length = math.sqrt(axis[0] * axis[0] + axis[1] * axis[1] + axis[2] * axis[2])
    if length <= 1.0e-9:
        return (-1.0, 0.0, 0.0)

    return (axis[0] / length, axis[1] / length, axis[2] / length)
