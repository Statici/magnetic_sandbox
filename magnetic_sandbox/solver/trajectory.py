"""Fast free-flight dipole trajectory prediction.

This module intentionally does not solve contacts. It is for interactive
diagnostics: hold the surrounding magnets fixed, integrate one probe/body, and
return the center path plus force/torque response values.
"""

from __future__ import annotations

from dataclasses import dataclass

from .dipole import dipole_field_at_point
from .dynamics import MagneticBodyState, MagneticDynamicsOptions, pairwise_dipole_force
from .math import Vec3, add, cross, dot, length, scale, subtract


@dataclass(frozen=True)
class ProbeDynamicsSample:
    """Force, torque, and gyroscopic response for one receiver body."""

    force: Vec3
    torque: Vec3
    field_at_center: Vec3
    angular_acceleration: Vec3
    precession_rate: Vec3
    axis_response_rate: Vec3
    spin_angular_momentum: Vec3


@dataclass(frozen=True)
class TrajectoryPrediction:
    """Predicted center path and final body state for one free-flight probe."""

    points: tuple[Vec3, ...]
    final_body: MagneticBodyState
    initial_sample: ProbeDynamicsSample


def evaluate_probe_dynamics(
    receiver: MagneticBodyState,
    sources: tuple[MagneticBodyState, ...],
    options: MagneticDynamicsOptions,
    *,
    include_gravity: bool = True,
    include_drag: bool = True,
    spin_moment_of_inertia: float | None = None,
    tilt_moment_of_inertia: float | None = None,
) -> ProbeDynamicsSample:
    """Evaluate one moving dipole against fixed source dipoles."""

    total_force = (0.0, 0.0, 0.0)
    total_field = (0.0, 0.0, 0.0)
    source_views = tuple(source.as_source() for source in sources)
    for source, source_view in zip(sources, source_views, strict=True):
        if _outside_cutoff(receiver.position, source.position, options):
            continue
        total_force = add(total_force, pairwise_dipole_force(receiver, source, options))
        total_field = add(
            total_field,
            dipole_field_at_point(
                receiver.position,
                source_view,
                soften_radius=options.soften_radius,
            ),
        )

    torque = scale(cross(receiver.dipole_moment, total_field), float(options.torque_scale))
    if include_gravity:
        total_force = add(total_force, scale(options.gravity, max(float(receiver.mass), 0.0)))
    if include_drag and receiver.fluid_drag_enabled:
        total_force, torque = _add_drag(receiver, options, total_force, torque)

    spin_inertia, tilt_inertia = _resolve_inertia(receiver, spin_moment_of_inertia, tilt_moment_of_inertia)
    angular_acceleration = scale(torque, 1.0 / max(tilt_inertia, 1.0e-12))
    spin_axis = _spin_axis(receiver)
    spin_rate = dot(receiver.angular_velocity, spin_axis)
    spin_angular_momentum = scale(spin_axis, spin_inertia * spin_rate)
    precession_rate = _precession_rate(spin_angular_momentum, torque)
    axis_response_rate = _axis_response_rate(
        spin_axis,
        angular_acceleration,
        precession_rate,
        float(options.fixed_timestep),
    )

    return ProbeDynamicsSample(
        force=total_force,
        torque=torque,
        field_at_center=total_field,
        angular_acceleration=angular_acceleration,
        precession_rate=precession_rate,
        axis_response_rate=axis_response_rate,
        spin_angular_momentum=spin_angular_momentum,
    )


