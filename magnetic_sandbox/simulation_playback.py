"""Helpers for live magnetic simulation playback scheduling."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class LiveSimulationTick:
    """Step count and accumulator state for one live playback timer tick."""

    step_count: int
    accumulated_seconds: float
    dropped_seconds: float


def schedule_live_simulation_tick(
    *,
    accumulated_seconds: float,
    elapsed_real_seconds: float,
    speed_multiplier: float,
    fixed_timestep: float,
    max_steps_per_tick: int,
) -> LiveSimulationTick:
    """Convert wall-clock time into a capped number of fixed simulation steps."""

    dt = max(float(fixed_timestep), 1.0e-9)
    cap = max(1, int(max_steps_per_tick))
    total = max(float(accumulated_seconds), 0.0)
    total += max(float(elapsed_real_seconds), 0.0) * max(float(speed_multiplier), 0.0)

    requested_steps = int(total / dt)
    step_count = min(requested_steps, cap)
    if requested_steps > cap:
        return LiveSimulationTick(
            step_count=step_count,
            accumulated_seconds=0.0,
            dropped_seconds=max(total - step_count * dt, 0.0),
        )

    return LiveSimulationTick(
        step_count=step_count,
        accumulated_seconds=max(total - step_count * dt, 0.0),
        dropped_seconds=0.0,
    )


__all__ = ["LiveSimulationTick", "schedule_live_simulation_tick"]
