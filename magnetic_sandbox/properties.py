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
    CollectionProperty,
    EnumProperty,
    FloatProperty,
    FloatVectorProperty,
    IntProperty,
    PointerProperty,
    StringProperty,
)
from bpy.types import PropertyGroup

from .benchmark_sweep import (
    DEFAULT_BENCHMARK_ACCELERATION_MODES_CSV,
    DEFAULT_BENCHMARK_AUTO_EPOCH_STEP_BUDGET_CSV,
    DEFAULT_BENCHMARK_AUTO_EPOCH_TRACE_THRESHOLD_CSV,
    DEFAULT_BENCHMARK_EPOCH_STEP_COUNTS_CSV,
    DEFAULT_BENCHMARK_GPU_STRATEGIES_CSV,
    DEFAULT_BENCHMARK_HYBRID_PREFIX_STEP_COUNTS_CSV,
    DEFAULT_BENCHMARK_MAX_SEEDS_CSV,
    DEFAULT_BENCHMARK_MAX_STEPS_CSV,
    DEFAULT_BENCHMARK_MAX_GPU_POINT_BUFFER_MB_CSV,
    DEFAULT_BENCHMARK_MIN_GPU_STEP_SAMPLES_CSV,
    DEFAULT_BENCHMARK_MIN_GPU_TRACES_CSV,
    DEFAULT_BENCHMARK_QUALITY_MODES_CSV,
    DEFAULT_BENCHMARK_STEP_SIZES_CSV,
    DEFAULT_BENCHMARK_SUMMATION_STRATEGIES_CSV,
    DEFAULT_BENCHMARK_TILED_MAGNET_THRESHOLDS_CSV,
    DEFAULT_BENCHMARK_TILE_SIZES_CSV,
    DEFAULT_BENCHMARK_OVERLAP_WARMUP_PREFIX_STEPS_CSV,
    DEFAULT_BENCHMARK_OVERLAP_CHECKPOINT_STEP_COUNTS_CSV,
    DEFAULT_BENCHMARK_OVERLAP_MIN_BUCKET_TRACES_CSV,
    DEFAULT_BENCHMARK_OVERLAP_MAX_BUCKET_SPREAD_CSV,
    DEFAULT_BENCHMARK_OVERLAP_SINK_FINISH_THRESHOLD_CSV,
    DEFAULT_BENCHMARK_OVERLAP_LONG_TAIL_LIMIT_CSV,
    DEFAULT_BENCHMARK_OVERLAP_CPU_RESERVE_THREADS_CSV,
    DEFAULT_BENCHMARK_OVERLAP_CPU_ASSIGNMENT_MULTIPLIER_CSV,
    DEFAULT_BENCHMARK_OVERLAP_ENABLE_NEIGHBOR_PRIORS_CSV,
    DEFAULT_BENCHMARK_OVERLAP_ENABLE_COOPERATIVE_KERNEL_CSV,
    DEFAULT_BENCHMARK_WORKER_COUNTS_CSV,
)
from .constants import DEFAULT_DIPOLE_TRANSITION_SCREEN_FRACTION, DEFAULT_FIELD_LINE_COLOR_RGB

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

SEED_COUNT_MODE_ITEMS = (
    ("TOTAL", "Total", "Treat Max Seeds as one scene-wide budget"),
    ("PER_MAGNET", "Per Magnet", "Give each magnet up to this many seeds"),
)

MAGNET_SEED_BUDGET_MODE_ITEMS = (
    ("RAW_COUNT", "Raw Count", "Use an explicit per-magnet seed count"),
    ("SHARE_FACTOR", "Share Factor", "Use a weighted share of the scene-wide global seed cap"),
)

VISUALIZATION_MODE_ITEMS = (
    ("FIELD_LINES", "Field Lines", "Render field lines / streamlines"),
)

TRACE_POLE_ITEMS = (
    ("BOTH", "Both", "Launch traces from both north and south poles"),
    ("NORTH", "North", "Launch traces only from north poles"),
    ("SOUTH", "South", "Launch traces only from south poles"),
)

SEED_RING_MODE_ITEMS = (
    ("MAX_PER_RING", "Max Seeds/Ring", "Derive ring count from the per-ring seed cap"),
    ("RING_COUNT", "Number of Rings", "Use an explicit ring count instead of a per-ring cap"),
)

TRACE_ACCELERATION_MODE_ITEMS = (
    ("AUTO", "Auto", "Use the CPU by default and route large uncached trace jobs to an optional GPU backend when it is a good fit"),
    ("CPU_ONLY", "CPU Only", "Disable optional GPU trace acceleration and keep field-line tracing on the CPU"),
    ("GPU_PREFERRED", "GPU Preferred", "Prefer the optional GPU backend for uncached trace work when one is available, with CPU fallback on errors"),
)

GPU_STRATEGY_MODE_ITEMS = (
    ("AUTO", "GPU Auto", "Automatically choose between the available GPU field-summation strategies"),
    ("TRACE_PARALLEL", "GPU Trace-Parallel", "Force the direct trace-parallel GPU strategy"),
    ("TILED", "GPU Tiled", "Force the tiled GPU field-summation strategy"),
    ("EPOCH", "GPU Epoch", "Force the epoch-based GPU tracer with survivor compaction between short batches of steps"),
    ("HYBRID", "GPU Hybrid", "Use a GPU prefix pass and continue only the surviving traces on the CPU"),
    ("OVERLAP_DYNAMIC", "GPU Overlap Dynamic", "Warm up traces on the GPU, rebucket survivors by composite score, and overlap GPU checkpoints with CPU long-tail completion"),
)

GPU_SUMMATION_STRATEGY_ITEMS = (
    ("AUTO", "Auto", "Choose between trace-parallel and tiled field summation inside the epoch GPU provider"),
    ("TRACE_PARALLEL", "Trace-Parallel", "Always use the direct trace-parallel field-summation strategy inside GPU epochs"),
    ("TILED", "Tiled", "Always use tiled field summation inside GPU epochs"),
)

SIMULATION_MOMENT_MODE_ITEMS = (
    ("LEGACY_STRENGTH", "Strength x Volume", "Map the existing magnet strength and primitive volume to dipole moment"),
    ("EXPLICIT_MOMENT", "Explicit Moment", "Use the explicit dipole moment magnitude in SI-ish units"),
)

SIMULATION_COLLISION_SHAPE_ITEMS = (
    ("AUTO", "Auto", "Use the analytic magnet shape as the collision primitive"),
    ("BOX", "Box", "Use a box collision primitive"),
    ("CYLINDER", "Cylinder", "Use a cylinder collision primitive"),
    ("SPHERE", "Sphere", "Use a sphere collision primitive"),
)


def _mark_preview_dirty(context, reason: str) -> None:
    """Mark the field preview dirty and request a redraw when context is valid."""
    scene = getattr(context, "scene", None)
    if scene is None:
        return

    from .runtime import runtime_state
    from .visualization import request_field_line_redraw

    runtime_state().mark_dirty(reason)
    request_field_line_redraw(context)


