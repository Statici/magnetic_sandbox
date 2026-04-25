# Magnetic Sandbox Multicore Trace Performance Tests

## Configuration

- Magnet counts: 1, 4, 8, 32
- Worker counts: 1, 4, 8, 16, 20
- Circular arrangement radius: 20.0
- Seeds per magnet: 24
- Warmup runs per case: 1
- Measured runs per case: 2

## 1 Magnets

Best observed runtime: 0.013184s at 1 workers.

| Workers | Median Runtime (s) | Speedup vs 1 Worker | Lines | Notes |
| --- | ---: | ---: | ---: | --- |
| 1 | 0.013184 | 1.000x | 24 | None. |
| 4 | 0.013391 | 0.985x | 24 | None. |
| 8 | 0.013497 | 0.977x | 24 | None. |
| 16 | 0.013597 | 0.970x | 24 | None. |
| 20 | 0.018850 | 0.699x | 24 | Observed performance dip: 43.0% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |

## 4 Magnets

Best observed runtime: 0.157227s at 1 workers.

| Workers | Median Runtime (s) | Speedup vs 1 Worker | Lines | Notes |
| --- | ---: | ---: | ---: | --- |
| 1 | 0.157227 | 1.000x | 96 | None. |
| 4 | 0.162237 | 0.969x | 96 | None. |
| 8 | 0.165545 | 0.950x | 96 | Observed performance dip: 5.3% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |
| 16 | 0.159477 | 0.986x | 96 | None. |
| 20 | 0.159369 | 0.987x | 96 | None. |

## 8 Magnets

Best observed runtime: 0.577075s at 4 workers.

| Workers | Median Runtime (s) | Speedup vs 1 Worker | Lines | Notes |
| --- | ---: | ---: | ---: | --- |
| 1 | 0.589639 | 1.000x | 192 | None. |
| 4 | 0.577075 | 1.022x | 192 | None. |
| 8 | 0.582263 | 1.013x | 192 | None. |
| 16 | 0.584926 | 1.008x | 192 | None. |
| 20 | 0.581185 | 1.015x | 192 | None. |

## 32 Magnets

Best observed runtime: 6.876411s at 20 workers.

| Workers | Median Runtime (s) | Speedup vs 1 Worker | Lines | Notes |
| --- | ---: | ---: | ---: | --- |
| 1 | 7.055307 | 1.000x | 768 | None. |
| 4 | 7.041226 | 1.002x | 768 | None. |
| 8 | 7.093520 | 0.995x | 768 | None. |
| 16 | 7.059571 | 0.999x | 768 | None. |
| 20 | 6.876411 | 1.026x | 768 | None. |
