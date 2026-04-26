"""Blender-facing bridge for magnetic dynamics.

The authoritative force/torque API lives in :mod:`magnetic_sandbox.solver`.
This module translates Blender scene state into that API, chooses a backend,
records debug output back onto objects, and syncs stepped transforms.
"""

from __future__ import annotations

from dataclasses import dataclass

from mathutils import Matrix, Quaternion, Vector

from .scene_bridge import iter_scene_magnet_sources, magnet_source_from_object
from .solver.dynamics import (
    DirectDipoleDynamicsBackend,
    ForceTorqueResult,
    MagneticBodyState,
    MagneticDynamicsOptions,
    evaluate_force_torque,
    step_dynamics_reference,
)
from .solver.math import Vec3, length, normalize, scale
from .solver.native_dynamics import MagsimNativeError, NativeCoreStatus, NativeMagneticDynamicsBackend, NativeMagSimCore


@dataclass(frozen=True)
class SimulationStepResult:
    """Summary returned after one bridge step."""

    body_count: int
    backend_name: str
    native_status: NativeCoreStatus


def magnetic_dynamics_options_from_scene(scene) -> MagneticDynamicsOptions:
    """Translate scene-level Blender settings into solver dynamics options."""

    settings = scene.magnetic_sandbox
    return MagneticDynamicsOptions(
        fixed_timestep=float(getattr(settings, "simulation_fixed_timestep", 1.0 / 120.0)),
        substeps=int(getattr(settings, "simulation_substeps", 1)),
        gravity=_vector_to_tuple(getattr(settings, "simulation_gravity", (0.0, 0.0, -9.81))),
        soften_radius=float(getattr(settings, "simulation_soften_radius", 1.0e-4)),
        force_scale=float(getattr(settings, "simulation_force_scale", 1.0)),
        torque_scale=float(getattr(settings, "simulation_torque_scale", 1.0)),
        interaction_cutoff=float(getattr(settings, "simulation_interaction_cutoff", 0.0)),
        default_fluid_velocity=_vector_to_tuple(getattr(settings, "simulation_fluid_velocity", (0.0, 0.0, 0.0))),
        default_fluid_linear_drag=float(getattr(settings, "simulation_default_fluid_linear_drag", 0.0)),
        default_fluid_angular_drag=float(getattr(settings, "simulation_default_fluid_angular_drag", 0.0)),
        solver_iterations=int(getattr(settings, "simulation_solver_iterations", 10)),
    )


def iter_scene_magnetic_bodies(scene) -> list[tuple[object, MagneticBodyState]]:
    """Collect tagged, dynamics-enabled magnets as ordered body records."""

    bodies: list[tuple[object, MagneticBodyState]] = []
    scene_settings = getattr(scene, "magnetic_sandbox", None)
    scene_fluid_velocity = (
        (0.0, 0.0, 0.0)
        if scene_settings is None
        else _vector_to_tuple(getattr(scene_settings, "simulation_fluid_velocity", (0.0, 0.0, 0.0)))
    )

    for obj in scene.objects:
        props = getattr(obj, "magnetic_sandbox", None)
        if props is None or not getattr(props, "is_source", False):
            continue
        if not getattr(props, "simulation_enabled", False):
            continue
        bodies.append((obj, magnetic_body_state_from_object(obj, scene_fluid_velocity=scene_fluid_velocity)))
    return bodies


