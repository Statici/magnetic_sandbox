"""Magnetic rigid-body force and torque queries.

This module is the first simulation-facing solver seam. It is deliberately
Blender-independent: Blender scene data is translated into these records by the
bridge layer, and acceleration backends can later satisfy the same request.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Protocol

from .dipole import MU0_OVER_4PI, dipole_field_at_point
from .math import Vec3, add, cross, dot, length, normalize, scale, subtract
from .models import MagnetShape, MagnetSource, identity_matrix


@dataclass(frozen=True)
class MagneticBodyState:
    """Simulation-facing state for one magnetic rigid body.

    ``dipole_moment`` is the authoritative magnetic moment for dynamics. The
    source fields are kept beside it so the same body can still map cleanly back
    to the field-line source model and future finite-shape force queries.
    """

    stable_id: str
    shape: MagnetShape
    position: Vec3
    size: Vec3
    orientation: tuple[Vec3, Vec3, Vec3]
    dipole_moment: Vec3
    linear_velocity: Vec3 = (0.0, 0.0, 0.0)
    angular_velocity: Vec3 = (0.0, 0.0, 0.0)
    mass: float = 1.0
    locked: bool = False
    linear_damping: float = 0.0
    angular_damping: float = 0.0
    fluid_drag_enabled: bool = False
    fluid_velocity: Vec3 = (0.0, 0.0, 0.0)
    fluid_linear_drag: float = 0.0
    fluid_angular_drag: float = 0.0
    collision_shape: str = "AUTO"

    @classmethod
    def from_source(
        cls,
        source: MagnetSource,
        *,
        stable_id: str | None = None,
        linear_velocity: Vec3 = (0.0, 0.0, 0.0),
        angular_velocity: Vec3 = (0.0, 0.0, 0.0),
        mass: float = 1.0,
        locked: bool = False,
        linear_damping: float = 0.0,
        angular_damping: float = 0.0,
        fluid_drag_enabled: bool = False,
        fluid_velocity: Vec3 = (0.0, 0.0, 0.0),
        fluid_linear_drag: float = 0.0,
        fluid_angular_drag: float = 0.0,
        collision_shape: str = "AUTO",
    ) -> "MagneticBodyState":
        """Build a body from the existing source model."""

        return cls(
            stable_id=stable_id or source.name,
            shape=source.shape,
            position=source.position,
            size=source.size,
            orientation=source.orientation,
            dipole_moment=source.estimated_dipole_moment(),
            linear_velocity=linear_velocity,
            angular_velocity=angular_velocity,
            mass=mass,
            locked=locked,
            linear_damping=linear_damping,
            angular_damping=angular_damping,
            fluid_drag_enabled=fluid_drag_enabled,
            fluid_velocity=fluid_velocity,
            fluid_linear_drag=fluid_linear_drag,
            fluid_angular_drag=fluid_angular_drag,
            collision_shape=collision_shape,
        )

    def as_source(self) -> MagnetSource:
        """Return a source view using this body's current dipole moment."""

        moment_length = length(self.dipole_moment)
        axis = normalize(self.dipole_moment)
        volume = _estimated_volume(self.shape, self.size)
        strength = 0.0 if volume <= 0.0 else moment_length / volume
        return MagnetSource(
            name=self.stable_id,
            shape=self.shape,
            position=self.position,
            size=self.size,
            orientation=self.orientation,
            magnetization_axis=axis,
            magnetization_strength=strength,
        )


@dataclass(frozen=True)
class MagneticDynamicsOptions:
    """Options shared across force/torque and stepping backends."""

    fixed_timestep: float = 1.0 / 120.0
    substeps: int = 1
    gravity: Vec3 = (0.0, 0.0, -9.81)
    soften_radius: float = 1.0e-4
    force_scale: float = 1.0
    torque_scale: float = 1.0
    interaction_cutoff: float = 0.0
    default_fluid_velocity: Vec3 = (0.0, 0.0, 0.0)
    default_fluid_linear_drag: float = 0.0
    default_fluid_angular_drag: float = 0.0
    solver_iterations: int = 10


@dataclass(frozen=True)
class ForceTorqueResult:
    """Accumulated force/torque output for one body."""

    stable_id: str
    force: Vec3
    torque: Vec3
    field_at_center: Vec3
    potential_energy: float
    pair_count: int


@dataclass(frozen=True)
class ForceTorqueRequest:
    """Ordered force/torque request for a batch of magnetic bodies."""

    bodies: tuple[MagneticBodyState, ...]
    options: MagneticDynamicsOptions = field(default_factory=MagneticDynamicsOptions)
    include_gravity: bool = False
    include_drag: bool = True


@dataclass(frozen=True)
class ForceTorqueBatchResult:
    """Ordered batch result matching the request body order."""

    results: tuple[ForceTorqueResult, ...]


