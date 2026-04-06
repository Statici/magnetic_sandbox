from magnetic_sandbox.solver.models import MagnetShape, MagnetSource, identity_matrix


def test_cuboid_volume_uses_dimensions() -> None:
    source = MagnetSource(
        name="bar",
        shape=MagnetShape.CUBOID,
        position=(0.0, 0.0, 0.0),
        size=(2.0, 3.0, 4.0),
        orientation=identity_matrix(),
        magnetization_axis=(0.0, 0.0, 1.0),
        magnetization_strength=1.0,
    )

    assert source.estimated_volume() == 24.0


def test_cylinder_volume_uses_elliptic_radius() -> None:
    source = MagnetSource(
        name="disc",
        shape=MagnetShape.CYLINDER,
        position=(0.0, 0.0, 0.0),
        size=(2.0, 2.0, 5.0),
        orientation=identity_matrix(),
        magnetization_axis=(0.0, 0.0, 1.0),
        magnetization_strength=1.0,
    )

    assert round(source.estimated_volume(), 6) == round(3.141592653589793 * 5.0, 6)
