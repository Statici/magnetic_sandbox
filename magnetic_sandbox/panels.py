"""UI panels for the Magnetic Sandbox add-on.

The current UI is intentionally compact:

- one scene-level panel for preview settings
- one active-object panel for magnet tagging and source parameters

This keeps the first prototype easy to scan while we learn which controls are
actually needed.
"""

from __future__ import annotations

import bpy
from bpy.types import Panel

from .constants import VIEW3D_CATEGORY
from .properties import field_line_ring_style


class VIEW3D_PT_magnetic_sandbox(Panel):
    """Scene-level Magnetic Sandbox controls."""

    bl_label = "Magnetic Sandbox"
    bl_idname = "VIEW3D_PT_magnetic_sandbox"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = VIEW3D_CATEGORY

    def draw(self, context: bpy.types.Context) -> None:
        layout = self.layout
        scene_settings = context.scene.magnetic_sandbox

        # Global preview controls live at the top because they affect every
        # magnet in the scene.
        layout.prop(scene_settings, "enable_visualization")
        layout.prop(scene_settings, "visualization_mode")
        layout.prop(scene_settings, "update_policy")
        layout.prop(scene_settings, "quality_mode")

        line_box = layout.box()
        line_box.label(text="Field Lines")
        seed_row = line_box.row(align=True)
        seed_row.prop(scene_settings, "field_line_seed_count")
        seed_row.prop(scene_settings, "field_line_seed_count_mode", text="")
        line_box.prop(scene_settings, "field_line_step_size")
        line_box.prop(scene_settings, "field_line_max_steps")
        line_box.prop(scene_settings, "field_line_min_strength")
        line_box.prop(scene_settings, "field_line_worker_count")
        line_box.prop(scene_settings, "field_line_acceleration_mode")
        line_box.prop(scene_settings, "field_line_seed_offset_scale")
        line_box.prop(scene_settings, "field_line_seed_radius_start_scale")
        line_box.prop(scene_settings, "field_line_seed_radius_end_scale")
        line_box.prop(scene_settings, "field_line_north_seed_angle")
        line_box.prop(scene_settings, "field_line_south_seed_angle")
        line_box.prop(scene_settings, "field_line_trace_poles")
        line_box.prop(scene_settings, "field_line_seed_ring_mode")
        if scene_settings.field_line_seed_ring_mode == "RING_COUNT":
            line_box.prop(scene_settings, "field_line_seed_ring_count")
        else:
            line_box.prop(scene_settings, "field_line_max_seeds_per_ring")
        style_box = line_box.box()
        style_box.label(text="Ring Styles")
        if scene_settings.field_line_seed_ring_mode == "RING_COUNT":
            style_box.use_property_split = False
            if scene_settings.field_line_trace_poles == "NORTH":
                active_poles = ("north",)
            elif scene_settings.field_line_trace_poles == "SOUTH":
                active_poles = ("south",)
            else:
                active_poles = ("north", "south")

            style_box.label(text="Ring cap 0 = Unlimited")
            drew_any_styles = False
            for pole in active_poles:
                for ring_index in range(scene_settings.field_line_seed_ring_count):
                    style = field_line_ring_style(scene_settings, pole, ring_index)
                    if style is None:
                        continue

                    drew_any_styles = True
                    style_column = style_box.column(align=True)
                    style_column.label(text=f"{pole.title()} Ring {ring_index + 1}")
                    style_row = style_column.row(align=True)
                    style_row.prop(style, "color", text="")
                    style_row.prop(style, "max_seed_count", text="Cap")
            if not drew_any_styles:
                style_box.label(text="Ring styles will appear after increasing ring count beyond 1.")
        else:
            style_box.label(text="Per-ring colors and caps are edited in Number of Rings mode.")
        line_box.prop(scene_settings, "field_line_sink_offset_scale")
        line_box.prop(scene_settings, "field_line_sink_radius_scale")

        layout.operator("magnetic_sandbox.refresh_field", icon="FILE_REFRESH")


class VIEW3D_PT_magnetic_sandbox_active_object(Panel):
    """Active-object magnet controls.

    This panel uses the selected Blender object as the editing target rather
    than creating a custom object type. That keeps scene authoring familiar and
    lowers the amount of Blender integration required in the early prototype.
    """

    bl_label = "Active Magnet"
    bl_idname = "VIEW3D_PT_magnetic_sandbox_active_object"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = VIEW3D_CATEGORY
    bl_parent_id = "VIEW3D_PT_magnetic_sandbox"

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        return context.active_object is not None

    def draw(self, context: bpy.types.Context) -> None:
        layout = self.layout
        obj = context.active_object
        magnet = obj.magnetic_sandbox

        layout.label(text=obj.name)
        layout.prop(magnet, "is_source")

        if magnet.is_source:
            layout.prop(magnet, "shape")
            layout.prop(magnet, "magnetization_axis")
            layout.prop(magnet, "magnetization_strength")
            layout.label(text="Shape dimensions come from the object transform.")
            layout.operator("magnetic_sandbox.unmark_active_as_magnet", icon="X")
        else:
            layout.operator("magnetic_sandbox.mark_active_as_magnet", icon="PLUS")

        layout.label(text="Dipole preview LOD is code-configured for now.")


CLASSES = (
    VIEW3D_PT_magnetic_sandbox,
    VIEW3D_PT_magnetic_sandbox_active_object,
)