class MagneticDynamicsBackend(Protocol):
    """Protocol implemented by force/torque backends."""

    def evaluate_force_torque(self, request: ForceTorqueRequest) -> ForceTorqueBatchResult:
        """Return one force/torque result per requested body."""


class DirectDipoleDynamicsBackend:
    """Reference backend using pairwise point-dipole force and torque."""

    def evaluate_force_torque(self, request: ForceTorqueRequest) -> ForceTorqueBatchResult:
        return ForceTorqueBatchResult(
            tuple(
                _evaluate_body_force_torque(
                    index,
                    request.bodies,
                    request.options,
                    include_gravity=request.include_gravity,
                    include_drag=request.include_drag,
                )
                for index in range(len(request.bodies))
            )
        )


def evaluate_force_torque(
    bodies: tuple[MagneticBodyState, ...],
    options: MagneticDynamicsOptions | None = None,
    *,
    backend: MagneticDynamicsBackend | None = None,
    include_gravity: bool = False,
    include_drag: bool = True,
) -> tuple[ForceTorqueResult, ...]:
    """Convenience wrapper for one-off force/torque evaluation."""

    request = ForceTorqueRequest(
        bodies=bodies,
        options=options or MagneticDynamicsOptions(),
        include_gravity=include_gravity,
        include_drag=include_drag,
    )
    backend = backend or DirectDipoleDynamicsBackend()
    return backend.evaluate_force_torque(request).results


