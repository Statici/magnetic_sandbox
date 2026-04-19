# Magnetic Sandbox Multicore Trace Performance Tests

## Configuration

- Magnet counts: 1, 4, 8, 32
- Worker counts: 1, 4, 8, 16, 20
- Circular arrangement radius: 20.0
- Seeds per magnet: 24
- Warmup runs per case: 1
- Measured runs per case: 2

## 1 Magnets

Best observed runtime: 0.013674s at 20 workers.

| Workers | Median Runtime (s) | Speedup vs 1 Worker | Lines | Notes |
| --- | ---: | ---: | ---: | --- |
| 1 | 0.015779 | 1.000x | 24 | None. |
| 4 | 0.017997 | 0.877x | 24 | Observed performance dip: 14.1% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |
| 8 | 0.020856 | 0.757x | 24 | Observed performance dip: 32.2% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |
| 16 | 0.087947 | 0.179x | 24 | Observed performance dip: 457.4% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |
| 20 | 0.013674 | 1.154x | 24 | None. |

## 4 Magnets

Best observed runtime: 0.066994s at 16 workers.

| Workers | Median Runtime (s) | Speedup vs 1 Worker | Lines | Notes |
| --- | ---: | ---: | ---: | --- |
| 1 | 0.175481 | 1.000x | 96 | None. |
| 4 | 0.070378 | 2.493x | 96 | None. |
| 8 | 0.074823 | 2.345x | 96 | Observed performance dip: 6.3% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |
| 16 | 0.066994 | 2.619x | 96 | None. |
| 20 | 0.122901 | 1.428x | 96 | Observed performance dip: 83.4% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |

## 8 Magnets

Best observed runtime: 0.112298s at 20 workers.

| Workers | Median Runtime (s) | Speedup vs 1 Worker | Lines | Notes |
| --- | ---: | ---: | ---: | --- |
| 1 | 0.650623 | 1.000x | 192 | None. |
| 4 | 0.228826 | 2.843x | 192 | None. |
| 8 | 0.168732 | 3.856x | 192 | None. |
| 16 | 0.139021 | 4.680x | 192 | None. |
| 20 | 0.112298 | 5.794x | 192 | None. |

## 32 Magnets

Best observed runtime: 1.058329s at 20 workers.

| Workers | Median Runtime (s) | Speedup vs 1 Worker | Lines | Notes |
| --- | ---: | ---: | ---: | --- |
| 1 | 7.479284 | 1.000x | 768 | None. |
| 4 | 2.496260 | 2.996x | 768 | None. |
| 8 | 1.529564 | 4.890x | 768 | None. |
| 16 | 1.089246 | 6.866x | 768 | None. |
| 20 | 1.058329 | 7.067x | 768 | None. |
