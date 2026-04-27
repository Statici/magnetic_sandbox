from magnetic_sandbox.simulation_playback import schedule_live_simulation_tick


def test_live_simulation_tick_accumulates_substep_time() -> None:
    tick = schedule_live_simulation_tick(
        accumulated_seconds=0.0,
        elapsed_real_seconds=1.0 / 240.0,
        speed_multiplier=1.0,
        fixed_timestep=1.0 / 120.0,
        max_steps_per_tick=64,
    )

    assert tick.step_count == 0
    assert tick.accumulated_seconds == 1.0 / 240.0
    assert tick.dropped_seconds == 0.0


def test_live_simulation_tick_scales_elapsed_time_by_speed() -> None:
    tick = schedule_live_simulation_tick(
        accumulated_seconds=0.0,
        elapsed_real_seconds=1.0 / 60.0,
        speed_multiplier=2.0,
        fixed_timestep=1.0 / 120.0,
        max_steps_per_tick=64,
    )

    assert tick.step_count == 4
    assert tick.accumulated_seconds == 0.0


def test_live_simulation_tick_caps_catchup_work() -> None:
    tick = schedule_live_simulation_tick(
        accumulated_seconds=0.0,
        elapsed_real_seconds=1.0,
        speed_multiplier=100.0,
        fixed_timestep=1.0 / 120.0,
        max_steps_per_tick=64,
    )

    assert tick.step_count == 64
    assert tick.accumulated_seconds == 0.0
    assert tick.dropped_seconds > 0.0
