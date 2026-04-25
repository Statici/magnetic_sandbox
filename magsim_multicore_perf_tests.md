# Magnetic Sandbox Multicore Trace Performance Tests

## Configuration

- Magnet counts: 1, 4, 8, 32
- Worker counts: 1, 4, 8, 16, 20
- Circular arrangement radius: 20.0
- Seeds per magnet: 24
- Warmup runs per case: 1
- Measured runs per case: 2

## 1 Magnets

Best observed runtime: 0.015523s at 20 workers.

| Workers | Median Runtime (s) | Speedup vs 1 Worker | Lines | Notes |
| --- | ---: | ---: | ---: | --- |
| 1 | 0.016486 | 1.000x | 24 | None. |
| 4 | 0.016944 | 0.973x | 24 | None. |
| 8 | 0.016068 | 1.026x | 24 | None. |
| 16 | 0.020046 | 0.822x | 24 | Observed performance dip: 24.8% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |
| 20 | 0.015523 | 1.062x | 24 | None. |

## 4 Magnets

Best observed runtime: 0.187636s at 4 workers.

| Workers | Median Runtime (s) | Speedup vs 1 Worker | Lines | Notes |
| --- | ---: | ---: | ---: | --- |
| 1 | 0.196540 | 1.000x | 96 | None. |
| 4 | 0.187636 | 1.047x | 96 | None. |
| 8 | 0.196350 | 1.001x | 96 | None. |
| 16 | 0.226874 | 0.866x | 96 | Observed performance dip: 20.9% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |
| 20 | 0.242155 | 0.812x | 96 | Observed performance dip: 29.1% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |

## 8 Magnets

Best observed runtime: 0.785696s at 4 workers.

| Workers | Median Runtime (s) | Speedup vs 1 Worker | Lines | Notes |
| --- | ---: | ---: | ---: | --- |
| 1 | 0.873852 | 1.000x | 192 | None. |
| 4 | 0.785696 | 1.112x | 192 | None. |
| 8 | 0.793432 | 1.101x | 192 | None. |
| 16 | 0.860883 | 1.015x | 192 | Observed performance dip: 9.6% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |
| 20 | 0.855028 | 1.022x | 192 | Observed performance dip: 8.8% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |

## 32 Magnets

Best observed runtime: 8.714998s at 20 workers.

| Workers | Median Runtime (s) | Speedup vs 1 Worker | Lines | Notes |
| --- | ---: | ---: | ---: | --- |
| 1 | 9.674722 | 1.000x | 768 | None. |
| 4 | 9.479686 | 1.021x | 768 | None. |
| 8 | 9.409164 | 1.028x | 768 | None. |
| 16 | 9.969462 | 0.970x | 768 | Observed performance dip: 6.0% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |
| 20 | 8.714998 | 1.110x | 768 | None. |
