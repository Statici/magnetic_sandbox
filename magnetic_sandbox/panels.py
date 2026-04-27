"""UI panels for the Magnetic Sandbox add-on.

The phase-2 UI layout breaks the growing control surface into logical,
collapsible sections so tuning work can happen inside Blender without one long
scrolling block:

- a light top-level panel with the global enable/refresh controls
- visualization controls
- per-magnet controls in the Physics properties editor
- performance settings
- performance metrics
"""

from __future__ import annotations

import bpy
from bpy.types import Panel
from bl_ui.properties_physics_common import PHYSICS_PT_add as BLENDER_PHYSICS_PT_add

from .constants import VIEW3D_CATEGORY
from .properties import ensure_magnet_field_line_settings_initialized, field_line_ring_style
from .runtime import FieldLinePreviewBuildRecord, runtime_state


class _MagneticSandboxPhysicsPanel:
    """Shared placement for object-level magnet controls in the Physics editor."""

    bl_space_type = "PROPERTIES"
    bl_region_type = "WINDOW"
    bl_context = "physics"


def _draw_magnetic_sandbox_physics_add(self, context: bpy.types.Context) -> None:
    """Append the magnetic-source toggle to Blender's native Physics add grid."""
    obj = context.object
    if obj is None:
        return

    flow = self.layout.grid_flow(
        row_major=True,
        columns=0,
        even_columns=True,
        even_rows=False,
        align=True,
    )
    col = flow.column()

    magnet = obj.magnetic_sandbox
    if getattr(magnet, "is_source", False):
        col.operator("magnetic_sandbox.unmark_active_as_magnet", text="Magnetic Source", icon="X")
    else:
        col.operator("magnetic_sandbox.mark_active_as_magnet", text="Magnetic Source", icon="FORCE_MAGNETIC")


def register_panel_hooks() -> None:
    """Attach add-on draw hooks to Blender-owned Physics panels."""
    BLENDER_PHYSICS_PT_add.append(_draw_magnetic_sandbox_physics_add)


def unregister_panel_hooks() -> None:
    """Remove add-on draw hooks from Blender-owned Physics panels."""
    try:
        BLENDER_PHYSICS_PT_add.remove(_draw_magnetic_sandbox_physics_add)
    except (AttributeError, ValueError):
        pass


def _selected_build_position() -> tuple[int, int]:
    """Return the selected build index and total history size as one-based values."""
    state = runtime_state()
    history_count = len(state.field_line_build_history)
    if history_count <= 0:
        return 0, 0
    selected_index = state.field_line_selected_build_index
    if selected_index < 0:
        selected_index = history_count - 1
    return selected_index + 1, history_count


def _selected_build_record() -> FieldLinePreviewBuildRecord | None:
    """Return the currently selected field-line build record."""
    return runtime_state().selected_field_line_build


def _format_ms(value: float | int | None) -> str:
    """Return a short millisecond label for the metrics panels."""
    return f"{float(value or 0.0):.2f} ms"


def _format_bytes(value: int | float | None) -> str:
    """Return a short byte label for provider buffer metrics."""
    byte_count = int(value or 0)
    if byte_count >= 1024 * 1024:
        return f"{byte_count / (1024 * 1024):.2f} MiB"
    if byte_count >= 1024:
        return f"{byte_count / 1024:.2f} KiB"
    return f"{byte_count} B"


def _draw_metric_row(layout, label: str, value, metric_key: str) -> None:
    """Draw one hoverable metric row with a tooltip-backed no-op operator."""
    row = layout.row(align=True)
    operator = row.operator(
        "magnetic_sandbox.metric_help",
        text=f"{label}: {value}",
        icon="INFO",
        emboss=False,
    )
    operator.metric_key = metric_key


def _draw_ring_styles(
    layout,
    settings_owner,
    *,
    trace_poles: str,
    seed_ring_mode: str,
    seed_ring_count: int,
) -> None:
    """Draw the explicit ring-count color/cap controls."""
    style_box = layout.box()
    style_box.label(text="Ring Styles")
    if seed_ring_mode == "RING_COUNT":
        style_box.use_property_split = False
        if trace_poles == "NORTH":
            active_poles = ("north",)
        elif trace_poles == "SOUTH":
            active_poles = ("south",)
        else:
            active_poles = ("north", "south")

        style_box.label(text="Ring cap 0 = Unlimited")
        drew_any_styles = False
        for pole in active_poles:
            for ring_index in range(seed_ring_count):
                style = field_line_ring_style(settings_owner, pole, ring_index)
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


def _draw_metrics_history_header(layout) -> FieldLinePreviewBuildRecord | None:
    """Draw the build-history navigation header and return the selected record."""
    state = runtime_state()
    record = state.selected_field_line_build
    header = layout.row(align=True)
    previous_enabled = len(state.field_line_build_history) > 1 and (
        state.field_line_selected_build_index > 0
        or state.field_line_selected_build_index < 0
    )
    next_enabled = len(state.field_line_build_history) > 1 and (
        state.field_line_selected_build_index >= 0
        and state.field_line_selected_build_index < len(state.field_line_build_history) - 1
    )
    left = header.row(align=True)
    left.enabled = previous_enabled
    left.operator("magnetic_sandbox.select_previous_build", text="", icon="TRIA_LEFT")
    selected_index, history_count = _selected_build_position()
    header.label(text=f"Build {selected_index}/{history_count}" if history_count else "No builds yet")
    right = header.row(align=True)
    right.enabled = next_enabled
    right.operator("magnetic_sandbox.select_next_build", text="", icon="TRIA_RIGHT")
    return record


def _draw_no_build_message(layout) -> None:
    """Draw the standard empty-state message for metrics panels."""
    layout.label(text="No preview has been built yet.")


def _draw_metrics_export_row(layout, enabled: bool) -> None:
    """Draw export controls for the selected build or the full history."""
    row = layout.row(align=True)
    row.enabled = enabled
    row.operator("magnetic_sandbox.export_selected_build", text="Export Build", icon="EXPORT")
    row.operator("magnetic_sandbox.export_build_history", text="Export History", icon="EXPORT")


class VIEW3D_PT_magnetic_sandbox(Panel):
    """Top-level Magnetic Sandbox shell panel."""

    bl_label = "Magnetic Sandbox"
    bl_idname = "VIEW3D_PT_magnetic_sandbox"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = VIEW3D_CATEGORY
    bl_order = 0

    def draw(self, context: bpy.types.Context) -> None:
        layout = self.layout
        scene_settings = context.scene.magnetic_sandbox

        layout.use_property_split = True
        layout.prop(scene_settings, "enable_visualization")
        row = layout.row(align=True)
        row.operator("magnetic_sandbox.refresh_field", icon="FILE_REFRESH", text="Refresh Build")


class VIEW3D_PT_magnetic_sandbox_visualization(Panel):
    """Visualization controls for the current scene preview."""

    bl_label = "Visualization Controls"
    bl_idname = "VIEW3D_PT_magnetic_sandbox_visualization"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = VIEW3D_CATEGORY
    bl_parent_id = "VIEW3D_PT_magnetic_sandbox"
    bl_order = 10

    def draw(self, context: bpy.types.Context) -> None:
        layout = self.layout
        scene_settings = context.scene.magnetic_sandbox

        layout.use_property_split = True
        layout.prop(scene_settings, "visualization_mode")
        layout.prop(scene_settings, "update_policy")