def predict_dipole_trajectory(
    receiver: MagneticBodyState,
    sources: tuple[MagneticBodyState, ...],
    options: MagneticDynamicsOptions,
    *,
    step_count: int,
    include_gravity: bool = True,
    include_drag: bool = True,
    spin_moment_of_inertia: float | None = None,
    tilt_moment_of_inertia: float | None = None,
) -> TrajectoryPrediction:
    """Predict one receiver body's center path with fixed surrounding sources."""

    substeps = max(1, int(options.substeps))
    dt = max(float(options.fixed_timestep), 0.0) / substeps
    active = receiver
    points: list[Vec3] = [receiver.position]
    initial_sample = evaluate_probe_dynamics(
        active,
        sources,
        options,
        include_gravity=include_gravity,
        include_drag=include_drag,
        spin_moment_of_inertia=spin_moment_of_inertia,
        tilt_moment_of_inertia=tilt_moment_of_inertia,
    )

    for _frame_step in range(max(0, int(step_count))):
        for _substep in range(substeps):
            sample = evaluate_probe_dynamics(
                active,
                sources,
                options,
                include_gravity=include_gravity,
                include_drag=include_drag,
                spin_moment_of_inertia=spin_moment_of_inertia,
                tilt_moment_of_inertia=tilt_moment_of_inertia,
            )
            mass = max(float(active.mass), 1.0e-12)
            linear_velocity = add(active.linear_velocity, scale(sample.force, dt / mass))
            if active.linear_damping > 0.0:
                linear_velocity = scale(linear_velocity, max(0.0, 1.0 - float(active.linear_damping) * dt))
            position = add(active.position, scale(linear_velocity, dt))

            angular_velocity = add(active.angular_velocity, scale(sample.angular_acceleration, dt))
            if active.angular_damping > 0.0:
                angular_velocity = scale(angular_velocity, max(0.0, 1.0 - float(active.angular_damping) * dt))
            dipole_moment = _rotate_by_angular_velocity(active.dipole_moment, angular_velocity, dt)
            orientation = tuple(_rotate_by_angular_velocity(row, angular_velocity, dt) for row in active.orientation)
            active = MagneticBodyState(
                stable_id=active.stable_id,
                shape=active.shape,
                position=position,
                size=active.size,
                orientation=orientation,
                dipole_moment=dipole_moment,
                linear_velocity=linear_velocity,
                angular_velocity=angular_velocity,
                mass=active.mass,
                locked=False,
                linear_damping=active.linear_damping,
                angular_damping=active.angular_damping,
                fluid_drag_enabled=active.fluid_drag_enabled,
                fluid_velocity=active.fluid_velocity,
                fluid_linear_drag=active.fluid_linear_drag,
                fluid_angular_drag=active.fluid_angular_drag,
                collision_shape=active.collision_shape,
            )
        points.append(active.position)

    return TrajectoryPrediction(points=tuple(points), final_body=active, initial_sample=initial_sample)


def step_free_flight_dipole(
    bodies: tuple[MagneticBodyState, ...],
    options: MagneticDynamicsOptions,
    *,
    spin_moment_of_inertia: float | None = None,
    tilt_moment_of_inertia: float | None = None,
) -> tuple[MagneticBodyState, ...] | None:
    """Step exactly one unlocked body against all other bodies as fixed sources.

    Returns ``None`` when the body set is not a one-free-body/non-contact case.
    """

    moving_indices = [index for index, body in enumerate(bodies) if not body.locked]
    if len(moving_indices) != 1:
        return None

    moving_index = moving_indices[0]
    receiver = bodies[moving_index]
    sources = tuple(
        _locked_source_view(body)
        for index, body in enumerate(bodies)
        if index != moving_index
    )
    prediction = predict_dipole_trajectory(
        receiver,
        sources,
        options,
        step_count=1,
        include_gravity=True,
        include_drag=True,
        spin_moment_of_inertia=spin_moment_of_inertia,
        tilt_moment_of_inertia=tilt_moment_of_inertia,
    )
    return tuple(
        prediction.final_body if index == moving_index else body
        for index, body in enumerate(bodies)
    )


