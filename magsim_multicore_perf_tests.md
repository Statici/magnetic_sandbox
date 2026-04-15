# Magnetic Sandbox Multicore Trace Performance Tests

## Configuration

- Magnet counts: 1, 4, 8, 32
- Worker counts: 1, 4, 8, 16, 20
- Circular arrangement radius: 20.0
- Seeds per magnet: 24
- Warmup runs per case: 1
- Measured runs per case: 2

## 1 Magnets

Best observed runtime: 0.012786s at 4 workers.

| Workers | Median Runtime (s) | Speedup vs 1 Worker | Lines | Notes |
| --- | ---: | ---: | ---: | --- |
| 1 | 0.018651 | 1.000x | 24 | None. |
| 4 | 0.012786 | 1.459x | 24 | None. |
| 8 | 0.015716 | 1.187x | 24 | Observed performance dip: 22.9% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |
| 16 | 0.016718 | 1.116x | 24 | Observed performance dip: 30.8% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |
| 20 | 0.038954 | 0.479x | 24 | Observed performance dip: 204.7% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |

## 4 Magnets

Best observed runtime: 0.077960s at 20 workers.

| Workers | Median Runtime (s) | Speedup vs 1 Worker | Lines | Notes |
| --- | ---: | ---: | ---: | --- |
| 1 | 0.192714 | 1.000x | 96 | None. |
| 4 | 0.082002 | 2.350x | 96 | None. |
| 8 | 0.091875 | 2.098x | 96 | Observed performance dip: 12.0% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |
| 16 | 0.090073 | 2.140x | 96 | Observed performance dip: 9.8% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |
| 20 | 0.077960 | 2.472x | 96 | None. |

## 8 Magnets

Best observed runtime: 0.163723s at 16 workers.

| Workers | Median Runtime (s) | Speedup vs 1 Worker | Lines | Notes |
| --- | ---: | ---: | ---: | --- |
| 1 | 0.669575 | 1.000x | 192 | None. |
| 4 | 0.230427 | 2.906x | 192 | None. |
| 8 | 0.181494 | 3.689x | 192 | None. |
| 16 | 0.163723 | 4.090x | 192 | None. |
| 20 | 0.196408 | 3.409x | 192 | Observed performance dip: 20.0% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |

## 32 Magnets

Best observed runtime: 1.281859s at 20 workers.

| Workers | Median Runtime (s) | Speedup vs 1 Worker | Lines | Notes |
| --- | ---: | ---: | ---: | --- |
| 1 | 8.005661 | 1.000x | 768 | None. |
| 4 | 2.625715 | 3.049x | 768 | None. |
| 8 | 1.634064 | 4.899x | 768 | None. |
| 16 | 1.330536 | 6.017x | 768 | None. |
| 20 | 1.281859 | 6.245x | 768 | None. |
