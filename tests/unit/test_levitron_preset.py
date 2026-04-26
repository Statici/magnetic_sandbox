import importlib.util
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from magnetic_sandbox.solver.dynamics import evaluate_force_torque
from magnetic_sandbox.solver.native_dynamics import NativeMagSimCore, NativeMagneticDynamicsBackend


_SCRIPT_PATH = Path(__file__).resolve().parents[2] / "scripts" / "create_levitron_scene.py"
_SPEC = importlib.util.spec_from_file_location("create_levitron_scene", _SCRIPT_PATH)
assert _SPEC is not None and _SPEC.loader is not None
levitron_scene = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = levitron_scene
_SPEC.loader.exec_module(levitron_scene)


def test_levitron_preset_balances_gravity_at_hover_height() -> None:
    preset = levitron_scene.PRESET
    force_scale = levitron_scene.balanced_force_scale(preset)
    options = levitron_scene.levitron_dynamics_options(preset, force_scale=force_scale)
    bodies = levitron_scene.build_levitron_bodies(preset, perturb_top=False)

    result = evaluate_force_torque(bodies, options, include_gravity=True)[-1]

    assert abs(result.force[0]) < 1.0e-12
    assert abs(result.force[1]) < 1.0e-12
    assert abs(result.force[2]) < 1.0e-12
    assert result.pair_count == preset.ring_count


def test_levitron_preset_stays_near_hover_in_native_bullet_stepper() -> None:
    status = NativeMagSimCore.status()
    if not status.available or not status.bullet_available:
        pytest.skip(f"Native Bullet dynamics unavailable: {status.reason}")

    summary = levitron_scene.simulate_levitron_preset(
        levitron_scene.PRESET,
        seconds=2.0,
        backend=NativeMagneticDynamicsBackend(),
    )

    assert summary.max_radius < 0.5
    assert 8.8 < summary.min_height < 9.2
    assert 8.9 < summary.max_height < 9.2
    assert summary.max_tilt_degrees < 8.0


def test_levitron_preset_tolerates_small_native_perturbation() -> None:
    status = NativeMagSimCore.status()
    if not status.available or not status.bullet_available:
        pytest.skip(f"Native Bullet dynamics unavailable: {status.reason}")

    perturbed = replace(
        levitron_scene.PRESET,
        top_initial_offset=(0.01, 0.005, 0.005),
    )
    summary = levitron_scene.simulate_levitron_preset(
        perturbed,
        seconds=1000.0 / 240.0,
        backend=NativeMagneticDynamicsBackend(),
    )

    assert summary.max_radius < 0.08
    assert 8.95 < summary.min_height < 9.05
    assert summary.max_tilt_degrees < 3.0
