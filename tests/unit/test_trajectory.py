import math

from magnetic_sandbox.solver.dynamics import (
    MagneticBodyState,
    MagneticDynamicsOptions,
    evaluate_force_torque,
)
from magnetic_sandbox.solver.models import MagnetShape, identity_matrix
from magnetic_sandbox.solver.trajectory import (
    evaluate_probe_dynamics,
    predict_free_flight_trajectory,
    predict_dipole_trajectory,
    step_free_flight_dipole,
)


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


def test_probe_dynamics_matches_existing_force_torque_evaluator() -> None:
    source = make_body(stable_id="source", position=(0.0, 0.0, 0.0), dipole_moment=(0.0, 0.0, 2.0), locked=True)
    receiver = make_body(
        stable_id="receiver",
        position=(1.0, 0.0, 0.0),
        dipole_moment=(1.0, 0.0, 0.0),
        mass=0.25,
    )
    options = MagneticDynamicsOptions(gravity=(0.0, 0.0, -9.81), force_scale=3.0, torque_scale=5.0)

    reference = evaluate_force_torque((source, receiver), options, include_gravity=True)[1]
    sample = evaluate_probe_dynamics(receiver, (source,), options)

    assert_vec_close(sample.force, reference.force)
    assert_vec_close(sample.torque, reference.torque)
    assert_vec_close(sample.field_at_center, reference.field_at_center)


def test_probe_dynamics_honors_interaction_cutoff_for_torque_and_force() -> None:
    source = make_body(stable_id="source", position=(0.0, 0.0, 0.0), dipole_moment=(0.0, 0.0, 3.0), locked=True)
    receiver = make_body(stable_id="receiver", position=(2.0, 0.0, 0.0), dipole_moment=(1.0, 0.0, 0.0))
    options = MagneticDynamicsOptions(gravity=(0.0, 0.0, 0.0), interaction_cutoff=1.0)

    sample = evaluate_probe_dynamics(receiver, (source,), options)

    assert_vec_close(sample.force, (0.0, 0.0, 0.0))
    assert_vec_close(sample.torque, (0.0, 0.0, 0.0))
    assert_vec_close(sample.field_at_center, (0.0, 0.0, 0.0))


def test_precession_rate_is_l_cross_tau_over_l_squared() -> None:
    receiver = make_body(
        stable_id="receiver",
        dipole_moment=(0.0, 0.0, 1.0),
        angular_velocity=(0.0, 0.0, 20.0),
        size=(1.0, 1.0, 1.0),
        mass=2.0,
    )
    source = make_body(stable_id="source", position=(1.0, 0.0, 0.0), dipole_moment=(0.0, 0.0, 5.0), locked=True)
    options = MagneticDynamicsOptions(gravity=(0.0, 0.0, 0.0), torque_scale=1.0)

    sample = evaluate_probe_dynamics(receiver, (source,), options, spin_moment_of_inertia=2.0)

    expected = (
        -sample.torque[1] / 40.0,
        sample.torque[0] / 40.0,
        0.0,
    )
    assert_vec_close(sample.spin_angular_momentum, (0.0, 0.0, 40.0))
    assert_vec_close(sample.precession_rate, expected)


def test_axis_response_rate_combines_precession_with_one_step_tilt_kick() -> None:
    receiver = make_body(
        stable_id="receiver",
        dipole_moment=(0.0, 0.0, 1.0),
        angular_velocity=(0.0, 0.0, 20.0),
        size=(1.0, 1.0, 1.0),
        mass=2.0,
    )
    source = make_body(stable_id="source", position=(1.0, 0.0, 0.0), dipole_moment=(0.0, 0.0, 5.0), locked=True)
    options = MagneticDynamicsOptions(fixed_timestep=0.25, gravity=(0.0, 0.0, 0.0), torque_scale=1.0)

    sample = evaluate_probe_dynamics(
        receiver,
        (source,),
        options,
        spin_moment_of_inertia=2.0,
        tilt_moment_of_inertia=4.0,
    )

    expected = tuple(
        sample.precession_rate[index] + sample.angular_acceleration[index] * options.fixed_timestep
        for index in range(3)
    )
    assert_vec_close(sample.axis_response_rate, expected)


