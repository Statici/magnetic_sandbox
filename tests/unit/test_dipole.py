from magnetic_sandbox.solver.dipole import dipole_field_at_point
from magnetic_sandbox.solver.models import MagnetShape, MagnetSource, identity_matrix


def test_dipole_field_points_along_axis_in_front_of_magnet() -> None:
    source = MagnetSource(
        name="bar",
        shape=MagnetShape.CUBOID,
        position=(0.0, 0.0, 0.0),
        size=(1.0, 1.0, 2.0),
        orientation=identity_matrix(),
        magnetization_axis=(0.0, 0.0, 1.0),
        magnetization_strength=1.0,
    )

    field = dipole_field_at_point((0.0, 0.0, 5.0), source)

    assert abs(field[0]) < 1.0e-12
    assert abs(field[1]) < 1.0e-12
    assert field[2] > 0.0
