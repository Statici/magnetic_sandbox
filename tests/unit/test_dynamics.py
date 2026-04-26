import math

from magnetic_sandbox.solver.dynamics import (
    DirectDipoleDynamicsBackend,
    ForceTorqueRequest,
    MagneticBodyState,
    MagneticDynamicsOptions,
    evaluate_force_torque,
    pairwise_dipole_force,
    step_dynamics_reference,
)
from magnetic_sandbox.solver.models import MagnetShape, identity_matrix


def make_body(**overrides) -> MagneticBodyState:
    data = {
        "stable_id": "body",
        "shape": MagnetShape.CUBOID,
        "position": (0.0, 0.0, 0.0),
        "size": (1.0, 1.0, 1.0),
        "orientation": identity_matrix(),
        "dipole_moment": (0.0, 0.0, 1.0),
        "linear_velocity": (0.0, 0.0, 0.0),
        "angular_velocity": (0.0, 0.0, 0.0),
        "mass": 1.0,
    }
    data.update(overrides)
    return MagneticBodyState(**data)


def assert_vec_close(actual, expected, tolerance=1.0e-12) -> None:
    for component, reference in zip(actual, expected, strict=True):
        assert abs(component - reference) <= tolerance


def test_parallel_end_to_end_dipoles_attract() -> None:
    lower = make_body(stable_id="lower", position=(0.0, 0.0, 0.0))
    upper = make_body(stable_id="upper", position=(0.0, 0.0, 2.0))

    force_on_upper = pairwise_dipole_force(upper, lower)

    assert force_on_upper[2] < 0.0
    assert abs(force_on_upper[0]) <= 1.0e-18
    assert abs(force_on_upper[1]) <= 1.0e-18


def test_antiparallel_end_to_end_dipoles_repel() -> None:
    lower = make_body(stable_id="lower", position=(0.0, 0.0, 0.0))
    upper = make_body(stable_id="upper", position=(0.0, 0.0, 2.0), dipole_moment=(0.0, 0.0, -1.0))

    force_on_upper = pairwise_dipole_force(upper, lower)

    assert force_on_upper[2] > 0.0


def test_pair_forces_are_equal_and_opposite() -> None:
    body_a = make_body(stable_id="a", position=(0.0, 0.0, 0.0), dipole_moment=(0.0, 0.0, 2.0))
    body_b = make_body(stable_id="b", position=(1.0, 0.5, 2.0), dipole_moment=(0.5, -0.25, 1.0))

    force_a = pairwise_dipole_force(body_a, body_b)
    force_b = pairwise_dipole_force(body_b, body_a)

    assert_vec_close(force_a, tuple(-component for component in force_b), tolerance=1.0e-18)


def test_torque_uses_external_field_at_body_center() -> None:
    source = make_body(stable_id="source", position=(0.0, 0.0, 0.0), dipole_moment=(0.0, 0.0, 1.0))
    receiver = make_body(stable_id="receiver", position=(1.0, 0.0, 0.0), dipole_moment=(1.0, 0.0, 0.0))

    results = evaluate_force_torque((source, receiver))
    torque = results[1].torque

    assert torque[1] > 0.0
    assert abs(torque[0]) <= 1.0e-18
    assert abs(torque[2]) <= 1.0e-18


def test_zero_strength_body_can_receive_no_magnetic_force() -> None:
    source = make_body(stable_id="source", position=(0.0, 0.0, 0.0), dipole_moment=(0.0, 0.0, 0.0))
    receiver = make_body(stable_id="receiver", position=(0.0, 0.0, 2.0), dipole_moment=(0.0, 0.0, 1.0))

    results = evaluate_force_torque((source, receiver))

    assert_vec_close(results[0].force, (0.0, 0.0, 0.0))
    assert_vec_close(results[1].force, (0.0, 0.0, 0.0))
    assert results[1].pair_count == 0


def test_locked_body_sources_field_but_receives_no_force_or_torque() -> None:
    locked = make_body(
        stable_id="locked",
        position=(0.0, 0.0, 0.0),
        dipole_moment=(0.0, 0.0, 2.0),
        locked=True,
    )
    free = make_body(
        stable_id="free",
        position=(0.0, 0.0, 2.0),
        dipole_moment=(0.0, 0.0, 1.0),
    )

    locked_result, free_result = evaluate_force_torque((locked, free))

    assert_vec_close(locked_result.force, (0.0, 0.0, 0.0))
    assert_vec_close(locked_result.torque, (0.0, 0.0, 0.0))
    assert free_result.force[2] < 0.0
    assert free_result.pair_count == 1


def test_reference_step_keeps_locked_body_fixed() -> None:
    locked = make_body(
        stable_id="locked",
        position=(0.0, 0.0, 0.0),
        dipole_moment=(0.0, 0.0, 2.0),
        linear_velocity=(10.0, 0.0, 0.0),
        angular_velocity=(0.0, 5.0, 0.0),
        locked=True,
    )
    free = make_body(
        stable_id="free",
        position=(0.0, 0.0, 2.0),
        dipole_moment=(0.0, 0.0, 1.0),
    )

    next_locked, next_free = step_dynamics_reference(
        (locked, free),
        MagneticDynamicsOptions(fixed_timestep=1.0 / 30.0, substeps=2, gravity=(0.0, 0.0, 0.0)),
    )

    assert next_locked.position == locked.position
    assert next_locked.orientation == locked.orientation
    assert next_locked.linear_velocity == locked.linear_velocity
    assert next_locked.angular_velocity == locked.angular_velocity
    assert next_free.position != free.position


def test_softening_keeps_coincident_bodies_finite() -> None:
    body_a = make_body(stable_id="a", position=(0.0, 0.0, 0.0))
    body_b = make_body(stable_id="b", position=(0.0, 0.0, 0.0), dipole_moment=(1.0, 0.0, 0.0))

    results = evaluate_force_torque(
        (body_a, body_b),
        MagneticDynamicsOptions(soften_radius=0.25),
    )

    for result in results:
        assert all(math.isfinite(component) for component in result.force)
        assert all(math.isfinite(component) for component in result.torque)


def test_fluid_drag_opposes_relative_linear_and_angular_motion() -> None:
    body = make_body(
        stable_id="dragged",
        dipole_moment=(0.0, 0.0, 0.0),
        linear_velocity=(3.0, 0.0, 0.0),
        angular_velocity=(0.0, 2.0, 0.0),
        fluid_drag_enabled=True,
        fluid_velocity=(1.0, 0.0, 0.0),
        fluid_linear_drag=4.0,
        fluid_angular_drag=5.0,
    )

    result = evaluate_force_torque((body,))[0]

    assert_vec_close(result.force, (-8.0, 0.0, 0.0))
    assert_vec_close(result.torque, (0.0, -10.0, 0.0))


def test_backend_preserves_result_order() -> None:
    backend = DirectDipoleDynamicsBackend()
    bodies = (
        make_body(stable_id="a", position=(0.0, 0.0, 0.0)),
        make_body(stable_id="b", position=(0.0, 0.0, 2.0)),
    )

    result = backend.evaluate_force_torque(ForceTorqueRequest(bodies=bodies))

    assert [item.stable_id for item in result.results] == ["a", "b"]
