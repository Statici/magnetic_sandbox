# Magnetic Sandbox Multicore Trace Performance Tests

## Configuration

- Magnet counts: 1, 4, 8, 32
- Worker counts: 1, 4, 8, 16, 20
- Circular arrangement radius: 20.0
- Seeds per magnet: 24
- Warmup runs per case: 1
- Measured runs per case: 2

## 1 Magnets

Best observed runtime: 0.010020s at 8 workers.

| Workers | Median Runtime (s) | Speedup vs 1 Worker | Lines | Notes |
| --- | ---: | ---: | ---: | --- |
| 1 | 0.017335 | 1.000x | 24 | None. |
| 4 | 0.011598 | 1.495x | 24 | None. |
| 8 | 0.010020 | 1.730x | 24 | None. |
| 16 | 0.044462 | 0.390x | 24 | Observed performance dip: 343.7% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |
| 20 | 0.089334 | 0.194x | 24 | Observed performance dip: 791.5% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |

## 4 Magnets

Best observed runtime: 0.070581s at 4 workers.

| Workers | Median Runtime (s) | Speedup vs 1 Worker | Lines | Notes |
| --- | ---: | ---: | ---: | --- |
| 1 | 0.187951 | 1.000x | 96 | None. |
| 4 | 0.070581 | 2.663x | 96 | None. |
| 8 | 0.078162 | 2.405x | 96 | Observed performance dip: 10.7% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |
| 16 | 0.139237 | 1.350x | 96 | Observed performance dip: 97.3% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |
| 20 | 0.132126 | 1.423x | 96 | Observed performance dip: 87.2% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |

## 8 Magnets

Best observed runtime: 0.135962s at 20 workers.

| Workers | Median Runtime (s) | Speedup vs 1 Worker | Lines | Notes |
| --- | ---: | ---: | ---: | --- |
| 1 | 0.684108 | 1.000x | 192 | None. |
| 4 | 0.215191 | 3.179x | 192 | None. |
| 8 | 0.148075 | 4.620x | 192 | None. |
| 16 | 0.141225 | 4.844x | 192 | None. |
| 20 | 0.135962 | 5.032x | 192 | None. |

## 32 Magnets

Best observed runtime: 0.994280s at 20 workers.

| Workers | Median Runtime (s) | Speedup vs 1 Worker | Lines | Notes |
| --- | ---: | ---: | ---: | --- |
| 1 | 7.504667 | 1.000x | 768 | None. |
| 4 | 2.439769 | 3.076x | 768 | None. |
| 8 | 1.484402 | 5.056x | 768 | None. |
| 16 | 1.056727 | 7.102x | 768 | None. |
| 20 | 0.994280 | 7.548x | 768 | None. |
