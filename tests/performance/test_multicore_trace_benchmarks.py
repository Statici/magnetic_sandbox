from pathlib import Path

from benchmarks.multicore_trace import MAGNET_COUNTS, WORKER_COUNTS, run_multicore_trace_benchmarks


def test_multicore_trace_benchmarks_generate_report() -> None:
    report_path = Path(__file__).resolve().parents[2] / "magsim_multicore_perf_tests.md"
    results = run_multicore_trace_benchmarks(report_path=report_path)

    assert len(results) == len(MAGNET_COUNTS) * len(WORKER_COUNTS)
    assert report_path.exists()
    assert all(result.runtime_seconds > 0.0 for result in results)
    assert all(result.line_count > 0 for result in results)
    assert all(result.seed_count > 0 for result in results)
    assert "## 32 Magnets" in report_path.read_text(encoding="utf-8")
