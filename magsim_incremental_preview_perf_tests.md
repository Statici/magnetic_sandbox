# Magnetic Sandbox Incremental Preview Cache Performance Tests

## Configuration

- Magnet count: 8
- Base total seeds: 192
- Reduced total seeds: 144
- Almost-base total seeds: 191
- Base max steps: 72
- Short max steps: 48
- Measured runs per case: 3

| Case | Median Runtime (s) | Visible Lines | Traced Seeds | Reused Traces | Backend Requests |
| --- | ---: | ---: | ---: | ---: | ---: |
| cold_build | 0.528319 | 192 | 192 | 0 | 1 |
| cache_hit | 0.001271 | 192 | 0 | 192 | 0 |
| max_steps_reduce | 0.004164 | 192 | 0 | 192 | 0 |
| max_steps_increase | 0.176479 | 192 | 192 | 192 | 1 |
| single_seed_increase | 0.005355 | 192 | 1 | 191 | 1 |
| seed_count_increase | 0.134273 | 192 | 48 | 144 | 1 |