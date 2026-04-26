import pytest

from magnetic_sandbox.solver.dynamics import MagneticBodyState
from magnetic_sandbox.solver.dynamics import MagneticDynamicsOptions, evaluate_force_torque
from magnetic_sandbox.solver.models import MagnetShape, identity_matrix
from magnetic_sandbox.solver.native_dynamics import NativeMagSimCore, NativeMagneticDynamicsBackend


def assert_vec_close(actual, expected, tolerance=1.0e-12) -> None:
    for component, reference in zip(actual, expected, strict=True):
        assert abs(component - reference) <= tolerance


def make_body(**overrides) -> MagneticBodyState:
    data = {
        "stable_id": "body",
        "shape": MagnetShape.CUBOID,
        "position": (0.0, 0.0, 0.0),
        "size": (1.0, 1.0, 1.0),
        "orientation": identity_matrix(),
        "dipole_moment": (0.0, 0.0, 1.0),
    }
    data.update(overrides)
    return MagneticBodyState(**data)


def test_native_status_reports_without_raising() -> None:
    status = NativeMagSimCore.status()

    assert isinstance(status.available, bool)


def test_native_force_torque_matches_python_reference_when_available() -> None:
    status = NativeMagSimCore.status()
    if not status.available:
        pytest.skip(status.reason or "native core unavailable")

    bodies = (
        make_body(stable_id="a", position=(0.0, 0.0, 0.0), dipole_moment=(0.0, 0.0, 2.0)),
        make_body(stable_id="b", position=(1.0, 0.5, 2.0), dipole_moment=(0.5, -0.25, 1.0)),
    )
    options = MagneticDynamicsOptions(soften_radius=1.0e-4)

    reference = evaluate_force_torque(bodies, options)
    native = evaluate_force_torque(bodies, options, backend=NativeMagneticDynamicsBackend())

    for expected, actual in zip(reference, native, strict=True):
        assert actual.stable_id == expected.stable_id
        assert_vec_close(actual.force, expected.force, tolerance=1.0e-15)
        assert_vec_close(actual.torque, expected.torque, tolerance=1.0e-15)
        assert_vec_close(actual.field_at_center, expected.field_at_center, tolerance=1.0e-15)


def test_native_bullet_step_advances_body_when_available() -> None:
    status = NativeMagSimCore.status()
    if not status.available:
        pytest.skip(status.reason or "native core unavailable")
    if not status.bullet_available:
        pytest.skip("native core was not built with Bullet")

    body = make_body(
        stable_id="falling",
        position=(0.0, 0.0, 2.0),
        dipole_moment=(0.0, 0.0, 0.0),
        mass=1.0,
    )
    options = MagneticDynamicsOptions(
        fixed_timestep=1.0 / 30.0,
        substeps=4,
        gravity=(0.0, 0.0, -9.81),
    )

    stepped = NativeMagSimCore.load().step_bodies((body,), options)

    assert len(stepped) == 1
    assert stepped[0].stable_id == "falling"
    assert stepped[0].position[2] < body.position[2]
    assert stepped[0].linear_velocity[2] < 0.0


def test_native_bullet_step_resolves_overlapping_boxes_when_available() -> None:
    status = NativeMagSimCore.status()
    if not status.available:
        pytest.skip(status.reason or "native core unavailable")
    if not status.bullet_available:
        pytest.skip("native core was not built with Bullet")

    bodies = (
        make_body(
            stable_id="left",
            position=(-0.25, 0.0, 0.0),
            size=(1.0, 1.0, 1.0),
            dipole_moment=(0.0, 0.0, 0.0),
            mass=1.0,
        ),
        make_body(
            stable_id="right",
            position=(0.25, 0.0, 0.0),
            size=(1.0, 1.0, 1.0),
            dipole_moment=(0.0, 0.0, 0.0),
            mass=1.0,
        ),
    )
    options = MagneticDynamicsOptions(
        fixed_timestep=1.0 / 30.0,
        substeps=8,
        gravity=(0.0, 0.0, 0.0),
        solver_iterations=50,
    )
    core = NativeMagSimCore.load()

    stepped = bodies
    for _ in range(10):
        stepped = core.step_bodies(stepped, options)

    initial_distance = bodies[1].position[0] - bodies[0].position[0]
    stepped_distance = stepped[1].position[0] - stepped[0].position[0]

    assert stepped_distance > initial_distance
    assert stepped_distance >= 1.0


def test_native_locked_body_stays_fixed_and_blocks_dynamic_body_when_available() -> None:
    status = NativeMagSimCore.status()
    if not status.available:
        pytest.skip(status.reason or "native core unavailable")
    if not status.bullet_available:
        pytest.skip("native core was not built with Bullet")

    locked = make_body(
        stable_id="locked",
        position=(0.0, 0.0, 0.0),
        size=(1.0, 1.0, 1.0),
        dipole_moment=(0.0, 0.0, 0.0),
        mass=1.0,
        locked=True,
    )
    dynamic = make_body(
        stable_id="dynamic",
        position=(0.4, 0.0, 0.0),
        size=(1.0, 1.0, 1.0),
        dipole_moment=(0.0, 0.0, 0.0),
        mass=1.0,
    )
    options = MagneticDynamicsOptions(
        fixed_timestep=1.0 / 30.0,
        substeps=8,
        gravity=(0.0, 0.0, 0.0),
        solver_iterations=50,
    )
    core = NativeMagSimCore.load()

    stepped = (locked, dynamic)
    for _ in range(10):
        stepped = core.step_bodies(stepped, options)

    assert_vec_close(stepped[0].position, locked.position)
    assert stepped[1].position[0] - stepped[0].position[0] >= 1.0
