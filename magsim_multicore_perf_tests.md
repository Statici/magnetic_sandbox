# Magnetic Sandbox Multicore Trace Performance Tests

## Configuration

- Magnet counts: 1, 4, 8, 32
- Worker counts: 1, 4, 8, 16, 20
- Circular arrangement radius: 20.0
- Seeds per magnet: 24
- Warmup runs per case: 1
- Measured runs per case: 2

## 1 Magnets

Best observed runtime: 0.009366s at 4 workers.

| Workers | Median Runtime (s) | Speedup vs 1 Worker | Lines | Notes |
| --- | ---: | ---: | ---: | --- |
| 1 | 0.018866 | 1.000x | 24 | None. |
| 4 | 0.009366 | 2.014x | 24 | None. |
| 8 | 0.013090 | 1.441x | 24 | Observed performance dip: 39.8% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |
| 16 | 0.024243 | 0.778x | 24 | Observed performance dip: 158.8% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |
| 20 | 0.051559 | 0.366x | 24 | Observed performance dip: 450.5% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |

## 4 Magnets

Best observed runtime: 0.060572s at 8 workers.

| Workers | Median Runtime (s) | Speedup vs 1 Worker | Lines | Notes |
| --- | ---: | ---: | ---: | --- |
| 1 | 0.191667 | 1.000x | 96 | None. |
| 4 | 0.080664 | 2.376x | 96 | None. |
| 8 | 0.060572 | 3.164x | 96 | None. |
| 16 | 0.083537 | 2.294x | 96 | Observed performance dip: 37.9% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |
| 20 | 0.082859 | 2.313x | 96 | Observed performance dip: 36.8% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |

## 8 Magnets

Best observed runtime: 0.155556s at 20 workers.

| Workers | Median Runtime (s) | Speedup vs 1 Worker | Lines | Notes |
| --- | ---: | ---: | ---: | --- |
| 1 | 0.743804 | 1.000x | 192 | None. |
| 4 | 0.250181 | 2.973x | 192 | None. |
| 8 | 0.164873 | 4.511x | 192 | None. |
| 16 | 0.175475 | 4.239x | 192 | Observed performance dip: 6.4% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |
| 20 | 0.155556 | 4.782x | 192 | None. |

## 32 Magnets

Best observed runtime: 1.230462s at 20 workers.

| Workers | Median Runtime (s) | Speedup vs 1 Worker | Lines | Notes |
| --- | ---: | ---: | ---: | --- |
| 1 | 8.513734 | 1.000x | 768 | None. |
| 4 | 2.652906 | 3.209x | 768 | None. |
| 8 | 1.989770 | 4.279x | 768 | None. |
| 16 | 1.276014 | 6.672x | 768 | None. |
| 20 | 1.230462 | 6.919x | 768 | None. |
