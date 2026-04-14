# Magnetic Sandbox Multicore Trace Performance Tests

## Configuration

- Magnet counts: 1, 4, 8, 32
- Worker counts: 1, 4, 8, 16, 20
- Circular arrangement radius: 20.0
- Seeds per magnet: 24
- Warmup runs per case: 1
- Measured runs per case: 2

## Before/After Comparison

Before Mixed-Direction Tracing Change:
- pre-change report reconstructed from the committed `magsim_multicore_perf_tests.md` in git history

After Mixed-Direction Tracing Change:
- regenerated from the current worktree with `py -m pytest tests/performance/test_multicore_trace_benchmarks.py` outside the sandbox

### Best-Case Summary

| Magnets | Best Before Mixed-Direction Tracing Change | Best After Mixed-Direction Tracing Change | Best Runtime Change |
| --- | --- | --- | --- |
| 1 | 0.008451s at 4 workers | 0.013129s at 4 workers | 1.554x slower |
| 4 | 0.055380s at 20 workers | 0.061674s at 8 workers | 1.114x slower |
| 8 | 0.132799s at 20 workers | 0.135089s at 16 workers | 1.017x slower |
| 32 | 0.946097s at 16 workers | 1.170779s at 20 workers | 1.238x slower |

### 1 Magnet

| Workers | Runtime Before Mixed-Direction Tracing Change (s) | Runtime After Mixed-Direction Tracing Change (s) | After/Before Runtime | Speedup Before Mixed-Direction Tracing Change | Speedup After Mixed-Direction Tracing Change |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 | 0.014091 | 0.018199 | 1.292x | 1.000x | 1.000x |
| 4 | 0.008451 | 0.013129 | 1.554x | 1.667x | 1.386x |
| 8 | 0.010509 | 0.014821 | 1.410x | 1.341x | 1.228x |
| 16 | 0.038829 | 0.022100 | 0.569x | 0.363x | 0.823x |
| 20 | 0.036134 | 0.085996 | 2.380x | 0.390x | 0.212x |

### 4 Magnets

| Workers | Runtime Before Mixed-Direction Tracing Change (s) | Runtime After Mixed-Direction Tracing Change (s) | After/Before Runtime | Speedup Before Mixed-Direction Tracing Change | Speedup After Mixed-Direction Tracing Change |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 | 0.165044 | 0.212647 | 1.288x | 1.000x | 1.000x |
| 4 | 0.061633 | 0.102439 | 1.662x | 2.678x | 2.076x |
| 8 | 0.060278 | 0.061674 | 1.023x | 2.738x | 3.448x |
| 16 | 0.107339 | 0.078687 | 0.733x | 1.538x | 2.702x |
| 20 | 0.055380 | 0.075691 | 1.367x | 2.980x | 2.809x |

### 8 Magnets

| Workers | Runtime Before Mixed-Direction Tracing Change (s) | Runtime After Mixed-Direction Tracing Change (s) | After/Before Runtime | Speedup Before Mixed-Direction Tracing Change | Speedup After Mixed-Direction Tracing Change |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 | 0.708341 | 0.751567 | 1.061x | 1.000x | 1.000x |
| 4 | 0.194882 | 0.226546 | 1.162x | 3.635x | 3.317x |
| 8 | 0.133884 | 0.165365 | 1.235x | 5.291x | 4.545x |
| 16 | 0.152303 | 0.135089 | 0.887x | 4.651x | 5.563x |
| 20 | 0.132799 | 0.159936 | 1.204x | 5.334x | 4.699x |

### 32 Magnets

| Workers | Runtime Before Mixed-Direction Tracing Change (s) | Runtime After Mixed-Direction Tracing Change (s) | After/Before Runtime | Speedup Before Mixed-Direction Tracing Change | Speedup After Mixed-Direction Tracing Change |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 | 6.928744 | 8.847518 | 1.277x | 1.000x | 1.000x |
| 4 | 2.289563 | 3.208902 | 1.402x | 3.026x | 2.757x |
| 8 | 1.471234 | 1.900384 | 1.292x | 4.709x | 4.656x |
| 16 | 0.946097 | 1.202578 | 1.271x | 7.323x | 7.357x |
| 20 | 0.957062 | 1.170779 | 1.223x | 7.240x | 7.557x |

## Current Detailed Results

## 1 Magnets

Best observed runtime: 0.013129s at 4 workers.

| Workers | Median Runtime (s) | Speedup vs 1 Worker | Lines | Notes |
| --- | ---: | ---: | ---: | --- |
| 1 | 0.018199 | 1.000x | 24 | None. |
| 4 | 0.013129 | 1.386x | 24 | None. |
| 8 | 0.014821 | 1.228x | 24 | Observed performance dip: 12.9% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |
| 16 | 0.022100 | 0.823x | 24 | Observed performance dip: 68.3% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |
| 20 | 0.085996 | 0.212x | 24 | Observed performance dip: 555.0% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |

## 4 Magnets

Best observed runtime: 0.061674s at 8 workers.

| Workers | Median Runtime (s) | Speedup vs 1 Worker | Lines | Notes |
| --- | ---: | ---: | ---: | --- |
| 1 | 0.212647 | 1.000x | 96 | None. |
| 4 | 0.102439 | 2.076x | 96 | None. |
| 8 | 0.061674 | 3.448x | 96 | None. |
| 16 | 0.078687 | 2.702x | 96 | Observed performance dip: 27.6% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |
| 20 | 0.075691 | 2.809x | 96 | Observed performance dip: 22.7% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |

## 8 Magnets

Best observed runtime: 0.135089s at 16 workers.

| Workers | Median Runtime (s) | Speedup vs 1 Worker | Lines | Notes |
| --- | ---: | ---: | ---: | --- |
| 1 | 0.751567 | 1.000x | 192 | None. |
| 4 | 0.226546 | 3.317x | 192 | None. |
| 8 | 0.165365 | 4.545x | 192 | None. |
| 16 | 0.135089 | 5.563x | 192 | None. |
| 20 | 0.159936 | 4.699x | 192 | Observed performance dip: 18.4% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |

## 32 Magnets

Best observed runtime: 1.170779s at 20 workers.

| Workers | Median Runtime (s) | Speedup vs 1 Worker | Lines | Notes |
| --- | ---: | ---: | ---: | --- |
| 1 | 8.847518 | 1.000x | 768 | None. |
| 4 | 3.208902 | 2.757x | 768 | None. |
| 8 | 1.900384 | 4.656x | 768 | None. |
| 16 | 1.202578 | 7.357x | 768 | None. |
| 20 | 1.170779 | 7.557x | 768 | None. |
