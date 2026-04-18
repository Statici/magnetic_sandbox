# Magnetic Sandbox Multicore Trace Performance Tests

## Configuration

- Magnet counts: 1, 4, 8, 32
- Worker counts: 1, 4, 8, 16, 20
- Circular arrangement radius: 20.0
- Seeds per magnet: 24
- Warmup runs per case: 1
- Measured runs per case: 2

## 1 Magnets

Best observed runtime: 0.012412s at 4 workers.

| Workers | Median Runtime (s) | Speedup vs 1 Worker | Lines | Notes |
| --- | ---: | ---: | ---: | --- |
| 1 | 0.017503 | 1.000x | 24 | None. |
| 4 | 0.012412 | 1.410x | 24 | None. |
| 8 | 0.073860 | 0.237x | 24 | Observed performance dip: 495.0% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |
| 16 | 0.024874 | 0.704x | 24 | Observed performance dip: 100.4% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |
| 20 | 0.022652 | 0.773x | 24 | Observed performance dip: 82.5% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |

## 4 Magnets

Best observed runtime: 0.065518s at 16 workers.

| Workers | Median Runtime (s) | Speedup vs 1 Worker | Lines | Notes |
| --- | ---: | ---: | ---: | --- |
| 1 | 0.236726 | 1.000x | 96 | None. |
| 4 | 0.090741 | 2.609x | 96 | None. |
| 8 | 0.074012 | 3.199x | 96 | None. |
| 16 | 0.065518 | 3.613x | 96 | None. |
| 20 | 0.161714 | 1.464x | 96 | Observed performance dip: 146.8% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |

## 8 Magnets

Best observed runtime: 0.118368s at 16 workers.

| Workers | Median Runtime (s) | Speedup vs 1 Worker | Lines | Notes |
| --- | ---: | ---: | ---: | --- |
| 1 | 0.794958 | 1.000x | 192 | None. |
| 4 | 0.231950 | 3.427x | 192 | None. |
| 8 | 0.176016 | 4.516x | 192 | None. |
| 16 | 0.118368 | 6.716x | 192 | None. |
| 20 | 0.175711 | 4.524x | 192 | Observed performance dip: 48.4% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |

## 32 Magnets

Best observed runtime: 1.105273s at 16 workers.

| Workers | Median Runtime (s) | Speedup vs 1 Worker | Lines | Notes |
| --- | ---: | ---: | ---: | --- |
| 1 | 7.887432 | 1.000x | 768 | None. |
| 4 | 2.712885 | 2.907x | 768 | None. |
| 8 | 1.685617 | 4.679x | 768 | None. |
| 16 | 1.105273 | 7.136x | 768 | None. |
| 20 | 1.106552 | 7.128x | 768 | None. |