def predict_free_flight_trajectory(
    bodies: tuple[MagneticBodyState, ...],
    moving_index: int,
    options: MagneticDynamicsOptions,
    *,
    step_count: int,
    spin_moment_of_inertia: float | None = None,
    tilt_moment_of_inertia: float | None = None,
) -> TrajectoryPrediction | None:
    """Predict a center path by repeatedly applying ``step_free_flight_dipole``."""

    if moving_index < 0 or moving_index >= len(bodies):
        return None
    receiver = bodies[moving_index]
    if receiver.locked:
        return None

    sources = tuple(_locked_source_view(body) for index, body in enumerate(bodies) if index != moving_index)
    initial_sample = evaluate_probe_dynamics(
        receiver,
        sources,
        options,
        include_gravity=True,
        include_drag=True,
        spin_moment_of_inertia=spin_moment_of_inertia,
        tilt_moment_of_inertia=tilt_moment_of_inertia,
    )

    active = tuple(bodies)
    points: list[Vec3] = [receiver.position]
    for _step_index in range(max(0, int(step_count))):
        stepped = step_free_flight_dipole(
            active,
            options,
            spin_moment_of_inertia=spin_moment_of_inertia,
            tilt_moment_of_inertia=tilt_moment_of_inertia,
        )
        if stepped is None:
            return None
        active = stepped
        points.append(active[moving_index].position)

    return TrajectoryPrediction(
        points=tuple(points),
        final_body=active[moving_index],
        initial_sample=initial_sample,
    )


def estimate_body_moments_of_inertia(body: MagneticBodyState) -> tuple[float, float]:
    """Return approximate spin-axis and tilt-axis moments of inertia."""

    mass = max(float(body.mass), 1.0e-12)
    sx, sy, sz = (max(float(component), 1.0e-12) for component in body.size)
    if str(body.shape).endswith("CYLINDER"):
        radius = max((sx + sy) * 0.25, 1.0e-12)
        height = sz
        spin = 0.5 * mass * radius * radius
        tilt = (1.0 / 12.0) * mass * (3.0 * radius * radius + height * height)
        return max(spin, 1.0e-12), max(tilt, 1.0e-12)

    ix = (1.0 / 12.0) * mass * (sy * sy + sz * sz)
    iy = (1.0 / 12.0) * mass * (sx * sx + sz * sz)
    iz = (1.0 / 12.0) * mass * (sx * sx + sy * sy)
    average = max((ix + iy + iz) / 3.0, 1.0e-12)
    return average, average


def _resolve_inertia(
    receiver: MagneticBodyState,
    spin_moment_of_inertia: float | None,
    tilt_moment_of_inertia: float | None,
) -> tuple[float, float]:
    auto_spin, auto_tilt = estimate_body_moments_of_inertia(receiver)
    spin = auto_spin if spin_moment_of_inertia is None or spin_moment_of_inertia <= 0.0 else spin_moment_of_inertia
    tilt = auto_tilt if tilt_moment_of_inertia is None or tilt_moment_of_inertia <= 0.0 else tilt_moment_of_inertia
    return max(float(spin), 1.0e-12), max(float(tilt), 1.0e-12)


def _spin_axis(receiver: MagneticBodyState) -> Vec3:
    moment_length = length(receiver.dipole_moment)
    if moment_length > 1.0e-12:
        return scale(receiver.dipole_moment, 1.0 / moment_length)
    angular_speed = length(receiver.angular_velocity)
    if angular_speed > 1.0e-12:
        return scale(receiver.angular_velocity, 1.0 / angular_speed)
    return (0.0, 0.0, 1.0)


def _precession_rate(spin_angular_momentum: Vec3, torque: Vec3) -> Vec3:
    angular_momentum_sq = dot(spin_angular_momentum, spin_angular_momentum)
    if angular_momentum_sq <= 1.0e-24:
        return (0.0, 0.0, 0.0)
    return scale(cross(spin_angular_momentum, torque), 1.0 / angular_momentum_sq)