class VIEW3D_PT_magnetic_sandbox_visualization_trace_settings(Panel):
    """Trace settings subsection for visualization controls."""

    bl_label = "Trace Settings"
    bl_idname = "VIEW3D_PT_magnetic_sandbox_visualization_trace_settings"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = VIEW3D_CATEGORY
    bl_parent_id = "VIEW3D_PT_magnetic_sandbox_visualization"
    bl_order = 11
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context: bpy.types.Context) -> None:
        layout = self.layout
        scene_settings = context.scene.magnetic_sandbox

        layout.use_property_split = True
        layout.prop(scene_settings, "field_line_step_size")
        layout.prop(scene_settings, "field_line_max_steps")
        layout.prop(scene_settings, "field_line_global_seed_cap_enabled")
        cap_row = layout.row()
        cap_row.enabled = scene_settings.field_line_global_seed_cap_enabled
        cap_row.prop(scene_settings, "field_line_global_seed_cap")


class VIEW3D_PT_magnetic_sandbox_simulation(Panel):
    """Scene-level magnetic dynamics controls."""

    bl_label = "Magnetic Simulation"
    bl_idname = "VIEW3D_PT_magnetic_sandbox_simulation"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = VIEW3D_CATEGORY
    bl_parent_id = "VIEW3D_PT_magnetic_sandbox"
    bl_order = 20

    def draw(self, context: bpy.types.Context) -> None:
        layout = self.layout
        scene_settings = context.scene.magnetic_sandbox

        layout.use_property_split = True
        layout.prop(scene_settings, "simulation_enabled")
        layout.prop(scene_settings, "simulation_prefer_native")
        layout.prop(scene_settings, "simulation_fast_free_flight")
        layout.prop(scene_settings, "simulation_live_speed_multiplier")
        layout.prop(scene_settings, "simulation_fixed_timestep")
        layout.prop(scene_settings, "simulation_substeps")
        layout.prop(scene_settings, "simulation_gravity")
        layout.prop(scene_settings, "simulation_soften_radius")
        layout.prop(scene_settings, "simulation_force_scale")
        layout.prop(scene_settings, "simulation_torque_scale")
        layout.prop(scene_settings, "simulation_interaction_cutoff")
        layout.prop(scene_settings, "simulation_solver_iterations")
        row = layout.row(align=True)
        row.enabled = scene_settings.simulation_enabled
        row.operator("magnetic_sandbox.sample_magnetic_forces", icon="INFO")
        row.operator("magnetic_sandbox.step_magnetic_simulation", text="Step", icon="NEXT_KEYFRAME")
        play_icon = "PAUSE" if scene_settings.simulation_live_running else "PLAY"
        play_text = "Stop" if scene_settings.simulation_live_running else "Run"
        row.operator("magnetic_sandbox.toggle_magnetic_simulation_playback", text=play_text, icon=play_icon)
        row.operator("magnetic_sandbox.reset_magnetic_simulation", text="", icon="FILE_REFRESH")
        trace_bake_row = layout.row()
        trace_bake_row.enabled = scene_settings.simulation_enabled
        trace_bake_row.prop(scene_settings, "simulation_bake_field_lines")
        bake_row = layout.row(align=True)
        bake_row.enabled = scene_settings.simulation_enabled
        bake_row.prop(scene_settings, "simulation_bake_frame_count")
        bake_row.operator("magnetic_sandbox.bake_magnetic_simulation", text="", icon="REC")


class VIEW3D_PT_magnetic_sandbox_simulation_fluid(Panel):
    """First fluid-drag adapter controls."""

    bl_label = "Fluid Drag"
    bl_idname = "VIEW3D_PT_magnetic_sandbox_simulation_fluid"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = VIEW3D_CATEGORY
    bl_parent_id = "VIEW3D_PT_magnetic_sandbox_simulation"
    bl_order = 21
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context: bpy.types.Context) -> None:
        layout = self.layout
        scene_settings = context.scene.magnetic_sandbox

        layout.use_property_split = True
        layout.prop(scene_settings, "simulation_fluid_velocity")
        layout.prop(scene_settings, "simulation_default_fluid_linear_drag")
        layout.prop(scene_settings, "simulation_default_fluid_angular_drag")


class VIEW3D_PT_magnetic_sandbox_simulation_status(Panel):
    """Native backend status for magnetic dynamics."""

    bl_label = "Simulation Status"
    bl_idname = "VIEW3D_PT_magnetic_sandbox_simulation_status"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = VIEW3D_CATEGORY
    bl_parent_id = "VIEW3D_PT_magnetic_sandbox_simulation"
    bl_order = 22
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context: bpy.types.Context) -> None:
        layout = self.layout
        scene_settings = context.scene.magnetic_sandbox

        layout.label(text=scene_settings.simulation_backend_status)
        layout.label(text=f"Native: {'Yes' if scene_settings.simulation_native_available else 'No'}")
        layout.label(text=f"Bullet: {'Yes' if scene_settings.simulation_native_bullet_available else 'No'}")


class VIEW3D_PT_magnetic_sandbox_active_object(_MagneticSandboxPhysicsPanel, Panel):
    """Active-object magnet controls."""

    bl_label = "Magnetic Source"
    bl_idname = "VIEW3D_PT_magnetic_sandbox_active_object"

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        obj = context.active_object
        return obj is not None and getattr(obj.magnetic_sandbox, "is_source", False)

    def draw(self, context: bpy.types.Context) -> None:
        layout = self.layout
        obj = context.active_object
        magnet = obj.magnetic_sandbox

        layout.use_property_split = True
        ensure_magnet_field_line_settings_initialized(magnet, context.scene.magnetic_sandbox)
        layout.prop(magnet, "shape")
        layout.prop(magnet, "magnetization_axis")
        layout.prop(magnet, "magnetization_strength")
        layout.label(text="Shape dimensions come from the object transform.")

        layout.label(text="Dipole preview LOD is code-configured for now.")


class VIEW3D_PT_magnetic_sandbox_active_object_simulation(_MagneticSandboxPhysicsPanel, Panel):
    """Per-magnet simulation controls."""

    bl_label = "Magnetic Simulation"
    bl_idname = "VIEW3D_PT_magnetic_sandbox_active_object_simulation"
    bl_parent_id = "VIEW3D_PT_magnetic_sandbox_active_object"
    bl_order = 20

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        obj = context.active_object
        return obj is not None and getattr(obj.magnetic_sandbox, "is_source", False)

    def draw(self, context: bpy.types.Context) -> None:
        layout = self.layout
        magnet = context.active_object.magnetic_sandbox

        layout.use_property_split = True
        layout.prop(magnet, "simulation_enabled")
        layout.prop(magnet, "simulation_locked")
        layout.prop(magnet, "simulation_use_rigid_body_mass")
        mass_row = layout.row()
        mass_row.enabled = not magnet.simulation_use_rigid_body_mass
        mass_row.prop(magnet, "simulation_mass")
        layout.prop(magnet, "simulation_moment_mode")
        moment_row = layout.row()
        moment_row.enabled = magnet.simulation_moment_mode == "EXPLICIT_MOMENT"
        moment_row.prop(magnet, "simulation_explicit_moment")
        layout.prop(magnet, "simulation_collision_shape")
        layout.prop(magnet, "simulation_linear_velocity")
        layout.prop(magnet, "simulation_angular_velocity")
        layout.prop(magnet, "simulation_linear_damping")
        layout.prop(magnet, "simulation_angular_damping")
        layout.prop(magnet, "simulation_fluid_drag_enabled")
        drag_box = layout.column()
        drag_box.enabled = magnet.simulation_fluid_drag_enabled
        drag_box.prop(magnet, "simulation_fluid_linear_drag")
        drag_box.prop(magnet, "simulation_fluid_angular_drag")


