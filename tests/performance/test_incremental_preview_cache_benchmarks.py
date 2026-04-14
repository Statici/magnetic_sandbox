from pathlib import Path

from benchmarks.incremental_preview_cache import (
    ALMOST_BASE_TOTAL_SEEDS,
    BASE_TOTAL_SEEDS,
    run_incremental_preview_cache_benchmarks,
)


def test_incremental_preview_cache_benchmarks_generate_report() -> None:
    report_path = Path(__file__).resolve().parents[2] / "magsim_incremental_preview_perf_tests.md"
    results = run_incremental_preview_cache_benchmarks(report_path=report_path)
    result_by_case = {result.case_name: result for result in results}

    assert report_path.exists()
    assert all(result.runtime_seconds > 0.0 for result in results)
    assert "cache_hit" in result_by_case
    assert result_by_case["cache_hit"].traced_seed_count == 0
    assert result_by_case["max_steps_reduce"].traced_seed_count == 0
    assert result_by_case["single_seed_increase"].traced_seed_count == (BASE_TOTAL_SEEDS - ALMOST_BASE_TOTAL_SEEDS)
    assert result_by_case["seed_count_increase"].traced_seed_count < BASE_TOTAL_SEEDS
    assert "max_steps_reduce" in report_path.read_text(encoding="utf-8")
