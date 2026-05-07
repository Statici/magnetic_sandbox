"""Pure helpers for diagnostic overlay geometry.

These helpers stay Blender-independent so the curved rotation diagnostics can be
unit-tested without importing ``bpy``.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .solver.math import Vec3, add, cross, dot, length, normalize, scale


@dataclass(frozen=True)
class RotationArcGeometry:
    """Polyline and tangent data for one curved rotation arrow."""

    points: tuple[Vec3, ...]
    tangent_direction: Vec3


def build_rotation_arc(
    center: Vec3,
    axis_vector: Vec3,
    reference_vector: Vec3,
    *,
    size: Vec3,
    scale_value: float,
    sweep_degrees: float = 250.0,
    point_count: int = 24,
) -> RotationArcGeometry | None:
    """Build a rotation arc whose arrowhead ends at the current reference arm.

    The arc is anchored so the final tangent follows the right-hand-rule motion
    of ``reference_vector`` about ``axis_vector``. That makes the overlay match
    the magnet's visible near-step reorientation much better than an arbitrary
    world-space phase around the same axis.
    """

    axis_length = length(axis_vector)
    if axis_length <= 1.0e-12 or scale_value <= 0.0 or point_count < 2:
        return None
    axis = normalize(axis_vector)
    reference_direction = _project_reference_direction(axis, reference_vector)
    if length(reference_direction) <= 1.0e-12:
        reference_direction, tangent_direction = _orthonormal_basis(axis)
    else:
        tangent_direction = normalize(cross(axis, reference_direction))
        if length(tangent_direction) <= 1.0e-12:
            reference_direction, tangent_direction = _orthonormal_basis(axis)
    base_radius = max(max(size) * 0.35, 1.0e-6)
    radius = base_radius + axis_length * float(scale_value)
    sweep = math.radians(float(sweep_degrees))
    arc_points = tuple(
        add(
            center,
            scale(
                add(
                    scale(reference_direction, math.cos(angle)),
                    scale(tangent_direction, math.sin(angle)),
                ),
                radius,
            ),
        )
        for angle in _arc_angles(point_count, sweep)
    )
    return RotationArcGeometry(points=arc_points, tangent_direction=tangent_direction)


def _arc_angles(point_count: int, sweep: float) -> tuple[float, ...]:
    return tuple(
        -sweep + (sweep * float(index) / float(point_count - 1))
        for index in range(point_count)
    )


def _project_reference_direction(axis: Vec3, reference_vector: Vec3) -> Vec3:
    projection = add(reference_vector, scale(axis, -dot(reference_vector, axis)))
    projection_length = length(projection)
    if projection_length <= 1.0e-12:
        return (0.0, 0.0, 0.0)
    return scale(projection, 1.0 / projection_length)


def _orthonormal_basis(axis: Vec3) -> tuple[Vec3, Vec3]:
    helper = (0.0, 0.0, 1.0) if abs(axis[2]) < 0.9 else (1.0, 0.0, 0.0)
    basis_a = normalize(cross(axis, helper))
    if length(basis_a) <= 1.0e-12:
        basis_a = (1.0, 0.0, 0.0)
    basis_b = normalize(cross(axis, basis_a))
    return basis_a, basis_b


__all__ = ["RotationArcGeometry", "build_rotation_arc"]