class VIEW3D_PT_magnetic_sandbox_active_object_simulation_debug(_MagneticSandboxPhysicsPanel, Panel):
    """Per-magnet dynamics debug readout."""

    bl_label = "Simulation Debug"
    bl_idname = "VIEW3D_PT_magnetic_sandbox_active_object_simulation_debug"
    bl_parent_id = "VIEW3D_PT_magnetic_sandbox_active_object_simulation"
    bl_order = 21
    bl_options = {"DEFAULT_CLOSED"}

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        obj = context.active_object
        return obj is not None and getattr(obj.magnetic_sandbox, "is_source", False)

    def draw(self, context: bpy.types.Context) -> None:
        layout = self.layout
        magnet = context.active_object.magnetic_sandbox

        layout.use_property_split = True
        readout = layout.column()
        readout.enabled = False
        readout.prop(magnet, "simulation_last_force")
        readout.prop(magnet, "simulation_last_torque")
        readout.prop(magnet, "simulation_last_field")
        readout.prop(magnet, "simulation_last_pair_count")


class VIEW3D_PT_magnetic_sandbox_active_object_diagnostics(_MagneticSandboxPhysicsPanel, Panel):
    """Per-magnet viewport force/torque diagnostics."""

    bl_label = "Force/Torque Visualizer"
    bl_idname = "VIEW3D_PT_magnetic_sandbox_active_object_diagnostics"
    bl_parent_id = "VIEW3D_PT_magnetic_sandbox_active_object_simulation"
    bl_order = 22
    bl_options = {"DEFAULT_CLOSED"}

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        obj = context.active_object
        return obj is not None and getattr(obj.magnetic_sandbox, "is_source", False)

    def draw(self, context: bpy.types.Context) -> None:
        layout = self.layout
        magnet = context.active_object.magnetic_sandbox

        layout.use_property_split = True
        layout.prop(magnet, "diagnostic_overlay_enabled")
        controls = layout.column()
        controls.enabled = magnet.diagnostic_overlay_enabled
        controls.prop(magnet, "diagnostic_moment_of_inertia")

        force_box = controls.box()
        force_box.prop(magnet, "diagnostic_show_force")
        force_box.enabled = magnet.diagnostic_overlay_enabled
        force_box.prop(magnet, "diagnostic_force_scale")
        force_box.prop(magnet, "diagnostic_force_color")

        torque_box = controls.box()
        torque_box.prop(magnet, "diagnostic_show_torque")
        torque_box.prop(magnet, "diagnostic_torque_scale")
        torque_box.prop(magnet, "diagnostic_torque_color")

        precession_box = controls.box()
        precession_box.prop(magnet, "diagnostic_show_precession")
        precession_box.prop(magnet, "diagnostic_precession_scale")
        precession_box.prop(magnet, "diagnostic_precession_color")

        response_box = controls.box()
        response_box.prop(magnet, "diagnostic_show_angular_response")
        response_box.prop(magnet, "diagnostic_angular_response_scale")
        response_box.prop(magnet, "diagnostic_angular_response_color")

        trajectory_box = controls.box()
        trajectory_box.prop(magnet, "diagnostic_show_trajectory")
        trajectory_box.prop(magnet, "diagnostic_trajectory_steps")
        trajectory_box.prop(magnet, "diagnostic_trajectory_color")


class VIEW3D_PT_magnetic_sandbox_active_object_seed_budget(_MagneticSandboxPhysicsPanel, Panel):
    """Per-magnet seed-budget controls."""

    bl_label = "Seed Budget"
    bl_idname = "VIEW3D_PT_magnetic_sandbox_active_object_seed_budget"
    bl_parent_id = "VIEW3D_PT_magnetic_sandbox_active_object"
    bl_order = 21
    bl_options = {"DEFAULT_CLOSED"}

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        obj = context.active_object
        return obj is not None and getattr(obj.magnetic_sandbox, "is_source", False)

    def draw(self, context: bpy.types.Context) -> None:
        layout = self.layout
        scene_settings = context.scene.magnetic_sandbox
        magnet_settings = context.active_object.magnetic_sandbox.field_line

        layout.use_property_split = True
        if scene_settings.field_line_global_seed_cap_enabled:
            layout.prop(magnet_settings, "seed_budget_mode")
            if magnet_settings.seed_budget_mode == "SHARE_FACTOR":
                layout.prop(magnet_settings, "share_factor")
            else:
                layout.prop(magnet_settings, "raw_seed_count")
        else:
            layout.prop(magnet_settings, "raw_seed_count")


class VIEW3D_PT_magnetic_sandbox_active_object_trace_settings(_MagneticSandboxPhysicsPanel, Panel):
    """Per-magnet trace overrides."""

    bl_label = "Trace Settings"
    bl_idname = "VIEW3D_PT_magnetic_sandbox_active_object_trace_settings"
    bl_parent_id = "VIEW3D_PT_magnetic_sandbox_active_object"
    bl_order = 22
    bl_options = {"DEFAULT_CLOSED"}

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        obj = context.active_object
        return obj is not None and getattr(obj.magnetic_sandbox, "is_source", False)

    def draw(self, context: bpy.types.Context) -> None:
        layout = self.layout
        magnet_settings = context.active_object.magnetic_sandbox.field_line

        layout.use_property_split = True
        layout.prop(magnet_settings, "use_max_steps_override")
        override_row = layout.row()
        override_row.enabled = magnet_settings.use_max_steps_override
        override_row.prop(magnet_settings, "max_steps_override")


class VIEW3D_PT_magnetic_sandbox_active_object_seed_sink_settings(_MagneticSandboxPhysicsPanel, Panel):
    """Per-magnet seed and sink placement settings."""

    bl_label = "Seed and Sink Settings"
    bl_idname = "VIEW3D_PT_magnetic_sandbox_active_object_seed_sink_settings"
    bl_parent_id = "VIEW3D_PT_magnetic_sandbox_active_object"
    bl_order = 23
    bl_options = {"DEFAULT_CLOSED"}

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        obj = context.active_object
        return obj is not None and getattr(obj.magnetic_sandbox, "is_source", False)

    def draw(self, context: bpy.types.Context) -> None:
        layout = self.layout
        magnet_settings = context.active_object.magnetic_sandbox.field_line

        layout.use_property_split = True
        layout.prop(magnet_settings, "trace_poles")
        layout.prop(magnet_settings, "seed_offset_scale")
        layout.prop(magnet_settings, "seed_radius_start_scale")
        layout.prop(magnet_settings, "seed_radius_end_scale")
        layout.prop(magnet_settings, "north_seed_angle")
        layout.prop(magnet_settings, "south_seed_angle")
        layout.prop(magnet_settings, "sink_offset_scale")
        layout.prop(magnet_settings, "sink_radius_scale")


