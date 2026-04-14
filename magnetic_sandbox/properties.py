"""Blender property groups for scene and object state.

These properties are the public data model that Blender users interact with.
They are split into:

- scene settings
  - how the preview is generated and displayed
- object settings
  - which objects act as magnetic sources and how they are interpreted
"""

from __future__ import annotations

import bpy
from bpy.props import (
    BoolProperty,
    EnumProperty,
    FloatProperty,
    IntProperty,
    PointerProperty,
)
from bpy.types import PropertyGroup

from .constants import DEFAULT_DIPOLE_TRANSITION_SCREEN_FRACTION

MAGNET_SHAPE_ITEMS = (
    ("CUBOID", "Cuboid", "Finite bar or block magnet"),
    ("CYLINDER", "Cylinder", "Finite rod or disc magnet"),
)

MAGNETIZATION_AXIS_ITEMS = (
    ("POS_X", "+X", "Magnetized along the object's local +X axis"),
    ("NEG_X", "-X", "Magnetized along the object's local -X axis"),
    ("POS_Y", "+Y", "Magnetized along the object's local +Y axis"),
    ("NEG_Y", "-Y", "Magnetized along the object's local -Y axis"),
    ("POS_Z", "+Z", "Magnetized along the object's local +Z axis"),
    ("NEG_Z", "-Z", "Magnetized along the object's local -Z axis"),
)

UPDATE_POLICY_ITEMS = (
    ("AUTO", "Auto", "Refresh previews automatically when magnet sources change"),
    ("MANUAL", "Manual", "Only rebuild previews when explicitly requested"),
)

QUALITY_MODE_ITEMS = (
    ("FAST", "Fast", "Bias toward responsiveness"),
    ("BALANCED", "Balanced", "Balanced defaults for day-to-day viewport work"),
    ("QUALITY", "Quality", "Bias toward cleaner final viewport previews"),
)

VISUALIZATION_MODE_ITEMS = (
    ("FIELD_LINES", "Field Lines", "Render field lines / streamlines"),
)

SEED_RING_MODE_ITEMS = (
    ("MAX_PER_RING", "Max Seeds/Ring", "Derive ring count from the per-ring seed cap"),
    ("RING_COUNT", "Number of Rings", "Use an explicit ring count instead of a per-ring cap"),
)


