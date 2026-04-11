# Magnetic Sandbox Multicore Trace Performance Tests

## Configuration

- Magnet counts: 1, 4, 8, 32
- Worker counts: 1, 4, 8, 16, 20
- Circular arrangement radius: 20.0
- Seeds per magnet: 24
- Warmup runs per case: 1
- Measured runs per case: 2

## 1 Magnets

Best observed runtime: 0.008451s at 4 workers.

| Workers | Median Runtime (s) | Speedup vs 1 Worker | Lines | Notes |
| --- | ---: | ---: | ---: | --- |
| 1 | 0.014091 | 1.000x | 24 | None. |
| 4 | 0.008451 | 1.667x | 24 | None. |
| 8 | 0.010509 | 1.341x | 24 | Observed performance dip: 24.4% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |
| 16 | 0.038829 | 0.363x | 24 | Observed performance dip: 359.5% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |
| 20 | 0.036134 | 0.390x | 24 | Observed performance dip: 327.6% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |

## 4 Magnets

Best observed runtime: 0.055380s at 20 workers.

| Workers | Median Runtime (s) | Speedup vs 1 Worker | Lines | Notes |
| --- | ---: | ---: | ---: | --- |
| 1 | 0.165044 | 1.000x | 96 | None. |
| 4 | 0.061633 | 2.678x | 96 | None. |
| 8 | 0.060278 | 2.738x | 96 | None. |
| 16 | 0.107339 | 1.538x | 96 | Observed performance dip: 78.1% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |
| 20 | 0.055380 | 2.980x | 96 | None. |

## 8 Magnets

Best observed runtime: 0.132799s at 20 workers.

| Workers | Median Runtime (s) | Speedup vs 1 Worker | Lines | Notes |
| --- | ---: | ---: | ---: | --- |
| 1 | 0.708341 | 1.000x | 192 | None. |
| 4 | 0.194882 | 3.635x | 192 | None. |
| 8 | 0.133884 | 5.291x | 192 | None. |
| 16 | 0.152303 | 4.651x | 192 | Observed performance dip: 13.8% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |
| 20 | 0.132799 | 5.334x | 192 | None. |

## 32 Magnets

Best observed runtime: 0.946097s at 16 workers.

| Workers | Median Runtime (s) | Speedup vs 1 Worker | Lines | Notes |
| --- | ---: | ---: | ---: | --- |
| 1 | 6.928744 | 1.000x | 768 | None. |
| 4 | 2.289563 | 3.026x | 768 | None. |
| 8 | 1.471234 | 4.709x | 768 | None. |
| 16 | 0.946097 | 7.323x | 768 | None. |
| 20 | 0.957062 | 7.240x | 768 | None. |