def _on_field_setting_changed(_self, context) -> None:
    """Mark the preview dirty for scene or object changes that affect the field."""
    if hasattr(_self, "field_line_ring_styles") and hasattr(_self, "field_line_seed_ring_count"):
        ensure_field_line_ring_styles(_self, int(_self.field_line_seed_ring_count))
    if hasattr(_self, "field_line_ring_styles") and hasattr(_self, "seed_ring_count"):
        ensure_field_line_ring_styles(_self, int(_self.seed_ring_count))
    _mark_preview_dirty(context, "property:field")


def _on_is_source_changed(self, context) -> None:
    """Initialize per-magnet field-line settings when an object becomes a source."""
    if getattr(self, "is_source", False):
        scene = getattr(context, "scene", None)
        scene_settings = None if scene is None else getattr(scene, "magnetic_sandbox", None)
        if scene_settings is not None:
            ensure_magnet_field_line_settings_initialized(self, scene_settings)
    _on_field_setting_changed(self, context)


def _on_enable_visualization_changed(self, context) -> None:
    """Redraw when visualization toggles, and rebuild on the next draw if enabled."""
    from .visualization import request_field_line_redraw

    if getattr(context, "scene", None) is None:
        return

    if self.enable_visualization:
        _mark_preview_dirty(context, "property:enable_visualization")
        return

    request_field_line_redraw(context)


def _on_update_policy_changed(_self, context) -> None:
    """Redraw so AUTO mode can pick up any already-dirty preview state."""
    from .visualization import request_field_line_redraw

    if getattr(context, "scene", None) is None:
        return

    request_field_line_redraw(context)


def _on_simulation_setting_changed(_self, context) -> None:
    """Mark simulated previews dirty when dynamics settings may affect motion."""
    if getattr(context, "scene", None) is None:
        return
    from .runtime import runtime_state

    runtime_state().clear_magnetic_simulation_state()
    _mark_preview_dirty(context, "property:simulation")


def _on_diagnostic_setting_changed(_self, context) -> None:
    """Redraw diagnostic overlays without resetting authored simulation state."""
    if getattr(context, "scene", None) is None:
        return
    from .visualization import request_field_line_redraw

    request_field_line_redraw(context)


class MagneticSandboxFieldLineRingStyle(PropertyGroup):
    """Per-pole ring styling and optional ring-local seed caps."""

    pole: StringProperty(options={"HIDDEN"})
    ring_index: IntProperty(options={"HIDDEN"})
    color: FloatVectorProperty(
        name="Color",
        description="Trace color for this pole/ring combination",
        subtype="COLOR",
        size=3,
        min=0.0,
        max=1.0,
        default=DEFAULT_FIELD_LINE_COLOR_RGB,
        update=_on_field_setting_changed,
    )
    max_seed_count: IntProperty(
        name="Max Seeds",
        description="Maximum seeds for this pole ring when using Number of Rings; 0 means unlimited",
        default=0,
        min=0,
        soft_max=1024,
        update=_on_field_setting_changed,
    )


def ensure_field_line_ring_styles(owner, ring_count: int) -> None:
    """Create any missing ring-style entries up to the requested ring count."""
    existing_keys = {
        (item.pole.lower(), int(item.ring_index))
        for item in owner.field_line_ring_styles
    }
    for pole in ("north", "south"):
        for ring_index in range(max(0, ring_count)):
            key = (pole, ring_index)
            if key in existing_keys:
                continue

            item = owner.field_line_ring_styles.add()
            item.pole = pole
            item.ring_index = ring_index
            existing_keys.add(key)


def field_line_ring_style(owner, pole: str, ring_index: int):
    """Return one ring-style entry if it exists."""
    pole = pole.lower()
    for item in owner.field_line_ring_styles:
        if item.pole.lower() == pole and int(item.ring_index) == int(ring_index):
            return item

    return None


def clear_field_line_ring_styles(owner) -> None:
    """Remove all existing pole/ring styles from one settings owner."""
    collection = getattr(owner, "field_line_ring_styles", None)
    if collection is None:
        return
    collection.clear()


def copy_field_line_ring_styles(source_owner, target_owner, ring_count: int) -> None:
    """Clone pole/ring styles from one settings owner onto another."""
    clear_field_line_ring_styles(target_owner)
    ensure_field_line_ring_styles(target_owner, ring_count)
    for pole in ("north", "south"):
        for ring_index in range(max(0, ring_count)):
            source_style = field_line_ring_style(source_owner, pole, ring_index)
            target_style = field_line_ring_style(target_owner, pole, ring_index)
            if source_style is None or target_style is None:
                continue
            target_style.color = tuple(source_style.color)
            target_style.max_seed_count = int(source_style.max_seed_count)


def ensure_all_scene_ring_styles() -> None:
    """Populate default ring-style entries for every currently loaded scene."""
    for scene in getattr(bpy.data, "scenes", ()):
        scene_settings = getattr(scene, "magnetic_sandbox", None)
        if scene_settings is None:
            continue

        ensure_field_line_ring_styles(scene_settings, int(scene_settings.field_line_seed_ring_count))


def ensure_scene_field_line_settings_migrated(scene_settings) -> None:
    """Initialize the new scene-global seed-cap settings from legacy values once."""
    if int(getattr(scene_settings, "field_line_settings_migration_version", 0)) >= 1:
        return
    legacy_seed_count_mode = getattr(scene_settings, "field_line_seed_count_mode", "TOTAL")
    legacy_seed_count = int(getattr(scene_settings, "field_line_seed_count", 48))
    scene_settings.field_line_global_seed_cap_enabled = legacy_seed_count_mode != "PER_MAGNET"
    scene_settings.field_line_global_seed_cap = legacy_seed_count
    scene_settings.field_line_settings_migration_version = 1


def initialize_magnet_field_line_settings(magnet_props, scene_settings) -> None:
    """Copy the current legacy scene field-line settings onto one magnet source."""
    field_line_settings = magnet_props.field_line
    if int(getattr(field_line_settings, "migration_version", 0)) >= 1:
        ensure_field_line_ring_styles(field_line_settings, int(field_line_settings.seed_ring_count))
        return

    ensure_scene_field_line_settings_migrated(scene_settings)
    legacy_seed_count_mode = getattr(scene_settings, "field_line_seed_count_mode", "TOTAL")
    legacy_seed_count = int(getattr(scene_settings, "field_line_seed_count", 48))
    if legacy_seed_count_mode == "PER_MAGNET":
        field_line_settings.seed_budget_mode = "RAW_COUNT"
        field_line_settings.raw_seed_count = legacy_seed_count
        field_line_settings.share_factor = 1
    else:
        field_line_settings.seed_budget_mode = "SHARE_FACTOR"
        field_line_settings.raw_seed_count = legacy_seed_count
        field_line_settings.share_factor = 1

    field_line_settings.trace_poles = getattr(scene_settings, "field_line_trace_poles", "BOTH")
    field_line_settings.seed_offset_scale = float(getattr(scene_settings, "field_line_seed_offset_scale", 0.35))
    field_line_settings.seed_radius_start_scale = float(
        getattr(scene_settings, "field_line_seed_radius_start_scale", 0.08)
    )
    field_line_settings.seed_radius_end_scale = float(
        getattr(scene_settings, "field_line_seed_radius_end_scale", 0.20)
    )
    field_line_settings.north_seed_angle = float(getattr(scene_settings, "field_line_north_seed_angle", 0.0))
    field_line_settings.south_seed_angle = float(getattr(scene_settings, "field_line_south_seed_angle", 0.0))
    field_line_settings.seed_ring_mode = getattr(scene_settings, "field_line_seed_ring_mode", "RING_COUNT")
    field_line_settings.max_seeds_per_ring = int(getattr(scene_settings, "field_line_max_seeds_per_ring", 4))
    field_line_settings.seed_ring_count = int(getattr(scene_settings, "field_line_seed_ring_count", 1))
    field_line_settings.sink_offset_scale = float(getattr(scene_settings, "field_line_sink_offset_scale", 0.35))
    field_line_settings.sink_radius_scale = float(getattr(scene_settings, "field_line_sink_radius_scale", 0.35))
    field_line_settings.use_max_steps_override = False
    field_line_settings.max_steps_override = int(getattr(scene_settings, "field_line_max_steps", 96))
    copy_field_line_ring_styles(
        scene_settings,
        field_line_settings,
        int(field_line_settings.seed_ring_count),
    )
    field_line_settings.migration_version = 1


