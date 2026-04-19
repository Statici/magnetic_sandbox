"""Operators for tagging magnets and refreshing viewport previews.

These are the user actions exposed in Blender's UI. The operators are small on
purpose: they mostly update Blender-side state, mark the runtime preview dirty,
and delegate the expensive work to the visualization layer.
"""

from __future__ import annotations

import bpy
from bpy.types import Operator

from .runtime import runtime_state
from .visualization import rebuild_field_line_preview, request_field_line_redraw


def _request_preview_refresh(context: bpy.types.Context, reason: str) -> None:
    """Mark the preview dirty and optionally rebuild immediately."""
    state = runtime_state()
    state.mark_dirty(reason)

    scene_settings = context.scene.magnetic_sandbox
    if scene_settings.update_policy == "AUTO":
        # Auto mode keeps the viewport feeling live while still routing all
        # heavy work through one preview builder.
        rebuild_field_line_preview(context.scene)

    request_field_line_redraw(context)


class MAGNETIC_SANDBOX_OT_mark_active_as_magnet(Operator):
    """Tag the active object as an analytic magnet source."""

    bl_idname = "magnetic_sandbox.mark_active_as_magnet"
    bl_label = "Mark Active Object as Magnet"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        return context.active_object is not None

    def execute(self, context: bpy.types.Context) -> set[str]:
        obj = context.active_object
        obj.magnetic_sandbox.is_source = True
        _request_preview_refresh(context, f"marked:{obj.name}")
        self.report({"INFO"}, f"{obj.name} is now a magnet source.")
        return {"FINISHED"}


class MAGNETIC_SANDBOX_OT_unmark_active_as_magnet(Operator):
    """Remove magnetic-source tagging from the active object."""

    bl_idname = "magnetic_sandbox.unmark_active_as_magnet"
    bl_label = "Remove Magnet Tag"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        return context.active_object is not None

    def execute(self, context: bpy.types.Context) -> set[str]:
        obj = context.active_object
        obj.magnetic_sandbox.is_source = False
        _request_preview_refresh(context, f"unmarked:{obj.name}")
        self.report({"INFO"}, f"{obj.name} is no longer a magnet source.")
        return {"FINISHED"}


class MAGNETIC_SANDBOX_OT_refresh_field(Operator):
    """Manually rebuild the current field-line preview snapshot from scratch.

    This is useful when the scene is in manual update mode or when the user
    simply wants an explicit cold rebuild while debugging or comparing
    performance settings.
    """

    bl_idname = "magnetic_sandbox.refresh_field"
    bl_label = "Refresh Build"

    def execute(self, context: bpy.types.Context) -> set[str]:
        state = runtime_state()
        state.invalidate_field_line_preview_cache()
        state.mark_dirty("manual:refresh_build")
        rebuild_field_line_preview(context.scene)
        request_field_line_redraw(context)
        self.report({"INFO"}, "Magnetic preview rebuilt from a cold trace cache.")
        return {"FINISHED"}


class MAGNETIC_SANDBOX_OT_select_previous_build(Operator):
    """Select the previous field-line build record in runtime history."""

    bl_idname = "magnetic_sandbox.select_previous_build"
    bl_label = "Previous Build"
    bl_options = {"INTERNAL"}

    def execute(self, context: bpy.types.Context) -> set[str]:
        runtime_state().select_previous_field_line_build()
        request_field_line_redraw(context)
        return {"FINISHED"}


class MAGNETIC_SANDBOX_OT_select_next_build(Operator):
    """Select the next field-line build record in runtime history."""

    bl_idname = "magnetic_sandbox.select_next_build"
    bl_label = "Next Build"
    bl_options = {"INTERNAL"}

    def execute(self, context: bpy.types.Context) -> set[str]:
        runtime_state().select_next_field_line_build()
        request_field_line_redraw(context)
        return {"FINISHED"}


CLASSES = (
    MAGNETIC_SANDBOX_OT_mark_active_as_magnet,
    MAGNETIC_SANDBOX_OT_unmark_active_as_magnet,
    MAGNETIC_SANDBOX_OT_refresh_field,
    MAGNETIC_SANDBOX_OT_select_previous_build,
    MAGNETIC_SANDBOX_OT_select_next_build,
)