class VIEW3D_PT_magnetic_sandbox_active_object_ring_settings(_MagneticSandboxPhysicsPanel, Panel):
    """Per-magnet ring distribution settings."""

    bl_label = "Ring Settings"
    bl_idname = "VIEW3D_PT_magnetic_sandbox_active_object_ring_settings"
    bl_parent_id = "VIEW3D_PT_magnetic_sandbox_active_object"
    bl_order = 24
    bl_options = {"DEFAULT_CLOSED"}

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        obj = context.active_object
        return obj is not None and getattr(obj.magnetic_sandbox, "is_source", False)

    def draw(self, context: bpy.types.Context) -> None:
        layout = self.layout
        magnet_settings = context.active_object.magnetic_sandbox.field_line

        layout.use_property_split = True
        layout.prop(magnet_settings, "seed_ring_mode")
        ring_count_row = layout.row()
        ring_count_row.enabled = magnet_settings.seed_ring_mode == "RING_COUNT"
        ring_count_row.prop(magnet_settings, "seed_ring_count")
        max_per_ring_row = layout.row()
        max_per_ring_row.enabled = magnet_settings.seed_ring_mode != "RING_COUNT"
        max_per_ring_row.prop(magnet_settings, "max_seeds_per_ring")


class VIEW3D_PT_magnetic_sandbox_active_object_ring_styles(_MagneticSandboxPhysicsPanel, Panel):
    """Per-magnet ring style settings."""

    bl_label = "Ring Styles"
    bl_idname = "VIEW3D_PT_magnetic_sandbox_active_object_ring_styles"
    bl_parent_id = "VIEW3D_PT_magnetic_sandbox_active_object"
    bl_order = 25
    bl_options = {"DEFAULT_CLOSED"}

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        obj = context.active_object
        return obj is not None and getattr(obj.magnetic_sandbox, "is_source", False)

    def draw(self, context: bpy.types.Context) -> None:
        layout = self.layout
        magnet_settings = context.active_object.magnetic_sandbox.field_line

        _draw_ring_styles(
            layout,
            magnet_settings,
            trace_poles=magnet_settings.trace_poles,
            seed_ring_mode=magnet_settings.seed_ring_mode,
            seed_ring_count=magnet_settings.seed_ring_count,
        )


class VIEW3D_PT_magnetic_sandbox_performance(Panel):
    """Performance controls that affect trace-backend selection and behavior."""

    bl_label = "Performance Settings"
    bl_idname = "VIEW3D_PT_magnetic_sandbox_performance"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = VIEW3D_CATEGORY
    bl_parent_id = "VIEW3D_PT_magnetic_sandbox"
    bl_order = 30

    def draw(self, context: bpy.types.Context) -> None:
        layout = self.layout
        scene_settings = context.scene.magnetic_sandbox

        layout.use_property_split = True
        layout.prop(scene_settings, "quality_mode")
        layout.prop(scene_settings, "field_line_worker_count")
        layout.prop(scene_settings, "field_line_acceleration_mode")
        if scene_settings.field_line_acceleration_mode != "CPU_ONLY":
            layout.prop(scene_settings, "field_line_gpu_strategy")


class VIEW3D_PT_magnetic_sandbox_performance_dispatch(Panel):
    """Dispatch heuristics for CPU-vs-GPU trace backend selection."""

    bl_label = "Dispatch"
    bl_idname = "VIEW3D_PT_magnetic_sandbox_performance_dispatch"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = VIEW3D_CATEGORY
    bl_parent_id = "VIEW3D_PT_magnetic_sandbox_performance"
    bl_order = 31
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context: bpy.types.Context) -> None:
        layout = self.layout
        scene_settings = context.scene.magnetic_sandbox

        layout.use_property_split = True
        gpu_controls = layout.column()
        gpu_controls.enabled = scene_settings.field_line_acceleration_mode != "CPU_ONLY"
        gpu_controls.prop(scene_settings, "field_line_gpu_min_traces")
        gpu_controls.prop(scene_settings, "field_line_gpu_min_step_samples")
        gpu_controls.prop(scene_settings, "field_line_gpu_max_point_buffer_mb")


class VIEW3D_PT_magnetic_sandbox_performance_gpu_auto(Panel):
    """GPU Auto strategy thresholds."""

    bl_label = "GPU Auto"
    bl_idname = "VIEW3D_PT_magnetic_sandbox_performance_gpu_auto"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = VIEW3D_CATEGORY
    bl_parent_id = "VIEW3D_PT_magnetic_sandbox_performance"
    bl_order = 32
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context: bpy.types.Context) -> None:
        layout = self.layout
        scene_settings = context.scene.magnetic_sandbox

        layout.use_property_split = True
        gpu_controls = layout.column()
        gpu_controls.enabled = scene_settings.field_line_acceleration_mode != "CPU_ONLY"
        gpu_controls.prop(scene_settings, "field_line_gpu_auto_epoch_trace_threshold")
        gpu_controls.prop(scene_settings, "field_line_gpu_auto_epoch_step_budget_threshold")


class VIEW3D_PT_magnetic_sandbox_performance_gpu_epoch(Panel):
    """Controls for the epoch-compaction GPU provider."""

    bl_label = "GPU Epoch"
    bl_idname = "VIEW3D_PT_magnetic_sandbox_performance_gpu_epoch"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = VIEW3D_CATEGORY
    bl_parent_id = "VIEW3D_PT_magnetic_sandbox_performance"
    bl_order = 33
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context: bpy.types.Context) -> None:
        layout = self.layout
        scene_settings = context.scene.magnetic_sandbox

        layout.use_property_split = True
        gpu_controls = layout.column()
        gpu_controls.enabled = scene_settings.field_line_acceleration_mode != "CPU_ONLY"
        gpu_controls.prop(scene_settings, "field_line_gpu_epoch_step_count")
        gpu_controls.prop(scene_settings, "field_line_gpu_summation_strategy")
        gpu_controls.prop(scene_settings, "field_line_gpu_tiled_magnet_threshold")
        gpu_controls.prop(scene_settings, "field_line_gpu_tile_size")


class VIEW3D_PT_magnetic_sandbox_performance_hybrid(Panel):
    """Controls for the GPU-prefix / CPU-tail hybrid backend."""

    bl_label = "Hybrid"
    bl_idname = "VIEW3D_PT_magnetic_sandbox_performance_hybrid"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = VIEW3D_CATEGORY
    bl_parent_id = "VIEW3D_PT_magnetic_sandbox_performance"
    bl_order = 34
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context: bpy.types.Context) -> None:
        layout = self.layout
        scene_settings = context.scene.magnetic_sandbox

        layout.use_property_split = True
        gpu_controls = layout.column()
        gpu_controls.enabled = scene_settings.field_line_acceleration_mode != "CPU_ONLY"
        gpu_controls.prop(scene_settings, "field_line_gpu_hybrid_prefix_step_count")


