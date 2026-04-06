"""Field-line / streamline integration helpers."""

from __future__ import annotations

from collections.abc import Callable

from .math import Vec3, add, length, normalize, scale
from .models import FieldLineSettings, IntegratorMode

FieldSampler = Callable[[Vec3], Vec3]


def trace_field_line(
    seed: Vec3,
    sample_field: FieldSampler,
    settings: FieldLineSettings,
    direction: int = 1,
) -> list[Vec3]:
    """Trace a single half-streamline from a seed point."""
    sign = 1.0 if direction >= 0 else -1.0
    points = [seed]
    point = seed

    for _ in range(settings.max_steps):
        field = sample_field(point)
        if length(field) < settings.min_field_strength:
            break

        if settings.integrator == IntegratorMode.RK2:
            midpoint = add(point, scale(normalize(field), 0.5 * settings.step_size * sign))
            midpoint_field = sample_field(midpoint)
            if length(midpoint_field) < settings.min_field_strength:
                break
            direction_vector = normalize(midpoint_field)
        else:
            direction_vector = normalize(field)

        point = add(point, scale(direction_vector, settings.step_size * sign))
        points.append(point)

    return points


def trace_bidirectional_field_line(
    seed: Vec3,
    sample_field: FieldSampler,
    settings: FieldLineSettings,
) -> list[Vec3]:
    """Trace both directions from a seed and return a single stitched polyline."""
    backward = trace_field_line(seed, sample_field, settings, direction=-1)
    forward = trace_field_line(seed, sample_field, settings, direction=1)
    return list(reversed(backward[1:])) + forward
