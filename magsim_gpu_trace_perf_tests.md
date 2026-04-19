# Magnetic Sandbox GPU Trace Performance Tests

## Configuration

- Benchmark scope: uncached complete-trace requests only (seed generation, geometry flattening, and viewport batch reuse are intentionally excluded).
- Magnet counts: 4, 8, 20, 32
- Seeds per magnet: 1, 4, 20, 32
- Circular arrangement radius: 20.0
- CPU worker count: 20
- Warmup runs per case: 1
- Measured runs per case: 2
- GPU strategy selector threshold in product code: 32 magnets

## Breakpoint Summary

- 4 magnets: GPU trace-parallel never beat CPU multicore in the measured seed-count range. GPU tiled first beat GPU trace-parallel at 1 seeds/magnet. GPU epoch never beat CPU multicore in the measured seed-count range.
- 8 magnets: GPU trace-parallel never beat CPU multicore in the measured seed-count range. GPU tiled first beat GPU trace-parallel at 4 seeds/magnet. GPU epoch never beat CPU multicore in the measured seed-count range.
- 20 magnets: GPU trace-parallel never beat CPU multicore in the measured seed-count range. GPU tiled first beat GPU trace-parallel at 32 seeds/magnet. GPU epoch never beat CPU multicore in the measured seed-count range.
- 32 magnets: GPU trace-parallel first beat CPU multicore at 32 seeds/magnet. GPU tiled first beat GPU trace-parallel at 20 seeds/magnet. GPU epoch first beat CPU multicore at 20 seeds/magnet.

## 4 Magnets

| Seeds / Magnet | CPU Multicore (s) | GPU Trace-Parallel (s) | GPU Tiled (s) | GPU Epoch (s) | Fastest | Best Speedup vs CPU | Notes |
| ---: | ---: | ---: | ---: | ---: | --- | ---: | --- |
| 1 | 0.004969 | 1.110979 | 0.982118 | 0.982263 | CPU multicore | 1.000x | CPU remained best; GPU launch and transfer overhead still outweighed uncached trace work. |
| 4 | 0.017252 | 0.987394 | 0.966960 | 0.806046 | CPU multicore | 1.000x | CPU remained best; GPU launch and transfer overhead still outweighed uncached trace work. |
| 20 | 0.027812 | 0.979533 | 0.980986 | 0.830966 | CPU multicore | 1.000x | CPU remained best; GPU launch and transfer overhead still outweighed uncached trace work. |
| 32 | 0.031674 | 0.973024 | 1.101963 | 0.961049 | CPU multicore | 1.000x | CPU remained best; GPU launch and transfer overhead still outweighed uncached trace work. |

## 8 Magnets

| Seeds / Magnet | CPU Multicore (s) | GPU Trace-Parallel (s) | GPU Tiled (s) | GPU Epoch (s) | Fastest | Best Speedup vs CPU | Notes |
| ---: | ---: | ---: | ---: | ---: | --- | ---: | --- |
| 1 | 0.008005 | 1.080844 | 1.254612 | 1.473120 | CPU multicore | 1.000x | CPU remained best; GPU launch and transfer overhead still outweighed uncached trace work. |
| 4 | 0.040003 | 1.686437 | 0.824674 | 0.654353 | CPU multicore | 1.000x | CPU remained best; GPU launch and transfer overhead still outweighed uncached trace work. |
| 20 | 0.067976 | 0.944840 | 0.871877 | 0.795111 | CPU multicore | 1.000x | CPU remained best; GPU launch and transfer overhead still outweighed uncached trace work. |
| 32 | 0.100718 | 0.949059 | 0.934117 | 0.743934 | CPU multicore | 1.000x | CPU remained best; GPU launch and transfer overhead still outweighed uncached trace work. |

## 20 Magnets

| Seeds / Magnet | CPU Multicore (s) | GPU Trace-Parallel (s) | GPU Tiled (s) | GPU Epoch (s) | Fastest | Best Speedup vs CPU | Notes |
| ---: | ---: | ---: | ---: | ---: | --- | ---: | --- |
| 1 | 0.022914 | 0.800162 | 0.821203 | 0.696595 | CPU multicore | 1.000x | CPU remained best; GPU launch and transfer overhead still outweighed uncached trace work. |
| 4 | 0.076616 | 0.819311 | 0.819364 | 0.702912 | CPU multicore | 1.000x | CPU remained best; GPU launch and transfer overhead still outweighed uncached trace work. |
| 20 | 0.343777 | 0.833479 | 0.890512 | 0.742185 | CPU multicore | 1.000x | CPU remained best; GPU launch and transfer overhead still outweighed uncached trace work. |
| 32 | 0.550689 | 1.369904 | 1.017026 | 0.918191 | CPU multicore | 1.000x | CPU remained best; GPU launch and transfer overhead still outweighed uncached trace work. |

## 32 Magnets

| Seeds / Magnet | CPU Multicore (s) | GPU Trace-Parallel (s) | GPU Tiled (s) | GPU Epoch (s) | Fastest | Best Speedup vs CPU | Notes |
| ---: | ---: | ---: | ---: | ---: | --- | ---: | --- |
| 1 | 0.054788 | 0.853958 | 1.019219 | 0.758681 | CPU multicore | 1.000x | CPU remained best; GPU launch and transfer overhead still outweighed uncached trace work. |
| 4 | 0.185682 | 0.950072 | 0.982880 | 0.819020 | CPU multicore | 1.000x | CPU remained best; GPU launch and transfer overhead still outweighed uncached trace work. |
| 20 | 0.907804 | 1.028950 | 0.955780 | 0.775522 | GPU epoch | 1.171x | GPU epoch tracing beat the CPU once survivor compaction outweighed launch overhead. Epoch compaction improved on the non-compacting GPU strategies for this workload. |
| 32 | 1.397049 | 0.896006 | 0.927447 | 0.811768 | GPU epoch | 1.721x | GPU epoch tracing beat the CPU once survivor compaction outweighed launch overhead. Epoch compaction improved on the non-compacting GPU strategies for this workload. |
