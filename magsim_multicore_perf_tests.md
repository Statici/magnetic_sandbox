# Magnetic Sandbox Multicore Trace Performance Tests

## Configuration

- Magnet counts: 1, 4, 8, 32
- Worker counts: 1, 4, 8, 16, 20
- Circular arrangement radius: 20.0
- Seeds per magnet: 24
- Warmup runs per case: 1
- Measured runs per case: 2

## 1 Magnets

Best observed runtime: 0.015225s at 8 workers.

| Workers | Median Runtime (s) | Speedup vs 1 Worker | Lines | Notes |
| --- | ---: | ---: | ---: | --- |
| 1 | 0.016221 | 1.000x | 24 | None. |
| 4 | 0.015753 | 1.030x | 24 | None. |
| 8 | 0.015225 | 1.065x | 24 | None. |
| 16 | 0.015918 | 1.019x | 24 | None. |
| 20 | 0.015270 | 1.062x | 24 | None. |

## 4 Magnets

Best observed runtime: 0.182012s at 1 workers.

| Workers | Median Runtime (s) | Speedup vs 1 Worker | Lines | Notes |
| --- | ---: | ---: | ---: | --- |
| 1 | 0.182012 | 1.000x | 96 | None. |
| 4 | 0.197555 | 0.921x | 96 | Observed performance dip: 8.5% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |
| 8 | 0.222453 | 0.818x | 96 | Observed performance dip: 22.2% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |
| 16 | 0.249159 | 0.731x | 96 | Observed performance dip: 36.9% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |
| 20 | 0.288498 | 0.631x | 96 | Observed performance dip: 58.5% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |

## 8 Magnets

Best observed runtime: 0.965076s at 16 workers.

| Workers | Median Runtime (s) | Speedup vs 1 Worker | Lines | Notes |
| --- | ---: | ---: | ---: | --- |
| 1 | 1.031382 | 1.000x | 192 | None. |
| 4 | 1.007102 | 1.024x | 192 | None. |
| 8 | 1.050627 | 0.982x | 192 | None. |
| 16 | 0.965076 | 1.069x | 192 | None. |
| 20 | 0.984292 | 1.048x | 192 | None. |

## 32 Magnets

Best observed runtime: 9.431604s at 8 workers.

| Workers | Median Runtime (s) | Speedup vs 1 Worker | Lines | Notes |
| --- | ---: | ---: | ---: | --- |
| 1 | 9.865681 | 1.000x | 768 | None. |
| 4 | 9.627613 | 1.025x | 768 | None. |
| 8 | 9.431604 | 1.046x | 768 | None. |
| 16 | 10.027131 | 0.984x | 768 | Observed performance dip: 6.3% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |
| 20 | 10.462627 | 0.943x | 768 | Observed performance dip: 10.9% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |
