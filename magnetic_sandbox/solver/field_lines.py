"""Field-line / streamline integration helpers.

The functions here know how to *follow* a field once a sampler is provided.
They do not know where the field comes from. That separation lets the same
tracing code work with direct sampling, cached grids, or future native backends.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum

from .math import Vec3, add, length, normalize, scale
from .models import FieldLineSettings, IntegratorMode

FieldSampler = Callable[[Vec3], Vec3]
TraceSegmentTerminator = Callable[[Vec3, Vec3], Vec3 | None]


class FieldLineTraceStopReason(str, Enum):
    """Why a trace stopped after its most recent step."""

    MAX_STEPS = "MAX_STEPS"
    WEAK_FIELD = "WEAK_FIELD"
    SINK = "SINK"


@dataclass(frozen=True)
class DetailedFieldLineTrace:
    """Detailed trace output with both raw and sink-clipped points.

    ``raw_points`` always stores the full integration step endpoints, including
    the last unclipped endpoint of a segment that hit a sink. ``visible_points``
    mirrors what users should actually see for the current sink setup.
    """

    raw_points: tuple[Vec3, ...]
    visible_points: tuple[Vec3, ...]
    stop_reason: FieldLineTraceStopReason

    @property
    def raw_step_count(self) -> int:
        """Return how many full integration steps were computed."""
        return max(0, len(self.raw_points) - 1)


def trace_field_line(
    seed: Vec3,
    sample_field: FieldSampler,
    settings: FieldLineSettings,
    direction: int = 1,
    segment_terminator: TraceSegmentTerminator | None = None,
) -> list[Vec3]:
    """Trace a single half-streamline and return the visible polyline."""
    return list(
        trace_field_line_detailed(
            seed,
            sample_field,
            settings,
            direction=direction,
            segment_terminator=segment_terminator,
        ).visible_points
    )


def trace_field_line_detailed(
    seed: Vec3,
    sample_field: FieldSampler,
    settings: FieldLineSettings,
    direction: int = 1,
    segment_terminator: TraceSegmentTerminator | None = None,
) -> DetailedFieldLineTrace:
    """Trace a single half-streamline from a seed point.

    The tracer walks in fixed-size steps along the local field direction. It
    stops when:

    - the maximum number of steps is reached
    - the sampled field becomes too weak
    - an optional segment terminator reports that the line reached a sink or
      other early-stop condition

    The tracer itself stays agnostic about *why* a line should stop early. That
    decision is delegated to ``segment_terminator`` so preview builders can
    provide sink logic without hard-coding it into the general integrator.
    """
    sign = 1.0 if direction >= 0 else -1.0
    raw_points = [seed]
    visible_points = [seed]
    point = seed

    for _ in range(settings.max_steps):
        field = sample_field(point)
        if length(field) < settings.min_field_strength:
            return DetailedFieldLineTrace(
                raw_points=tuple(raw_points),
                visible_points=tuple(visible_points),
                stop_reason=FieldLineTraceStopReason.WEAK_FIELD,
            )

        if settings.integrator == IntegratorMode.RK2:
            # RK2 samples the field at an estimated midpoint, which usually
            # gives smoother curves than plain Euler tracing for a small extra
            # cost.
            midpoint = add(point, scale(normalize(field), 0.5 * settings.step_size * sign))
            midpoint_field = sample_field(midpoint)
            if length(midpoint_field) < settings.min_field_strength:
                return DetailedFieldLineTrace(
                    raw_points=tuple(raw_points),
                    visible_points=tuple(visible_points),
                    stop_reason=FieldLineTraceStopReason.WEAK_FIELD,
                )
            direction_vector = normalize(midpoint_field)
        else:
            direction_vector = normalize(field)

        next_point = add(point, scale(direction_vector, settings.step_size * sign))
        raw_points.append(next_point)
        if segment_terminator is not None:
            terminated_point = segment_terminator(point, next_point)
            if terminated_point is not None:
                visible_points.append(terminated_point)
                return DetailedFieldLineTrace(
                    raw_points=tuple(raw_points),
                    visible_points=tuple(visible_points),
                    stop_reason=FieldLineTraceStopReason.SINK,
                )

        point = next_point
        visible_points.append(point)

    return DetailedFieldLineTrace(
        raw_points=tuple(raw_points),
        visible_points=tuple(visible_points),
        stop_reason=FieldLineTraceStopReason.MAX_STEPS,
    )


def trace_bidirectional_field_line(
    seed: Vec3,
    sample_field: FieldSampler,
    settings: FieldLineSettings,
    segment_terminator: TraceSegmentTerminator | None = None,
) -> list[Vec3]:
    """Trace both directions from a seed and return a single stitched polyline."""
    backward = trace_field_line(seed, sample_field, settings, direction=-1, segment_terminator=segment_terminator)
    forward = trace_field_line(seed, sample_field, settings, direction=1, segment_terminator=segment_terminator)
    return list(reversed(backward[1:])) + forward