class MagneticSandboxSceneProperties(PropertyGroup):
    """Scene-level settings for the active magnetic visualization.

    These settings affect how the preview is generated for the entire scene.
    They are intentionally small for now so we can validate the core UX before
    growing a larger control surface.
    """

    enable_visualization: BoolProperty(
        name="Enable Visualization",
        description="Enable Magnetic Sandbox viewport drawing",
        default=True,
    )
    visualization_mode: EnumProperty(
        name="Visualization",
        items=VISUALIZATION_MODE_ITEMS,
        default="FIELD_LINES",
    )
    update_policy: EnumProperty(
        name="Update",
        items=UPDATE_POLICY_ITEMS,
        default="AUTO",
    )
    quality_mode: EnumProperty(
        name="Quality",
        items=QUALITY_MODE_ITEMS,
        default="BALANCED",
    )
    field_line_seed_count: IntProperty(
        name="Seed Count",
        description="How many field-line seeds to attempt during preview generation",
        default=48,
        min=4,
        soft_max=4096,
    )
    field_line_step_size: FloatProperty(
        name="Step Size",
        description="Distance between streamline integration samples",
        default=0.25,
        min=0.001,
        soft_max=2.0,
        precision=4,
    )
    field_line_max_steps: IntProperty(
        name="Max Steps",
        description="Maximum integration steps per half-streamline",
        default=96,
        min=8,
        soft_max=131072,
    )
    field_line_min_strength: FloatProperty(
        name="Min Strength",
        description="Stop tracing when the sampled field drops below this threshold",
        default=0,
        min=0.0,
        precision=7,
    )
    field_line_seed_offset_scale: FloatProperty(
        name="Seed Offset",
        description="Multiplier on magnet size used to place field-line seeds away from the source center",
        default=0.35,
        min=0.01,
        soft_max=2.0,
        precision=3,
    )
    field_line_seed_radius_start_scale: FloatProperty(
        name="Seed Radius Start",
        description="Inner ring radius multiplier based on magnet thickness",
        default=0.08,
        min=0.0,
        soft_max=2.0,
        precision=3,
    )
    field_line_seed_radius_end_scale: FloatProperty(
        name="Seed Radius End",
        description="Outer ring radius multiplier based on magnet thickness",
        default=0.20,
        min=0.0,
        soft_max=2.0,
        precision=3,
    )
    field_line_north_seed_angle: FloatProperty(
        name="North Seed Angle",
        description="Rotation of north-side seed rings around the magnet axis",
        default=0.0,
        subtype="ANGLE",
    )
    field_line_south_seed_angle: FloatProperty(
        name="South Seed Angle",
        description="Additional rotation of south-side seed rings after the automatic opposite-side offset",
        default=0.0,
        subtype="ANGLE",
    )
    field_line_seed_ring_mode: EnumProperty(
        name="Seed Rings",
        description="Choose how seed rings are determined",
        items=SEED_RING_MODE_ITEMS,
        default="RING_COUNT",
    )
    field_line_max_seeds_per_ring: IntProperty(
        name="Max Seeds/Ring",
        description="Maximum number of seeds assigned to a single ring before additional rings are added",
        default=4,
        min=1,
        soft_max=32,
    )
    field_line_seed_ring_count: IntProperty(
        name="Number of Rings",
        description="Explicit number of concentric seed rings to use",
        default=1,
        min=1,
        soft_max=32,
    )
    field_line_sink_offset_scale: FloatProperty(
        name="Sink Offset",
        description="Multiplier on magnet size used to place sink centers away from the source center",
        default=0.35,
        min=0.01,
        soft_max=2.0,
        precision=3,
    )
    field_line_sink_radius_scale: FloatProperty(
        name="Sink Radius",
        description="Multiplier on magnet thickness used for the sink sphere radius",
        default=0.35,
        min=0.01,
        soft_max=2.0,
        precision=3,
    )
    field_line_worker_count: IntProperty(
        name="Worker Threads",
        description="Number of parallel trace workers to use for complete field-line trace jobs",
        default=8,
        min=1,
        soft_max=64,
    )
    dipole_transition_screen_fraction: FloatProperty(
        name="Dipole LOD Threshold",
        description="Internal threshold for switching small viewport magnets to dipole preview",
        default=DEFAULT_DIPOLE_TRANSITION_SCREEN_FRACTION,
        min=0.0,
        max=1.0,
        options={"HIDDEN"},
    )


class MagneticSandboxMagnetProperties(PropertyGroup):
    """Object-level properties for tagged magnet sources.

    The current solver uses the object's transform and dimensions as part of the
    source description. These properties only capture the magnetic meaning we
    want to layer on top of a normal Blender object.
    """

    is_source: BoolProperty(
        name="Magnet Source",
        description="Treat this object as a magnetic source",
        default=False,
    )
    shape: EnumProperty(
        name="Shape",
        description="Analytic primitive used by the solver",
        items=MAGNET_SHAPE_ITEMS,
        default="CUBOID",
    )
    magnetization_axis: EnumProperty(
        name="Magnetization Axis",
        description="Local axis that defines north-to-south orientation",
        items=MAGNETIZATION_AXIS_ITEMS,
        default="POS_Z",
    )
    magnetization_strength: FloatProperty(
        name="Strength",
        description="Relative magnetization strength used by the solver",
        default=1.0,
        min=0.0,
        soft_max=10.0,
        precision=4,
    )


CLASSES = (
    MagneticSandboxSceneProperties,
    MagneticSandboxMagnetProperties,
)


def register_properties() -> None:
    """Attach the property groups to Scene and Object.

    Blender property groups are attached at runtime instead of declared in
    ``bl_info``. That keeps the rest of the code free to access
    ``scene.magnetic_sandbox`` and ``object.magnetic_sandbox`` directly.
    """
    bpy.types.Scene.magnetic_sandbox = PointerProperty(type=MagneticSandboxSceneProperties)
    bpy.types.Object.magnetic_sandbox = PointerProperty(type=MagneticSandboxMagnetProperties)


def unregister_properties() -> None:
    """Detach the property groups from Scene and Object."""
    if hasattr(bpy.types.Object, "magnetic_sandbox"):
        del bpy.types.Object.magnetic_sandbox
    if hasattr(bpy.types.Scene, "magnetic_sandbox"):
        del bpy.types.Scene.magnetic_sandbox
