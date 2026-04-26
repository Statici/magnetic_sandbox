"""Convert Blender scene data into solver-friendly source models.

The solver package should not need to know anything about Blender objects or
Blender property groups. This module is the translation layer between those two
worlds.
"""

from __future__ import annotations

from mathutils import Vector

from .properties import (
    ensure_magnet_field_line_settings_initialized,
    ensure_scene_field_line_settings_migrated,
)
from .solver.math import normalize
from .solver.models import MagnetShape, MagnetSource
from .solver.preview_lines import (
    FieldLinePreviewRingStyle,
    FieldLinePreviewSource,
    FieldLineSourcePreviewSettings,
)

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


def iter_scene_field_line_preview_sources(scene) -> list[FieldLinePreviewSource]:
    """Collect tagged magnets plus their per-source preview controls."""
    preview_sources: list[FieldLinePreviewSource] = []
    scene_settings = getattr(scene, "magnetic_sandbox", None)
    if scene_settings is None:
        return preview_sources

    ensure_scene_field_line_settings_migrated(scene_settings)

    for obj in scene.objects:
        magnet_props = getattr(obj, "magnetic_sandbox", None)
        if magnet_props is None or not magnet_props.is_source:
            continue

        ensure_magnet_field_line_settings_initialized(magnet_props, scene_settings)
        preview_sources.append(
            FieldLinePreviewSource(
                source=magnet_source_from_object(obj),
                preview=_field_line_source_preview_settings_from_object(magnet_props.field_line),
            )
        )

    return preview_sources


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

    size = tuple(max(abs(component), 1.0e-6) for component in obj.dimensions)
    strength = float(magnet_props.magnetization_strength)
    if getattr(magnet_props, "simulation_moment_mode", "LEGACY_STRENGTH") == "EXPLICIT_MOMENT":
        volume_source = MagnetSource(
            name=obj.name,
            shape=_SHAPE_LOOKUP[magnet_props.shape],
            position=_vector_to_tuple(obj.matrix_world.translation),
            size=size,
            orientation=tuple(_vector_to_tuple(row) for row in orientation_matrix),
            magnetization_axis=normalize(_vector_to_tuple(axis_world)),
            magnetization_strength=1.0,
        )
        volume = volume_source.estimated_volume()
        strength = 0.0 if volume <= 0.0 else float(magnet_props.simulation_explicit_moment) / volume

    return MagnetSource(
        name=obj.name,
        shape=_SHAPE_LOOKUP[magnet_props.shape],
        position=_vector_to_tuple(obj.matrix_world.translation),
        # A tiny minimum size avoids zero-volume edge cases when users flatten
        # or collapse an object in Blender.
        size=size,
        orientation=tuple(_vector_to_tuple(row) for row in orientation_matrix),
        magnetization_axis=normalize(_vector_to_tuple(axis_world)),
        magnetization_strength=strength,
    )


def _vector_to_tuple(value) -> tuple[float, float, float]:
    return (float(value[0]), float(value[1]), float(value[2]))


def _field_line_source_preview_settings_from_object(field_line_settings) -> FieldLineSourcePreviewSettings:
    """Translate object-level field-line settings into solver-facing preview controls."""
    return FieldLineSourcePreviewSettings(
        seed_budget_mode=getattr(field_line_settings, "seed_budget_mode", "RAW_COUNT"),
        raw_seed_count=int(getattr(field_line_settings, "raw_seed_count", 48)),
        share_factor=int(getattr(field_line_settings, "share_factor", 1)),
        trace_poles=getattr(field_line_settings, "trace_poles", "BOTH"),
        use_max_steps_override=bool(getattr(field_line_settings, "use_max_steps_override", False)),
        max_steps_override=int(getattr(field_line_settings, "max_steps_override", 96)),
        seed_offset_scale=float(getattr(field_line_settings, "seed_offset_scale", 0.35)),
        seed_radius_start_scale=float(getattr(field_line_settings, "seed_radius_start_scale", 0.08)),
        seed_radius_end_scale=float(getattr(field_line_settings, "seed_radius_end_scale", 0.20)),
        seed_ring_mode=getattr(field_line_settings, "seed_ring_mode", "RING_COUNT"),
        max_seeds_per_ring=int(getattr(field_line_settings, "max_seeds_per_ring", 4)),
        seed_ring_count=int(getattr(field_line_settings, "seed_ring_count", 1)),
        north_seed_angle=float(getattr(field_line_settings, "north_seed_angle", 0.0)),
        south_seed_angle=float(getattr(field_line_settings, "south_seed_angle", 0.0)),
        ring_styles=tuple(
            FieldLinePreviewRingStyle(
                pole=str(item.pole).lower(),
                ring_index=int(item.ring_index),
                color=(item.color[0], item.color[1], item.color[2], 1.0),
                max_seed_count=(None if int(item.max_seed_count) <= 0 else int(item.max_seed_count)),
            )
            for item in getattr(field_line_settings, "field_line_ring_styles", ())
        ),
        sink_offset_scale=float(getattr(field_line_settings, "sink_offset_scale", 0.35)),
        sink_radius_scale=float(getattr(field_line_settings, "sink_radius_scale", 0.35)),
    )