def ensure_magnet_field_line_settings_initialized(magnet_props, scene_settings) -> None:
    """Initialize one source magnet's field-line settings lazily."""
    if scene_settings is None:
        return
    initialize_magnet_field_line_settings(magnet_props, scene_settings)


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
        update=_on_enable_visualization_changed,
    )
    visualization_mode: EnumProperty(
        name="Visualization",
        items=VISUALIZATION_MODE_ITEMS,
        default="FIELD_LINES",
        update=_on_field_setting_changed,
    )
    update_policy: EnumProperty(
        name="Update",
        items=UPDATE_POLICY_ITEMS,
        default="AUTO",
        update=_on_update_policy_changed,
    )
    quality_mode: EnumProperty(
        name="Quality",
        items=QUALITY_MODE_ITEMS,
        default="BALANCED",
        update=_on_field_setting_changed,
    )
    simulation_enabled: BoolProperty(
        name="Enable Magnetic Simulation",
        description="Allow MagSim-owned magnetic dynamics to step enabled magnets",
        default=False,
        update=_on_simulation_setting_changed,
    )
    simulation_prefer_native: BoolProperty(
        name="Prefer Native Core",
        description="Use the native C ABI dynamics core when it is available, with Python reference fallback",
        default=True,
        update=_on_simulation_setting_changed,
    )
    simulation_fast_free_flight: BoolProperty(
        name="Fast Free-Flight",
        description="Use a lightweight non-contact point-dipole step when exactly one simulated magnet is unlocked",
        default=True,
        update=_on_simulation_setting_changed,
    )
    simulation_live_speed_multiplier: FloatProperty(
        name="Live Speed",
        description="Simulation seconds advanced per real second while live magnetic playback is running",
        default=1.0,
        min=0.0,
        soft_max=20.0,
        precision=3,
    )
    simulation_live_running: BoolProperty(default=False, options={"HIDDEN"})
    simulation_fixed_timestep: FloatProperty(
        name="Fixed Timestep",
        description="Simulation timestep in seconds; Blender units are treated as meters",
        default=1.0 / 120.0,
        min=1.0e-5,
        soft_max=1.0 / 24.0,
        precision=5,
        update=_on_simulation_setting_changed,
    )
    simulation_substeps: IntProperty(
        name="Substeps",
        description="Magnetic dynamics substeps per simulation step",
        default=4,
        min=1,
        soft_max=256,
        update=_on_simulation_setting_changed,
    )
    simulation_gravity: FloatVectorProperty(
        name="Gravity",
        description="Gravity acceleration in Blender units per second squared",
        subtype="ACCELERATION",
        size=3,
        default=(0.0, 0.0, -9.81),
        update=_on_simulation_setting_changed,
    )
    simulation_soften_radius: FloatProperty(
        name="Softening Radius",
        description="Minimum effective pair distance used to keep dipole forces finite",
        default=1.0e-4,
        min=1.0e-9,
        soft_max=1.0,
        precision=6,
        update=_on_simulation_setting_changed,
    )
    simulation_force_scale: FloatProperty(
        name="Force Scale",
        description="Multiplier for magnetic forces after SI-ish dipole evaluation",
        default=10000000.0,
        min=0.0,
        soft_max=1000.0,
        precision=4,
        update=_on_simulation_setting_changed,
    )
    simulation_torque_scale: FloatProperty(
        name="Torque Scale",
        description="Multiplier for magnetic torques after SI-ish dipole evaluation",
        default=10000000.0,
        min=0.0,
        soft_max=1000.0,
        precision=4,
        update=_on_simulation_setting_changed,
    )
    simulation_interaction_cutoff: FloatProperty(
        name="Interaction Cutoff",
        description="Optional maximum interaction distance; 0 disables cutoff",
        default=0.0,
        min=0.0,
        soft_max=100.0,
        precision=3,
        update=_on_simulation_setting_changed,
    )
    simulation_solver_iterations: IntProperty(
        name="Solver Iterations",
        description="Native rigid-body solver iteration count target for the Bullet-backed bridge",
        default=10,
        min=1,
        soft_max=1000,
        update=_on_simulation_setting_changed,
    )
    simulation_fluid_velocity: FloatVectorProperty(
        name="Fluid Velocity",
        description="Scene-level fluid velocity used by the first drag adapter",
        subtype="VELOCITY",
        size=3,
        default=(0.0, 0.0, 0.0),
        update=_on_simulation_setting_changed,
    )
    simulation_default_fluid_linear_drag: FloatProperty(
        name="Default Linear Drag",
        description="Scene default linear drag coefficient for fluid-coupled magnetic bodies",
        default=0.0,
        min=0.0,
        soft_max=100.0,
        precision=4,
        update=_on_simulation_setting_changed,
    )
    simulation_default_fluid_angular_drag: FloatProperty(
        name="Default Angular Drag",
        description="Scene default angular drag coefficient for fluid-coupled magnetic bodies",
        default=0.0,
        min=0.0,
        soft_max=100.0,
        precision=4,
        update=_on_simulation_setting_changed,
    )
    simulation_bake_frame_count: IntProperty(
        name="Bake Frames",
        description="Number of frames to bake when using the magnetic simulation bake operator",
        default=120,
        min=1,
        soft_max=10000,
    )
    simulation_bake_field_lines: BoolProperty(
        name="Refresh Lines On Playback",
        description="Refresh the live field-line overlay during playback of baked magnetic motion without creating per-frame curve objects",
        default=False,
        update=_on_simulation_setting_changed,
    )
    simulation_native_available: BoolProperty(default=False, options={"HIDDEN"})
    simulation_native_bullet_available: BoolProperty(default=False, options={"HIDDEN"})
    simulation_backend_status: StringProperty(
        name="Backend Status",
        description="Last magnetic simulation backend status",
        default="Magnetic simulation has not stepped yet.",
    )
    field_line_settings_migration_version: IntProperty(default=0, options={"HIDDEN"})
    field_line_global_seed_cap_enabled: BoolProperty(
        name="Use Global Seed Cap",
        description="Limit share-factor magnets with one scene-wide seed cap",
        default=True,
        update=_on_field_setting_changed,
    )
    field_line_global_seed_cap: IntProperty(
        name="Global Seed Cap",
        description="Scene-wide maximum seed count used when the global seed cap is enabled",
        default=48,
        min=1,
        soft_max=8192,
        update=_on_field_setting_changed,
    )
    field_line_seed_count_mode: EnumProperty(
        name="Seed Budget",
        items=SEED_COUNT_MODE_ITEMS,
        default="TOTAL",
        update=_on_field_setting_changed,
    )
    field_line_seed_count: IntProperty(
        name="Max Seeds",
        description="Maximum number of field-line seeds to attempt during preview generation",
        default=48,
        min=1,
        soft_max=8192,
        update=_on_field_setting_changed,
    )
    field_line_step_size: FloatProperty(
        name="Step Size",
        description="Distance between streamline integration samples",
        default=0.25,
        min=0.001,
        soft_max=2.0,
        precision=4,
        update=_on_field_setting_changed,
    )
    field_line_max_steps: IntProperty(
        name="Max Steps",
        description="Maximum integration steps per half-streamline",
        default=96,
        min=1,
        soft_max=131072,
        update=_on_field_setting_changed,
    )
    field_line_seed_offset_scale: FloatProperty(
        name="Seed Offset",
        description="Multiplier on magnet size used to place field-line seeds away from the source center",
        default=0.35,
        min=0.01,
        soft_max=2.0,
        precision=3,
        update=_on_field_setting_changed,
    )
    field_line_seed_radius_start_scale: FloatProperty(
        name="Seed Radius Start",
        description="Inner ring radius multiplier based on magnet thickness",
        default=0.08,
        min=0.0,
        soft_max=2.0,
        precision=3,
        update=_on_field_setting_changed,
    )
    field_line_seed_radius_end_scale: FloatProperty(
        name="Seed Radius End",
        description="Outer ring radius multiplier based on magnet thickness",
        default=0.20,
        min=0.0,
        soft_max=2.0,
        precision=3,
        update=_on_field_setting_changed,
    )
    field_line_north_seed_angle: FloatProperty(
        name="North Seed Angle",
        description="Rotation of north-side seed rings around the magnet axis",
        default=0.0,
        subtype="ANGLE",
        update=_on_field_setting_changed,
    )
    field_line_south_seed_angle: FloatProperty(
        name="South Seed Angle",
        description="Additional rotation of south-side seed rings after the automatic opposite-side offset",
        default=0.0,
        subtype="ANGLE",
        update=_on_field_setting_changed,
    )
    field_line_trace_poles: EnumProperty(
        name="Trace From",
        items=TRACE_POLE_ITEMS,
        default="BOTH",
        update=_on_field_setting_changed,
    )
    field_line_seed_ring_mode: EnumProperty(
        name="Seed Rings",
        description="Choose how seed rings are determined",
        items=SEED_RING_MODE_ITEMS,
        default="RING_COUNT",
        update=_on_field_setting_changed,
    )
    field_line_max_seeds_per_ring: IntProperty(
        name="Max Seeds/Ring",
        description="Maximum number of seeds assigned to a single ring before additional rings are added",
        default=4,
        min=1,
        soft_max=256,
        update=_on_field_setting_changed,
    )
    field_line_seed_ring_count: IntProperty(
        name="Number of Rings",
        description="Explicit number of concentric seed rings to use",
        default=1,
        min=1,
        soft_max=64,
        update=_on_field_setting_changed,
    )
    field_line_ring_styles: CollectionProperty(type=MagneticSandboxFieldLineRingStyle)
    field_line_sink_offset_scale: FloatProperty(
        name="Sink Offset",
        description="Multiplier on magnet size used to place sink centers away from the source center",
        default=0.35,
        min=0.01,
        soft_max=2.0,
        precision=3,
        update=_on_field_setting_changed,
    )
    field_line_sink_radius_scale: FloatProperty(
        name="Sink Radius",
        description="Multiplier on magnet thickness used for the sink sphere radius",
        default=0.35,
        min=0.0,
        soft_max=2.0,
        precision=3,
        update=_on_field_setting_changed,
    )
    field_line_worker_count: IntProperty(
        name="Worker Threads",
        description="Number of parallel trace workers to use for complete field-line trace jobs",
        default=8,
        min=1,
        soft_max=64,
        update=_on_field_setting_changed,
    )
    field_line_acceleration_mode: EnumProperty(
        name="Acceleration",
        items=TRACE_ACCELERATION_MODE_ITEMS,
        default="AUTO",
        update=_on_field_setting_changed,
    )
    field_line_gpu_strategy: EnumProperty(
        name="GPU Strategy",
        description="Choose the GPU tracing strategy when acceleration is allowed, including explicit overlap experiments",
        items=GPU_STRATEGY_MODE_ITEMS,
        default="AUTO",
        update=_on_field_setting_changed,
    )
    field_line_gpu_min_traces: IntProperty(
        name="Min GPU Traces",
        description="Minimum uncached trace count before AUTO considers routing a request to the GPU",
        default=128,
        min=1,
        soft_max=65536,
        update=_on_field_setting_changed,
    )
    field_line_gpu_min_step_samples: IntProperty(
        name="Min GPU Step Samples",
        description="Minimum estimated uncached step-sample budget before AUTO considers routing a request to the GPU",
        default=8_192,
        min=1,
        soft_max=4_194_304,
        update=_on_field_setting_changed,
    )
    field_line_gpu_max_point_buffer_mb: IntProperty(
        name="Max GPU Point Buffer (MB)",
        description="Maximum estimated point-buffer size allowed for one GPU request before it stays on the CPU",
        default=768,
        min=1,
        soft_max=8192,
        update=_on_field_setting_changed,
    )
    field_line_gpu_auto_epoch_trace_threshold: IntProperty(
        name="Auto Epoch Trace Threshold",
        description="Minimum uncached trace count before GPU Auto prefers the epoch-compaction provider",
        default=512,
        min=1,
        soft_max=65536,
        update=_on_field_setting_changed,
    )
    field_line_gpu_auto_epoch_step_budget_threshold: IntProperty(
        name="Auto Epoch Step Budget",
        description="Minimum estimated uncached step-sample budget before GPU Auto prefers the epoch-compaction provider",
        default=32_768,
        min=1,
        soft_max=16_777_216,
        update=_on_field_setting_changed,
    )
    field_line_gpu_epoch_step_count: IntProperty(
        name="Epoch Step Count",
        description="Maximum number of GPU trace steps per survivor-compaction epoch",
        default=8,
        min=1,
        soft_max=1024,
        update=_on_field_setting_changed,
    )
    field_line_gpu_summation_strategy: EnumProperty(
        name="Summation Strategy",
        items=GPU_SUMMATION_STRATEGY_ITEMS,
        default="AUTO",
        update=_on_field_setting_changed,
    )
    field_line_gpu_tiled_magnet_threshold: IntProperty(
        name="Tiled Magnet Threshold",
        description="Minimum magnet count before AUTO switches from trace-parallel to tiled field summation",
        default=32,
        min=1,
        soft_max=4096,
        update=_on_field_setting_changed,
    )
    field_line_gpu_tile_size: IntProperty(
        name="Tile Size",
        description="How many magnets to accumulate in each GPU summation tile",
        default=64,
        min=1,
        soft_max=4096,
        update=_on_field_setting_changed,
    )
    field_line_gpu_hybrid_prefix_step_count: IntProperty(
        name="Prefix Step Count",
        description="Maximum number of GPU prefix steps before Hybrid hands surviving traces to the CPU tail",
        default=16,
        min=1,
        soft_max=4096,
        update=_on_field_setting_changed,
    )
    field_line_gpu_overlap_warmup_prefix_steps: IntProperty(
        name="Warmup Prefix Steps",
        description="Initial GPU prefix length before the dynamic overlap scheduler computes per-trace descriptors",
        default=8,
        min=1,
        soft_max=4096,
        update=_on_field_setting_changed,
    )
    field_line_gpu_overlap_checkpoint_step_count: IntProperty(
        name="Checkpoint Step Count",
        description="GPU checkpoint length used before overlap survivors are re-described and rebucketed",
        default=16,
        min=1,
        soft_max=4096,
        update=_on_field_setting_changed,
    )
    field_line_gpu_overlap_min_bucket_traces: IntProperty(
        name="Min Bucket Traces",
        description="Minimum survivor count required before the overlap scheduler treats a GPU bucket as dense/coherent",
        default=128,
        min=1,
        soft_max=65536,
        update=_on_field_setting_changed,
    )
    field_line_gpu_overlap_max_bucket_spread: FloatProperty(
        name="Max Bucket Spread",
        description="Maximum normalized predicted-remaining-work spread allowed for one dense GPU overlap bucket",
        default=0.45,
        min=0.0,
        soft_max=4.0,
        precision=3,
        update=_on_field_setting_changed,
    )
    field_line_gpu_overlap_sink_finish_score_threshold: FloatProperty(
        name="Sink Finish Score",
        description="Composite finishing-score threshold above which the overlap scheduler prefers to keep survivors on the GPU",
        default=0.75,
        min=0.0,
        soft_max=4.0,
        precision=3,
        update=_on_field_setting_changed,
    )
    field_line_gpu_overlap_long_tail_checkpoint_limit: IntProperty(
        name="Long-Tail Checkpoint Limit",
        description="How many poor-shrinkage GPU checkpoints a survivor can survive before the overlap scheduler migrates it to CPU",
        default=4,
        min=1,
        soft_max=64,
        update=_on_field_setting_changed,
    )
    field_line_gpu_overlap_cpu_reserve_threads: IntProperty(
        name="CPU Reserve Threads",
        description="How many configured CPU worker slots to hold back when overlap mode is keeping the GPU busy at the same time",
        default=2,
        min=0,
        soft_max=64,
        update=_on_field_setting_changed,
    )
    field_line_gpu_overlap_cpu_assignment_multiplier: IntProperty(
        name="CPU Assign Multiplier",
        description="How many traces per reserved overlap CPU worker may be handed to the CPU at one checkpoint before overflow stays on the GPU side",
        default=2,
        min=1,
        soft_max=64,
        update=_on_field_setting_changed,
    )
    field_line_gpu_overlap_enable_neighbor_priors: BoolProperty(
        name="Enable Neighbor Priors",
        description="Use nearby completed traces from the same source/pole/ring neighborhood as soft priors when overlap mode predicts remaining work",
        default=True,
        update=_on_field_setting_changed,
    )
    field_line_gpu_overlap_enable_cooperative_kernel: BoolProperty(
        name="Enable Cooperative Kernel",
        description="Use the warp-per-trace cooperative GPU field-summation kernel for overlap mode when available",
        default=True,
        update=_on_field_setting_changed,
    )
    field_line_benchmark_quality_modes_csv: StringProperty(
        name="Quality Modes",
        description="Comma-separated quality modes for the benchmark sweep; valid values: FAST, BALANCED, QUALITY",
        default=DEFAULT_BENCHMARK_QUALITY_MODES_CSV,
    )
    field_line_benchmark_max_seed_counts_csv: StringProperty(
        name="Global Seed Caps",
        description="Comma-separated scene-global seed-cap values used as workload variants during the benchmark sweep",
        default=DEFAULT_BENCHMARK_MAX_SEEDS_CSV,
    )
    field_line_benchmark_max_steps_csv: StringProperty(
        name="Max Steps",
        description="Comma-separated Max Steps values used as workload variants during the benchmark sweep",
        default=DEFAULT_BENCHMARK_MAX_STEPS_CSV,
    )
    field_line_benchmark_step_sizes_csv: StringProperty(
        name="Step Sizes",
        description="Comma-separated Step Size values used as workload variants during the benchmark sweep",
        default=DEFAULT_BENCHMARK_STEP_SIZES_CSV,
    )
    field_line_benchmark_acceleration_modes_csv: StringProperty(
        name="Acceleration Modes",
        description="Comma-separated acceleration families to include in the benchmark sweep; valid values: AUTO, CPU_ONLY, GPU_PREFERRED",
        default=DEFAULT_BENCHMARK_ACCELERATION_MODES_CSV,
    )
    field_line_benchmark_gpu_strategies_csv: StringProperty(
        name="GPU Strategies",
        description="Comma-separated GPU strategy values used for forced-GPU benchmark cases; valid values: AUTO, TRACE_PARALLEL, TILED, EPOCH, HYBRID, OVERLAP_DYNAMIC",
        default=DEFAULT_BENCHMARK_GPU_STRATEGIES_CSV,
    )
    field_line_benchmark_worker_counts_csv: StringProperty(
        name="Worker Counts",
        description="Comma-separated CPU worker counts used by the CPU-only sweep",
        default=DEFAULT_BENCHMARK_WORKER_COUNTS_CSV,
    )
    field_line_benchmark_min_gpu_traces_csv: StringProperty(
        name="Min GPU Traces",
        description="Comma-separated AUTO threshold values for minimum uncached trace count",
        default=DEFAULT_BENCHMARK_MIN_GPU_TRACES_CSV,
    )
    field_line_benchmark_min_gpu_step_samples_csv: StringProperty(
        name="Min GPU Step Samples",
        description="Comma-separated AUTO threshold values for estimated uncached step-sample budget",
        default=DEFAULT_BENCHMARK_MIN_GPU_STEP_SAMPLES_CSV,
    )
    field_line_benchmark_max_gpu_point_buffer_mb_csv: StringProperty(
        name="Max GPU Point Buffer (MB)",
        description="Comma-separated AUTO/GPU guard values for estimated point-buffer size",
        default=DEFAULT_BENCHMARK_MAX_GPU_POINT_BUFFER_MB_CSV,
    )
    field_line_benchmark_auto_epoch_trace_threshold_csv: StringProperty(
        name="Auto Epoch Trace Thresholds",
        description="Comma-separated AUTO threshold values for preferring the epoch GPU provider by uncached trace count",
        default=DEFAULT_BENCHMARK_AUTO_EPOCH_TRACE_THRESHOLD_CSV,
    )
    field_line_benchmark_auto_epoch_step_budget_threshold_csv: StringProperty(
        name="Auto Epoch Step Budgets",
        description="Comma-separated AUTO threshold values for preferring the epoch GPU provider by estimated step-sample budget",
        default=DEFAULT_BENCHMARK_AUTO_EPOCH_STEP_BUDGET_CSV,
    )
    field_line_benchmark_epoch_step_counts_csv: StringProperty(
        name="Epoch Step Counts",
        description="Comma-separated epoch sizes used for GPU Epoch and GPU Hybrid benchmark cases",
        default=DEFAULT_BENCHMARK_EPOCH_STEP_COUNTS_CSV,
    )
    field_line_benchmark_summation_strategies_csv: StringProperty(
        name="Summation Strategies",
        description="Comma-separated summation strategies for GPU Epoch and GPU Hybrid cases; valid values: AUTO, TRACE_PARALLEL, TILED",
        default=DEFAULT_BENCHMARK_SUMMATION_STRATEGIES_CSV,
    )
    field_line_benchmark_tiled_magnet_thresholds_csv: StringProperty(
        name="Tiled Magnet Thresholds",
        description="Comma-separated tiled-magnet thresholds used by GPU Epoch AUTO summation cases",
        default=DEFAULT_BENCHMARK_TILED_MAGNET_THRESHOLDS_CSV,
    )
    field_line_benchmark_tile_sizes_csv: StringProperty(
        name="Tile Sizes",
        description="Comma-separated tile sizes used by tiled GPU benchmark cases",
        default=DEFAULT_BENCHMARK_TILE_SIZES_CSV,
    )
    field_line_benchmark_hybrid_prefix_step_counts_csv: StringProperty(
        name="Hybrid Prefix Step Counts",
        description="Comma-separated GPU prefix-step counts used by GPU Hybrid benchmark cases",
        default=DEFAULT_BENCHMARK_HYBRID_PREFIX_STEP_COUNTS_CSV,
    )
    field_line_benchmark_overlap_warmup_prefix_steps_csv: StringProperty(
        name="Overlap Warmup Prefix Steps",
        description="Comma-separated warmup prefix lengths used by GPU Overlap Dynamic benchmark cases",
        default=DEFAULT_BENCHMARK_OVERLAP_WARMUP_PREFIX_STEPS_CSV,
    )
    field_line_benchmark_overlap_checkpoint_step_counts_csv: StringProperty(
        name="Overlap Checkpoint Step Counts",
        description="Comma-separated checkpoint lengths used by GPU Overlap Dynamic benchmark cases",
        default=DEFAULT_BENCHMARK_OVERLAP_CHECKPOINT_STEP_COUNTS_CSV,
    )
    field_line_benchmark_overlap_min_bucket_traces_csv: StringProperty(
        name="Overlap Min Bucket Traces",
        description="Comma-separated minimum dense-bucket sizes used by GPU Overlap Dynamic benchmark cases",
        default=DEFAULT_BENCHMARK_OVERLAP_MIN_BUCKET_TRACES_CSV,
    )
    field_line_benchmark_overlap_max_bucket_spread_csv: StringProperty(
        name="Overlap Max Bucket Spread",
        description="Comma-separated maximum normalized bucket-spread values used by GPU Overlap Dynamic benchmark cases",
        default=DEFAULT_BENCHMARK_OVERLAP_MAX_BUCKET_SPREAD_CSV,
    )
    field_line_benchmark_overlap_sink_finish_thresholds_csv: StringProperty(
        name="Overlap Sink Finish Thresholds",
        description="Comma-separated finishing-score thresholds used by GPU Overlap Dynamic benchmark cases",
        default=DEFAULT_BENCHMARK_OVERLAP_SINK_FINISH_THRESHOLD_CSV,
    )
    field_line_benchmark_overlap_long_tail_limits_csv: StringProperty(
        name="Overlap Long Tail Limits",
        description="Comma-separated poor-shrinkage checkpoint limits used by GPU Overlap Dynamic benchmark cases",
        default=DEFAULT_BENCHMARK_OVERLAP_LONG_TAIL_LIMIT_CSV,
    )
    field_line_benchmark_overlap_cpu_reserve_threads_csv: StringProperty(
        name="Overlap CPU Reserve Threads",
        description="Comma-separated CPU reserve-thread counts used by GPU Overlap Dynamic benchmark cases",
        default=DEFAULT_BENCHMARK_OVERLAP_CPU_RESERVE_THREADS_CSV,
    )
    field_line_benchmark_overlap_cpu_assignment_multipliers_csv: StringProperty(
        name="Overlap CPU Assign Multipliers",
        description="Comma-separated traces-per-worker multipliers used to cap CPU handoff volume for GPU Overlap Dynamic benchmark cases",
        default=DEFAULT_BENCHMARK_OVERLAP_CPU_ASSIGNMENT_MULTIPLIER_CSV,
    )
    field_line_benchmark_overlap_enable_neighbor_priors_csv: StringProperty(
        name="Overlap Enable Neighbor Priors",
        description="Comma-separated TRUE/FALSE values controlling neighborhood priors for GPU Overlap Dynamic benchmark cases",
        default=DEFAULT_BENCHMARK_OVERLAP_ENABLE_NEIGHBOR_PRIORS_CSV,
    )
    field_line_benchmark_overlap_enable_cooperative_kernel_csv: StringProperty(
        name="Overlap Enable Cooperative Kernel",
        description="Comma-separated TRUE/FALSE values controlling the cooperative GPU field kernel for GPU Overlap Dynamic benchmark cases",
        default=DEFAULT_BENCHMARK_OVERLAP_ENABLE_COOPERATIVE_KERNEL_CSV,
    )
    dipole_transition_screen_fraction: FloatProperty(
        name="Dipole LOD Threshold",
        description="Internal threshold for switching small viewport magnets to dipole preview",
        default=DEFAULT_DIPOLE_TRANSITION_SCREEN_FRACTION,
        min=0.0,
        max=1.0,
        options={"HIDDEN"},
    )