class VIEW3D_PT_magnetic_sandbox_performance_overlap(Panel):
    """Controls for the dynamic CPU/GPU overlap scheduler."""

    bl_label = "GPU Overlap"
    bl_idname = "VIEW3D_PT_magnetic_sandbox_performance_overlap"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = VIEW3D_CATEGORY
    bl_parent_id = "VIEW3D_PT_magnetic_sandbox_performance"
    bl_order = 35
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context: bpy.types.Context) -> None:
        layout = self.layout
        scene_settings = context.scene.magnetic_sandbox

        layout.use_property_split = True
        gpu_controls = layout.column()
        gpu_controls.enabled = scene_settings.field_line_acceleration_mode != "CPU_ONLY"
        gpu_controls.prop(scene_settings, "field_line_gpu_overlap_warmup_prefix_steps")
        gpu_controls.prop(scene_settings, "field_line_gpu_overlap_checkpoint_step_count")
        gpu_controls.prop(scene_settings, "field_line_gpu_overlap_min_bucket_traces")
        gpu_controls.prop(scene_settings, "field_line_gpu_overlap_max_bucket_spread")
        gpu_controls.prop(scene_settings, "field_line_gpu_overlap_sink_finish_score_threshold")
        gpu_controls.prop(scene_settings, "field_line_gpu_overlap_long_tail_checkpoint_limit")
        gpu_controls.prop(scene_settings, "field_line_gpu_overlap_cpu_reserve_threads")
        gpu_controls.prop(scene_settings, "field_line_gpu_overlap_cpu_assignment_multiplier")
        gpu_controls.prop(scene_settings, "field_line_gpu_overlap_enable_neighbor_priors")
        gpu_controls.prop(scene_settings, "field_line_gpu_overlap_enable_cooperative_kernel")


class VIEW3D_PT_magnetic_sandbox_metrics(Panel):
    """Summary view of the selected field-line build record."""

    bl_label = "Performance Metrics"
    bl_idname = "VIEW3D_PT_magnetic_sandbox_metrics"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = VIEW3D_CATEGORY
    bl_parent_id = "VIEW3D_PT_magnetic_sandbox"
    bl_order = 40

    def draw(self, context: bpy.types.Context) -> None:
        layout = self.layout
        record = _draw_metrics_history_header(layout)
        _draw_metrics_export_row(layout, record is not None)
        if record is None:
            _draw_no_build_message(layout)
            return


class _MetricsSubpanel(Panel):
    """Shared polling helpers for metrics child panels."""

    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = VIEW3D_CATEGORY
    bl_parent_id = "VIEW3D_PT_magnetic_sandbox_metrics"
    bl_options = {"DEFAULT_CLOSED"}

    @classmethod
    def poll(cls, _context: bpy.types.Context) -> bool:
        return _selected_build_record() is not None


class VIEW3D_PT_magnetic_sandbox_metrics_diagnostics(_MetricsSubpanel):
    """Diagnostic details for the selected build record."""

    bl_label = "Diagnostics"
    bl_idname = "VIEW3D_PT_magnetic_sandbox_metrics_diagnostics"
    bl_order = 41

    def draw(self, context: bpy.types.Context) -> None:
        del context
        layout = self.layout
        record = _selected_build_record()
        if record is None:
            _draw_no_build_message(layout)
            return

        diagnostics = record.diagnostics
        preview_build_stats = record.preview_build_stats
        trace_backend_stats = record.trace_backend_stats
        settings_summary = record.settings_summary

        layout.use_property_split = True
        _draw_metric_row(layout, "Timestamp", record.timestamp_utc, "timestamp_utc")
        _draw_metric_row(layout, "Revision", record.revision, "revision")
        _draw_metric_row(layout, "Trace Path", diagnostics.get("trace_path", "Unknown"), "trace_path")
        _draw_metric_row(layout, "Backend", diagnostics.get("trace_backend", "Unknown"), "trace_backend")
        if diagnostics.get("provider_name"):
            _draw_metric_row(layout, "GPU Provider", diagnostics.get("provider_name"), "gpu_provider")
        if diagnostics.get("gpu_available") is not None:
            _draw_metric_row(
                layout,
                "GPU Available",
                "Yes" if diagnostics.get("gpu_available") else "No",
                "gpu_available",
            )
        if diagnostics.get("gpu_unavailable_reason"):
            _draw_metric_row(layout, "GPU Reason", diagnostics.get("gpu_unavailable_reason"), "gpu_reason")
        if diagnostics.get("gpu_dispatch_reason"):
            _draw_metric_row(layout, "Dispatch", diagnostics.get("gpu_dispatch_reason"), "dispatch_reason")
        _draw_metric_row(
            layout,
            "Quality",
            settings_summary.get("quality_mode", "BALANCED"),
            "quality_mode",
        )
        _draw_metric_row(
            layout,
            "Worker Count",
            settings_summary.get("worker_count", 1),
            "worker_count",
        )
        _draw_metric_row(
            layout,
            "Acceleration Mode",
            settings_summary.get("acceleration_mode", "AUTO"),
            "acceleration_mode",
        )
        _draw_metric_row(
            layout,
            "GPU Strategy",
            settings_summary.get("gpu_strategy", "AUTO"),
            "gpu_strategy",
        )
        _draw_metric_row(
            layout,
            "Backend Requests",
            preview_build_stats.get("backend_request_count", 0),
            "backend_request_count",
        )
        _draw_metric_row(
            layout,
            "Traced Seeds",
            preview_build_stats.get("traced_seed_count", 0),
            "traced_seed_count",
        )
        _draw_metric_row(
            layout,
            "GPU Requests",
            trace_backend_stats.get("gpu_request_count", 0),
            "gpu_request_count",
        )
        _draw_metric_row(
            layout,
            "CPU Requests",
            trace_backend_stats.get("cpu_request_count", 0),
            "cpu_request_count",
        )
        _draw_metric_row(
            layout,
            "Fallbacks",
            diagnostics.get("fallback_request_count", 0),
            "fallback_request_count",
        )
        _draw_metric_row(
            layout,
            "New Traces",
            preview_build_stats.get("new_trace_count", 0),
            "new_trace_count",
        )
        _draw_metric_row(
            layout,
            "Extended Traces",
            preview_build_stats.get("extended_trace_count", 0),
            "extended_trace_count",
        )
        _draw_metric_row(
            layout,
            "Reused Traces",
            preview_build_stats.get("reused_trace_count", 0),
            "reused_trace_count",
        )


class VIEW3D_PT_magnetic_sandbox_metrics_timings(_MetricsSubpanel):
    """Timing breakdown for the selected build record."""

    bl_label = "Timings"
    bl_idname = "VIEW3D_PT_magnetic_sandbox_metrics_timings"
    bl_order = 42

    def draw(self, context: bpy.types.Context) -> None:
        del context
        layout = self.layout
        record = _selected_build_record()
        if record is None:
            _draw_no_build_message(layout)
            return

        timings = record.timings_ms
        layout.use_property_split = True
        _draw_metric_row(layout, "Total Rebuild", _format_ms(timings.get("total_rebuild_ms")), "total_rebuild_ms")
        _draw_metric_row(layout, "Scene Extraction", _format_ms(timings.get("scene_extraction_ms")), "scene_extraction_ms")
        _draw_metric_row(layout, "Settings Translation", _format_ms(timings.get("settings_translation_ms")), "settings_translation_ms")
        _draw_metric_row(layout, "Backend Selection", _format_ms(timings.get("backend_selection_ms")), "backend_selection_ms")
        _draw_metric_row(layout, "Preview Total", _format_ms(timings.get("preview_total_ms")), "preview_total_ms")
        _draw_metric_row(layout, "Seed/Sink Generation", _format_ms(timings.get("seed_sink_generation_ms")), "seed_sink_generation_ms")
        _draw_metric_row(layout, "Pending Trace Construction", _format_ms(timings.get("pending_trace_construction_ms")), "pending_trace_construction_ms")
        _draw_metric_row(layout, "Preview Trace Backend", _format_ms(timings.get("preview_trace_backend_ms")), "preview_trace_backend_ms")
        _draw_metric_row(layout, "Visibility Refresh", _format_ms(timings.get("visibility_refresh_ms")), "visibility_refresh_ms")
        _draw_metric_row(layout, "Geometry Build", _format_ms(timings.get("geometry_build_ms")), "geometry_build_ms")
        _draw_metric_row(layout, "Draw Groups", _format_ms(timings.get("draw_group_build_ms")), "draw_group_build_ms")
        _draw_metric_row(layout, "Trace Backend Total", _format_ms(timings.get("trace_backend_total_ms")), "trace_backend_total_ms")
        _draw_metric_row(layout, "Trace Backend CPU", _format_ms(timings.get("trace_backend_cpu_ms")), "trace_backend_cpu_ms")
        _draw_metric_row(layout, "Trace Backend GPU", _format_ms(timings.get("trace_backend_gpu_ms")), "trace_backend_gpu_ms")
        _draw_metric_row(layout, "GPU Prefix", _format_ms(timings.get("trace_backend_gpu_prefix_ms")), "trace_backend_gpu_prefix_ms")
        _draw_metric_row(layout, "CPU Tail", _format_ms(timings.get("trace_backend_cpu_tail_ms")), "trace_backend_cpu_tail_ms")


