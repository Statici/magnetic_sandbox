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
- 8 magnets: GPU trace-parallel never beat CPU multicore in the measured seed-count range. GPU tiled first beat GPU trace-parallel at 4 seeds/magnet. GPU epoch never beat CPU multicore in the measured seed-count range. GPU hybrid never beat CPU multicore in the measured seed-count range.
- 20 magnets: GPU trace-parallel never beat CPU multicore in the measured seed-count range. GPU tiled first beat GPU trace-parallel at 32 seeds/magnet. GPU epoch never beat CPU multicore in the measured seed-count range. GPU hybrid never beat CPU multicore in the measured seed-count range.
- 32 magnets: GPU trace-parallel first beat CPU multicore at 20 seeds/magnet. GPU tiled never beat GPU trace-parallel in the measured seed-count range. GPU epoch first beat CPU multicore at 20 seeds/magnet. GPU hybrid first beat CPU multicore at 20 seeds/magnet.

## 4 Magnets

| Seeds / Magnet | CPU Multicore (s) | GPU Trace-Parallel (s) | GPU Tiled (s) | GPU Epoch (s) | GPU Hybrid (s) | Fastest | Best Speedup vs CPU | Notes |
| ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: | --- |
| 1 | 0.006319 | 0.891966 | 1.040765 | 0.703260 | 0.161899 | CPU multicore | 1.000x | CPU remained best; GPU launch and transfer overhead still outweighed uncached trace work. |
| 4 | 0.015786 | 1.130187 | 0.893652 | 0.733967 | 0.223500 | CPU multicore | 1.000x | CPU remained best; GPU launch and transfer overhead still outweighed uncached trace work. |
| 20 | 0.039866 | 0.979165 | 0.986084 | 0.804239 | 0.218907 | CPU multicore | 1.000x | CPU remained best; GPU launch and transfer overhead still outweighed uncached trace work. |
| 32 | 0.044155 | 0.950117 | 1.045275 | 0.863031 | 0.210689 | CPU multicore | 1.000x | CPU remained best; GPU launch and transfer overhead still outweighed uncached trace work. |

## 8 Magnets

| Seeds / Magnet | CPU Multicore (s) | GPU Trace-Parallel (s) | GPU Tiled (s) | GPU Epoch (s) | GPU Hybrid (s) | Fastest | Best Speedup vs CPU | Notes |
| ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: | --- |
| 1 | 0.008819 | 1.021382 | 1.134587 | 1.144368 | 0.187158 | CPU multicore | 1.000x | CPU remained best; GPU launch and transfer overhead still outweighed uncached trace work. |
| 4 | 0.027108 | 1.683579 | 1.387436 | 0.681907 | 0.126615 | CPU multicore | 1.000x | CPU remained best; GPU launch and transfer overhead still outweighed uncached trace work. |
| 20 | 0.069124 | 0.829844 | 0.894318 | 0.729044 | 0.177154 | CPU multicore | 1.000x | CPU remained best; GPU launch and transfer overhead still outweighed uncached trace work. |
| 32 | 0.117805 | 0.893943 | 0.893020 | 0.748128 | 0.234097 | CPU multicore | 1.000x | CPU remained best; GPU launch and transfer overhead still outweighed uncached trace work. |

## 20 Magnets

| Seeds / Magnet | CPU Multicore (s) | GPU Trace-Parallel (s) | GPU Tiled (s) | GPU Epoch (s) | GPU Hybrid (s) | Fastest | Best Speedup vs CPU | Notes |
| ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: | --- |
| 1 | 0.021818 | 0.808971 | 0.826206 | 0.756089 | 0.147198 | CPU multicore | 1.000x | CPU remained best; GPU launch and transfer overhead still outweighed uncached trace work. |
| 4 | 0.079657 | 0.925115 | 1.070200 | 0.850636 | 0.185306 | CPU multicore | 1.000x | CPU remained best; GPU launch and transfer overhead still outweighed uncached trace work. |
| 20 | 0.335798 | 0.968257 | 1.036808 | 0.822934 | 0.401539 | CPU multicore | 1.000x | CPU remained best; GPU launch and transfer overhead still outweighed uncached trace work. |
| 32 | 0.554450 | 1.016866 | 0.895953 | 0.705815 | 0.561984 | CPU multicore | 1.000x | CPU remained best; GPU launch and transfer overhead still outweighed uncached trace work. |

## 32 Magnets

| Seeds / Magnet | CPU Multicore (s) | GPU Trace-Parallel (s) | GPU Tiled (s) | GPU Epoch (s) | GPU Hybrid (s) | Fastest | Best Speedup vs CPU | Notes |
| ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: | --- |
| 1 | 0.058138 | 0.796361 | 0.815858 | 0.724497 | 0.169484 | CPU multicore | 1.000x | CPU remained best; GPU launch and transfer overhead still outweighed uncached trace work. |
| 4 | 0.191535 | 0.812211 | 0.814339 | 0.718790 | 0.277649 | CPU multicore | 1.000x | CPU remained best; GPU launch and transfer overhead still outweighed uncached trace work. |
| 20 | 0.863833 | 0.859090 | 0.902065 | 0.747697 | 0.829717 | GPU epoch | 1.155x | GPU epoch tracing beat the CPU once survivor compaction outweighed launch overhead. Epoch compaction improved on the non-compacting GPU strategies for this workload. |
| 32 | 1.360618 | 0.870157 | 0.906049 | 0.801676 | 1.284636 | GPU epoch | 1.697x | GPU epoch tracing beat the CPU once survivor compaction outweighed launch overhead. Epoch compaction improved on the non-compacting GPU strategies for this workload. |
