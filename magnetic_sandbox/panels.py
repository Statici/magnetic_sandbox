"""UI panels for the Magnetic Sandbox add-on."""

from __future__ import annotations

import bpy
from bpy.types import Panel

from .constants import VIEW3D_CATEGORY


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

        layout.prop(scene_settings, "enable_visualization")
        layout.prop(scene_settings, "visualization_mode")
        layout.prop(scene_settings, "update_policy")
        layout.prop(scene_settings, "quality_mode")

        line_box = layout.box()
        line_box.label(text="Field Lines")
        line_box.prop(scene_settings, "field_line_seed_count")
        line_box.prop(scene_settings, "field_line_step_size")
        line_box.prop(scene_settings, "field_line_max_steps")
        line_box.prop(scene_settings, "field_line_min_strength")

        layout.operator("magnetic_sandbox.refresh_field", icon="FILE_REFRESH")


class VIEW3D_PT_magnetic_sandbox_active_object(Panel):
    """Active-object magnet controls."""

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
