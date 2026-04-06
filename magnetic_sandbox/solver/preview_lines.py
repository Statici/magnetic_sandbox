"""Helpers for building a direct-evaluation field-line preview.

This module answers the question: "Given a set of magnet sources and some trace
settings, what line segments should we draw in the viewport right now?"

The current strategy is intentionally straightforward:

1. distribute seed points near each source's positive pole
   - seeds can be spread across multiple concentric rings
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
    Seed rings can be determined either by an explicit ring count or by a
    max-seeds-per-ring rule, depending on ``seed_ring_mode``.
    """

    seed_offset_scale: float = 0.35
    seed_radius_start_scale: float = 0.12
    seed_radius_end_scale: float = 0.24
    seed_ring_mode: str = "MAX_PER_RING"
    max_seeds_per_ring: int = 2
    seed_ring_count: int = 3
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
            radius_start_scale=preview_parameters.seed_radius_start_scale,
            radius_end_scale=preview_parameters.seed_radius_end_scale,
            ring_mode=preview_parameters.seed_ring_mode,
            max_seeds_per_ring=preview_parameters.max_seeds_per_ring,
            ring_count=preview_parameters.seed_ring_count,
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
    radius_start_scale: float = 0.12,
    radius_end_scale: float = 0.24,
    ring_mode: str = "MAX_PER_RING",
    max_seeds_per_ring: int = 2,
    ring_count: int = 3,
) -> list[Vec3]:
    """Distribute seed points in a ring around the source's positive pole.

    The offset keeps seeds away from the singular center of the dipole field.
    Seeds can be distributed across multiple concentric rings to keep larger
    seed counts more evenly spread without resorting to one very crowded ring.
    """
    if seed_count <= 0:
        return []

    axis = normalize(source.magnetization_axis)
    if length(axis) <= 1.0e-9:
        axis = (0.0, 0.0, 1.0)

    largest_extent = max(source.size)
    smallest_extent = max(min(source.size), 1.0e-4)
    pole_center = add(source.position, scale(axis, offset_scale * largest_extent))
    ring_radii = build_seed_ring_radii(
        seed_count,
        radius_start_scale=radius_start_scale,
        radius_end_scale=radius_end_scale,
        ring_mode=ring_mode,
        max_seeds_per_ring=max_seeds_per_ring,
        ring_count=ring_count,
    )
    ring_seed_counts = distribute_seeds_across_rings(
        seed_count,
        ring_count=len(ring_radii),
        max_seeds_per_ring=max_seeds_per_ring if ring_mode == "MAX_PER_RING" else None,
    )

    tangent, bitangent = orthonormal_basis(axis)
    seeds: list[Vec3] = []

    for ring_index, (ring_radius_scale, ring_seed_count) in enumerate(zip(ring_radii, ring_seed_counts, strict=True)):
        ring_radius = ring_radius_scale * smallest_extent
        phase = 0.0 if ring_seed_count <= 1 or ring_index % 2 == 0 else math.pi / ring_seed_count

        for seed_index in range(ring_seed_count):
            angle = phase + math.tau * seed_index / ring_seed_count
            ring_offset = add(
                scale(tangent, math.cos(angle) * ring_radius),
                scale(bitangent, math.sin(angle) * ring_radius),
            )
            seeds.append(add(pole_center, ring_offset))

    return seeds


def build_seed_ring_radii(
    seed_count: int,
    radius_start_scale: float = 0.12,
    radius_end_scale: float = 0.24,
    ring_mode: str = "MAX_PER_RING",
    max_seeds_per_ring: int = 2,
    ring_count: int = 3,
) -> list[float]:
    """Return evenly spaced seed-ring radii for the requested seed count.

    The logic is intentionally simple:

    - in ``MAX_PER_RING`` mode, 1 to 3 seeds share one midpoint ring
    - in ``MAX_PER_RING`` mode, larger counts add more rings based on the cap
    - in ``RING_COUNT`` mode, the requested ring count is used directly
    - ring radii are evenly spaced between the configured start and end values
    """
    if seed_count <= 0:
        return []

    if ring_mode == "RING_COUNT":
        resolved_ring_count = max(1, min(ring_count, seed_count))
    else:
        if seed_count <= 3:
            return [0.5 * (radius_start_scale + radius_end_scale)]

        resolved_ring_count = max(2, math.ceil(seed_count / max(max_seeds_per_ring, 1)))

    if resolved_ring_count == 1:
        return [0.5 * (radius_start_scale + radius_end_scale)]

    if resolved_ring_count == 2:
        return [radius_start_scale, radius_end_scale]

    return [
        radius_start_scale + (radius_end_scale - radius_start_scale) * ring_index / (resolved_ring_count - 1)
        for ring_index in range(resolved_ring_count)
    ]


def distribute_seeds_across_rings(
    seed_count: int,
    ring_count: int,
    max_seeds_per_ring: int | None = 2,
) -> list[int]:
    """Distribute seeds across rings while favoring a symmetric outer-to-inner fill.

    For more than one ring, the algorithm gives each ring one seed first and
    then adds the remaining seeds in an outer-to-inner order. With the default
    ``max_seeds_per_ring=2``, this naturally yields the desired behavior:

    - 4 seeds -> 2 on the start ring, 2 on the end ring
    - 5 seeds -> 2, 1, 2 across start/mid/end rings
    - 6 seeds -> 2, 2, 2 across start/mid/end rings
    """
    if ring_count <= 0 or seed_count <= 0:
        return []

    if ring_count == 1:
        return [seed_count]

    counts = [1] * ring_count
    remaining = seed_count - ring_count
    fill_order = build_ring_fill_order(ring_count)

    while remaining > 0:
        progress_made = False
        for ring_index in fill_order:
            if remaining <= 0:
                break

            if max_seeds_per_ring is not None and counts[ring_index] >= max_seeds_per_ring:
                continue

            counts[ring_index] += 1
            remaining -= 1
            progress_made = True

        if not progress_made:
            break

    return counts


def build_ring_fill_order(ring_count: int) -> list[int]:
    """Return a stable outer-to-inner order for filling seed rings.

    This order is used when extra seeds need to be assigned after each ring has
    received one initial seed.
    """
    order: list[int] = []
    low = 0
    high = ring_count - 1

    while low < high:
        order.extend((low, high))
        low += 1
        high -= 1

    if low == high:
        order.append(low)

    return order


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
