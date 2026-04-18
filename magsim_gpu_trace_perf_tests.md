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

- 4 magnets: GPU trace-parallel never beat CPU multicore in the measured seed-count range. GPU tiled first beat GPU trace-parallel at 20 seeds/magnet.
- 8 magnets: GPU trace-parallel never beat CPU multicore in the measured seed-count range. GPU tiled first beat GPU trace-parallel at 32 seeds/magnet.
- 20 magnets: GPU trace-parallel never beat CPU multicore in the measured seed-count range. GPU tiled first beat GPU trace-parallel at 1 seeds/magnet.
- 32 magnets: GPU trace-parallel first beat CPU multicore at 32 seeds/magnet. GPU tiled never beat GPU trace-parallel in the measured seed-count range.

## 4 Magnets

| Seeds / Magnet | CPU Multicore (s) | GPU Trace-Parallel (s) | GPU Tiled (s) | Fastest | Best Speedup vs CPU | Notes |
| ---: | ---: | ---: | ---: | --- | ---: | --- |
| 1 | 0.013762 | 1.238913 | 1.347099 | CPU multicore | 1.000x | CPU remained best; GPU launch and transfer overhead still outweighed uncached trace work. |
| 4 | 0.013173 | 1.125338 | 1.368300 | CPU multicore | 1.000x | CPU remained best; GPU launch and transfer overhead still outweighed uncached trace work. |
| 20 | 0.036404 | 1.175394 | 1.106162 | CPU multicore | 1.000x | CPU remained best; GPU launch and transfer overhead still outweighed uncached trace work. |
| 32 | 0.035633 | 1.089135 | 1.066738 | CPU multicore | 1.000x | CPU remained best; GPU launch and transfer overhead still outweighed uncached trace work. |

## 8 Magnets

| Seeds / Magnet | CPU Multicore (s) | GPU Trace-Parallel (s) | GPU Tiled (s) | Fastest | Best Speedup vs CPU | Notes |
| ---: | ---: | ---: | ---: | --- | ---: | --- |
| 1 | 0.008835 | 1.024952 | 1.053788 | CPU multicore | 1.000x | CPU remained best; GPU launch and transfer overhead still outweighed uncached trace work. |
| 4 | 0.018523 | 1.062502 | 1.273809 | CPU multicore | 1.000x | CPU remained best; GPU launch and transfer overhead still outweighed uncached trace work. |
| 20 | 0.098119 | 1.299922 | 1.611525 | CPU multicore | 1.000x | CPU remained best; GPU launch and transfer overhead still outweighed uncached trace work. |
| 32 | 0.180907 | 1.926977 | 1.500544 | CPU multicore | 1.000x | CPU remained best; GPU launch and transfer overhead still outweighed uncached trace work. |

## 20 Magnets

| Seeds / Magnet | CPU Multicore (s) | GPU Trace-Parallel (s) | GPU Tiled (s) | Fastest | Best Speedup vs CPU | Notes |
| ---: | ---: | ---: | ---: | --- | ---: | --- |
| 1 | 0.026307 | 0.986410 | 0.958272 | CPU multicore | 1.000x | CPU remained best; GPU launch and transfer overhead still outweighed uncached trace work. |
| 4 | 0.082854 | 1.068962 | 1.032522 | CPU multicore | 1.000x | CPU remained best; GPU launch and transfer overhead still outweighed uncached trace work. |
| 20 | 0.370434 | 1.015069 | 0.927006 | CPU multicore | 1.000x | CPU remained best; GPU launch and transfer overhead still outweighed uncached trace work. |
| 32 | 0.580813 | 0.947548 | 0.968327 | CPU multicore | 1.000x | CPU remained best; GPU launch and transfer overhead still outweighed uncached trace work. |

## 32 Magnets

| Seeds / Magnet | CPU Multicore (s) | GPU Trace-Parallel (s) | GPU Tiled (s) | Fastest | Best Speedup vs CPU | Notes |
| ---: | ---: | ---: | ---: | --- | ---: | --- |
| 1 | 0.057121 | 0.843331 | 0.881199 | CPU multicore | 1.000x | CPU remained best; GPU launch and transfer overhead still outweighed uncached trace work. |
| 4 | 0.196984 | 0.872074 | 0.913845 | CPU multicore | 1.000x | CPU remained best; GPU launch and transfer overhead still outweighed uncached trace work. |
| 20 | 0.891387 | 0.952375 | 0.956899 | CPU multicore | 1.000x | CPU remained best; GPU launch and transfer overhead still outweighed uncached trace work. |
| 32 | 1.425591 | 0.962983 | 0.963698 | GPU trace-parallel | 1.480x | GPU beat the CPU once uncached trace parallelism outweighed dispatch overhead. |
