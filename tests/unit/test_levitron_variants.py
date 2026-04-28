import importlib.util
import math
import sys
from dataclasses import dataclass
from pathlib import Path
from statistics import mean

import pytest

from magnetic_sandbox.solver.dynamics import step_dynamics_reference
from magnetic_sandbox.solver.native_dynamics import NativeMagSimCore, NativeMagneticDynamicsBackend


_SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
_VARIANT_SCRIPT_PATHS = (
    _SCRIPTS_DIR / "create_levitron_variant_axial_cap.py",
    _SCRIPTS_DIR / "create_levitron_variant_side_cage.py",
    _SCRIPTS_DIR / "create_levitron_variant_hybrid_bowl.py",
)

_EARLY_WINDOW = (0.20, 0.40)
_LATE_WINDOW = (0.60, 0.80)


@dataclass(frozen=True)
class _WindowStats:
    avg: float
    amplitude: float
    peak: float
    trough: float


@dataclass(frozen=True)
class _GrowthLimits:
    max_radius_mean_growth: float
    max_radius_peak_growth: float
    max_tilt_mean_growth_degrees: float
    max_tilt_peak_growth_degrees: float
    max_height_mean_drop: float


@dataclass(frozen=True)
class _RunMetrics:
    completed_steps: int
    escaped: bool
    max_radius: float
    min_height: float
    max_height: float
    max_tilt_degrees: float
    early_radius: _WindowStats
    late_radius: _WindowStats
    early_tilt: _WindowStats
    late_tilt: _WindowStats
    early_height: _WindowStats
    late_height: _WindowStats


_GROWTH_LIMITS_BY_DESCRIPTOR = {
    "axial_cap": _GrowthLimits(
        max_radius_mean_growth=0.09,
        max_radius_peak_growth=0.14,
        max_tilt_mean_growth_degrees=3.2,
        max_tilt_peak_growth_degrees=3.7,
        max_height_mean_drop=0.05,
    ),
    "side_cage": _GrowthLimits(
        max_radius_mean_growth=0.09,
        max_radius_peak_growth=0.18,
        max_tilt_mean_growth_degrees=4.0,
        max_tilt_peak_growth_degrees=4.9,
        max_height_mean_drop=0.09,
    ),
    "hybrid_bowl": _GrowthLimits(
        max_radius_mean_growth=0.08,
        max_radius_peak_growth=0.20,
        max_tilt_mean_growth_degrees=3.9,
        max_tilt_peak_growth_degrees=5.1,
        max_height_mean_drop=0.08,
    ),
}


def _load_variant_module(path: Path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _window_stats(samples: list[float], start_fraction: float, end_fraction: float) -> _WindowStats:
    count = len(samples)
    start_index = int(count * start_fraction)
    end_index = max(start_index + 1, int(count * end_fraction))
    window = samples[start_index:end_index]
    assert window, "validation window must contain at least one sample"
    return _WindowStats(
        avg=mean(window),
        amplitude=max(window) - min(window),
        peak=max(window),
        trough=min(window),
    )


def _simulate_variant_run(module, preset, backend: NativeMagneticDynamicsBackend) -> _RunMetrics:
    active = module.build_variant_bodies(preset, perturb_top=True)
    force_scale = module.balanced_force_scale(preset, backend=backend)
    options = module.variant_dynamics_options(preset, force_scale=force_scale, backend=backend)
    radii: list[float] = []
    heights: list[float] = []
    tilts: list[float] = []
    max_radius = 0.0
    min_height = float("inf")
    max_height = float("-inf")
    max_tilt_degrees = 0.0
    escaped = False

    for _step_index in range(preset.validation_steps):
        if hasattr(backend, "step_bodies"):
            active = backend.step_bodies(active, options)
        else:
            active = step_dynamics_reference(active, options, backend=backend)
        top = active[-1]
        radius = math.hypot(top.position[0], top.position[1])
        tilt_degrees = module._tilt_from_down_axis_degrees(top.dipole_moment)
        radii.append(radius)
        heights.append(top.position[2])
        tilts.append(tilt_degrees)
        max_radius = max(max_radius, radius)
        min_height = min(min_height, top.position[2])
        max_height = max(max_height, top.position[2])
        max_tilt_degrees = max(max_tilt_degrees, tilt_degrees)
        if module._has_escaped(preset, top, radius):
            escaped = True
            break

    return _RunMetrics(
        completed_steps=len(radii),
        escaped=escaped,
        max_radius=max_radius,
        min_height=min_height,
        max_height=max_height,
        max_tilt_degrees=max_tilt_degrees,
        early_radius=_window_stats(radii, *_EARLY_WINDOW),
        late_radius=_window_stats(radii, *_LATE_WINDOW),
        early_tilt=_window_stats(tilts, *_EARLY_WINDOW),
        late_tilt=_window_stats(tilts, *_LATE_WINDOW),
        early_height=_window_stats(heights, *_EARLY_WINDOW),
        late_height=_window_stats(heights, *_LATE_WINDOW),
    )


@pytest.mark.parametrize("script_path", _VARIANT_SCRIPT_PATHS)
def test_levitron_variant_stays_trapped_without_late_window_growth(script_path: Path) -> None:
    status = NativeMagSimCore.status()
    if not status.available or not status.bullet_available:
        pytest.skip(f"Native Bullet dynamics unavailable: {status.reason}")

    module = _load_variant_module(script_path)
    preset = module.PRESET
    limits = _GROWTH_LIMITS_BY_DESCRIPTOR[preset.descriptor]
    metrics = _simulate_variant_run(module, preset, backend=NativeMagneticDynamicsBackend())

    assert not metrics.escaped
    assert metrics.completed_steps == preset.validation_steps
    assert metrics.max_radius < preset.validation_radius_limit
    assert metrics.late_height.trough > preset.validation_min_height
    assert metrics.late_height.peak < preset.validation_max_height
    assert metrics.late_tilt.peak < preset.validation_max_tilt_degrees
    assert metrics.late_radius.avg - metrics.early_radius.avg < limits.max_radius_mean_growth
    assert metrics.late_radius.peak - metrics.early_radius.peak < limits.max_radius_peak_growth
    assert metrics.late_tilt.avg - metrics.early_tilt.avg < limits.max_tilt_mean_growth_degrees
    assert metrics.late_tilt.peak - metrics.early_tilt.peak < limits.max_tilt_peak_growth_degrees
    assert metrics.early_height.avg - metrics.late_height.avg < limits.max_height_mean_drop