class VIEW3D_PT_magnetic_sandbox_metrics_trace_stats(_MetricsSubpanel):
    """Trace-shape statistics for the selected build record."""

    bl_label = "Trace Statistics"
    bl_idname = "VIEW3D_PT_magnetic_sandbox_metrics_trace_stats"
    bl_order = 43

    def draw(self, context: bpy.types.Context) -> None:
        del context
        layout = self.layout
        record = _selected_build_record()
        if record is None:
            _draw_no_build_message(layout)
            return

        trace_stats = record.trace_stats
        trace_backend_stats = record.trace_backend_stats
        stop_reason_counts = trace_stats.get("stop_reason_counts", {})
        scene_summary = record.scene_summary

        layout.use_property_split = True
        _draw_metric_row(layout, "Sources", scene_summary.get("source_count", 0), "source_count")
        _draw_metric_row(layout, "Lines", scene_summary.get("line_count", 0), "line_count")
        _draw_metric_row(layout, "Seeds", scene_summary.get("seed_count", 0), "seed_count")
        _draw_metric_row(layout, "Total Raw Steps", trace_stats.get("total_raw_step_count", 0), "total_raw_step_count")
        _draw_metric_row(layout, "Mean Raw Steps", f"{float(trace_stats.get('mean_raw_step_count', 0.0)):.2f}", "mean_raw_step_count")
        _draw_metric_row(layout, "P50 Raw Steps", trace_stats.get("p50_raw_step_count", 0), "p50_raw_step_count")
        _draw_metric_row(layout, "P95 Raw Steps", trace_stats.get("p95_raw_step_count", 0), "p95_raw_step_count")
        _draw_metric_row(layout, "Sink Hits", trace_stats.get("sink_hit_trace_count", 0), "sink_hit_trace_count")
        _draw_metric_row(layout, "GPU Sink Hits", trace_backend_stats.get("gpu_sink_trace_count", 0), "gpu_sink_trace_count")
        _draw_metric_row(layout, "CPU Sink Hits", trace_backend_stats.get("cpu_sink_trace_count", 0), "cpu_sink_trace_count")
        _draw_metric_row(layout, "GPU Finished", trace_backend_stats.get("gpu_finished_trace_count", 0), "gpu_finished_trace_count")
        _draw_metric_row(layout, "CPU Finished", trace_backend_stats.get("cpu_finished_trace_count", 0), "cpu_finished_trace_count")
        _draw_metric_row(layout, "Stop Max Steps", stop_reason_counts.get("max_steps", 0), "stop_max_steps_count")
        _draw_metric_row(layout, "Stop Sink", stop_reason_counts.get("sink", 0), "stop_sink_count")


class VIEW3D_PT_magnetic_sandbox_metrics_epoch_stats(_MetricsSubpanel):
    """Epoch-specific GPU metrics for the selected build record."""

    bl_label = "Epoch Statistics"
    bl_idname = "VIEW3D_PT_magnetic_sandbox_metrics_epoch_stats"
    bl_order = 44

    def draw(self, context: bpy.types.Context) -> None:
        del context
        layout = self.layout
        record = _selected_build_record()
        if record is None:
            _draw_no_build_message(layout)
            return

        epoch_stats = record.epoch_stats
        if int(epoch_stats.get("epoch_count", 0) or 0) <= 0:
            layout.label(text="No epoch metrics were recorded for this build.")
            return

        layout.use_property_split = True
        _draw_metric_row(layout, "Epoch Count", epoch_stats.get("epoch_count", 0), "epoch_count")
        if epoch_stats.get("summation_provider_name"):
            _draw_metric_row(layout, "Summation", epoch_stats.get("summation_provider_name"), "summation_provider_name")
        if epoch_stats.get("prefix_step_count") is not None:
            _draw_metric_row(layout, "Prefix Step Count", epoch_stats.get("prefix_step_count"), "prefix_step_count")
        active_counts = ", ".join(str(value) for value in epoch_stats.get("epoch_active_trace_counts", ()) or ())
        survivor_counts = ", ".join(str(value) for value in epoch_stats.get("epoch_survivor_trace_counts", ()) or ())
        if active_counts:
            _draw_metric_row(layout, "Epoch Active", active_counts, "epoch_active_trace_counts")
        if survivor_counts:
            _draw_metric_row(layout, "Epoch Survivors", survivor_counts, "epoch_survivor_trace_counts")