class MagneticSandboxMagnetFieldLineSettings(PropertyGroup):
    """Per-magnet field-line placement and budgeting settings."""

    migration_version: IntProperty(default=0, options={"HIDDEN"})
    seed_budget_mode: EnumProperty(
        name="Seed Budget Mode",
        items=MAGNET_SEED_BUDGET_MODE_ITEMS,
        default="RAW_COUNT",
        update=_on_field_setting_changed,
    )
    raw_seed_count: IntProperty(
        name="Raw Seed Count",
        description="Explicit seed count contributed by this magnet when the global seed cap is off or when raw-count mode is selected",
        default=48,
        min=0,
        soft_max=8192,
        update=_on_field_setting_changed,
    )
    share_factor: IntProperty(
        name="Share Factor",
        description="Weighted share of the scene-wide global seed cap for this magnet when share-factor mode is selected",
        default=1,
        min=1,
        soft_max=1024,
        update=_on_field_setting_changed,
    )
    trace_poles: EnumProperty(
        name="Trace From",
        items=TRACE_POLE_ITEMS,
        default="BOTH",
        update=_on_field_setting_changed,
    )
    use_max_steps_override: BoolProperty(
        name="Use Max Steps Override",
        description="Use this magnet's own max-step budget for traces launched from its seeds instead of the scene-global max-step value",
        default=False,
        update=_on_field_setting_changed,
    )
    max_steps_override: IntProperty(
        name="Max Steps Override",
        description="Per-magnet max-step budget for traces launched from this source when the override is enabled",
        default=96,
        min=0,
        soft_max=131072,
        update=_on_field_setting_changed,
    )
    seed_offset_scale: FloatProperty(
        name="Seed Offset",
        description="Multiplier on magnet size used to place this magnet's field-line seeds away from the source center",
        default=0.35,
        min=0.01,
        soft_max=2.0,
        precision=3,
        update=_on_field_setting_changed,
    )
    seed_radius_start_scale: FloatProperty(
        name="Seed Radius Start",
        description="Inner ring radius multiplier based on this magnet's thickness",
        default=0.08,
        min=0.0,
        soft_max=2.0,
        precision=3,
        update=_on_field_setting_changed,
    )
    seed_radius_end_scale: FloatProperty(
        name="Seed Radius End",
        description="Outer ring radius multiplier based on this magnet's thickness",
        default=0.20,
        min=0.0,
        soft_max=2.0,
        precision=3,
        update=_on_field_setting_changed,
    )
    north_seed_angle: FloatProperty(
        name="North Seed Angle",
        description="Rotation of this magnet's north-side seed rings around the magnet axis",
        default=0.0,
        subtype="ANGLE",
        update=_on_field_setting_changed,
    )
    south_seed_angle: FloatProperty(
        name="South Seed Angle",
        description="Additional rotation of this magnet's south-side seed rings after the automatic opposite-side offset",
        default=0.0,
        subtype="ANGLE",
        update=_on_field_setting_changed,
    )
    seed_ring_mode: EnumProperty(
        name="Seed Rings",
        description="Choose how this magnet's seed rings are determined",
        items=SEED_RING_MODE_ITEMS,
        default="RING_COUNT",
        update=_on_field_setting_changed,
    )
    max_seeds_per_ring: IntProperty(
        name="Max Seeds/Ring",
        description="Maximum seeds assigned to one ring of this magnet before additional rings are added",
        default=4,
        min=1,
        soft_max=256,
        update=_on_field_setting_changed,
    )
    seed_ring_count: IntProperty(
        name="Number of Rings",
        description="Explicit number of concentric seed rings to use for this magnet",
        default=1,
        min=1,
        soft_max=64,
        update=_on_field_setting_changed,
    )
    field_line_ring_styles: CollectionProperty(type=MagneticSandboxFieldLineRingStyle)
    sink_offset_scale: FloatProperty(
        name="Sink Offset",
        description="Multiplier on magnet size used to place this magnet's sink centers away from the source center",
        default=0.35,
        min=0.01,
        soft_max=2.0,
        precision=3,
        update=_on_field_setting_changed,
    )
    sink_radius_scale: FloatProperty(
        name="Sink Radius",
        description="Multiplier on magnet thickness used for this magnet's sink sphere radius",
        default=0.35,
        min=0.0,
        soft_max=2.0,
        precision=3,
        update=_on_field_setting_changed,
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
        update=_on_is_source_changed,
    )
    shape: EnumProperty(
        name="Shape",
        description="Analytic primitive used by the solver",
        items=MAGNET_SHAPE_ITEMS,
        default="CUBOID",
        update=_on_field_setting_changed,
    )
    magnetization_axis: EnumProperty(
        name="Magnetization Axis",
        description="Local axis that defines north-to-south orientation",
        items=MAGNETIZATION_AXIS_ITEMS,
        default="POS_Z",
        update=_on_field_setting_changed,
    )
    magnetization_strength: FloatProperty(
        name="Strength",
        description="Relative magnetization strength used by the solver",
        default=1.0,
        min=0.0,
        soft_max=10.0,
        precision=4,
        update=_on_field_setting_changed,
    )
    simulation_enabled: BoolProperty(
        name="Simulate Body",
        description="Let the MagSim dynamics bridge advance this magnet as a magnetic rigid body",
        default=False,
        update=_on_simulation_setting_changed,
    )
    simulation_locked: BoolProperty(
        name="Locked Body",
        description="Keep this magnet fixed while it still contributes magnetic field and collision geometry to other simulated magnets",
        default=False,
        update=_on_simulation_setting_changed,
    )
    simulation_use_rigid_body_mass: BoolProperty(
        name="Use Rigid Body Mass",
        description="Use Blender rigid-body mass as the authoring value when available",
        default=False,
        update=_on_simulation_setting_changed,
    )
    simulation_mass: FloatProperty(
        name="Mass",
        description="MagSim body mass in kilograms when not using Blender rigid-body mass",
        default=0.1,
        min=0.001,
        soft_max=1000.0,
        precision=4,
        update=_on_simulation_setting_changed,
    )
    simulation_moment_mode: EnumProperty(
        name="Moment",
        description="Set magnetic moment explicitly or scale to magnet 'strength' and its volume",
        items=SIMULATION_MOMENT_MODE_ITEMS,
        default="EXPLICIT_MOMENT",
        update=_on_field_setting_changed,
    )
    simulation_explicit_moment: FloatProperty(
        name="Dipole Moment",
        description="Explicit dipole moment magnitude in SI-ish ampere square meter units",
        default=100.0,
        min=0.0,
        soft_max=10000000.0,
        precision=4,
        update=_on_field_setting_changed,
    )
    simulation_collision_shape: EnumProperty(
        name="Collision Shape",
        description="Collision primitive requested from the native dynamics core",
        items=SIMULATION_COLLISION_SHAPE_ITEMS,
        default="AUTO",
        update=_on_simulation_setting_changed,
    )
    simulation_linear_velocity: FloatVectorProperty(
        name="Linear Velocity",
        description="MagSim-owned body velocity in Blender units per second",
        subtype="VELOCITY",
        size=3,
        default=(0.0, 0.0, 0.0),
        update=_on_simulation_setting_changed,
    )
    simulation_angular_velocity: FloatVectorProperty(
        name="Angular Velocity",
        description="MagSim-owned angular velocity in radians per second",
        subtype="XYZ",
        size=3,
        default=(0.0, 0.0, 0.0),
        update=_on_simulation_setting_changed,
    )
    simulation_linear_damping: FloatProperty(
        name="Linear Damping",
        description="Reference-step linear damping coefficient",
        default=0.0,
        min=0.0,
        soft_max=10.0,
        precision=4,
        update=_on_simulation_setting_changed,
    )
    simulation_angular_damping: FloatProperty(
        name="Angular Damping",
        description="Reference-step angular damping coefficient",
        default=0.0,
        min=0.0,
        soft_max=10.0,
        precision=4,
        update=_on_simulation_setting_changed,
    )
    simulation_fluid_drag_enabled: BoolProperty(
        name="Fluid Drag",
        description="Apply the first fluid-coupling drag model to this magnetic body",
        default=False,
        update=_on_simulation_setting_changed,
    )
    simulation_fluid_linear_drag: FloatProperty(
        name="Fluid Linear Drag",
        description="Per-body fluid linear drag coefficient; 0 uses the scene default",
        default=0.0,
        min=0.0,
        soft_max=100.0,
        precision=4,
        update=_on_simulation_setting_changed,
    )
    simulation_fluid_angular_drag: FloatProperty(
        name="Fluid Angular Drag",
        description="Per-body fluid angular drag coefficient; 0 uses the scene default",
        default=0.0,
        min=0.0,
        soft_max=100.0,
        precision=4,
        update=_on_simulation_setting_changed,
    )
    diagnostic_overlay_enabled: BoolProperty(
        name="Force/Torque Overlay",
        description="Draw force, torque, precession, angular-response, and predicted center-path diagnostics for this magnet",
        default=False,
        update=_on_diagnostic_setting_changed,
    )
    diagnostic_show_force: BoolProperty(
        name="Force",
        description="Draw the net force vector used by the free-flight diagnostic predictor",
        default=True,
        update=_on_diagnostic_setting_changed,
    )
    diagnostic_force_scale: FloatProperty(
        name="Force Scale",
        description="Viewport scale applied to the diagnostic force vector",
        default=1.0,
        min=0.0,
        soft_max=100.0,
        precision=4,
        update=_on_diagnostic_setting_changed,
    )
    diagnostic_force_color: FloatVectorProperty(
        name="Force Color",
        description="Color for the diagnostic force vector",
        subtype="COLOR",
        size=3,
        min=0.0,
        max=1.0,
        default=(0.2, 1.0, 0.25),
        update=_on_diagnostic_setting_changed,
    )
    diagnostic_show_torque: BoolProperty(
        name="Torque",
        description="Draw a curved arrow around the raw magnetic torque axis, anchored to the magnet's current body axis",
        default=True,
        update=_on_diagnostic_setting_changed,
    )
    diagnostic_torque_scale: FloatProperty(
        name="Torque Scale",
        description="Viewport scale applied to the magnetic torque curved arrow",
        default=0.2,
        min=0.0,
        soft_max=100.0,
        precision=4,
        update=_on_diagnostic_setting_changed,
    )
    diagnostic_torque_color: FloatVectorProperty(
        name="Torque Color",
        description="Color for the diagnostic torque curved arrow",
        subtype="COLOR",
        size=3,
        min=0.0,
        max=1.0,
        default=(1.0, 0.55, 0.05),
        update=_on_diagnostic_setting_changed,
    )
    diagnostic_show_precession: BoolProperty(
        name="Precession",
        description="Draw the torque-driven gyroscopic precession-rate curved arrow derived from existing angular momentum and torque",
        default=True,
        update=_on_diagnostic_setting_changed,
    )
    diagnostic_precession_scale: FloatProperty(
        name="Precession Scale",
        description="Viewport scale applied to the precession-rate curved arrow",
        default=1.0,
        min=0.0,
        soft_max=100.0,
        precision=4,
        update=_on_diagnostic_setting_changed,
    )
    diagnostic_precession_color: FloatVectorProperty(
        name="Precession Color",
        description="Color for the diagnostic precession curved arrow",
        subtype="COLOR",
        size=3,
        min=0.0,
        max=1.0,
        default=(0.15, 0.6, 1.0),
        update=_on_diagnostic_setting_changed,
    )
    diagnostic_show_angular_response: BoolProperty(
        name="Axis Response",
        description="Draw the torque-driven one-step axis-response arrow that combines gyroscopic precession with the direct tilt kick from torque",
        default=True,
        update=_on_diagnostic_setting_changed,
    )
    diagnostic_angular_response_scale: FloatProperty(
        name="Response Scale",
        description="Viewport scale applied to the axis-response curved arrow",
        default=0.005,
        min=0.0,
        soft_max=100.0,
        precision=6,
        update=_on_diagnostic_setting_changed,
    )
    diagnostic_angular_response_color: FloatVectorProperty(
        name="Response Color",
        description="Color for the diagnostic axis-response curved arrow",
        subtype="COLOR",
        size=3,
        min=0.0,
        max=1.0,
        default=(1.0, 0.95, 0.15),
        update=_on_diagnostic_setting_changed,
    )
    diagnostic_show_trajectory: BoolProperty(
        name="Trajectory",
        description="Draw the predicted free-flight center path for this magnet against the current fixed source layout",
        default=True,
        update=_on_diagnostic_setting_changed,
    )
    diagnostic_trajectory_steps: IntProperty(
        name="Trajectory Steps",
        description="Number of scene-timestep samples in the predicted free-flight center path",
        default=240,
        min=1,
        soft_max=10000,
        update=_on_diagnostic_setting_changed,
    )
    diagnostic_trajectory_color: FloatVectorProperty(
        name="Trajectory Color",
        description="Color for the predicted free-flight center path",
        subtype="COLOR",
        size=3,
        min=0.0,
        max=1.0,
        default=(1.0, 0.0, 1.0),
        update=_on_diagnostic_setting_changed,
    )
    diagnostic_moment_of_inertia: FloatProperty(
        name="Moment Of Inertia",
        description="Override scalar moment of inertia for diagnostic precession/response; 0 derives an approximation from mass and shape",
        default=0.0,
        min=0.0,
        soft_max=1000.0,
        precision=6,
        update=_on_diagnostic_setting_changed,
    )
    simulation_last_force: FloatVectorProperty(
        name="Last Force",
        description="Last computed magnetic simulation force",
        subtype="XYZ",
        size=3,
        default=(0.0, 0.0, 0.0),
    )
    simulation_last_torque: FloatVectorProperty(
        name="Last Torque",
        description="Last computed magnetic simulation torque",
        subtype="XYZ",
        size=3,
        default=(0.0, 0.0, 0.0),
    )
    simulation_last_field: FloatVectorProperty(
        name="Last Field",
        description="Last sampled external magnetic field at this body center",
        size=3,
        default=(0.0, 0.0, 0.0),
    )
    simulation_last_pair_count: IntProperty(
        name="Last Pair Count",
        description="Number of other magnetic bodies that contributed to the last dynamics result",
        default=0,
        min=0,
    )
    field_line: PointerProperty(type=MagneticSandboxMagnetFieldLineSettings)


CLASSES = (
    MagneticSandboxFieldLineRingStyle,
    MagneticSandboxSceneProperties,
    MagneticSandboxMagnetFieldLineSettings,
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
    ensure_all_scene_ring_styles()


def unregister_properties() -> None:
    """Detach the property groups from Scene and Object."""
    if hasattr(bpy.types.Object, "magnetic_sandbox"):
        del bpy.types.Object.magnetic_sandbox
    if hasattr(bpy.types.Scene, "magnetic_sandbox"):
        del bpy.types.Scene.magnetic_sandbox