def magnetic_body_state_from_object(obj, *, scene_fluid_velocity: Vec3 = (0.0, 0.0, 0.0)) -> MagneticBodyState:
    """Build one dynamics body from a Blender object."""

    props = obj.magnetic_sandbox
    source = magnet_source_from_object(obj)
    body = MagneticBodyState.from_source(
        source,
        stable_id=_stable_object_id(obj),
        linear_velocity=_vector_to_tuple(getattr(props, "simulation_linear_velocity", (0.0, 0.0, 0.0))),
        angular_velocity=_vector_to_tuple(getattr(props, "simulation_angular_velocity", (0.0, 0.0, 0.0))),
        mass=_resolve_mass(obj),
        linear_damping=float(getattr(props, "simulation_linear_damping", 0.0)),
        angular_damping=float(getattr(props, "simulation_angular_damping", 0.0)),
        fluid_drag_enabled=bool(getattr(props, "simulation_fluid_drag_enabled", False)),
        fluid_velocity=scene_fluid_velocity,
        fluid_linear_drag=float(getattr(props, "simulation_fluid_linear_drag", 0.0)),
        fluid_angular_drag=float(getattr(props, "simulation_fluid_angular_drag", 0.0)),
        collision_shape=getattr(props, "simulation_collision_shape", "AUTO"),
    )

    if getattr(props, "simulation_moment_mode", "LEGACY_STRENGTH") == "EXPLICIT_MOMENT":
        axis = normalize(source.magnetization_axis)
        moment = scale(axis, float(getattr(props, "simulation_explicit_moment", 1.0)))
        body = MagneticBodyState(
            stable_id=body.stable_id,
            shape=body.shape,
            position=body.position,
            size=body.size,
            orientation=body.orientation,
            dipole_moment=moment,
            linear_velocity=body.linear_velocity,
            angular_velocity=body.angular_velocity,
            mass=body.mass,
            linear_damping=body.linear_damping,
            angular_damping=body.angular_damping,
            fluid_drag_enabled=body.fluid_drag_enabled,
            fluid_velocity=body.fluid_velocity,
            fluid_linear_drag=body.fluid_linear_drag,
            fluid_angular_drag=body.fluid_angular_drag,
            collision_shape=body.collision_shape,
        )

    return body


def evaluate_scene_force_torque(scene) -> tuple[list[ForceTorqueResult], str, NativeCoreStatus]:
    """Evaluate current force/torque values and update object debug fields."""

    pairs = iter_scene_magnetic_bodies(scene)
    bodies = tuple(body for _obj, body in pairs)
    backend, backend_name, native_status = _select_backend(scene)
    options = magnetic_dynamics_options_from_scene(scene)
    results = list(
        evaluate_force_torque(
            bodies,
            options,
            backend=backend,
            include_gravity=False,
            include_drag=True,
        )
    )
    _record_results(pairs, results, scene, backend_name, native_status)
    return results, backend_name, native_status


def step_scene_magnetic_simulation(scene) -> SimulationStepResult:
    """Advance the MagSim-owned magnetic bodies and sync Blender transforms."""

    pairs = iter_scene_magnetic_bodies(scene)
    if not pairs:
        status = NativeMagSimCore.status()
        _set_scene_status(scene, "No dynamics-enabled magnets in the scene.", status)
        return SimulationStepResult(0, "None", status)

    bodies = tuple(body for _obj, body in pairs)
    backend, backend_name, native_status = _select_backend(scene)
    options = magnetic_dynamics_options_from_scene(scene)
    next_bodies = step_dynamics_reference(bodies, options, backend=backend)
    results = evaluate_force_torque(
        next_bodies,
        options,
        backend=backend,
        include_gravity=False,
        include_drag=True,
    )

    for (obj, _old_body), body in zip(pairs, next_bodies, strict=True):
        _apply_body_to_object(obj, body, options.fixed_timestep)

    _record_results(pairs, list(results), scene, backend_name, native_status)
    return SimulationStepResult(len(next_bodies), backend_name, native_status)


def bake_scene_magnetic_simulation(scene, *, frame_count: int) -> SimulationStepResult:
    """Step the simulation for ``frame_count`` frames and insert transform keys."""

    frame_start = int(scene.frame_current)
    last_result = SimulationStepResult(0, "None", NativeMagSimCore.status())
    for offset in range(max(0, int(frame_count))):
        scene.frame_set(frame_start + offset)
        last_result = step_scene_magnetic_simulation(scene)
        for obj, _body in iter_scene_magnetic_bodies(scene):
            obj.keyframe_insert(data_path="location", frame=scene.frame_current)
            obj.keyframe_insert(data_path="rotation_euler", frame=scene.frame_current)
            obj.keyframe_insert(data_path="rotation_quaternion", frame=scene.frame_current)
    return last_result


def _select_backend(scene):
    settings = scene.magnetic_sandbox
    if bool(getattr(settings, "simulation_prefer_native", True)):
        try:
            native = NativeMagneticDynamicsBackend()
        except MagsimNativeError as exc:
            status = NativeCoreStatus(available=False, reason=str(exc))
            _set_scene_status(scene, f"Native unavailable; using Python reference. {exc}", status)
            return DirectDipoleDynamicsBackend(), "Python Reference", status
        status = NativeCoreStatus(
            available=True,
            path=str(native.core.path),
            abi_version=native.core.abi_version,
            bullet_available=native.core.bullet_available,
        )
        _set_scene_status(scene, _native_status_label(status), status)
        return native, "Native C ABI", status

    status = NativeMagSimCore.status()
    _set_scene_status(scene, "Using Python reference backend.", status)
    return DirectDipoleDynamicsBackend(), "Python Reference", status


def _record_results(
    pairs: list[tuple[object, MagneticBodyState]],
    results: list[ForceTorqueResult],
    scene,
    backend_name: str,
    native_status: NativeCoreStatus,
) -> None:
    by_id = {result.stable_id: result for result in results}
    for obj, body in pairs:
        result = by_id.get(body.stable_id)
        if result is None:
            continue
        props = obj.magnetic_sandbox
        props.simulation_last_force = result.force
        props.simulation_last_torque = result.torque
        props.simulation_last_field = result.field_at_center
        props.simulation_last_pair_count = int(result.pair_count)

    _set_scene_status(scene, _native_status_label(native_status, backend_name=backend_name), native_status)


def _apply_body_to_object(obj, body: MagneticBodyState, dt: float) -> None:
    obj.location = body.position
    props = obj.magnetic_sandbox
    props.simulation_linear_velocity = body.linear_velocity
    props.simulation_angular_velocity = body.angular_velocity

    angular_speed = length(body.angular_velocity)
    if angular_speed <= 1.0e-12:
        return

    axis = Vector(body.angular_velocity).normalized()
    delta = Quaternion(axis, angular_speed * max(float(dt), 0.0)).to_matrix().to_4x4()
    current = obj.matrix_world.copy()
    translation = Matrix.Translation(current.translation)
    rotation_scale = translation.inverted_safe() @ current
    obj.matrix_world = Matrix.Translation(Vector(body.position)) @ delta @ rotation_scale


def _resolve_mass(obj) -> float:
    props = obj.magnetic_sandbox
    if bool(getattr(props, "simulation_use_rigid_body_mass", True)):
        rigid_body = getattr(obj, "rigid_body", None)
        if rigid_body is not None:
            return max(float(getattr(rigid_body, "mass", 1.0)), 1.0e-6)
    return max(float(getattr(props, "simulation_mass", 1.0)), 1.0e-6)


def _stable_object_id(obj) -> str:
    return str(getattr(obj, "session_uid", "") or obj.name_full or obj.name)


def _vector_to_tuple(value) -> Vec3:
    return (float(value[0]), float(value[1]), float(value[2]))


def _set_scene_status(scene, message: str, status: NativeCoreStatus) -> None:
    settings = scene.magnetic_sandbox
    settings.simulation_backend_status = message[:1024]
    settings.simulation_native_available = bool(status.available)
    settings.simulation_native_bullet_available = bool(status.bullet_available)


def _native_status_label(status: NativeCoreStatus, *, backend_name: str | None = None) -> str:
    prefix = f"{backend_name}: " if backend_name else ""
    if status.available:
        bullet = "Bullet available" if status.bullet_available else "Bullet not linked"
        return f"{prefix}Native core loaded; {bullet}."
    return f"{prefix}Native core unavailable: {status.reason or 'unknown reason'}"


__all__ = [
    "SimulationStepResult",
    "bake_scene_magnetic_simulation",
    "evaluate_scene_force_torque",
    "iter_scene_magnetic_bodies",
    "magnetic_body_state_from_object",
    "magnetic_dynamics_options_from_scene",
    "step_scene_magnetic_simulation",
]
