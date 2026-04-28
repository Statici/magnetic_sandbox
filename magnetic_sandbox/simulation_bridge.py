"""Blender-facing bridge for magnetic dynamics.

The authoritative force/torque API lives in :mod:`magnetic_sandbox.solver`.
This module translates Blender scene state into that API, chooses a backend,
records debug output back onto objects, and syncs stepped transforms.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from mathutils import Matrix, Vector

from .scene_bridge import iter_scene_magnet_sources, magnet_source_from_object
from .runtime import runtime_state
from .solver.dynamics import (
    DirectDipoleDynamicsBackend,
    ForceTorqueResult,
    MagneticBodyState,
    MagneticDynamicsOptions,
    evaluate_force_torque,
    step_dynamics_reference,
)
from .solver.math import Vec3, normalize, scale
from .solver.native_dynamics import MagsimNativeError, NativeCoreStatus, NativeMagneticDynamicsBackend, NativeMagSimCore
from .solver.trajectory import step_free_flight_dipole


LEGACY_BAKED_FIELD_LINE_COLLECTION_NAME = "MagSim Baked Field Lines"
LEGACY_BAKED_FIELD_LINE_FLAG = "magnetic_sandbox_baked_field_line"


@dataclass(frozen=True)
class SimulationStepResult:
    """Summary returned after one bridge step."""

    body_count: int
    backend_name: str
    native_status: NativeCoreStatus


@dataclass(frozen=True)
class MagneticSimulationSession:
    """Cached live-step session so Blender does not rebuild the same scene every tick."""

    objects: tuple[object, ...]
    bodies: tuple[MagneticBodyState, ...]
    backend: object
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


def iter_scene_magnetic_bodies(scene, *, use_runtime_velocities: bool = True) -> list[tuple[object, MagneticBodyState]]:
    """Collect tagged, dynamics-enabled magnets as ordered body records."""

    bodies: list[tuple[object, MagneticBodyState]] = []
    scene_settings = getattr(scene, "magnetic_sandbox", None)
    state = runtime_state() if use_runtime_velocities else None
    scene_fluid_velocity = (
        (0.0, 0.0, 0.0)
        if scene_settings is None
        else _vector_to_tuple(getattr(scene_settings, "simulation_fluid_velocity", (0.0, 0.0, 0.0)))
    )

    for obj in scene.objects:
        props = getattr(obj, "magnetic_sandbox", None)
        if props is None or not getattr(props, "is_source", False):
            continue
        simulation_enabled = bool(getattr(props, "simulation_enabled", False))
        stable_id = _stable_object_id(obj)
        runtime_velocity = None if state is None else state.magnetic_simulation_velocity(stable_id)
        body = magnetic_body_state_from_object(
            obj,
            scene_fluid_velocity=scene_fluid_velocity,
            stable_id=stable_id,
            velocity_override=runtime_velocity,
        )
        if not simulation_enabled:
            body = replace(
                body,
                locked=True,
                linear_velocity=(0.0, 0.0, 0.0),
                angular_velocity=(0.0, 0.0, 0.0),
            )
        bodies.append(
            (
                obj,
                body,
            )
        )
    return bodies


def magnetic_body_state_from_object(
    obj,
    *,
    scene_fluid_velocity: Vec3 = (0.0, 0.0, 0.0),
    stable_id: str | None = None,
    velocity_override: tuple[Vec3, Vec3] | None = None,
) -> MagneticBodyState:
    """Build one dynamics body from a Blender object."""

    props = obj.magnetic_sandbox
    source = magnet_source_from_object(obj)
    if velocity_override is None:
        linear_velocity = _vector_to_tuple(getattr(props, "simulation_linear_velocity", (0.0, 0.0, 0.0)))
        angular_velocity = _vector_to_tuple(getattr(props, "simulation_angular_velocity", (0.0, 0.0, 0.0)))
    else:
        linear_velocity, angular_velocity = velocity_override
    locked = bool(getattr(props, "simulation_locked", False))
    if locked:
        linear_velocity = (0.0, 0.0, 0.0)
        angular_velocity = (0.0, 0.0, 0.0)
    body = MagneticBodyState.from_source(
        source,
        stable_id=stable_id or _stable_object_id(obj),
        linear_velocity=linear_velocity,
        angular_velocity=angular_velocity,
        mass=_resolve_mass(obj),
        locked=locked,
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
            locked=body.locked,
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
    objects = tuple(obj for obj, _body in pairs)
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
    _record_results(objects, bodies, results, scene, backend_name, native_status)
    return results, backend_name, native_status


def step_scene_magnetic_simulation(
    scene,
    *,
    reset_runtime_state: bool = False,
    use_cached_session: bool = False,
    update_debug_readouts: bool = True,
) -> SimulationStepResult:
    """Advance the MagSim-owned magnetic bodies and sync Blender transforms."""

    state = runtime_state()
    if reset_runtime_state:
        state.clear_magnetic_simulation_state()

    session = None
    if use_cached_session:
        cached_session = state.magnetic_simulation_session
        if isinstance(cached_session, MagneticSimulationSession):
            if _cached_session_is_usable(scene, cached_session):
                session = cached_session
            else:
                state.clear_magnetic_simulation_state()

    if session is None:
        pairs = iter_scene_magnetic_bodies(scene)
        if not pairs:
            status = NativeMagSimCore.status()
            _set_scene_status(scene, "No dynamics-enabled magnets in the scene.", status)
            state.clear_magnetic_simulation_state()
            return SimulationStepResult(0, "None", status)

        objects = tuple(obj for obj, _body in pairs)
        bodies = tuple(body for _obj, body in pairs)
        state.prune_magnetic_simulation_state(body.stable_id for body in bodies)
        backend, backend_name, native_status = _select_backend(scene)
    else:
        objects = session.objects
        bodies = session.bodies
        backend = session.backend
        backend_name = session.backend_name
        native_status = session.native_status

    if not bodies:
        status = NativeMagSimCore.status()
        _set_scene_status(scene, "No dynamics-enabled magnets in the scene.", status)
        state.clear_magnetic_simulation_state()
        return SimulationStepResult(0, "None", status)

    options = magnetic_dynamics_options_from_scene(scene)
    if bool(getattr(scene.magnetic_sandbox, "simulation_fast_free_flight", True)):
        inertia_override = _free_flight_moment_of_inertia_override(objects, bodies)
        next_bodies = step_free_flight_dipole(
            bodies,
            options,
            spin_moment_of_inertia=inertia_override,
            tilt_moment_of_inertia=inertia_override,
        )
        if next_bodies is not None:
            native_status = NativeCoreStatus(
                available=False,
                reason="native core not used by the fast free-flight path",
            )
            backend = DirectDipoleDynamicsBackend()
            result = _sync_step_results(
                objects,
                next_bodies,
                options,
                backend,
                scene,
                "Python Free Flight",
                native_status,
                state,
                update_debug_readouts=update_debug_readouts,
            )
            if use_cached_session:
                state.magnetic_simulation_session = MagneticSimulationSession(
                    objects=objects,
                    bodies=next_bodies,
                    backend=backend,
                    backend_name="Python Free Flight",
                    native_status=native_status,
                )
            return result

    next_bodies, step_backend_name = _step_bodies(bodies, options, backend, backend_name, native_status)
    result = _sync_step_results(
        objects,
        next_bodies,
        options,
        backend,
        scene,
        step_backend_name,
        native_status,
        state,
        update_debug_readouts=update_debug_readouts,
    )
    if use_cached_session:
        state.magnetic_simulation_session = MagneticSimulationSession(
            objects=objects,
            bodies=next_bodies,
            backend=backend,
            backend_name=step_backend_name,
            native_status=native_status,
        )
    return result


def _sync_step_results(
    objects: tuple[object, ...],
    next_bodies: tuple[MagneticBodyState, ...],
    options: MagneticDynamicsOptions,
    backend,
    scene,
    backend_name: str,
    native_status: NativeCoreStatus,
    state,
    *,
    update_debug_readouts: bool,
) -> SimulationStepResult:
    results = None
    if update_debug_readouts:
        results = evaluate_force_torque(
            next_bodies,
            options,
            backend=backend,
            include_gravity=False,
            include_drag=True,
        )

    for obj, body in zip(objects, next_bodies, strict=True):
        _apply_body_to_object(obj, body, options.fixed_timestep)
        if body.locked:
            state.set_magnetic_simulation_velocity(
                body.stable_id,
                linear_velocity=(0.0, 0.0, 0.0),
                angular_velocity=(0.0, 0.0, 0.0),
            )
        else:
            state.set_magnetic_simulation_velocity(
                body.stable_id,
                linear_velocity=body.linear_velocity,
                angular_velocity=body.angular_velocity,
            )

    if results is not None:
        _record_results(objects, next_bodies, list(results), scene, backend_name, native_status)
    else:
        _set_scene_status(scene, _native_status_label(native_status, backend_name=backend_name), native_status)
    return SimulationStepResult(len(next_bodies), backend_name, native_status)


def _free_flight_moment_of_inertia_override(
    objects: tuple[object, ...],
    bodies: tuple[MagneticBodyState, ...],
) -> float | None:
    moving_indices = [index for index, body in enumerate(bodies) if not body.locked]
    if len(moving_indices) != 1:
        return None
    moving_props = getattr(objects[moving_indices[0]], "magnetic_sandbox", None)
    if moving_props is None:
        return None
    value = float(getattr(moving_props, "diagnostic_moment_of_inertia", 0.0))
    return value if value > 0.0 else None


def bake_scene_magnetic_simulation(
    scene,
    *,
    frame_count: int,
    refresh_field_lines: bool = False,
) -> SimulationStepResult:
    """Step the simulation for ``frame_count`` frames and insert transform keys."""

    runtime_state().clear_magnetic_simulation_state()
    if refresh_field_lines:
        _clear_legacy_baked_field_line_collection(scene)
    frame_start = int(scene.frame_current)
    last_result = SimulationStepResult(0, "None", NativeMagSimCore.status())
    for offset in range(max(0, int(frame_count))):
        scene.frame_set(frame_start + offset)
        last_result = step_scene_magnetic_simulation(scene)
        for obj, _body in iter_scene_magnetic_bodies(scene):
            if bool(getattr(obj.magnetic_sandbox, "simulation_locked", False)):
                continue
            _insert_body_keyframes(obj, frame=scene.frame_current)
        if refresh_field_lines:
            _refresh_live_field_lines_for_frame(scene, frame=scene.frame_current)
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


def _step_bodies(
    bodies: tuple[MagneticBodyState, ...],
    options: MagneticDynamicsOptions,
    backend,
    backend_name: str,
    native_status: NativeCoreStatus,
) -> tuple[tuple[MagneticBodyState, ...], str]:
    if isinstance(backend, NativeMagneticDynamicsBackend) and native_status.bullet_available:
        try:
            return backend.step_bodies(bodies, options), "Native Bullet"
        except MagsimNativeError:
            # Fall back to the reference stepper if a development DLL reports
            # Bullet support but the step entry point fails at runtime.
            pass

    return step_dynamics_reference(bodies, options, backend=backend), backend_name


def _record_results(
    objects: tuple[object, ...],
    bodies: tuple[MagneticBodyState, ...],
    results: list[ForceTorqueResult],
    scene,
    backend_name: str,
    native_status: NativeCoreStatus,
) -> None:
    by_id = {result.stable_id: result for result in results}
    for obj, body in zip(objects, bodies, strict=True):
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
    del dt
    current = obj.matrix_world.copy()
    _location, _rotation, scale_vector = current.decompose()
    rotation = Matrix(body.orientation).to_4x4()
    scale_matrix = Matrix.Diagonal((scale_vector[0], scale_vector[1], scale_vector[2], 1.0))
    obj.matrix_world = Matrix.Translation(Vector(body.position)) @ rotation @ scale_matrix


def _insert_body_keyframes(obj, *, frame: int) -> None:
    obj.keyframe_insert(data_path="location", frame=frame)
    rotation_mode = getattr(obj, "rotation_mode", "XYZ")
    if rotation_mode == "QUATERNION":
        obj.keyframe_insert(data_path="rotation_quaternion", frame=frame)
    elif rotation_mode == "AXIS_ANGLE":
        obj.keyframe_insert(data_path="rotation_axis_angle", frame=frame)
    else:
        obj.keyframe_insert(data_path="rotation_euler", frame=frame)


def _resolve_mass(obj) -> float:
    props = obj.magnetic_sandbox
    if bool(getattr(props, "simulation_use_rigid_body_mass", True)):
        rigid_body = getattr(obj, "rigid_body", None)
        if rigid_body is not None:
            return max(float(getattr(rigid_body, "mass", 1.0)), 1.0e-6)
    return max(float(getattr(props, "simulation_mass", 1.0)), 1.0e-6)


def _stable_object_id(obj) -> str:
    return str(getattr(obj, "session_uid", "") or obj.name_full or obj.name)


def _cached_session_is_usable(scene, session: MagneticSimulationSession) -> bool:
    try:
        current_source_ids = tuple(
            _stable_object_id(obj)
            for obj in scene.objects
            if bool(getattr(getattr(obj, "magnetic_sandbox", None), "is_source", False))
        )
        body_ids = tuple(body.stable_id for body in session.bodies)
        if current_source_ids != body_ids:
            return False

        for obj, body in zip(session.objects, session.bodies, strict=True):
            props = getattr(obj, "magnetic_sandbox", None)
            if props is None or not bool(getattr(props, "is_source", False)):
                return False
            if not _object_matches_body_state(obj, body):
                return False
        return True
    except ReferenceError:
        # Blender keeps Python proxies after their underlying RNA datablocks are
        # removed. Cached live sessions can therefore hold objects that explode
        # on attribute access after user deletion; treat that as a stale cache.
        return False


def _object_matches_body_state(obj, body: MagneticBodyState, *, tolerance: float = 1.0e-6) -> bool:
    if not _vector_matches(getattr(obj.matrix_world, "translation", (0.0, 0.0, 0.0)), body.position, tolerance):
        return False
    if not _vector_matches(getattr(obj, "dimensions", (0.0, 0.0, 0.0)), body.size, tolerance):
        return False

    object_quaternion = obj.matrix_world.to_quaternion()
    body_quaternion = Matrix(body.orientation).to_quaternion()
    return abs(abs(object_quaternion.dot(body_quaternion)) - 1.0) <= tolerance


def _vector_matches(value, target: Vec3, tolerance: float) -> bool:
    return all(abs(float(value[index]) - float(target[index])) <= tolerance for index in range(3))


def _vector_to_tuple(value) -> Vec3:
    return (float(value[0]), float(value[1]), float(value[2]))


def _set_scene_status(scene, message: str, status: NativeCoreStatus) -> None:
    settings = scene.magnetic_sandbox
    settings.simulation_backend_status = message[:1024]
    settings.simulation_native_available = bool(status.available)
    settings.simulation_native_bullet_available = bool(status.bullet_available)


def _refresh_live_field_lines_for_frame(scene, *, frame: int) -> None:
    settings = getattr(scene, "magnetic_sandbox", None)
    if settings is None or not bool(getattr(settings, "enable_visualization", True)):
        return

    state = runtime_state()
    state.invalidate_field_line_preview_cache()
    state.mark_dirty(f"simulation:refresh_field_lines:{int(frame)}")


def _clear_legacy_baked_field_line_collection(scene) -> None:
    import bpy

    collection = bpy.data.collections.get(LEGACY_BAKED_FIELD_LINE_COLLECTION_NAME)
    if collection is None:
        return

    for obj in tuple(collection.objects):
        if not bool(obj.get(LEGACY_BAKED_FIELD_LINE_FLAG, False)):
            continue
        data = getattr(obj, "data", None)
        bpy.data.objects.remove(obj, do_unlink=True)
        if data is not None and int(getattr(data, "users", 0)) == 0:
            if getattr(data, "bl_rna", None) is not None and data.bl_rna.identifier == "Curve":
                bpy.data.curves.remove(data)


def _native_status_label(status: NativeCoreStatus, *, backend_name: str | None = None) -> str:
    if backend_name == "Python Free Flight":
        return "Python Free Flight: non-contact one-body point-dipole step; native core not used."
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
