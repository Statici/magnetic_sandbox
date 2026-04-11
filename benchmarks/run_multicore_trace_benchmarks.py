"""Run the multicore trace benchmark matrix and write a markdown report."""

from __future__ import annotations

from pathlib import Path

from benchmarks.multicore_trace import run_multicore_trace_benchmarks


def main() -> None:
    report_path = Path(__file__).resolve().parents[1] / "magsim_multicore_perf_tests.md"
    run_multicore_trace_benchmarks(report_path=report_path)
    print(f"Wrote {report_path}")


if __name__ == "__main__":
    main()
