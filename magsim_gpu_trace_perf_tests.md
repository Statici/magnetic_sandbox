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

- 4 magnets: GPU trace-parallel never beat CPU multicore in the measured seed-count range. GPU tiled first beat GPU trace-parallel at 4 seeds/magnet. GPU epoch never beat CPU multicore in the measured seed-count range. GPU hybrid never beat CPU multicore in the measured seed-count range.
- 8 magnets: GPU trace-parallel never beat CPU multicore in the measured seed-count range. GPU tiled first beat GPU trace-parallel at 20 seeds/magnet. GPU epoch never beat CPU multicore in the measured seed-count range. GPU hybrid never beat CPU multicore in the measured seed-count range.
- 20 magnets: GPU trace-parallel never beat CPU multicore in the measured seed-count range. GPU tiled first beat GPU trace-parallel at 1 seeds/magnet. GPU epoch first beat CPU multicore at 20 seeds/magnet. GPU hybrid first beat CPU multicore at 32 seeds/magnet.
- 32 magnets: GPU trace-parallel first beat CPU multicore at 20 seeds/magnet. GPU tiled first beat GPU trace-parallel at 1 seeds/magnet. GPU epoch first beat CPU multicore at 20 seeds/magnet. GPU hybrid first beat CPU multicore at 20 seeds/magnet.

## 4 Magnets

| Seeds / Magnet | CPU Multicore (s) | GPU Trace-Parallel (s) | GPU Tiled (s) | GPU Epoch (s) | GPU Hybrid (s) | Fastest | Best Speedup vs CPU | Notes |
| ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: | --- |
| 1 | 0.007982 | 0.263243 | 0.280553 | 0.265142 | 0.048776 | CPU multicore | 1.000x | CPU remained best; GPU launch and transfer overhead still outweighed uncached trace work. |
| 4 | 0.014624 | 0.291748 | 0.275158 | 0.256293 | 0.168277 | CPU multicore | 1.000x | CPU remained best; GPU launch and transfer overhead still outweighed uncached trace work. |
| 20 | 0.251229 | 0.515208 | 0.380762 | 0.307024 | 0.518525 | CPU multicore | 1.000x | CPU remained best; GPU launch and transfer overhead still outweighed uncached trace work. |
| 32 | 0.030836 | 0.316339 | 0.307324 | 0.318342 | 0.116600 | CPU multicore | 1.000x | CPU remained best; GPU launch and transfer overhead still outweighed uncached trace work. |

## 8 Magnets

| Seeds / Magnet | CPU Multicore (s) | GPU Trace-Parallel (s) | GPU Tiled (s) | GPU Epoch (s) | GPU Hybrid (s) | Fastest | Best Speedup vs CPU | Notes |
| ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: | --- |
| 1 | 0.008936 | 0.383005 | 0.400856 | 0.358918 | 0.075114 | CPU multicore | 1.000x | CPU remained best; GPU launch and transfer overhead still outweighed uncached trace work. |
| 4 | 0.017143 | 0.320443 | 0.387319 | 0.328262 | 0.086267 | CPU multicore | 1.000x | CPU remained best; GPU launch and transfer overhead still outweighed uncached trace work. |
| 20 | 0.081688 | 0.439673 | 0.380068 | 0.743613 | 0.259971 | CPU multicore | 1.000x | CPU remained best; GPU launch and transfer overhead still outweighed uncached trace work. |
| 32 | 0.152467 | 0.575126 | 0.437100 | 0.352707 | 0.208609 | CPU multicore | 1.000x | CPU remained best; GPU launch and transfer overhead still outweighed uncached trace work. |

## 20 Magnets

| Seeds / Magnet | CPU Multicore (s) | GPU Trace-Parallel (s) | GPU Tiled (s) | GPU Epoch (s) | GPU Hybrid (s) | Fastest | Best Speedup vs CPU | Notes |
| ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: | --- |
| 1 | 0.035433 | 0.305726 | 0.289720 | 0.357336 | 0.089681 | CPU multicore | 1.000x | CPU remained best; GPU launch and transfer overhead still outweighed uncached trace work. |
| 4 | 0.088828 | 0.304170 | 0.364026 | 0.331525 | 0.136959 | CPU multicore | 1.000x | CPU remained best; GPU launch and transfer overhead still outweighed uncached trace work. |
| 20 | 0.419418 | 0.469360 | 0.497346 | 0.362112 | 0.425371 | GPU epoch | 1.158x | GPU epoch tracing beat the CPU once survivor compaction outweighed launch overhead. Epoch compaction improved on the non-compacting GPU strategies for this workload. |
| 32 | 0.673743 | 0.719073 | 0.538999 | 0.494629 | 0.622486 | GPU epoch | 1.362x | GPU epoch tracing beat the CPU once survivor compaction outweighed launch overhead. Epoch compaction improved on the non-compacting GPU strategies for this workload. |

## 32 Magnets

| Seeds / Magnet | CPU Multicore (s) | GPU Trace-Parallel (s) | GPU Tiled (s) | GPU Epoch (s) | GPU Hybrid (s) | Fastest | Best Speedup vs CPU | Notes |
| ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: | --- |
| 1 | 0.065434 | 0.426581 | 0.353421 | 0.338309 | 0.147060 | CPU multicore | 1.000x | CPU remained best; GPU launch and transfer overhead still outweighed uncached trace work. |
| 4 | 0.233426 | 0.353112 | 0.383754 | 0.444904 | 0.254760 | CPU multicore | 1.000x | CPU remained best; GPU launch and transfer overhead still outweighed uncached trace work. |
| 20 | 1.129828 | 0.393821 | 0.674646 | 0.488120 | 0.961798 | GPU trace-parallel | 2.869x | GPU beat the CPU once uncached trace parallelism outweighed dispatch overhead. |
| 32 | 1.828137 | 0.417893 | 0.498725 | 0.543229 | 1.371403 | GPU trace-parallel | 4.375x | GPU beat the CPU once uncached trace parallelism outweighed dispatch overhead. |