def _axis_response_rate(
    spin_axis: Vec3,
    angular_acceleration: Vec3,
    precession_rate: Vec3,
    step_dt: float,
) -> Vec3:
    """Approximate the torque-driven one-step axis reorientation rate.

    ``precession_rate`` captures the gyroscopic turn caused by existing spin
    angular momentum, while the projected ``angular_acceleration * dt`` term
    keeps low-spin or non-spinning probes readable by showing the direct tilt
    kick the configured scene step would add.
    """

    projected_acceleration = _project_onto_plane(angular_acceleration, spin_axis)
    direct_tilt_kick = scale(projected_acceleration, max(step_dt, 0.0))
    return add(precession_rate, direct_tilt_kick)


def _add_drag(
    receiver: MagneticBodyState,
    options: MagneticDynamicsOptions,
    force: Vec3,
    torque: Vec3,
) -> tuple[Vec3, Vec3]:
    fluid_velocity = receiver.fluid_velocity
    if dot(fluid_velocity, fluid_velocity) <= 1.0e-30:
        fluid_velocity = options.default_fluid_velocity
    linear_drag = receiver.fluid_linear_drag or options.default_fluid_linear_drag
    angular_drag = receiver.fluid_angular_drag or options.default_fluid_angular_drag
    relative_velocity = add(receiver.linear_velocity, scale(fluid_velocity, -1.0))
    return (
        add(force, scale(relative_velocity, -max(float(linear_drag), 0.0))),
        add(torque, scale(receiver.angular_velocity, -max(float(angular_drag), 0.0))),
    )


def _outside_cutoff(receiver_position: Vec3, source_position: Vec3, options: MagneticDynamicsOptions) -> bool:
    cutoff = float(options.interaction_cutoff)
    if cutoff <= 0.0:
        return False
    distance = max(length(subtract(receiver_position, source_position)), max(float(options.soften_radius), 1.0e-12))
    return distance > cutoff


def _project_onto_plane(vector: Vec3, normal: Vec3) -> Vec3:
    normal_length_sq = dot(normal, normal)
    if normal_length_sq <= 1.0e-24:
        return vector
    return add(vector, scale(normal, -dot(vector, normal) / normal_length_sq))


def _locked_source_view(body: MagneticBodyState) -> MagneticBodyState:
    return MagneticBodyState(
        stable_id=body.stable_id,
        shape=body.shape,
        position=body.position,
        size=body.size,
        orientation=body.orientation,
        dipole_moment=body.dipole_moment,
        linear_velocity=(0.0, 0.0, 0.0),
        angular_velocity=(0.0, 0.0, 0.0),
        mass=body.mass,
        locked=True,
        linear_damping=body.linear_damping,
        angular_damping=body.angular_damping,
        fluid_drag_enabled=body.fluid_drag_enabled,
        fluid_velocity=body.fluid_velocity,
        fluid_linear_drag=body.fluid_linear_drag,
        fluid_angular_drag=body.fluid_angular_drag,
        collision_shape=body.collision_shape,
    )


def _rotate_by_angular_velocity(vector: Vec3, angular_velocity: Vec3, dt: float) -> Vec3:
    import math

    speed = length(angular_velocity)
    angle = speed * dt
    if speed <= 1.0e-17 or abs(angle) <= 1.0e-17:
        return vector
    axis = scale(angular_velocity, 1.0 / speed)
    cos_angle = math.cos(angle)
    sin_angle = math.sin(angle)
    return add(
        add(scale(vector, cos_angle), scale(cross(axis, vector), sin_angle)),
        scale(axis, dot(axis, vector) * (1.0 - cos_angle)),
    )


__all__ = [
    "ProbeDynamicsSample",
    "TrajectoryPrediction",
    "estimate_body_moments_of_inertia",
    "evaluate_probe_dynamics",
    "predict_dipole_trajectory",
    "predict_free_flight_trajectory",
    "step_free_flight_dipole",
]