def test_axis_response_rate_falls_back_to_direct_tilt_kick_without_spin() -> None:
    receiver = make_body(
        stable_id="receiver",
        dipole_moment=(0.0, 0.0, 1.0),
        angular_velocity=(0.0, 0.0, 0.0),
    )
    source = make_body(stable_id="source", position=(1.0, 0.0, 0.0), dipole_moment=(0.0, 0.0, 5.0), locked=True)
    options = MagneticDynamicsOptions(fixed_timestep=0.5, gravity=(0.0, 0.0, 0.0), torque_scale=1.0)

    sample = evaluate_probe_dynamics(
        receiver,
        (source,),
        options,
        spin_moment_of_inertia=2.0,
        tilt_moment_of_inertia=4.0,
    )

    expected = tuple(sample.angular_acceleration[index] * options.fixed_timestep for index in range(3))
    assert_vec_close(sample.precession_rate, (0.0, 0.0, 0.0))
    assert_vec_close(sample.axis_response_rate, expected)


def test_predict_trajectory_returns_center_path_and_final_body() -> None:
    receiver = make_body(
        stable_id="receiver",
        dipole_moment=(0.0, 0.0, 0.0),
        linear_velocity=(1.0, 0.0, 0.0),
    )
    options = MagneticDynamicsOptions(fixed_timestep=0.25, substeps=1, gravity=(0.0, 0.0, 0.0))

    prediction = predict_dipole_trajectory(receiver, (), options, step_count=4)

    assert len(prediction.points) == 5
    assert_vec_close(prediction.points[0], (0.0, 0.0, 0.0))
    assert_vec_close(prediction.points[-1], (1.0, 0.0, 0.0))
    assert_vec_close(prediction.final_body.position, prediction.points[-1])


def test_free_flight_step_only_accepts_one_unlocked_body() -> None:
    locked = make_body(stable_id="locked", locked=True)
    free = make_body(stable_id="free", dipole_moment=(0.0, 0.0, 0.0), linear_velocity=(0.0, 1.0, 0.0))
    other_free = make_body(stable_id="other_free", position=(4.0, 0.0, 0.0))
    options = MagneticDynamicsOptions(fixed_timestep=0.5, substeps=1, gravity=(0.0, 0.0, 0.0))

    stepped = step_free_flight_dipole((locked, free), options)
    rejected = step_free_flight_dipole((locked, free, other_free), options)

    assert stepped is not None
    assert_vec_close(stepped[0].position, locked.position)
    assert_vec_close(stepped[1].position, (0.0, 0.5, 0.0))
    assert rejected is None
    assert math.isfinite(stepped[1].position[1])


def test_free_flight_trajectory_matches_repeated_free_flight_steps() -> None:
    locked = make_body(
        stable_id="locked",
        locked=True,
        position=(0.0, 0.0, 0.0),
        dipole_moment=(0.0, 0.0, 2.0),
    )
    free = make_body(
        stable_id="free",
        position=(0.0, 0.0, 2.0),
        dipole_moment=(0.0, 0.0, -1.0),
        linear_velocity=(0.1, 0.0, 0.0),
        mass=0.25,
    )
    options = MagneticDynamicsOptions(
        fixed_timestep=1.0 / 120.0,
        substeps=2,
        gravity=(0.0, 0.0, -9.81),
        force_scale=10_000_000.0,
    )

    prediction = predict_free_flight_trajectory((locked, free), 1, options, step_count=5)
    active = (locked, free)
    repeated_points = [free.position]
    for _step_index in range(5):
        stepped = step_free_flight_dipole(active, options)
        assert stepped is not None
        active = stepped
        repeated_points.append(active[1].position)

    assert prediction is not None
    assert prediction.points == tuple(repeated_points)
    assert prediction.final_body == active[1]
