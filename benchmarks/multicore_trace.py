"""Benchmark helpers for multicore complete-trace field-line generation."""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from pathlib import Path
from statistics import median
from time import perf_counter

from magnetic_sandbox.solver.models import FieldLineSettings, MagnetShape, MagnetSource, identity_matrix
from magnetic_sandbox.solver.preview_lines import FieldLinePreviewParameters, build_field_line_preview_geometry
from magnetic_sandbox.solver.trace_backend import ParallelFieldLineTraceBackend

MAGNET_COUNTS = (1, 4, 8, 32)
WORKER_COUNTS = (1, 4, 8, 16, 20)
CIRCLE_RADIUS = 20.0
SEEDS_PER_MAGNET = 24
MEASURED_RUNS = 2
WARMUP_RUNS = 1


@dataclass(frozen=True)
class MulticoreTraceBenchmarkResult:
    """One measured benchmark case."""

    magnet_count: int
    worker_count: int
    runtime_seconds: float
    line_count: int
    seed_count: int
    speedup_vs_single_worker: float
    notes: str = "None."


def run_multicore_trace_benchmarks(
    report_path: Path | None = None,
    measured_runs: int = MEASURED_RUNS,
    warmup_runs: int = WARMUP_RUNS,
) -> list[MulticoreTraceBenchmarkResult]:
    """Run the requested multicore trace benchmark matrix."""
    measured_runs = max(1, measured_runs)
    warmup_runs = max(0, warmup_runs)
    results: list[MulticoreTraceBenchmarkResult] = []

    for magnet_count in MAGNET_COUNTS:
        scenario_results = _run_benchmark_scenario(
            magnet_count=magnet_count,
            measured_runs=measured_runs,
            warmup_runs=warmup_runs,
        )
        results.extend(_annotate_performance_dips(scenario_results))

    if report_path is not None:
        write_multicore_trace_report(report_path, results, measured_runs=measured_runs, warmup_runs=warmup_runs)

    return results


def write_multicore_trace_report(
    report_path: Path,
    results: list[MulticoreTraceBenchmarkResult],
    measured_runs: int,
    warmup_runs: int,
) -> None:
    """Write a markdown report for the multicore trace benchmark run."""
    report_path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Magnetic Sandbox Multicore Trace Performance Tests",
        "",
        "## Configuration",
        "",
        f"- Magnet counts: {', '.join(str(count) for count in MAGNET_COUNTS)}",
        f"- Worker counts: {', '.join(str(count) for count in WORKER_COUNTS)}",
        f"- Circular arrangement radius: {CIRCLE_RADIUS}",
        f"- Seeds per magnet: {SEEDS_PER_MAGNET}",
        f"- Warmup runs per case: {warmup_runs}",
        f"- Measured runs per case: {measured_runs}",
        "",
    ]

    for magnet_count in MAGNET_COUNTS:
        scenario_results = [result for result in results if result.magnet_count == magnet_count]
        best_result = min(scenario_results, key=lambda result: result.runtime_seconds)
        lines.extend(
            [
                f"## {magnet_count} Magnets",
                "",
                f"Best observed runtime: {best_result.runtime_seconds:.6f}s at {best_result.worker_count} workers.",
                "",
                "| Workers | Median Runtime (s) | Speedup vs 1 Worker | Lines | Notes |",
                "| --- | ---: | ---: | ---: | --- |",
            ]
        )
        for result in scenario_results:
            lines.append(
                "| "
                f"{result.worker_count} | "
                f"{result.runtime_seconds:.6f} | "
                f"{result.speedup_vs_single_worker:.3f}x | "
                f"{result.line_count} | "
                f"{result.notes} |"
            )
        lines.append("")

    report_path.write_text("\n".join(lines), encoding="utf-8")


def _run_benchmark_scenario(
    magnet_count: int,
    measured_runs: int,
    warmup_runs: int,
) -> list[MulticoreTraceBenchmarkResult]:
    sources = _build_circular_magnet_sources(magnet_count)
    settings = FieldLineSettings(step_size=0.25, max_steps=96, min_field_strength=0.0)
    preview_parameters = FieldLinePreviewParameters(seed_ring_mode="RING_COUNT", seed_ring_count=1)
    total_seed_count = magnet_count * SEEDS_PER_MAGNET
    scenario_results: list[MulticoreTraceBenchmarkResult] = []
    baseline_runtime: float | None = None

    for worker_count in WORKER_COUNTS:
        backend = ParallelFieldLineTraceBackend(max_workers=worker_count)
        try:
            for _ in range(warmup_runs):
                build_field_line_preview_geometry(
                    sources,
                    total_seed_count=total_seed_count,
                    settings=settings,
                    preview_parameters=preview_parameters,
                    trace_backend=backend,
                )

            runtimes: list[float] = []
            line_count = 0
            seed_count = 0
            for _ in range(measured_runs):
                start_time = perf_counter()
                geometry = build_field_line_preview_geometry(
                    sources,
                    total_seed_count=total_seed_count,
                    settings=settings,
                    preview_parameters=preview_parameters,
                    trace_backend=backend,
                )
                runtimes.append(perf_counter() - start_time)
                line_count = geometry.line_count
                seed_count = geometry.seed_count
        finally:
            backend.shutdown()

        runtime_seconds = median(runtimes)
        if baseline_runtime is None:
            baseline_runtime = runtime_seconds
        speedup = baseline_runtime / runtime_seconds if runtime_seconds > 0.0 else 0.0
        scenario_results.append(
            MulticoreTraceBenchmarkResult(
                magnet_count=magnet_count,
                worker_count=worker_count,
                runtime_seconds=runtime_seconds,
                line_count=line_count,
                seed_count=seed_count,
                speedup_vs_single_worker=speedup,
            )
        )

    return scenario_results


def _annotate_performance_dips(
    results: list[MulticoreTraceBenchmarkResult],
) -> list[MulticoreTraceBenchmarkResult]:
    annotated_results: list[MulticoreTraceBenchmarkResult] = []
    best_prior_runtime: float | None = None

    for result in results:
        notes: list[str] = []
        if best_prior_runtime is not None and result.runtime_seconds > best_prior_runtime * 1.05:
            slowdown_percent = ((result.runtime_seconds / best_prior_runtime) - 1.0) * 100.0
            notes.append(
                f"Observed performance dip: {slowdown_percent:.1f}% slower than the best lower-worker case, likely from worker overhead or trace imbalance."
            )

        annotated_results.append(replace(result, notes=" ".join(notes) if notes else "None."))
        best_prior_runtime = result.runtime_seconds if best_prior_runtime is None else min(best_prior_runtime, result.runtime_seconds)

    return annotated_results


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
