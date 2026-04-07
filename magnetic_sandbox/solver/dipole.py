"""Point-dipole helper functions for previews and tests.

This is the current field model used by the first viewport preview. It is fast
and simple, but it is only an approximation for finite magnets, especially in
the near field.
"""

from __future__ import annotations

from collections.abc import Iterable
from math import sqrt

from .math import Vec3, add, dot, scale, subtract
from .models import MagnetSource

MU0_OVER_4PI = 1.0e-7


def dipole_field_at_point(
    point: Vec3,
    source: MagnetSource,
    soften_radius: float = 1.0e-6,
) -> Vec3:
    """Evaluate the magnetic field of a dipole approximation at a point.

    ``soften_radius`` prevents the field from exploding to infinity near the
    source center. This keeps tracing numerically stable for preview purposes.
    """
    moment = source.estimated_dipole_moment()
    offset = subtract(point, source.position)
    radius_squared = max(dot(offset, offset), soften_radius * soften_radius)
    radius = sqrt(radius_squared)
    radius_hat = scale(offset, 1.0 / radius)

    projection = dot(moment, radius_hat)
    leading_term = scale(radius_hat, 3.0 * projection)
    numerator = subtract(leading_term, moment)

    return scale(numerator, MU0_OVER_4PI / (radius**3))


def aggregate_dipole_field_at_point(
    point: Vec3,
    sources: Iterable[MagnetSource],
    soften_radius: float = 1.0e-6,
) -> Vec3:
    """Sum the dipole contribution from multiple sources."""
    total = (0.0, 0.0, 0.0)

    for source in sources:
        total = add(total, dipole_field_at_point(point, source, soften_radius=soften_radius))

    return total


def aggregate_dipole_field_at_points(
    points: Iterable[Vec3],
    sources: Iterable[MagnetSource],
    soften_radius: float = 1.0e-6,
) -> tuple[Vec3, ...]:
    """Return aggregate dipole-field samples for many points.

    This is the reference batched implementation used by the backend seam. It
    is intentionally simple and still single-threaded, but it defines the
    ordered batched behavior that accelerated backends should match.
    """
    sources = tuple(sources)
    return tuple(
        aggregate_dipole_field_at_point(point, sources, soften_radius=soften_radius)
        for point in points
    )
