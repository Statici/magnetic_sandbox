"""Convert Blender scene data into solver-friendly source models.

The solver package should not need to know anything about Blender objects or
Blender property groups. This module is the translation layer between those two
worlds.
"""

from __future__ import annotations

from mathutils import Vector

from .solver.math import normalize
from .solver.models import MagnetShape, MagnetSource

_AXIS_TO_VECTOR = {
    "POS_X": (1.0, 0.0, 0.0),
    "NEG_X": (-1.0, 0.0, 0.0),
    "POS_Y": (0.0, 1.0, 0.0),
    "NEG_Y": (0.0, -1.0, 0.0),
    "POS_Z": (0.0, 0.0, 1.0),
    "NEG_Z": (0.0, 0.0, -1.0),
}

_SHAPE_LOOKUP = {
    "CUBOID": MagnetShape.CUBOID,
    "CYLINDER": MagnetShape.CYLINDER,
}


def iter_scene_magnet_sources(scene) -> list[MagnetSource]:
    """Collect every tagged magnet in the current scene."""
    sources: list[MagnetSource] = []

    for obj in scene.objects:
        magnet_props = getattr(obj, "magnetic_sandbox", None)
        if magnet_props is None or not magnet_props.is_source:
            continue

        sources.append(magnet_source_from_object(obj))

    return sources


def magnet_source_from_object(obj) -> MagnetSource:
    """Build a solver-facing magnetic source from a Blender object.

    The current mapping is deliberately straightforward:

    - object location becomes source position
    - object dimensions become primitive size
    - object rotation maps the chosen local magnetization axis into world space
    - Blender-side magnetic properties become solver-side source metadata
    """
    magnet_props = obj.magnetic_sandbox
    orientation_matrix = obj.matrix_world.to_quaternion().to_matrix()
    axis_world = orientation_matrix @ Vector(_AXIS_TO_VECTOR[magnet_props.magnetization_axis])

    return MagnetSource(
        name=obj.name,
        shape=_SHAPE_LOOKUP[magnet_props.shape],
        position=_vector_to_tuple(obj.matrix_world.translation),
        # A tiny minimum size avoids zero-volume edge cases when users flatten
        # or collapse an object in Blender.
        size=tuple(max(abs(component), 1.0e-6) for component in obj.dimensions),
        orientation=tuple(_vector_to_tuple(row) for row in orientation_matrix),
        magnetization_axis=normalize(_vector_to_tuple(axis_world)),
        magnetization_strength=float(magnet_props.magnetization_strength),
    )


def _vector_to_tuple(value) -> tuple[float, float, float]:
    return (float(value[0]), float(value[1]), float(value[2]))
