"""Create and validate the hybrid-bowl Levitron variant in Blender.

Run from Blender's text editor or with:
blender --python scripts/create_levitron_variant_hybrid_bowl.py
"""

from __future__ import annotations

import math
import sys
from dataclasses import dataclass
from pathlib import Path


REPO_ROOT = Path(r"c:\Users\htregill\Downloads\Blender_magsim")
COLLECTION_NAME = "MagSim Levitron Variant - Hybrid Bowl"
SCENE_SCALE = 100.0
MOMENT_SCALE = SCENE_SCALE * SCENE_SCALE

if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from magnetic_sandbox.solver.dynamics import (  # noqa: E402
    MagneticBodyState,
    MagneticDynamicsOptions,
    evaluate_force_torque,
    step_dynamics_reference,
)
from magnetic_sandbox.solver.math import Vec3, length  # noqa: E402
from magnetic_sandbox.solver.models import MagnetShape, identity_matrix  # noqa: E402
from magnetic_sandbox.solver.native_dynamics import NativeMagSimCore  # noqa: E402


@dataclass(frozen=True)
class RingMagnetGroup:
    key: str
    object_prefix: str
    count: int
    radius: float
    height: float
    signed_moment: float
    size: Vec3
    material_name: str
    color: tuple[float, float, float, float]
    raw_seed_count: int = 6


@dataclass(frozen=True)
class LevitronVariantPreset:
    descriptor: str
    collection_name: str
    description: str
    groups: tuple[RingMagnetGroup, ...]
    hover_height: float
    top_initial_offset: Vec3
    top_spin_rpm: float
    top_mass: float
    top_moment: float
    top_size: Vec3
    fixed_timestep: float
    substeps: int
    gravity: Vec3
    soften_radius: float
    solver_iterations: int
    torque_scale_multiplier: float
    linear_damping: float
    angular_damping: float
    validation_steps: int
    validation_radius_limit: float
    validation_min_height: float
    validation_max_height: float
    validation_max_tilt_degrees: float
    validation_hard_radius_limit: float
    validation_hard_height_margin: float


@dataclass(frozen=True)
class LevitronVariantSimulationSummary:
    descriptor: str
    steps: int
    completed_steps: int
    force_scale: float
    final_position: Vec3
    final_angular_velocity: Vec3
    max_radius: float
    min_height: float
    max_height: float
    max_tilt_degrees: float
    escaped: bool
    escape_step: int | None


DEFAULT_BASE_SIZE: Vec3 = (0.016 * SCENE_SCALE, 0.016 * SCENE_SCALE, 0.012 * SCENE_SCALE)
DEFAULT_TOP_SIZE: Vec3 = (0.032 * SCENE_SCALE, 0.032 * SCENE_SCALE, 0.018 * SCENE_SCALE)
TOP_MASS = 0.022
TOP_MOMENT = 0.18 * MOMENT_SCALE
SUPPORT_RING_MOMENT = 0.35 * MOMENT_SCALE

PRESET = LevitronVariantPreset(
    descriptor="hybrid_bowl",
    collection_name=COLLECTION_NAME,
    description=(
        "Support ring plus the tuned side cage and a very gentle same-polarity high cap. "
        "The top starts off-axis so the broader bowl can be inspected without the stronger late wobble of the earlier hybrid."
    ),
    groups=(
        RingMagnetGroup(
            key="support",
            object_prefix="Support Ring",
            count=12,
            radius=0.050 * SCENE_SCALE,
            height=0.0,
            signed_moment=SUPPORT_RING_MOMENT,
            size=DEFAULT_BASE_SIZE,
            material_name="MagSim Variant Support Ring",
            color=(0.10, 0.28, 0.95, 1.0),
        ),
        RingMagnetGroup(
            key="side_cage",
            object_prefix="Side Cage Ring",
            count=8,
            radius=0.110 * SCENE_SCALE,
            height=0.100 * SCENE_SCALE,
            signed_moment=-0.15 * MOMENT_SCALE,
            size=DEFAULT_BASE_SIZE,
            material_name="MagSim Variant Side Cage",
            color=(0.92, 0.64, 0.12, 1.0),
        ),
        RingMagnetGroup(
            key="cap",
            object_prefix="Hybrid Cap Ring",
            count=12,
            radius=0.090 * SCENE_SCALE,
            height=0.240 * SCENE_SCALE,
            signed_moment=0.03 * MOMENT_SCALE,
            size=DEFAULT_BASE_SIZE,
            material_name="MagSim Variant Hybrid Cap",
            color=(0.18, 0.74, 0.52, 1.0),
        ),
    ),
    hover_height=0.100 * SCENE_SCALE,
    top_initial_offset=(0.20, 0.0, 0.05),
    top_spin_rpm=2400.0,
    top_mass=TOP_MASS,
    top_moment=TOP_MOMENT,
    top_size=DEFAULT_TOP_SIZE,
    fixed_timestep=1.0 / 480.0,
    substeps=8,
    gravity=(0.0, 0.0, -9.81),
    soften_radius=1.0e-5 * SCENE_SCALE,
    solver_iterations=20,
    torque_scale_multiplier=8.0,
    linear_damping=0.0,
    angular_damping=0.0,
    validation_steps=30_000,
    validation_radius_limit=0.50,
    validation_min_height=9.80,
    validation_max_height=10.08,
    validation_max_tilt_degrees=8.5,
    validation_hard_radius_limit=4.0,
    validation_hard_height_margin=4.0,
)


