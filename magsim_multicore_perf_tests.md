# Magnetic Sandbox Multicore Trace Performance Tests

## Configuration

- Magnet counts: 1, 4, 8, 32
- Worker counts: 1, 4, 8, 16, 20
- Circular arrangement radius: 20.0
- Seeds per magnet: 24
- Warmup runs per case: 1
- Measured runs per case: 2

## 1 Magnets

Best observed runtime: 0.016568s at 4 workers.

| Workers | Median Runtime (s) | Speedup vs 1 Worker | Lines | Notes |
| --- | ---: | ---: | ---: | --- |
| 1 | 0.019448 | 1.000x | 24 | None. |
| 4 | 0.016568 | 1.174x | 24 | None. |
| 8 | 0.017182 | 1.132x | 24 | None. |
| 16 | 0.017429 | 1.116x | 24 | Observed performance dip: 5.2% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |
| 20 | 0.016663 | 1.167x | 24 | None. |

## 4 Magnets

Best observed runtime: 0.178532s at 8 workers.

| Workers | Median Runtime (s) | Speedup vs 1 Worker | Lines | Notes |
| --- | ---: | ---: | ---: | --- |
| 1 | 0.193364 | 1.000x | 96 | None. |
| 4 | 0.186893 | 1.035x | 96 | None. |
| 8 | 0.178532 | 1.083x | 96 | None. |
| 16 | 0.186912 | 1.035x | 96 | None. |
| 20 | 0.194330 | 0.995x | 96 | Observed performance dip: 8.8% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |

## 8 Magnets

Best observed runtime: 0.613662s at 16 workers.

| Workers | Median Runtime (s) | Speedup vs 1 Worker | Lines | Notes |
| --- | ---: | ---: | ---: | --- |
| 1 | 0.670232 | 1.000x | 192 | None. |
| 4 | 0.768742 | 0.872x | 192 | Observed performance dip: 14.7% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |
| 8 | 0.809056 | 0.828x | 192 | Observed performance dip: 20.7% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |
| 16 | 0.613662 | 1.092x | 192 | None. |
| 20 | 0.921594 | 0.727x | 192 | Observed performance dip: 50.2% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |

## 32 Magnets

Best observed runtime: 8.173249s at 1 workers.

| Workers | Median Runtime (s) | Speedup vs 1 Worker | Lines | Notes |
| --- | ---: | ---: | ---: | --- |
| 1 | 8.173249 | 1.000x | 768 | None. |
| 4 | 8.879149 | 0.920x | 768 | Observed performance dip: 8.6% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |
| 8 | 10.956311 | 0.746x | 768 | Observed performance dip: 34.1% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |
| 16 | 9.945056 | 0.822x | 768 | Observed performance dip: 21.7% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |
| 20 | 9.777939 | 0.836x | 768 | Observed performance dip: 19.6% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |
