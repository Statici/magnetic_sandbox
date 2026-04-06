"""Small vector-math helpers for the solver package."""

from __future__ import annotations

import math

Vec3 = tuple[float, float, float]


def add(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def subtract(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def scale(v: Vec3, factor: float) -> Vec3:
    return (v[0] * factor, v[1] * factor, v[2] * factor)


def cross(a: Vec3, b: Vec3) -> Vec3:
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def dot(a: Vec3, b: Vec3) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def length_squared(v: Vec3) -> float:
    return dot(v, v)


def length(v: Vec3) -> float:
    return math.sqrt(length_squared(v))


def normalize(v: Vec3, eps: float = 1.0e-12) -> Vec3:
    magnitude = length(v)
    if magnitude <= eps:
        return (0.0, 0.0, 0.0)

    return scale(v, 1.0 / magnitude)
