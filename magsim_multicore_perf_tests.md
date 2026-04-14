# Magnetic Sandbox Multicore Trace Performance Tests

## Configuration

- Magnet counts: 1, 4, 8, 32
- Worker counts: 1, 4, 8, 16, 20
- Circular arrangement radius: 20.0
- Seeds per magnet: 24
- Warmup runs per case: 1
- Measured runs per case: 2

## 1 Magnets

Best observed runtime: 0.007329s at 8 workers.

| Workers | Median Runtime (s) | Speedup vs 1 Worker | Lines | Notes |
| --- | ---: | ---: | ---: | --- |
| 1 | 0.017129 | 1.000x | 24 | None. |
| 4 | 0.008333 | 2.055x | 24 | None. |
| 8 | 0.007329 | 2.337x | 24 | None. |
| 16 | 0.021614 | 0.792x | 24 | Observed performance dip: 194.9% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |
| 20 | 0.094633 | 0.181x | 24 | Observed performance dip: 1191.1% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |

## 4 Magnets

Best observed runtime: 0.048206s at 20 workers.

| Workers | Median Runtime (s) | Speedup vs 1 Worker | Lines | Notes |
| --- | ---: | ---: | ---: | --- |
| 1 | 0.186448 | 1.000x | 96 | None. |
| 4 | 0.074403 | 2.506x | 96 | None. |
| 8 | 0.055627 | 3.352x | 96 | None. |
| 16 | 0.065681 | 2.839x | 96 | Observed performance dip: 18.1% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |
| 20 | 0.048206 | 3.868x | 96 | None. |

## 8 Magnets

Best observed runtime: 0.132915s at 16 workers.

| Workers | Median Runtime (s) | Speedup vs 1 Worker | Lines | Notes |
| --- | ---: | ---: | ---: | --- |
| 1 | 0.689829 | 1.000x | 192 | None. |
| 4 | 0.213787 | 3.227x | 192 | None. |
| 8 | 0.136167 | 5.066x | 192 | None. |
| 16 | 0.132915 | 5.190x | 192 | None. |
| 20 | 0.139810 | 4.934x | 192 | Observed performance dip: 5.2% slower than the best lower-worker case, likely from worker overhead or trace imbalance. |

## 32 Magnets

Best observed runtime: 1.061992s at 20 workers.

| Workers | Median Runtime (s) | Speedup vs 1 Worker | Lines | Notes |
| --- | ---: | ---: | ---: | --- |
| 1 | 7.828877 | 1.000x | 768 | None. |
| 4 | 2.481379 | 3.155x | 768 | None. |
| 8 | 1.521783 | 5.145x | 768 | None. |
| 16 | 1.082592 | 7.232x | 768 | None. |
| 20 | 1.061992 | 7.372x | 768 | None. |
