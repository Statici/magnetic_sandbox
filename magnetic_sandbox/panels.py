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
from .runtime import runtime_state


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
        if scene_settings.field_line_acceleration_mode != "CPU_ONLY":
            line_box.prop(scene_settings, "field_line_gpu_strategy")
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
        self._draw_trace_debug_box(layout)

        layout.operator("magnetic_sandbox.refresh_field", icon="FILE_REFRESH")

    def _draw_trace_debug_box(self, layout) -> None:
        """Show the last preview-build backend and cache state."""
        snapshot = runtime_state().field_line_preview_snapshot
        debug_box = layout.box()
        debug_box.label(text="Last Build")
        if snapshot is None:
            debug_box.label(text="No preview has been built yet.")
            return

        trace_backend = snapshot.get("trace_backend", "Unknown")
        trace_backend_stats = snapshot.get("trace_backend_stats") or {}
        preview_build_stats = snapshot.get("preview_build_stats") or {}
        trace_stats = snapshot.get("trace_stats") or {}
        epoch_stats = snapshot.get("epoch_stats") or {}
        timings_ms = snapshot.get("timings_ms") or {}
        backend_request_count = int(preview_build_stats.get("backend_request_count", 0))
        traced_seed_count = int(preview_build_stats.get("traced_seed_count", 0))
        provider_name = trace_backend_stats.get("provider_name")
        gpu_request_count = int(trace_backend_stats.get("gpu_request_count", 0) or 0)
        cpu_request_count = int(trace_backend_stats.get("cpu_request_count", 0) or 0)
        gpu_available = trace_backend_stats.get("gpu_available")
        gpu_unavailable_reason = trace_backend_stats.get("gpu_unavailable_reason")
        gpu_dispatch_reason = trace_backend_stats.get("gpu_dispatch_reason")
        fallback_request_count = int(trace_backend_stats.get("fallback_request_count", 0) or 0)

        last_path = snapshot.get("trace_path")
        if not last_path:
            if backend_request_count <= 0:
                last_path = "Cache reuse only"
            elif gpu_request_count > 0:
                last_path = provider_name or "GPU"
            else:
                last_path = "CPU"

        build_record = snapshot.get("build_record") or {}
        build_id = build_record.get("build_id")
        if build_id is not None:
            debug_box.label(text=f"Build ID: {build_id}")
        debug_box.label(text=f"Trace Path: {last_path}")
        debug_box.label(text=f"Backend: {trace_backend}")
        if provider_name:
            debug_box.label(text=f"GPU Provider: {provider_name}")
        if gpu_available is not None:
            debug_box.label(text=f"GPU Available: {'Yes' if gpu_available else 'No'}")
        if gpu_unavailable_reason:
            debug_box.label(text=f"GPU Reason: {gpu_unavailable_reason}")
        if gpu_dispatch_reason:
            debug_box.label(text=f"Dispatch: {gpu_dispatch_reason}")

        debug_box.label(
            text=(
                f"Backend Requests: {backend_request_count} | "
                f"Traced Seeds: {traced_seed_count}"
            )
        )
        debug_box.label(
            text=(
                f"GPU Requests: {gpu_request_count} | "
                f"CPU Requests: {cpu_request_count} | "
                f"Fallbacks: {fallback_request_count}"
            )
        )
        debug_box.label(
            text=(
                f"New: {preview_build_stats.get('new_trace_count', 0)} | "
                f"Extended: {preview_build_stats.get('extended_trace_count', 0)} | "
                f"Reused: {preview_build_stats.get('reused_trace_count', 0)}"
            )
        )
        debug_box.label(
            text=(
                f"Total: {timings_ms.get('total_rebuild_ms', 0.0):.2f} ms | "
                f"Trace: {timings_ms.get('trace_backend_total_ms', 0.0):.2f} ms | "
                f"Geometry: {timings_ms.get('geometry_build_ms', 0.0):.2f} ms"
            )
        )
        debug_box.label(
            text=(
                f"Raw Steps: {trace_stats.get('total_raw_step_count', 0)} | "
                f"P50: {trace_stats.get('p50_raw_step_count', 0)} | "
                f"P95: {trace_stats.get('p95_raw_step_count', 0)}"
            )
        )
        epoch_count = int(epoch_stats.get("epoch_count", 0) or 0)
        if epoch_count > 0:
            debug_box.label(text=f"Epochs: {epoch_count}")
        debug_box.label(
            text=(
                f"Lines: {snapshot.get('line_count', 0)} | "
                f"Seeds: {snapshot.get('seed_count', 0)}"
            )
        )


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
