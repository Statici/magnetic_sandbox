"""Helpers for building a direct-evaluation field-line preview."""

from __future__ import annotations

import math
from dataclasses import dataclass
from itertools import cycle

from .dipole import aggregate_dipole_field_at_point
from .field_lines import trace_field_line
from .math import Vec3, add, cross, length, normalize, scale
from .models import FieldLineSettings, MagnetSource


@dataclass(frozen=True)
class FieldLinePreviewGeometry:
    """GPU-friendly line geometry generated from traced field lines."""

    coords: tuple[Vec3, ...]
    indices: tuple[tuple[int, int], ...]
    line_count: int
    seed_count: int


def build_field_line_preview_geometry(
    sources: list[MagnetSource],
    total_seed_count: int,
    settings: FieldLineSettings,
) -> FieldLinePreviewGeometry:
    """Generate direct-sampled field-line preview geometry."""
    if not sources or total_seed_count <= 0:
        return FieldLinePreviewGeometry(coords=(), indices=(), line_count=0, seed_count=0)

    soften_radius = max(max(source.size) for source in sources) * 0.05
    soften_radius = max(soften_radius, 1.0e-4)
    sample_field = lambda point: aggregate_dipole_field_at_point(point, sources, soften_radius=soften_radius)

    coords: list[Vec3] = []
    indices: list[tuple[int, int]] = []
    line_count = 0
    seed_count = 0

    for source, seed_budget in zip(sources, _allocate_seed_counts(len(sources), total_seed_count), strict=True):
        for seed in build_positive_pole_seeds(source, seed_budget):
            polyline = trace_field_line(seed, sample_field, settings, direction=1)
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


def build_positive_pole_seeds(source: MagnetSource, seed_count: int) -> list[Vec3]:
    """Distribute seed points in a ring around the source's positive pole."""
    if seed_count <= 0:
        return []

    axis = normalize(source.magnetization_axis)
    if length(axis) <= 1.0e-9:
        axis = (0.0, 0.0, 1.0)

    pole_offset = 0.30 * max(source.size)
    ring_radius = 0.18 * max(min(source.size), 1.0e-4)
    outward_bias = 0.05 * max(source.size)
    pole_center = add(source.position, scale(axis, pole_offset + outward_bias))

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


def orthonormal_basis(axis: Vec3) -> tuple[Vec3, Vec3]:
    """Return two unit vectors perpendicular to the given unit axis."""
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
