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

- 4 magnets: GPU trace-parallel never beat CPU multicore in the measured seed-count range. GPU tiled never beat GPU trace-parallel in the measured seed-count range. GPU epoch never beat CPU multicore in the measured seed-count range. GPU hybrid never beat CPU multicore in the measured seed-count range. GPU overlap dynamic first beat CPU multicore at 4 seeds/magnet.
- 8 magnets: GPU trace-parallel first beat CPU multicore at 20 seeds/magnet. GPU tiled first beat GPU trace-parallel at 4 seeds/magnet. GPU epoch first beat CPU multicore at 20 seeds/magnet. GPU hybrid first beat CPU multicore at 32 seeds/magnet. GPU overlap dynamic first beat CPU multicore at 1 seeds/magnet.
- 20 magnets: GPU trace-parallel first beat CPU multicore at 4 seeds/magnet. GPU tiled first beat GPU trace-parallel at 1 seeds/magnet. GPU epoch first beat CPU multicore at 4 seeds/magnet. GPU hybrid first beat CPU multicore at 4 seeds/magnet. GPU overlap dynamic first beat CPU multicore at 32 seeds/magnet.
- 32 magnets: GPU trace-parallel first beat CPU multicore at 1 seeds/magnet. GPU tiled first beat GPU trace-parallel at 4 seeds/magnet. GPU epoch first beat CPU multicore at 1 seeds/magnet. GPU hybrid first beat CPU multicore at 1 seeds/magnet. GPU overlap dynamic first beat CPU multicore at 1 seeds/magnet.

## 4 Magnets

| Seeds / Magnet | CPU Multicore (s) | GPU Trace-Parallel (s) | GPU Tiled (s) | GPU Epoch (s) | GPU Hybrid (s) | GPU Overlap Dynamic (s) | Fastest | Best Speedup vs CPU | Notes |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: | --- |
| 1 | 0.008113 | 0.332016 | 0.377102 | 0.438835 | 0.097408 | 0.012310 | CPU multicore | 1.000x | CPU remained best; GPU launch and transfer overhead still outweighed uncached trace work. |
| 4 | 0.040164 | 0.388201 | 0.432846 | 0.344682 | 0.088866 | 0.032974 | GPU overlap dynamic | 1.218x | Dynamic overlap beat the CPU once GPU checkpoints and CPU long-tail completion overlapped effectively. Dynamic rebucketing improved on the earlier one-shot hybrid split. Concurrent CPU long-tail completion paid off relative to pure GPU epoch tracing. |
| 20 | 0.160346 | 0.551808 | 0.605657 | 0.416096 | 0.237571 | 0.197713 | CPU multicore | 1.000x | CPU remained best; GPU launch and transfer overhead still outweighed uncached trace work. |
| 32 | 0.286993 | 0.435169 | 0.502706 | 0.480821 | 0.451796 | 0.298952 | CPU multicore | 1.000x | CPU remained best; GPU launch and transfer overhead still outweighed uncached trace work. |

## 8 Magnets

| Seeds / Magnet | CPU Multicore (s) | GPU Trace-Parallel (s) | GPU Tiled (s) | GPU Epoch (s) | GPU Hybrid (s) | GPU Overlap Dynamic (s) | Fastest | Best Speedup vs CPU | Notes |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: | --- |
| 1 | 0.041276 | 0.560191 | 0.626992 | 0.601539 | 0.106791 | 0.034902 | GPU overlap dynamic | 1.183x | Dynamic overlap beat the CPU once GPU checkpoints and CPU long-tail completion overlapped effectively. Dynamic rebucketing improved on the earlier one-shot hybrid split. Concurrent CPU long-tail completion paid off relative to pure GPU epoch tracing. |
| 4 | 0.122403 | 0.471919 | 0.447754 | 0.409606 | 0.182956 | 0.123045 | CPU multicore | 1.000x | CPU remained best; GPU launch and transfer overhead still outweighed uncached trace work. |
| 20 | 0.657233 | 0.422730 | 0.406557 | 0.402958 | 0.662102 | 0.554517 | GPU epoch | 1.631x | GPU epoch tracing beat the CPU once survivor compaction outweighed launch overhead. |
| 32 | 1.033167 | 0.460953 | 0.362432 | 0.518358 | 0.865984 | 1.109614 | GPU tiled | 2.851x | Tiled GPU beat the CPU after magnet reuse outweighed launch overhead. |

## 20 Magnets

| Seeds / Magnet | CPU Multicore (s) | GPU Trace-Parallel (s) | GPU Tiled (s) | GPU Epoch (s) | GPU Hybrid (s) | GPU Overlap Dynamic (s) | Fastest | Best Speedup vs CPU | Notes |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: | --- |
| 1 | 0.194328 | 0.512837 | 0.446782 | 0.482722 | 0.254469 | 0.196553 | CPU multicore | 1.000x | CPU remained best; GPU launch and transfer overhead still outweighed uncached trace work. |
| 4 | 0.805267 | 0.377073 | 0.348862 | 0.367692 | 0.698036 | 0.822416 | GPU tiled | 2.308x | Tiled GPU beat the CPU after magnet reuse outweighed launch overhead. |
| 20 | 3.358511 | 0.639507 | 0.479510 | 0.571006 | 2.870111 | 3.391326 | GPU tiled | 7.004x | Tiled GPU beat the CPU after magnet reuse outweighed launch overhead. |
| 32 | 5.426927 | 0.661508 | 0.759689 | 0.637190 | 4.144019 | 4.972982 | GPU epoch | 8.517x | GPU epoch tracing beat the CPU once survivor compaction outweighed launch overhead. |

## 32 Magnets

| Seeds / Magnet | CPU Multicore (s) | GPU Trace-Parallel (s) | GPU Tiled (s) | GPU Epoch (s) | GPU Hybrid (s) | GPU Overlap Dynamic (s) | Fastest | Best Speedup vs CPU | Notes |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: | --- |
| 1 | 0.463319 | 0.321201 | 0.387664 | 0.367762 | 0.375985 | 0.422895 | GPU trace-parallel | 1.442x | GPU beat the CPU once uncached trace parallelism outweighed dispatch overhead. |
| 4 | 1.804261 | 0.357297 | 0.352635 | 0.390328 | 1.595125 | 1.791080 | GPU tiled | 5.117x | Tiled GPU beat the CPU after magnet reuse outweighed launch overhead. |
| 20 | 7.992500 | 0.527822 | 0.540148 | 0.463422 | 5.507111 | 6.727753 | GPU epoch | 17.247x | GPU epoch tracing beat the CPU once survivor compaction outweighed launch overhead. Epoch compaction improved on the non-compacting GPU strategies for this workload. |
| 32 | 10.496930 | 0.408780 | 0.648047 | 0.473653 | 9.164954 | 11.055957 | GPU trace-parallel | 25.679x | GPU beat the CPU once uncached trace parallelism outweighed dispatch overhead. |
