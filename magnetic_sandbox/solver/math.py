"""Small vector-math helpers for the solver package.

The solver intentionally avoids depending on NumPy or Blender math types right
now. Keeping these helpers tiny and explicit makes the core logic portable and
easy to unit test.
"""

from __future__ import annotations

import math

Vec3 = tuple[float, float, float]


def add(a: Vec3, b: Vec3) -> Vec3:
    """Return ``a + b``."""
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def subtract(a: Vec3, b: Vec3) -> Vec3:
    """Return ``a - b``."""
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def scale(v: Vec3, factor: float) -> Vec3:
    """Return ``v`` scaled by ``factor``."""
    return (v[0] * factor, v[1] * factor, v[2] * factor)


def cross(a: Vec3, b: Vec3) -> Vec3:
    """Return the 3D cross product ``a x b``."""
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def dot(a: Vec3, b: Vec3) -> float:
    """Return the 3D dot product."""
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def length_squared(v: Vec3) -> float:
    """Return the squared magnitude of ``v``."""
    return dot(v, v)


def length(v: Vec3) -> float:
    """Return the magnitude of ``v``."""
    return math.sqrt(length_squared(v))


def normalize(v: Vec3, eps: float = 1.0e-12) -> Vec3:
    """Return a unit-length copy of ``v`` or the zero vector if too small."""
    magnitude = length(v)
    if magnitude <= eps:
        return (0.0, 0.0, 0.0)

    return scale(v, 1.0 / magnitude)
