from pathlib import Path

import pytest

from benchmarks.gpu_trace import (
    MAGNET_COUNTS,
    SEEDS_PER_MAGNET_COUNTS,
    TRACE_STRATEGY_ORDER,
    gpu_trace_benchmarks_available,
    run_gpu_trace_benchmarks,
)


def test_gpu_trace_benchmarks_generate_report() -> None:
    availability = gpu_trace_benchmarks_available()
    if availability is not None:
        pytest.skip(availability)

    report_path = Path(__file__).resolve().parents[2] / "magsim_gpu_trace_perf_tests.md"
    results = run_gpu_trace_benchmarks(report_path=report_path)

    assert len(results) == len(MAGNET_COUNTS) * len(SEEDS_PER_MAGNET_COUNTS) * len(TRACE_STRATEGY_ORDER)
    assert report_path.exists()
    assert all(result.runtime_seconds > 0.0 for result in results)
    assert all(result.trace_count > 0 for result in results)
    assert all(result.total_segment_count > 0 for result in results)
    report_text = report_path.read_text(encoding="utf-8")
    assert "## Breakpoint Summary" in report_text
    assert "GPU tiled" in report_text
    assert "GPU epoch" in report_text
    assert "GPU hybrid" in report_text
    assert "GPU overlap dynamic" in report_text