def radians_per_second_from_rpm(rpm: float) -> float:
    return float(rpm) * 2.0 * math.pi / 60.0


def build_variant_bodies(
    preset: LevitronVariantPreset = PRESET,
    *,
    perturb_top: bool = True,
    spin_rpm: float | None = None,
) -> tuple[MagneticBodyState, ...]:
    bodies: list[MagneticBodyState] = []
    for group in preset.groups:
        for index in range(group.count):
            bodies.append(
                MagneticBodyState(
                    stable_id=f"{preset.descriptor}_{group.key}_{index:02d}",
                    shape=MagnetShape.CYLINDER,
                    position=_ring_position(index, group.count, group.radius, group.height),
                    size=group.size,
                    orientation=identity_matrix(),
                    dipole_moment=(0.0, 0.0, group.signed_moment),
                    mass=1.0,
                    locked=True,
                    collision_shape="CYLINDER",
                )
            )

    offset = preset.top_initial_offset if perturb_top else (0.0, 0.0, 0.0)
    rpm = preset.top_spin_rpm if spin_rpm is None else float(spin_rpm)
    bodies.append(
        MagneticBodyState(
            stable_id=f"{preset.descriptor}_top",
            shape=MagnetShape.CYLINDER,
            position=(offset[0], offset[1], preset.hover_height + offset[2]),
            size=preset.top_size,
            orientation=identity_matrix(),
            dipole_moment=(0.0, 0.0, -preset.top_moment),
            angular_velocity=(0.0, 0.0, -radians_per_second_from_rpm(rpm)),
            mass=preset.top_mass,
            locked=False,
            linear_damping=preset.linear_damping,
            angular_damping=preset.angular_damping,
            collision_shape="CYLINDER",
        )
    )
    return tuple(bodies)


def balanced_force_scale(
    preset: LevitronVariantPreset = PRESET,
    *,
    backend=None,
) -> float:
    bodies = build_variant_bodies(preset, perturb_top=False)
    options = MagneticDynamicsOptions(
        fixed_timestep=preset.fixed_timestep,
        substeps=preset.substeps,
        gravity=preset.gravity,
        soften_radius=preset.soften_radius,
        force_scale=1.0,
        torque_scale=1.0,
        solver_iterations=preset.solver_iterations,
    )
    force = evaluate_force_torque(
        bodies,
        options,
        include_gravity=False,
        backend=backend,
    )[-1].force
    upward_force_per_scale = force[2]
    required_weight = -preset.top_mass * preset.gravity[2]
    if upward_force_per_scale <= 0.0 or required_weight <= 0.0:
        raise ValueError("Hybrid-bowl preset does not produce upward magnetic support.")
    return required_weight / upward_force_per_scale


def variant_dynamics_options(
    preset: LevitronVariantPreset = PRESET,
    *,
    force_scale: float | None = None,
    backend=None,
) -> MagneticDynamicsOptions:
    resolved_scale = balanced_force_scale(preset, backend=backend) if force_scale is None else float(force_scale)
    return MagneticDynamicsOptions(
        fixed_timestep=preset.fixed_timestep,
        substeps=preset.substeps,
        gravity=preset.gravity,
        soften_radius=preset.soften_radius,
        force_scale=resolved_scale,
        torque_scale=resolved_scale * preset.torque_scale_multiplier,
        solver_iterations=preset.solver_iterations,
    )


def simulate_variant_preset(
    preset: LevitronVariantPreset = PRESET,
    *,
    step_count: int | None = None,
    spin_rpm: float | None = None,
    backend=None,
) -> LevitronVariantSimulationSummary:
    active = build_variant_bodies(preset, perturb_top=True, spin_rpm=spin_rpm)
    resolved_force_scale = balanced_force_scale(preset, backend=backend)
    options = variant_dynamics_options(preset, force_scale=resolved_force_scale)
    total_steps = preset.validation_steps if step_count is None else max(1, int(step_count))
    max_radius = 0.0
    min_height = float("inf")
    max_height = float("-inf")
    max_tilt_degrees = 0.0
    escape_step: int | None = None

    for step_index in range(total_steps):
        if backend is not None and hasattr(backend, "step_bodies"):
            active = backend.step_bodies(active, options)
        else:
            active = step_dynamics_reference(active, options, backend=backend)
        top = active[-1]
        radius = math.hypot(top.position[0], top.position[1])
        max_radius = max(max_radius, radius)
        min_height = min(min_height, top.position[2])
        max_height = max(max_height, top.position[2])
        max_tilt_degrees = max(max_tilt_degrees, _tilt_from_down_axis_degrees(top.dipole_moment))
        if _has_escaped(preset, top, radius):
            escape_step = step_index + 1
            break

    top = active[-1]
    completed_steps = total_steps if escape_step is None else escape_step
    return LevitronVariantSimulationSummary(
        descriptor=preset.descriptor,
        steps=total_steps,
        completed_steps=completed_steps,
        force_scale=resolved_force_scale,
        final_position=top.position,
        final_angular_velocity=top.angular_velocity,
        max_radius=max_radius,
        min_height=min_height,
        max_height=max_height,
        max_tilt_degrees=max_tilt_degrees,
        escaped=escape_step is not None,
        escape_step=escape_step,
    )


def ensure_addon_registered() -> None:
    import bpy
    import magnetic_sandbox

    if not hasattr(bpy.context.scene, "magnetic_sandbox"):
        magnetic_sandbox.register()


def reset_collection():
    import bpy

    collection = bpy.data.collections.get(COLLECTION_NAME)
    if collection is None:
        collection = bpy.data.collections.new(COLLECTION_NAME)
        bpy.context.scene.collection.children.link(collection)
        return collection

    for obj in tuple(collection.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    return collection


def material(name: str, color: tuple[float, float, float, float]):
    import bpy

    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.diffuse_color = color
    return mat


def link_only_to(collection, obj) -> None:
    if obj.name not in collection.objects.keys():
        collection.objects.link(obj)
    for current in tuple(obj.users_collection):
        if current != collection:
            current.objects.unlink(obj)


def make_cylinder(
    collection,
    *,
    name: str,
    location: tuple[float, float, float],
    size: tuple[float, float, float],
    mat,
):
    import bpy

    bpy.ops.mesh.primitive_cylinder_add(
        vertices=48,
        radius=max(size[0], size[1]) * 0.5,
        depth=size[2],
        location=location,
    )
    obj = bpy.context.object
    obj.name = name
    obj.data.name = f"{name} Mesh"
    obj.data.materials.append(mat)
    link_only_to(collection, obj)
    return obj


def configure_magnet(
    obj,
    *,
    signed_moment: float,
    locked: bool,
    mass: float,
    angular_velocity: tuple[float, float, float] = (0.0, 0.0, 0.0),
    raw_seed_count: int = 6,
) -> None:
    props = obj.magnetic_sandbox
    props.is_source = True
    props.shape = "CYLINDER"
    props.magnetization_axis = "POS_Z" if signed_moment >= 0.0 else "NEG_Z"
    props.magnetization_strength = 1.0
    props.simulation_enabled = True
    props.simulation_locked = locked
    props.simulation_use_rigid_body_mass = False
    props.simulation_mass = mass
    props.simulation_moment_mode = "EXPLICIT_MOMENT"
    props.simulation_explicit_moment = abs(float(signed_moment))
    props.simulation_collision_shape = "CYLINDER"
    props.simulation_linear_velocity = (0.0, 0.0, 0.0)
    props.simulation_angular_velocity = angular_velocity
    props.simulation_linear_damping = PRESET.linear_damping
    props.simulation_angular_damping = PRESET.angular_damping
    props.simulation_fluid_drag_enabled = False
    props.field_line.raw_seed_count = raw_seed_count
    props.field_line.trace_poles = "BOTH"


def configure_scene() -> float:
    import bpy

    scene = bpy.context.scene
    settings = scene.magnetic_sandbox
    scale = balanced_force_scale(PRESET)
    settings.simulation_enabled = True
    settings.simulation_prefer_native = True
    # Match the validation path: use the native Bullet-backed stepper instead of
    # the one-body Python free-flight shortcut during bake/playback.
    settings.simulation_fast_free_flight = False
    settings.simulation_fixed_timestep = PRESET.fixed_timestep
    settings.simulation_substeps = PRESET.substeps
    settings.simulation_gravity = PRESET.gravity
    settings.simulation_soften_radius = PRESET.soften_radius
    settings.simulation_force_scale = scale
    settings.simulation_torque_scale = scale * PRESET.torque_scale_multiplier
    settings.simulation_interaction_cutoff = 0.0
    settings.simulation_solver_iterations = PRESET.solver_iterations
    settings.simulation_bake_frame_count = PRESET.validation_steps
    settings.simulation_bake_field_lines = False
    settings.enable_visualization = True
    settings.visualization_mode = "FIELD_LINES"
    settings.update_policy = "AUTO"
    settings.quality_mode = "BALANCED"
    settings.field_line_step_size = 0.25
    settings.field_line_max_steps = 192
    return scale


def refresh_field_lines_after_setup() -> None:
    import bpy

    from magnetic_sandbox.runtime import runtime_state
    from magnetic_sandbox.visualization import rebuild_field_line_preview, request_field_line_redraw

    state = runtime_state()
    state.invalidate_field_line_preview_cache()
    state.mark_dirty("script:create_levitron_variant_hybrid_bowl")
    rebuild_field_line_preview(bpy.context.scene)
    request_field_line_redraw(bpy.context)


def add_spin_marker(collection, top) -> None:
    import bpy

    radius = max(PRESET.top_size[0], PRESET.top_size[1]) * 0.5
    thickness = max(PRESET.top_size[2] * 0.12, 0.04)
    marker_mat = material("MagSim Variant Top Spin Marker", (1.0, 0.86, 0.08, 1.0))

    bpy.ops.mesh.primitive_cube_add(size=1.0, location=top.location)
    marker = bpy.context.object
    marker.name = "Top Spin Marker"
    marker.data.name = "Top Spin Marker Mesh"
    marker.data.materials.append(marker_mat)
    marker.parent = top
    marker.location = (radius * 0.22, 0.0, PRESET.top_size[2] * 0.60)
    marker.rotation_euler = (0.0, 0.0, 0.0)
    marker.dimensions = (radius * 0.95, radius * 0.14, thickness)
    link_only_to(collection, marker)


def main() -> None:
    ensure_addon_registered()
    collection = reset_collection()

    for group in PRESET.groups:
        group_mat = material(group.material_name, group.color)
        for index in range(group.count):
            obj = make_cylinder(
                collection,
                name=f"{group.object_prefix} {index + 1:02d}",
                location=_ring_position(index, group.count, group.radius, group.height),
                size=group.size,
                mat=group_mat,
            )
            configure_magnet(
                obj,
                signed_moment=group.signed_moment,
                locked=True,
                mass=1.0,
                raw_seed_count=group.raw_seed_count,
            )

    top_mat = material("MagSim Variant Top", (0.95, 0.16, 0.10, 1.0))
    offset = PRESET.top_initial_offset
    top = make_cylinder(
        collection,
        name="Spinning Levitron Top",
        location=(offset[0], offset[1], PRESET.hover_height + offset[2]),
        size=PRESET.top_size,
        mat=top_mat,
    )
    configure_magnet(
        top,
        signed_moment=-PRESET.top_moment,
        locked=False,
        mass=PRESET.top_mass,
        angular_velocity=(0.0, 0.0, -radians_per_second_from_rpm(PRESET.top_spin_rpm)),
        raw_seed_count=12,
    )
    add_spin_marker(collection, top)
    scale = configure_scene()
    refresh_field_lines_after_setup()
    status = NativeMagSimCore.status()
    print(f"Created {COLLECTION_NAME}.")
    print(PRESET.description)
    print(
        f"Validated target: {PRESET.validation_steps} steps at dt={PRESET.fixed_timestep:.6f} s, "
        f"substeps={PRESET.substeps}, top spin {PRESET.top_spin_rpm:.0f} RPM."
    )
    print(
        f"Force scale {scale:.6g}, native dynamics available={status.available}, "
        f"bullet={status.bullet_available}."
    )
    print("Fast Free-Flight is disabled in this preset so Blender bake/playback uses the same native step path that was validated.")
    print("Use Magnetics > Step Magnetic Simulation, Run Magnetic Simulation, or Bake Magnetic Simulation to inspect it.")


def _ring_position(index: int, count: int, radius: float, height: float) -> Vec3:
    angle = 2.0 * math.pi * float(index) / float(count)
    return (float(radius) * math.cos(angle), float(radius) * math.sin(angle), float(height))


def _tilt_from_down_axis_degrees(moment: Vec3) -> float:
    magnitude = length(moment)
    if magnitude <= 0.0:
        return 0.0
    cosine = max(-1.0, min(1.0, -moment[2] / magnitude))
    return math.degrees(math.acos(cosine))


def _has_escaped(preset: LevitronVariantPreset, top: MagneticBodyState, radius: float) -> bool:
    if radius > float(preset.validation_hard_radius_limit):
        return True
    height_margin = float(preset.validation_hard_height_margin)
    if top.position[2] < preset.hover_height - height_margin:
        return True
    if top.position[2] > preset.hover_height + height_margin:
        return True
    return False


if __name__ == "__main__":
    main()