class VIEW3D_PT_magnetic_sandbox_metrics_gpu_provider(_MetricsSubpanel):
    """Detailed provider-side staging metrics for GPU trace requests."""

    bl_label = "GPU Provider Detail"
    bl_idname = "VIEW3D_PT_magnetic_sandbox_metrics_gpu_provider"
    bl_order = 45

    def draw(self, context: bpy.types.Context) -> None:
        del context
        layout = self.layout
        record = _selected_build_record()
        if record is None:
            _draw_no_build_message(layout)
            return

        provider_metrics = dict(record.trace_backend_stats.get("provider_metrics", {}) or {})
        if not provider_metrics:
            layout.label(text="No provider-side GPU metrics were recorded for this build.")
            return

        layout.use_property_split = True
        _draw_metric_row(layout, "Provider", provider_metrics.get("provider_name", "Unknown"), "provider_name")
        if provider_metrics.get("summation_provider_name"):
            _draw_metric_row(
                layout,
                "Summation Provider",
                provider_metrics.get("summation_provider_name"),
                "summation_provider_name",
            )
        if provider_metrics.get("dtype_name"):
            _draw_metric_row(layout, "DType", provider_metrics.get("dtype_name"), "dtype_name")
        _draw_metric_row(layout, "Source Count", provider_metrics.get("source_count", 0), "provider_source_count")
        _draw_metric_row(layout, "Sink Groups", provider_metrics.get("sink_group_count", 0), "sink_group_count")
        _draw_metric_row(layout, "Trace Count", provider_metrics.get("trace_count", 0), "provider_trace_count")
        _draw_metric_row(layout, "Executed Steps", provider_metrics.get("executed_step_count", 0), "executed_step_count")
        _draw_metric_row(
            layout,
            "Field Sample Calls",
            provider_metrics.get("field_sample_call_count", 0),
            "field_sample_call_count",
        )
        _draw_metric_row(
            layout,
            "Sink Hit Tests",
            provider_metrics.get("sink_hit_test_count", 0),
            "sink_hit_test_count",
        )
        _draw_metric_row(layout, "Device Sync Count", provider_metrics.get("device_sync_count", 0), "device_sync_count")
        _draw_metric_row(
            layout,
            "Point Buffer",
            _format_bytes(provider_metrics.get("point_buffer_bytes", 0)),
            "point_buffer_bytes",
        )
        _draw_metric_row(
            layout,
            "Download Bytes",
            _format_bytes(provider_metrics.get("device_download_bytes", 0)),
            "device_download_bytes",
        )
        _draw_metric_row(layout, "CuPy Import", _format_ms(provider_metrics.get("cupy_import_ms")), "cupy_import_ms")
        _draw_metric_row(
            layout,
            "Source CPU Pack",
            _format_ms(provider_metrics.get("source_cpu_pack_ms")),
            "source_cpu_pack_ms",
        )
        _draw_metric_row(
            layout,
            "Source Upload",
            _format_ms(provider_metrics.get("source_upload_ms")),
            "source_upload_ms",
        )
        _draw_metric_row(
            layout,
            "Sink CPU Pack",
            _format_ms(provider_metrics.get("sink_cpu_pack_ms")),
            "sink_cpu_pack_ms",
        )
        _draw_metric_row(
            layout,
            "Sink Upload",
            _format_ms(provider_metrics.get("sink_upload_ms")),
            "sink_upload_ms",
        )
        _draw_metric_row(
            layout,
            "Device Allocation",
            _format_ms(provider_metrics.get("device_allocation_ms")),
            "device_allocation_ms",
        )
        _draw_metric_row(
            layout,
            "Field Sampling",
            _format_ms(provider_metrics.get("field_sample_ms")),
            "field_sample_ms",
        )
        _draw_metric_row(
            layout,
            "Direction Normalize",
            _format_ms(provider_metrics.get("direction_normalize_ms")),
            "direction_normalize_ms",
        )
        _draw_metric_row(
            layout,
            "Midpoint Sampling",
            _format_ms(provider_metrics.get("midpoint_field_sample_ms")),
            "midpoint_field_sample_ms",
        )
        _draw_metric_row(
            layout,
            "Midpoint Normalize",
            _format_ms(provider_metrics.get("midpoint_direction_normalize_ms")),
            "midpoint_direction_normalize_ms",
        )
        _draw_metric_row(
            layout,
            "Integration Update",
            _format_ms(provider_metrics.get("integration_update_ms")),
            "integration_update_ms",
        )
        _draw_metric_row(
            layout,
            "Sink Hit Test",
            _format_ms(provider_metrics.get("sink_hit_test_ms")),
            "sink_hit_test_ms",
        )
        _draw_metric_row(
            layout,
            "Device Sync Wait",
            _format_ms(provider_metrics.get("device_sync_ms")),
            "device_sync_ms",
        )
        _draw_metric_row(
            layout,
            "Device Download",
            _format_ms(provider_metrics.get("device_download_ms")),
            "device_download_ms",
        )
        _draw_metric_row(
            layout,
            "Host Record Build",
            _format_ms(provider_metrics.get("host_record_build_ms")),
            "host_record_build_ms",
        )


class VIEW3D_PT_magnetic_sandbox_metrics_overlap_stats(_MetricsSubpanel):
    """Dynamic overlap scheduling metrics for the selected build record."""

    bl_label = "Overlap Statistics"
    bl_idname = "VIEW3D_PT_magnetic_sandbox_metrics_overlap_stats"
    bl_order = 46

    def draw(self, context: bpy.types.Context) -> None:
        del context
        layout = self.layout
        record = _selected_build_record()
        if record is None:
            _draw_no_build_message(layout)
            return

        overlap_stats = getattr(record, "overlap_stats", {}) or {}
        if int(overlap_stats.get("checkpoint_count", 0) or 0) <= 0:
            layout.label(text="No dynamic overlap metrics were recorded for this build.")
            return

        layout.use_property_split = True
        _draw_metric_row(layout, "Checkpoint Count", overlap_stats.get("checkpoint_count", 0), "overlap_checkpoint_count")
        _draw_metric_row(layout, "CPU Worker Cap", overlap_stats.get("cpu_worker_cap", 0), "overlap_cpu_worker_cap")
        _draw_metric_row(
            layout,
            "Warmup Traces",
            overlap_stats.get("warmup_trace_count", 0),
            "overlap_warmup_trace_count",
        )
        _draw_metric_row(
            layout,
            "Warmup Finished",
            overlap_stats.get("warmup_finished_trace_count", 0),
            "overlap_warmup_finished_trace_count",
        )
        _draw_metric_row(
            layout,
            "Warmup Survivors",
            overlap_stats.get("warmup_survivor_trace_count", 0),
            "overlap_warmup_survivor_trace_count",
        )
        _draw_metric_row(
            layout,
            "Post-Warmup GPU",
            overlap_stats.get("post_warmup_gpu_assignment_count", 0),
            "overlap_post_warmup_gpu_assignment_count",
        )
        _draw_metric_row(
            layout,
            "Post-Warmup CPU",
            overlap_stats.get("post_warmup_cpu_assignment_count", 0),
            "overlap_post_warmup_cpu_assignment_count",
        )
        _draw_metric_row(
            layout,
            "CPU Assign Multiplier",
            overlap_stats.get("cpu_assignment_multiplier", 0),
            "overlap_cpu_assignment_multiplier",
        )
        _draw_metric_row(
            layout,
            "Neighbor Priors",
            "Enabled" if overlap_stats.get("neighbor_priors_enabled") else "Disabled",
            "overlap_neighbor_priors_enabled",
        )
        _draw_metric_row(
            layout,
            "Cooperative Kernel",
            "Enabled" if overlap_stats.get("cooperative_kernel_enabled") else "Disabled",
            "overlap_cooperative_kernel_enabled",
        )
        _draw_metric_row(
            layout,
            "Cooperative Uses",
            overlap_stats.get("cooperative_kernel_usage_count", 0),
            "cooperative_kernel_usage_count",
        )
        for label, key, tooltip in (
            ("Checkpoint Survivors", "checkpoint_survivor_counts", "overlap_checkpoint_survivor_counts"),
            ("GPU Assignments", "gpu_assignment_counts", "overlap_gpu_assignment_counts"),
            ("CPU Assignments", "cpu_assignment_counts", "overlap_cpu_assignment_counts"),
            ("Deferred", "defer_assignment_counts", "overlap_defer_assignment_counts"),
            ("GPU Finishing", "gpu_finishing_assignment_counts", "overlap_gpu_finishing_assignment_counts"),
            ("GPU Dense", "gpu_dense_assignment_counts", "overlap_gpu_dense_assignment_counts"),
            ("CPU Candidates", "cpu_candidate_counts", "overlap_cpu_candidate_counts"),
            ("CPU Overflow->GPU", "cpu_overflow_to_gpu_counts", "overlap_cpu_overflow_to_gpu_counts"),
            ("No Dense Bucket", "no_gpu_dense_bucket_flags", "overlap_no_gpu_dense_bucket_flags"),
            ("GPU Finished", "gpu_finished_counts", "overlap_gpu_finished_trace_counts"),
            ("CPU Finished", "cpu_finished_counts", "overlap_cpu_finished_trace_counts"),
            ("GPU->CPU", "gpu_to_cpu_migration_counts", "overlap_gpu_to_cpu_migration_counts"),
            ("CPU->GPU", "cpu_to_gpu_migration_counts", "overlap_cpu_to_gpu_migration_counts"),
            ("Bucket Spread", "bucket_spread_values", "overlap_bucket_spread_values"),
            ("Bucket Remaining", "bucket_mean_predicted_remaining", "overlap_bucket_mean_predicted_remaining"),
            ("Bucket Coherence", "bucket_coherence_scores", "overlap_bucket_coherence_scores"),
        ):
            values = ", ".join(str(value) for value in overlap_stats.get(key, ()) or ())
            if values:
                _draw_metric_row(layout, label, values, tooltip)


