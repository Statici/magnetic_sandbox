# Benchmarks

This folder is for repeatable scene and solver benchmarks.

The first benchmark targets should be:

- a small scene with 2 magnets and field-line preview enabled
- a medium scene with 8 magnets and denser field lines
- a stress scene with 24 magnets to measure cache invalidation and redraw cost

Benchmark code should prefer deterministic scene generation so that performance
changes are easier to compare over time.

The current multicore trace benchmark harness lives in
[benchmarks/multicore_trace.py](/c:/Users/htregill/Downloads/Blender_magsim/benchmarks/multicore_trace.py)
and writes its latest report to
[magsim_multicore_perf_tests.md](/c:/Users/htregill/Downloads/Blender_magsim/magsim_multicore_perf_tests.md).

When performance-sensitive code changes, rerun
[tests/performance/test_multicore_trace_benchmarks.py](/c:/Users/htregill/Downloads/Blender_magsim/tests/performance/test_multicore_trace_benchmarks.py)
or [benchmarks/run_multicore_trace_benchmarks.py](/c:/Users/htregill/Downloads/Blender_magsim/benchmarks/run_multicore_trace_benchmarks.py)
so the report reflects the current implementation rather than stale numbers.

For multicore scaling conclusions, prefer an unsandboxed run when available.
The sandbox can distort worker scheduling enough to make parallel scaling look
much flatter than the real host result.