def step_dynamics_reference(
    bodies: tuple[MagneticBodyState, ...],
    options: MagneticDynamicsOptions | None = None,
    *,
    backend: MagneticDynamicsBackend | None = None,
) -> tuple[MagneticBodyState, ...]:
    """Advance body centers and velocities with a simple reference integrator.

    This is not the final collision/contact solver. It exists so the bridge can
    validate force accumulation, drag, and transform sync before the native
    Bullet-backed stepper is available in every environment.
    """

    options = options or MagneticDynamicsOptions()
    substeps = max(1, int(options.substeps))
    dt = max(float(options.fixed_timestep), 0.0) / substeps
    active = tuple(bodies)

    for _ in range(substeps):
        results = evaluate_force_torque(
            active,
            options,
            backend=backend,
            include_gravity=True,
            include_drag=True,
        )
        next_bodies: list[MagneticBodyState] = []
        for body, result in zip(active, results, strict=True):
            if body.locked:
                next_bodies.append(body)
                continue

            mass = max(float(body.mass), 1.0e-12)
            acceleration = scale(result.force, 1.0 / mass)
            next_velocity = add(body.linear_velocity, scale(acceleration, dt))
            if body.linear_damping > 0.0:
                next_velocity = scale(next_velocity, max(0.0, 1.0 - float(body.linear_damping) * dt))
            next_position = add(body.position, scale(next_velocity, dt))

            next_angular_velocity = add(body.angular_velocity, scale(result.torque, dt / mass))
            if body.angular_damping > 0.0:
                next_angular_velocity = scale(
                    next_angular_velocity,
                    max(0.0, 1.0 - float(body.angular_damping) * dt),
                )
            next_moment = _rotate_by_angular_velocity(body.dipole_moment, next_angular_velocity, dt)
            next_orientation = tuple(
                _rotate_by_angular_velocity(row, next_angular_velocity, dt)
                for row in body.orientation
            )
            next_bodies.append(
                MagneticBodyState(
                    stable_id=body.stable_id,
                    shape=body.shape,
                    position=next_position,
                    size=body.size,
                    orientation=next_orientation,
                    dipole_moment=next_moment,
                    linear_velocity=next_velocity,
                    angular_velocity=next_angular_velocity,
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
            )
        active = tuple(next_bodies)

    return active


def pairwise_dipole_force(
    receiver: MagneticBodyState,
    source: MagneticBodyState,
    options: MagneticDynamicsOptions | None = None,
) -> Vec3:
    """Return magnetic force on ``receiver`` from ``source``.

    The formula uses the vector from source to receiver. With that convention,
    two parallel end-to-end dipoles attract.
    """

    options = options or MagneticDynamicsOptions()
    receiver_moment = receiver.dipole_moment
    source_moment = source.dipole_moment
    if _is_zero(receiver_moment) or _is_zero(source_moment):
        return (0.0, 0.0, 0.0)

    offset = subtract(receiver.position, source.position)
    radius = _softened_radius(offset, options.soften_radius)
    if _outside_cutoff(radius, options.interaction_cutoff):
        return (0.0, 0.0, 0.0)

    radius_hat = scale(offset, 1.0 / radius)
    receiver_radial = dot(receiver_moment, radius_hat)
    source_radial = dot(source_moment, radius_hat)
    moment_dot = dot(receiver_moment, source_moment)
    term = add(
        add(scale(source_moment, receiver_radial), scale(receiver_moment, source_radial)),
        scale(radius_hat, moment_dot - 5.0 * receiver_radial * source_radial),
    )
    return scale(term, 3.0 * MU0_OVER_4PI * float(options.force_scale) / (radius**4))


def external_dipole_field_at_body(
    receiver: MagneticBodyState,
    bodies: tuple[MagneticBodyState, ...],
    options: MagneticDynamicsOptions | None = None,
) -> tuple[Vec3, int]:
    """Return the magnetic field at one body center from all other bodies."""

    options = options or MagneticDynamicsOptions()
    total = (0.0, 0.0, 0.0)
    count = 0
    for source in bodies:
        if source.stable_id == receiver.stable_id:
            continue
        if _is_zero(source.dipole_moment):
            continue
        distance = _softened_radius(subtract(receiver.position, source.position), options.soften_radius)
        if _outside_cutoff(distance, options.interaction_cutoff):
            continue
        total = add(
            total,
            dipole_field_at_point(
                receiver.position,
                source.as_source(),
                soften_radius=options.soften_radius,
            ),
        )
        count += 1
    return total, count


def _evaluate_body_force_torque(
    index: int,
    bodies: tuple[MagneticBodyState, ...],
    options: MagneticDynamicsOptions,
    *,
    include_gravity: bool,
    include_drag: bool,
) -> ForceTorqueResult:
    body = bodies[index]
    if body.locked:
        return ForceTorqueResult(
            stable_id=body.stable_id,
            force=(0.0, 0.0, 0.0),
            torque=(0.0, 0.0, 0.0),
            field_at_center=(0.0, 0.0, 0.0),
            potential_energy=0.0,
            pair_count=0,
        )

    total_force = (0.0, 0.0, 0.0)
    total_energy = 0.0
    pair_count = 0

    for source_index, source in enumerate(bodies):
        if source_index == index:
            continue
        force = pairwise_dipole_force(body, source, options)
        if not _is_zero(force):
            pair_count += 1
        total_force = add(total_force, force)
        field = dipole_field_at_point(body.position, source.as_source(), soften_radius=options.soften_radius)
        total_energy += -dot(body.dipole_moment, field)

    field_at_center, field_pair_count = external_dipole_field_at_body(body, bodies, options)
    pair_count = max(pair_count, field_pair_count)
    total_torque = scale(cross(body.dipole_moment, field_at_center), float(options.torque_scale))

    if include_gravity:
        total_force = add(total_force, scale(options.gravity, max(float(body.mass), 0.0)))

    if include_drag:
        drag_force, drag_torque = _drag_force_torque(body, options)
        total_force = add(total_force, drag_force)
        total_torque = add(total_torque, drag_torque)

    return ForceTorqueResult(
        stable_id=body.stable_id,
        force=total_force,
        torque=total_torque,
        field_at_center=field_at_center,
        potential_energy=total_energy,
        pair_count=pair_count,
    )


def _drag_force_torque(body: MagneticBodyState, options: MagneticDynamicsOptions) -> tuple[Vec3, Vec3]:
    if not body.fluid_drag_enabled:
        return (0.0, 0.0, 0.0), (0.0, 0.0, 0.0)

    fluid_velocity = body.fluid_velocity
    if _is_zero(fluid_velocity):
        fluid_velocity = options.default_fluid_velocity
    linear_drag = body.fluid_linear_drag or options.default_fluid_linear_drag
    angular_drag = body.fluid_angular_drag or options.default_fluid_angular_drag

    relative_velocity = subtract(body.linear_velocity, fluid_velocity)
    force = scale(relative_velocity, -max(float(linear_drag), 0.0))
    torque = scale(body.angular_velocity, -max(float(angular_drag), 0.0))
    return force, torque


def _estimated_volume(shape: MagnetShape, size: Vec3) -> float:
    return MagnetSource(
        name="volume",
        shape=shape,
        position=(0.0, 0.0, 0.0),
        size=size,
        orientation=identity_matrix(),
        magnetization_axis=(1.0, 0.0, 0.0),
        magnetization_strength=1.0,
    ).estimated_volume()


def _softened_radius(offset: Vec3, soften_radius: float) -> float:
    return max(length(offset), max(float(soften_radius), 1.0e-12))


def _outside_cutoff(radius: float, cutoff: float) -> bool:
    return float(cutoff) > 0.0 and radius > float(cutoff)


def _is_zero(vector: Vec3, eps: float = 1.0e-30) -> bool:
    return dot(vector, vector) <= eps


def _rotate_by_angular_velocity(vector: Vec3, angular_velocity: Vec3, dt: float) -> Vec3:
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