class VIEW3D_PT_magnetic_sandbox_metrics_benchmark_sweep(Panel):
    """Manual benchmark harness for repeated cold rebuilds on the current scene."""

    bl_label = "Benchmark Sweep"
    bl_idname = "VIEW3D_PT_magnetic_sandbox_metrics_benchmark_sweep"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = VIEW3D_CATEGORY
    bl_parent_id = "VIEW3D_PT_magnetic_sandbox_metrics"
    bl_order = 46
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context: bpy.types.Context) -> None:
        layout = self.layout
        scene_settings = context.scene.magnetic_sandbox

        layout.label(text="Cold rebuild sweep on the current magnet layout.")
        layout.label(text="Trace workload variants get the CPU/AUTO/GPU sweeps applied to them.")
        layout.label(text="CPU workers run under CPU Only.")
        layout.label(text="Forced GPU strategies run under GPU Preferred.")
        layout.label(text="AUTO thresholds sweep one setting at a time.")
        layout.label(text="Running the sweep replaces the transient build history.")
        layout.label(text="The final benchmark settings stay applied afterward.")

        layout.use_property_split = True

        general_box = layout.box()
        general_box.label(text="General")
        general_box.prop(scene_settings, "field_line_benchmark_quality_modes_csv")
        workload_box = layout.box()
        workload_box.label(text="Trace Workload")
        workload_box.prop(scene_settings, "field_line_benchmark_max_seed_counts_csv")
        workload_box.prop(scene_settings, "field_line_benchmark_max_steps_csv")
        workload_box.prop(scene_settings, "field_line_benchmark_step_sizes_csv")

        general_box = layout.box()
        general_box.label(text="Performance Families")
        general_box.prop(scene_settings, "field_line_benchmark_acceleration_modes_csv")
        general_box.prop(scene_settings, "field_line_benchmark_gpu_strategies_csv")
        general_box.prop(scene_settings, "field_line_benchmark_worker_counts_csv")

        dispatch_box = layout.box()
        dispatch_box.label(text="Dispatch")
        dispatch_box.prop(scene_settings, "field_line_benchmark_min_gpu_traces_csv")
        dispatch_box.prop(scene_settings, "field_line_benchmark_min_gpu_step_samples_csv")
        dispatch_box.prop(scene_settings, "field_line_benchmark_max_gpu_point_buffer_mb_csv")
        dispatch_box.prop(scene_settings, "field_line_benchmark_auto_epoch_trace_threshold_csv")
        dispatch_box.prop(scene_settings, "field_line_benchmark_auto_epoch_step_budget_threshold_csv")

        gpu_box = layout.box()
        gpu_box.label(text="GPU")
        gpu_box.prop(scene_settings, "field_line_benchmark_epoch_step_counts_csv")
        gpu_box.prop(scene_settings, "field_line_benchmark_summation_strategies_csv")
        gpu_box.prop(scene_settings, "field_line_benchmark_tiled_magnet_thresholds_csv")
        gpu_box.prop(scene_settings, "field_line_benchmark_tile_sizes_csv")
        gpu_box.prop(scene_settings, "field_line_benchmark_hybrid_prefix_step_counts_csv")
        gpu_box.prop(scene_settings, "field_line_benchmark_overlap_warmup_prefix_steps_csv")
        gpu_box.prop(scene_settings, "field_line_benchmark_overlap_checkpoint_step_counts_csv")
        gpu_box.prop(scene_settings, "field_line_benchmark_overlap_min_bucket_traces_csv")
        gpu_box.prop(scene_settings, "field_line_benchmark_overlap_max_bucket_spread_csv")
        gpu_box.prop(scene_settings, "field_line_benchmark_overlap_sink_finish_thresholds_csv")
        gpu_box.prop(scene_settings, "field_line_benchmark_overlap_long_tail_limits_csv")
        gpu_box.prop(scene_settings, "field_line_benchmark_overlap_cpu_reserve_threads_csv")
        gpu_box.prop(scene_settings, "field_line_benchmark_overlap_cpu_assignment_multipliers_csv")
        gpu_box.prop(scene_settings, "field_line_benchmark_overlap_enable_neighbor_priors_csv")
        gpu_box.prop(scene_settings, "field_line_benchmark_overlap_enable_cooperative_kernel_csv")

        layout.operator("magnetic_sandbox.run_benchmark_tests", icon="PLAY")


CLASSES = (
    VIEW3D_PT_magnetic_sandbox,
    VIEW3D_PT_magnetic_sandbox_visualization,
    VIEW3D_PT_magnetic_sandbox_visualization_trace_settings,
    VIEW3D_PT_magnetic_sandbox_simulation,
    VIEW3D_PT_magnetic_sandbox_simulation_fluid,
    VIEW3D_PT_magnetic_sandbox_simulation_status,
    VIEW3D_PT_magnetic_sandbox_active_object,
    VIEW3D_PT_magnetic_sandbox_active_object_simulation,
    VIEW3D_PT_magnetic_sandbox_active_object_simulation_debug,
    VIEW3D_PT_magnetic_sandbox_active_object_diagnostics,
    VIEW3D_PT_magnetic_sandbox_active_object_seed_budget,
    VIEW3D_PT_magnetic_sandbox_active_object_trace_settings,
    VIEW3D_PT_magnetic_sandbox_active_object_seed_sink_settings,
    VIEW3D_PT_magnetic_sandbox_active_object_ring_settings,
    VIEW3D_PT_magnetic_sandbox_active_object_ring_styles,
    VIEW3D_PT_magnetic_sandbox_performance,
    VIEW3D_PT_magnetic_sandbox_performance_dispatch,
    VIEW3D_PT_magnetic_sandbox_performance_gpu_auto,
    VIEW3D_PT_magnetic_sandbox_performance_gpu_epoch,
    VIEW3D_PT_magnetic_sandbox_performance_hybrid,
    VIEW3D_PT_magnetic_sandbox_performance_overlap,
    VIEW3D_PT_magnetic_sandbox_metrics,
    VIEW3D_PT_magnetic_sandbox_metrics_diagnostics,
    VIEW3D_PT_magnetic_sandbox_metrics_timings,
    VIEW3D_PT_magnetic_sandbox_metrics_trace_stats,
    VIEW3D_PT_magnetic_sandbox_metrics_epoch_stats,
    VIEW3D_PT_magnetic_sandbox_metrics_gpu_provider,
    VIEW3D_PT_magnetic_sandbox_metrics_overlap_stats,
    VIEW3D_PT_magnetic_sandbox_metrics_benchmark_sweep,
)
