from magnetic_sandbox.solver.backend import (
    DirectDipoleFieldBackend,
    FieldEvaluationOptions,
    FieldEvaluationRequest,
    evaluate_field,
    evaluate_field_at_point,
)
from magnetic_sandbox.solver.dipole import (
    aggregate_dipole_field_at_point,
    aggregate_dipole_field_at_points,
)
from magnetic_sandbox.solver.models import MagnetShape, MagnetSource, identity_matrix


def make_source(**overrides):
    data = {
        "name": "bar",
        "shape": MagnetShape.CUBOID,
        "position": (0.0, 0.0, 0.0),
        "size": (2.0, 1.0, 1.0),
        "orientation": identity_matrix(),
        "magnetization_axis": (1.0, 0.0, 0.0),
        "magnetization_strength": 1.0,
    }
    data.update(overrides)
    return MagnetSource(**data)


def assert_vec3_close(actual, expected, tolerance=1.0e-12) -> None:
    for component, reference in zip(actual, expected, strict=True):
        assert abs(component - reference) <= tolerance


def test_batched_dipole_field_matches_pointwise_reference() -> None:
    source_a = make_source(name="A")
    source_b = make_source(name="B", position=(1.0, 0.5, 0.0), magnetization_axis=(0.0, 1.0, 0.0))
    samples = (
        (0.0, 0.0, 1.0),
        (0.5, 0.2, 0.3),
        (2.0, -0.5, 0.4),
    )

    batched = aggregate_dipole_field_at_points(samples, (source_a, source_b), soften_radius=0.1)

    assert len(batched) == len(samples)
    for sample, field in zip(samples, batched, strict=True):
        assert_vec3_close(
            field,
            aggregate_dipole_field_at_point(sample, (source_a, source_b), soften_radius=0.1),
        )


def test_direct_dipole_backend_preserves_sample_order() -> None:
    backend = DirectDipoleFieldBackend()
    request = FieldEvaluationRequest(
        samples=((0.0, 0.0, 1.0), (1.0, 0.0, 0.5)),
        sources=(make_source(),),
        options=FieldEvaluationOptions(soften_radius=0.1),
    )

    result = backend.evaluate_field(request)

    assert len(result.vectors) == 2
    assert_vec3_close(
        result.vectors[0],
        aggregate_dipole_field_at_point((0.0, 0.0, 1.0), request.sources, soften_radius=0.1),
    )
    assert_vec3_close(
        result.vectors[1],
        aggregate_dipole_field_at_point((1.0, 0.0, 0.5), request.sources, soften_radius=0.1),
    )


def test_evaluate_field_convenience_uses_reference_backend_by_default() -> None:
    source = make_source()
    samples = ((0.0, 0.0, 1.0), (0.5, 0.0, 0.0))

    vectors = evaluate_field(
        samples=samples,
        sources=(source,),
        options=FieldEvaluationOptions(soften_radius=0.1),
    )

    assert len(vectors) == 2
    assert_vec3_close(
        vectors[0],
        aggregate_dipole_field_at_point(samples[0], (source,), soften_radius=0.1),
    )
    assert_vec3_close(
        vectors[1],
        aggregate_dipole_field_at_point(samples[1], (source,), soften_radius=0.1),
    )


def test_evaluate_field_at_point_routes_through_same_backend_seam() -> None:
    source = make_source()

    vector = evaluate_field_at_point(
        sample=(0.0, 0.0, 1.0),
        sources=(source,),
        options=FieldEvaluationOptions(soften_radius=0.1),
    )

    assert_vec3_close(
        vector,
        aggregate_dipole_field_at_point((0.0, 0.0, 1.0), (source,), soften_radius=0.1),
    )
