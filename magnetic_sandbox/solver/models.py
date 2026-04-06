"""Solver-facing data models."""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum

from .math import Vec3, scale

Mat3 = tuple[Vec3, Vec3, Vec3]


class MagnetShape(str, Enum):
    """Analytic magnet shapes currently planned for v1."""

    CUBOID = "CUBOID"
    CYLINDER = "CYLINDER"


class IntegratorMode(str, Enum):
    """Supported field-line integration modes."""

    EULER = "EULER"
    RK2 = "RK2"


def identity_matrix() -> Mat3:
    """Return a 3x3 identity matrix."""
    return (
        (1.0, 0.0, 0.0),
        (0.0, 1.0, 0.0),
        (0.0, 0.0, 1.0),
    )


@dataclass(frozen=True)
class MagnetSource:
    """A solver-facing magnet source built from Blender scene data."""

    name: str
    shape: MagnetShape
    position: Vec3
    size: Vec3
    orientation: Mat3
    magnetization_axis: Vec3
    magnetization_strength: float

    def estimated_volume(self) -> float:
        """Estimate volume from the object's analytic primitive dimensions."""
        if self.shape == MagnetShape.CYLINDER:
            radius_x = max(self.size[0] * 0.5, 0.0)
            radius_y = max(self.size[1] * 0.5, 0.0)
            height = max(self.size[2], 0.0)
            return math.pi * radius_x * radius_y * height

        return max(self.size[0], 0.0) * max(self.size[1], 0.0) * max(self.size[2], 0.0)

    def estimated_dipole_moment(self) -> Vec3:
        """Approximate the total dipole moment from uniform magnetization."""
        return scale(self.magnetization_axis, self.magnetization_strength * self.estimated_volume())


@dataclass(frozen=True)
class FieldLineSettings:
    """Integrator settings shared across field-line tracing."""

    step_size: float = 0.25
    max_steps: int = 96
    min_field_strength: float = 1.0e-6
    integrator: IntegratorMode = IntegratorMode.RK2
