# Magnetic Sandbox Multicore Trace Performance Tests

## Configuration

- Magnet counts: 1, 4, 8, 32
- Worker counts: 1, 4, 8, 16, 20
- Circular arrangement radius: 20.0
- Seeds per magnet: 24
- Warmup runs per case: 1
- Measured runs per case: 2

## 1 Magnets

Best observed runtime: 0.014495s at 4 workers.

| Workers | Median Runtime (s) | Speedup vs 1 Worker | Lines | Notes |
| --- | ---: | ---: | ---: | --- |
| 1 | 0.015558 | 1.000x | 24 | None. |
| 4 | 0.014495 | 1.073x | 24 | None. |
| 8 | 0.014861 | 1.047x | 24 | None. |
| 16 | 0.014708 | 1.058x | 24 | None. |
| 20 | 0.014900 | 1.044x | 24 | None. |

## 4 Magnets

Best observed runtime: 0.165824s at 4 workers.

| Workers | Median Runtime (s) | Speedup vs 1 Worker | Lines | Notes |
| --- | ---: | ---: | ---: | --- |
| 1 | 0.168488 | 1.000x | 96 | None. |
| 4 | 0.165824 | 1.016x | 96 | None. |
| 8 | 0.171277 | 0.984x | 96 | None. |
| 16 | 0.169216 | 0.996x | 96 | None. |
| 20 | 0.169161 | 0.996x | 96 | None. |

## 8 Magnets

Best observed runtime: 0.612651s at 8 workers.

| Workers | Median Runtime (s) | Speedup vs 1 Worker | Lines | Notes |
| --- | ---: | ---: | ---: | --- |
| 1 | 0.638139 | 1.000x | 192 | None. |
| 4 | 0.619264 | 1.030x | 192 | None. |
| 8 | 0.612651 | 1.042x | 192 | None. |
| 16 | 0.632102 | 1.010x | 192 | None. |
| 20 | 0.614866 | 1.038x | 192 | None. |

## 32 Magnets

Best observed runtime: 7.210392s at 4 workers.

| Workers | Median Runtime (s) | Speedup vs 1 Worker | Lines | Notes |
| --- | ---: | ---: | ---: | --- |
| 1 | 7.283399 | 1.000x | 768 | None. |
| 4 | 7.210392 | 1.010x | 768 | None. |
| 8 | 8.048657 | 0.905x | 768 | Observed performance dip: 11.6% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |
| 16 | 9.928102 | 0.734x | 768 | Observed performance dip: 37.7% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |
| 20 | 8.578111 | 0.849x | 768 | Observed performance dip: 19.0% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |
