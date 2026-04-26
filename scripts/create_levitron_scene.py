"""Create and validate a Levitron-style MagSim scene in Blender.

Run from Blender's text editor or with:
blender --python scripts/create_levitron_scene.py
"""

from __future__ import annotations

import math
import sys
from dataclasses import dataclass
from pathlib import Path


REPO_ROOT = Path(r"c:\Users\htregill\Downloads\Blender_magsim")
COLLECTION_NAME = "MagSim Levitron Demo"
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
class LevitronPreset:
    """Constants tuned for the add-on's current point-dipole dynamics."""

    scene_scale: float = SCENE_SCALE
    ring_count: int = 12
    ring_radius: float = 0.050 * SCENE_SCALE
    hover_height: float = 0.090 * SCENE_SCALE
    base_moment: float = 0.35 * MOMENT_SCALE
    top_moment: float = 0.18 * MOMENT_SCALE
    top_mass: float = 0.022
    top_spin_rpm: float = 2400.0
    top_initial_offset: Vec3 = (0.0, 0.0, 0.0)
    base_size: Vec3 = (0.016 * SCENE_SCALE, 0.016 * SCENE_SCALE, 0.012 * SCENE_SCALE)
    top_size: Vec3 = (0.032 * SCENE_SCALE, 0.032 * SCENE_SCALE, 0.018 * SCENE_SCALE)
    fixed_timestep: float = 1.0 / 240.0
    substeps: int = 4
    gravity: Vec3 = (0.0, 0.0, -9.81)
    soften_radius: float = 1.0e-5 * SCENE_SCALE
    linear_damping: float = 0.0
    angular_damping: float = 0.0
    solver_iterations: int = 20
    torque_scale_multiplier: float = 10.0


@dataclass(frozen=True)
class LevitronSimulationSummary:
    """Compact trajectory summary for quick preset checks."""

    steps: int
    final_position: Vec3
    final_angular_velocity: Vec3
    max_radius: float
    min_height: float
    max_height: float
    max_tilt_degrees: float


PRESET = LevitronPreset()


def radians_per_second_from_rpm(rpm: float) -> float:
    return float(rpm) * 2.0 * math.pi / 60.0


def balanced_force_scale(preset: LevitronPreset = PRESET) -> float:
    bodies = build_levitron_bodies(preset, perturb_top=False)
    options = MagneticDynamicsOptions(
        fixed_timestep=preset.fixed_timestep,
        substeps=preset.substeps,
        gravity=preset.gravity,
        soften_radius=preset.soften_radius,
        force_scale=1.0,
        torque_scale=1.0,
        solver_iterations=preset.solver_iterations,
    )
    force = evaluate_force_torque(bodies, options, include_gravity=False)[-1].force
    upward_force_per_scale = force[2]
    required_weight = -preset.top_mass * preset.gravity[2]
    if upward_force_per_scale <= 0.0 or required_weight <= 0.0:
        raise ValueError("Levitron preset does not produce upward magnetic support.")
    return required_weight / upward_force_per_scale


def levitron_dynamics_options(
    preset: LevitronPreset = PRESET,
    *,
    force_scale: float | None = None,
) -> MagneticDynamicsOptions:
    resolved_scale = balanced_force_scale(preset) if force_scale is None else float(force_scale)
    return MagneticDynamicsOptions(
        fixed_timestep=preset.fixed_timestep,
        substeps=preset.substeps,
        gravity=preset.gravity,
        soften_radius=preset.soften_radius,
        force_scale=resolved_scale,
        torque_scale=resolved_scale * preset.torque_scale_multiplier,
        solver_iterations=preset.solver_iterations,
    )


def build_levitron_bodies(
    preset: LevitronPreset = PRESET,
    *,
    perturb_top: bool = True,
    spin_rpm: float | None = None,
) -> tuple[MagneticBodyState, ...]:
    bodies = [
        MagneticBodyState(
            stable_id=f"levitron_base_{index:02d}",
            shape=MagnetShape.CYLINDER,
            position=_ring_position(index, preset.ring_count, preset.ring_radius),
            size=preset.base_size,
            orientation=identity_matrix(),
            dipole_moment=(0.0, 0.0, preset.base_moment),
            mass=1.0,
            locked=True,
            collision_shape="CYLINDER",
        )
        for index in range(preset.ring_count)
    ]

    offset = preset.top_initial_offset if perturb_top else (0.0, 0.0, 0.0)
    rpm = preset.top_spin_rpm if spin_rpm is None else float(spin_rpm)
    bodies.append(
        MagneticBodyState(
            stable_id="levitron_top",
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


def simulate_levitron_preset(
    preset: LevitronPreset = PRESET,
    *,
    seconds: float = 2.0,
    spin_rpm: float | None = None,
    backend=None,
) -> LevitronSimulationSummary:
    bodies = build_levitron_bodies(preset, perturb_top=True, spin_rpm=spin_rpm)
    options = levitron_dynamics_options(preset)
    total_steps = max(1, int(round(float(seconds) / options.fixed_timestep)))
    max_radius = 0.0
    min_height = float("inf")
    max_height = float("-inf")
    max_tilt_degrees = 0.0

    for _step in range(total_steps):
        if backend is not None and hasattr(backend, "step_bodies"):
            bodies = backend.step_bodies(bodies, options)
        else:
            bodies = step_dynamics_reference(bodies, options, backend=backend)
        top = bodies[-1]
        max_radius = max(max_radius, math.hypot(top.position[0], top.position[1]))
        min_height = min(min_height, top.position[2])
        max_height = max(max_height, top.position[2])
        max_tilt_degrees = max(max_tilt_degrees, _tilt_from_down_axis_degrees(top.dipole_moment))

    top = bodies[-1]
    return LevitronSimulationSummary(
        steps=total_steps,
        final_position=top.position,
        final_angular_velocity=top.angular_velocity,
        max_radius=max_radius,
        min_height=min_height,
        max_height=max_height,
        max_tilt_degrees=max_tilt_degrees,
    )


def _ring_position(index: int, count: int, radius: float) -> Vec3:
    angle = 2.0 * math.pi * float(index) / float(count)
    return (float(radius) * math.cos(angle), float(radius) * math.sin(angle), 0.0)


def _tilt_from_down_axis_degrees(moment: Vec3) -> float:
    magnitude = length(moment)
    if magnitude <= 0.0:
        return 0.0
    cosine = max(-1.0, min(1.0, -moment[2] / magnitude))
    return math.degrees(math.acos(cosine))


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
    moment: float,
    axis: str,
    locked: bool,
    mass: float,
    angular_velocity: tuple[float, float, float] = (0.0, 0.0, 0.0),
) -> None:
    props = obj.magnetic_sandbox
    props.is_source = True
    props.shape = "CYLINDER"
    props.magnetization_axis = axis
    props.magnetization_strength = 1.0
    props.simulation_enabled = True
    props.simulation_locked = locked
    props.simulation_use_rigid_body_mass = False
    props.simulation_mass = mass
    props.simulation_moment_mode = "EXPLICIT_MOMENT"
    props.simulation_explicit_moment = moment
    props.simulation_collision_shape = "CYLINDER"
    props.simulation_linear_velocity = (0.0, 0.0, 0.0)
    props.simulation_angular_velocity = angular_velocity
    props.simulation_linear_damping = PRESET.linear_damping
    props.simulation_angular_damping = PRESET.angular_damping
    props.simulation_fluid_drag_enabled = False
    props.field_line.raw_seed_count = 12
    props.field_line.trace_poles = "BOTH"


def configure_scene() -> float:
    import bpy

    scene = bpy.context.scene
    settings = scene.magnetic_sandbox
    scale = balanced_force_scale(PRESET)
    settings.simulation_enabled = True
    settings.simulation_prefer_native = True
    settings.simulation_fixed_timestep = PRESET.fixed_timestep
    settings.simulation_substeps = PRESET.substeps
    settings.simulation_gravity = PRESET.gravity
    settings.simulation_soften_radius = PRESET.soften_radius
    settings.simulation_force_scale = scale
    settings.simulation_torque_scale = scale * PRESET.torque_scale_multiplier
    settings.simulation_interaction_cutoff = 0.0
    settings.simulation_solver_iterations = PRESET.solver_iterations
    settings.simulation_bake_frame_count = 240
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
    state.mark_dirty("script:create_levitron_scene")
    rebuild_field_line_preview(bpy.context.scene)
    request_field_line_redraw(bpy.context)


def add_spin_marker(collection, top) -> None:
    import bpy

    radius = max(PRESET.top_size[0], PRESET.top_size[1]) * 0.5
    thickness = max(PRESET.top_size[2] * 0.12, 0.04)
    marker_mat = material("MagSim Top Spin Marker", (1.0, 0.85, 0.05, 1.0))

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
    base_mat = material("MagSim Base North-Up", (0.10, 0.26, 0.95, 1.0))
    top_mat = material("MagSim Spinning Top North-Down", (0.95, 0.12, 0.08, 1.0))

    for index in range(PRESET.ring_count):
        obj = make_cylinder(
            collection,
            name=f"Locked Base Dipole {index + 1:02d}",
            location=_ring_position(index, PRESET.ring_count, PRESET.ring_radius),
            size=PRESET.base_size,
            mat=base_mat,
        )
        configure_magnet(obj, moment=PRESET.base_moment, axis="POS_Z", locked=True, mass=1.0)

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
        moment=PRESET.top_moment,
        axis="NEG_Z",
        locked=False,
        mass=PRESET.top_mass,
        angular_velocity=(0.0, 0.0, -radians_per_second_from_rpm(PRESET.top_spin_rpm)),
    )

    add_spin_marker(collection, top)
    scale = configure_scene()
    refresh_field_lines_after_setup()
    status = NativeMagSimCore.status()
    print(
        f"Created MagSim Levitron demo: {PRESET.top_spin_rpm:.0f} RPM, "
        f"{PRESET.scene_scale:.0f}x scene scale, force scale {scale:.6g}."
    )
    print(f"Native dynamics: available={status.available}, bullet={status.bullet_available}.")
    print("Use Magnetics > Step Magnetic Simulation or Bake Magnetic Simulation to run it.")


if __name__ == "__main__":
    main()
