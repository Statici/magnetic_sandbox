"""Benchmark helpers for incremental field-line preview cache updates."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from statistics import median
from time import perf_counter

from magnetic_sandbox.solver.models import FieldLineSettings
from magnetic_sandbox.solver.preview_lines import FieldLinePreviewParameters, build_cached_field_line_preview
from magnetic_sandbox.solver.trace_backend import DirectFieldLineTraceBackend

from .multicore_trace import _build_circular_magnet_sources

MAGNET_COUNT = 8
SEEDS_PER_MAGNET = 24
BASE_TOTAL_SEEDS = MAGNET_COUNT * SEEDS_PER_MAGNET
REDUCED_TOTAL_SEEDS = MAGNET_COUNT * 18
ALMOST_BASE_TOTAL_SEEDS = BASE_TOTAL_SEEDS - 1
BASE_SETTINGS = FieldLineSettings(step_size=0.25, max_steps=72, min_field_strength=0.0)
SHORT_SETTINGS = FieldLineSettings(
    step_size=BASE_SETTINGS.step_size,
    max_steps=48,
    min_field_strength=BASE_SETTINGS.min_field_strength,
    integrator=BASE_SETTINGS.integrator,
)
PREVIEW_PARAMETERS = FieldLinePreviewParameters(
    seed_ring_mode="RING_COUNT",
    seed_ring_count=1,
    sink_offset_scale=5.0,
    sink_radius_scale=0.05,
)
MEASURED_RUNS = 3


@dataclass(frozen=True)
class IncrementalPreviewBenchmarkResult:
    """One measured incremental preview benchmark case."""

    case_name: str
    runtime_seconds: float
    line_count: int
    seed_count: int
    traced_seed_count: int
    reused_trace_count: int
    backend_request_count: int


def run_incremental_preview_cache_benchmarks(
    report_path: Path | None = None,
    measured_runs: int = MEASURED_RUNS,
) -> list[IncrementalPreviewBenchmarkResult]:
    """Measure common cache-friendly preview rebuild scenarios."""
    measured_runs = max(1, measured_runs)
    sources = _build_circular_magnet_sources(MAGNET_COUNT)
    scenario_factories = (
        ("cold_build", _run_cold_build),
        ("cache_hit", _run_cache_hit),
        ("max_steps_reduce", _run_max_steps_reduce),
        ("max_steps_increase", _run_max_steps_increase),
        ("single_seed_increase", _run_single_seed_increase),
        ("seed_count_increase", _run_seed_count_increase),
    )
    results: list[IncrementalPreviewBenchmarkResult] = []

    for case_name, scenario in scenario_factories:
        runtimes: list[float] = []
        measured_result = None
        for _ in range(measured_runs):
            measured_call = scenario(sources)
            start_time = perf_counter()
            measured_result = measured_call()
            runtimes.append(perf_counter() - start_time)

        assert measured_result is not None
        results.append(
            IncrementalPreviewBenchmarkResult(
                case_name=case_name,
                runtime_seconds=median(runtimes),
                line_count=measured_result.geometry.line_count,
                seed_count=measured_result.geometry.seed_count,
                traced_seed_count=measured_result.build_stats.traced_seed_count,
                reused_trace_count=measured_result.build_stats.reused_trace_count,
                backend_request_count=measured_result.build_stats.backend_request_count,
            )
        )

    if report_path is not None:
        write_incremental_preview_cache_report(report_path, results, measured_runs=measured_runs)

    return results


def write_incremental_preview_cache_report(
    report_path: Path,
    results: list[IncrementalPreviewBenchmarkResult],
    measured_runs: int,
) -> None:
    """Write a markdown report for the incremental preview cache benchmark."""
    report_path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Magnetic Sandbox Incremental Preview Cache Performance Tests",
        "",
        "## Configuration",
        "",
        f"- Magnet count: {MAGNET_COUNT}",
        f"- Base total seeds: {BASE_TOTAL_SEEDS}",
        f"- Reduced total seeds: {REDUCED_TOTAL_SEEDS}",
        f"- Almost-base total seeds: {ALMOST_BASE_TOTAL_SEEDS}",
        f"- Base max steps: {BASE_SETTINGS.max_steps}",
        f"- Short max steps: {SHORT_SETTINGS.max_steps}",
        f"- Measured runs per case: {measured_runs}",
        "",
        "| Case | Median Runtime (s) | Visible Lines | Traced Seeds | Reused Traces | Backend Requests |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]

    for result in results:
        lines.append(
            "| "
            f"{result.case_name} | "
            f"{result.runtime_seconds:.6f} | "
            f"{result.line_count} | "
            f"{result.traced_seed_count} | "
            f"{result.reused_trace_count} | "
            f"{result.backend_request_count} |"
        )

    report_path.write_text("\n".join(lines), encoding="utf-8")


def _run_cold_build(sources):
    backend = DirectFieldLineTraceBackend()
    return lambda: build_cached_field_line_preview(
        sources,
        total_seed_count=BASE_TOTAL_SEEDS,
        settings=BASE_SETTINGS,
        preview_parameters=PREVIEW_PARAMETERS,
        trace_backend=backend,
    )


def _run_cache_hit(sources):
    backend = DirectFieldLineTraceBackend()
    primed = build_cached_field_line_preview(
        sources,
        total_seed_count=BASE_TOTAL_SEEDS,
        settings=BASE_SETTINGS,
        preview_parameters=PREVIEW_PARAMETERS,
        trace_backend=backend,
    )
    return lambda: build_cached_field_line_preview(
        sources,
        total_seed_count=BASE_TOTAL_SEEDS,
        settings=BASE_SETTINGS,
        preview_parameters=PREVIEW_PARAMETERS,
        trace_backend=backend,
        trace_cache=primed.trace_cache,
    )


def _run_max_steps_increase(sources):
    backend = DirectFieldLineTraceBackend()
    primed = build_cached_field_line_preview(
        sources,
        total_seed_count=BASE_TOTAL_SEEDS,
        settings=SHORT_SETTINGS,
        preview_parameters=PREVIEW_PARAMETERS,
        trace_backend=backend,
    )
    return lambda: build_cached_field_line_preview(
        sources,
        total_seed_count=BASE_TOTAL_SEEDS,
        settings=BASE_SETTINGS,
        preview_parameters=PREVIEW_PARAMETERS,
        trace_backend=backend,
        trace_cache=primed.trace_cache,
    )


def _run_max_steps_reduce(sources):
    backend = DirectFieldLineTraceBackend()
    primed = build_cached_field_line_preview(
        sources,
        total_seed_count=BASE_TOTAL_SEEDS,
        settings=BASE_SETTINGS,
        preview_parameters=PREVIEW_PARAMETERS,
        trace_backend=backend,
    )
    return lambda: build_cached_field_line_preview(
        sources,
        total_seed_count=BASE_TOTAL_SEEDS,
        settings=SHORT_SETTINGS,
        preview_parameters=PREVIEW_PARAMETERS,
        trace_backend=backend,
        trace_cache=primed.trace_cache,
    )


def _run_single_seed_increase(sources):
    backend = DirectFieldLineTraceBackend()
    primed = build_cached_field_line_preview(
        sources,
        total_seed_count=ALMOST_BASE_TOTAL_SEEDS,
        settings=BASE_SETTINGS,
        preview_parameters=PREVIEW_PARAMETERS,
        trace_backend=backend,
    )
    return lambda: build_cached_field_line_preview(
        sources,
        total_seed_count=BASE_TOTAL_SEEDS,
        settings=BASE_SETTINGS,
        preview_parameters=PREVIEW_PARAMETERS,
        trace_backend=backend,
        trace_cache=primed.trace_cache,
    )


def _run_seed_count_increase(sources):
    backend = DirectFieldLineTraceBackend()
    primed = build_cached_field_line_preview(
        sources,
        total_seed_count=REDUCED_TOTAL_SEEDS,
        settings=BASE_SETTINGS,
        preview_parameters=PREVIEW_PARAMETERS,
        trace_backend=backend,
    )
    return lambda: build_cached_field_line_preview(
        sources,
        total_seed_count=BASE_TOTAL_SEEDS,
        settings=BASE_SETTINGS,
        preview_parameters=PREVIEW_PARAMETERS,
        trace_backend=backend,
        trace_cache=primed.trace_cache,
    )
