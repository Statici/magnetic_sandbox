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
