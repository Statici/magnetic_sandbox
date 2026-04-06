"""Helpers for building a direct-evaluation field-line preview.

This module answers the question: "Given a set of magnet sources and some trace
settings, what line segments should we draw in the viewport right now?"

The current strategy is intentionally straightforward:

1. distribute seed points near each source's positive pole
2. sample the aggregate dipole field directly at each integration step
3. stop traces early when they hit heuristic sinks near negative poles
4. trace one forward streamline from each seed
5. flatten the result into GPU-friendly coordinates and line indices

This is a useful prototype path, but it is also the place where we expect to
revisit performance and clutter behavior later.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from itertools import cycle

from .dipole import aggregate_dipole_field_at_point
from .field_lines import TraceSegmentTerminator, trace_field_line
from .math import Vec3, add, cross, dot, length, normalize, scale, subtract
from .models import FieldLineSettings, MagnetSource


@dataclass(frozen=True)
class FieldLinePreviewGeometry:
    """GPU-friendly line geometry generated from traced field lines.

    ``coords`` and ``indices`` are shaped to match what Blender's
    ``batch_for_shader`` helper expects for line drawing.
    """

    coords: tuple[Vec3, ...]
    indices: tuple[tuple[int, int], ...]
    line_count: int
    seed_count: int


@dataclass(frozen=True)
class FieldLinePreviewParameters:
    """Heuristic controls for seed and sink placement in the preview.

    These values are not physical constants. They are viewport-oriented tuning
    knobs that control where lines start and where they are allowed to end.
    """

    seed_offset_scale: float = 0.35
    seed_ring_radius_scale: float = 0.18
    sink_offset_scale: float = 0.35
    sink_radius_scale: float = 0.35
    sink_min_step_scale: float = 1.10


@dataclass(frozen=True)
class FieldLineSink:
    """A spherical sink used to terminate field lines near a magnet pole.

    The sink position and radius are heuristic. They are meant to reduce long,
    cluttered loops in the preview rather than define an exact physical
    boundary.
    """

    center: Vec3
    radius: float
    source_name: str


def build_field_line_preview_geometry(
    sources: list[MagnetSource],
    total_seed_count: int,
    settings: FieldLineSettings,
    preview_parameters: FieldLinePreviewParameters | None = None,
) -> FieldLinePreviewGeometry:
    """Generate direct-sampled field-line preview geometry.

    The preview currently evaluates every source for every traced sample. That
    makes the implementation easy to understand, but it also means performance
    degrades with both source count and trace density even after sink-based
    early termination.
    """
    if not sources or total_seed_count <= 0:
        return FieldLinePreviewGeometry(coords=(), indices=(), line_count=0, seed_count=0)

    preview_parameters = preview_parameters or FieldLinePreviewParameters()

    # The soften radius is a simple guard against singularities at the source.
    # Tying it loosely to source size makes it scale more naturally across very
    # small and very large magnets.
    soften_radius = max(max(source.size) for source in sources) * 0.05
    soften_radius = max(soften_radius, 1.0e-4)
    sample_field = lambda point: aggregate_dipole_field_at_point(point, sources, soften_radius=soften_radius)
    sink_terminator = build_sink_terminator(
        build_negative_pole_sinks(
            sources,
            step_size=settings.step_size,
            offset_scale=preview_parameters.sink_offset_scale,
            radius_scale=preview_parameters.sink_radius_scale,
            min_step_scale=preview_parameters.sink_min_step_scale,
        )
    )

    coords: list[Vec3] = []
    indices: list[tuple[int, int]] = []
    line_count = 0
    seed_count = 0

    for source, seed_budget in zip(sources, _allocate_seed_counts(len(sources), total_seed_count), strict=True):
        for seed in build_positive_pole_seeds(
            source,
            seed_budget,
            offset_scale=preview_parameters.seed_offset_scale,
            ring_radius_scale=preview_parameters.seed_ring_radius_scale,
        ):
            # We currently trace only one direction away from the positive pole.
            # This keeps the preview simple, but it also contributes to the
            # current "seed placement matters a lot" behavior for wide scenes.
            polyline = trace_field_line(
                seed,
                sample_field,
                settings,
                direction=1,
                segment_terminator=sink_terminator,
            )
            if len(polyline) < 2:
                continue

            seed_count += 1
            base_index = len(coords)
            coords.extend(polyline)
            indices.extend(
                (base_index + point_index, base_index + point_index + 1)
                for point_index in range(len(polyline) - 1)
            )
            line_count += 1

    return FieldLinePreviewGeometry(
        coords=tuple(coords),
        indices=tuple(indices),
        line_count=line_count,
        seed_count=seed_count,
    )


def build_positive_pole_seeds(
    source: MagnetSource,
    seed_count: int,
    offset_scale: float = 0.35,
    ring_radius_scale: float = 0.18,
) -> list[Vec3]:
    """Distribute seed points in a ring around the source's positive pole.

    The offset keeps seeds away from the singular center of the dipole field.
    The ring shape is a simple first guess; smarter seeding will likely be one
    of the next quality improvements.
    """
    if seed_count <= 0:
        return []

    axis = normalize(source.magnetization_axis)
    if length(axis) <= 1.0e-9:
        axis = (0.0, 0.0, 1.0)

    largest_extent = max(source.size)
    ring_radius = ring_radius_scale * max(min(source.size), 1.0e-4)
    pole_center = add(source.position, scale(axis, offset_scale * largest_extent))

    tangent, bitangent = orthonormal_basis(axis)
    seeds: list[Vec3] = []

    for index in range(seed_count):
        angle = math.tau * index / seed_count
        ring_offset = add(
            scale(tangent, math.cos(angle) * ring_radius),
            scale(bitangent, math.sin(angle) * ring_radius),
        )
        seeds.append(add(pole_center, ring_offset))

    return seeds


def build_negative_pole_sinks(
    sources: list[MagnetSource],
    step_size: float,
    offset_scale: float = 0.35,
    radius_scale: float = 0.35,
    min_step_scale: float = 1.10,
) -> list[FieldLineSink]:
    """Build heuristic sink spheres near each source's negative pole.

    The sink size is tied both to source size and step size. That keeps sinks
    large enough to be hit by traced segments without making them so large that
    lines terminate far away from the magnet.
    """
    sinks: list[FieldLineSink] = []

    for source in sources:
        axis = normalize(source.magnetization_axis)
        if length(axis) <= 1.0e-9:
            axis = (0.0, 0.0, 1.0)

        largest_extent = max(source.size)
        smallest_extent = max(min(source.size), 1.0e-4)
        sink_center = add(source.position, scale(axis, -(offset_scale * largest_extent)))
        sink_radius = max(radius_scale * smallest_extent, step_size * min_step_scale)
        sinks.append(FieldLineSink(center=sink_center, radius=sink_radius, source_name=source.name))

    return sinks


def build_sink_terminator(sinks: list[FieldLineSink]) -> TraceSegmentTerminator | None:
    """Return a segment terminator that stops lines when they enter a sink.

    The returned callback tests the traced segment against every sink and, when
    a hit occurs, returns the earliest hit point along that segment so the line
    ends cleanly at the sink boundary.
    """
    if not sinks:
        return None

    def terminate(start: Vec3, end: Vec3) -> Vec3 | None:
        earliest_hit_t: float | None = None
        earliest_hit_point: Vec3 | None = None

        for sink in sinks:
            hit = _segment_sphere_intersection(start, end, sink.center, sink.radius)
            if hit is None:
                continue

            hit_t, hit_point = hit
            if earliest_hit_t is None or hit_t < earliest_hit_t:
                earliest_hit_t = hit_t
                earliest_hit_point = hit_point

        return earliest_hit_point

    return terminate


def orthonormal_basis(axis: Vec3) -> tuple[Vec3, Vec3]:
    """Return two unit vectors perpendicular to the given unit axis.

    This is used to build the local ring plane for seed placement.
    """
    reference = (0.0, 0.0, 1.0)
    if abs(axis[2]) > 0.9:
        reference = (0.0, 1.0, 0.0)

    tangent = normalize(cross(axis, reference))
    if length(tangent) <= 1.0e-9:
        tangent = (1.0, 0.0, 0.0)

    bitangent = normalize(cross(axis, tangent))
    return tangent, bitangent


def _allocate_seed_counts(source_count: int, total_seed_count: int) -> list[int]:
    """Distribute the total seed budget evenly across all sources."""
    if source_count <= 0 or total_seed_count <= 0:
        return []

    counts = [total_seed_count // source_count] * source_count
    remainder_indices = cycle(range(source_count))
    for _ in range(total_seed_count % source_count):
        counts[next(remainder_indices)] += 1

    return counts


def _segment_sphere_intersection(
    start: Vec3,
    end: Vec3,
    center: Vec3,
    radius: float,
) -> tuple[float, Vec3] | None:
    """Return the first intersection between a line segment and a sphere.

    The returned ``t`` value is normalized to the segment range ``[0, 1]`` and
    is mainly used so the caller can choose the earliest hit across many sinks.
    """
    direction = subtract(end, start)
    offset = subtract(start, center)
    a = dot(direction, direction)
    if a <= 1.0e-12:
        return None

    b = 2.0 * dot(offset, direction)
    c = dot(offset, offset) - radius * radius
    discriminant = b * b - 4.0 * a * c
    if discriminant < 0.0:
        return None

    sqrt_discriminant = math.sqrt(discriminant)
    candidates = [
        (-b - sqrt_discriminant) / (2.0 * a),
        (-b + sqrt_discriminant) / (2.0 * a),
    ]
    valid_candidates = [candidate for candidate in candidates if 0.0 <= candidate <= 1.0]
    if not valid_candidates:
        return None

    hit_t = min(valid_candidates)
    hit_point = add(start, scale(direction, hit_t))
    return hit_t, hit_point
