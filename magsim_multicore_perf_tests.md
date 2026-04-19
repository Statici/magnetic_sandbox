# Magnetic Sandbox Multicore Trace Performance Tests

## Configuration

- Magnet counts: 1, 4, 8, 32
- Worker counts: 1, 4, 8, 16, 20
- Circular arrangement radius: 20.0
- Seeds per magnet: 24
- Warmup runs per case: 1
- Measured runs per case: 2

## 1 Magnets

Best observed runtime: 0.008952s at 8 workers.

| Workers | Median Runtime (s) | Speedup vs 1 Worker | Lines | Notes |
| --- | ---: | ---: | ---: | --- |
| 1 | 0.015580 | 1.000x | 24 | None. |
| 4 | 0.011620 | 1.341x | 24 | None. |
| 8 | 0.008952 | 1.740x | 24 | None. |
| 16 | 0.014607 | 1.067x | 24 | Observed performance dip: 63.2% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |
| 20 | 0.093222 | 0.167x | 24 | Observed performance dip: 941.3% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |

## 4 Magnets

Best observed runtime: 0.058249s at 16 workers.

| Workers | Median Runtime (s) | Speedup vs 1 Worker | Lines | Notes |
| --- | ---: | ---: | ---: | --- |
| 1 | 0.169061 | 1.000x | 96 | None. |
| 4 | 0.077663 | 2.177x | 96 | None. |
| 8 | 0.066380 | 2.547x | 96 | None. |
| 16 | 0.058249 | 2.902x | 96 | None. |
| 20 | 0.136678 | 1.237x | 96 | Observed performance dip: 134.6% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |

## 8 Magnets

Best observed runtime: 0.126832s at 16 workers.

| Workers | Median Runtime (s) | Speedup vs 1 Worker | Lines | Notes |
| --- | ---: | ---: | ---: | --- |
| 1 | 0.625349 | 1.000x | 192 | None. |
| 4 | 0.235428 | 2.656x | 192 | None. |
| 8 | 0.137802 | 4.538x | 192 | None. |
| 16 | 0.126832 | 4.931x | 192 | None. |
| 20 | 0.178734 | 3.499x | 192 | Observed performance dip: 40.9% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |

## 32 Magnets

Best observed runtime: 1.088295s at 16 workers.

| Workers | Median Runtime (s) | Speedup vs 1 Worker | Lines | Notes |
| --- | ---: | ---: | ---: | --- |
| 1 | 7.624312 | 1.000x | 768 | None. |
| 4 | 2.453672 | 3.107x | 768 | None. |
| 8 | 1.494459 | 5.102x | 768 | None. |
| 16 | 1.088295 | 7.006x | 768 | None. |
| 20 | 1.095241 | 6.961x | 768 | None. |
