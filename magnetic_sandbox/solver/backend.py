"""Minimal backend-neutral seam for batched field evaluation.

The solver currently traces field lines by sampling one point at a time, but
the first serious acceleration step should operate on batches of sample points.
This module defines the smallest seam we need before starting multicore work:

- a request describing sample points, sources, and evaluation options
- a result containing one field vector per sample point
- a tiny backend protocol
- a Python reference backend using the existing dipole approximation

The goal is not to design the final solver API up front. It is simply to create
one stable hot-path boundary that native multicore and future GPU backends can
drop in behind.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from .dipole import aggregate_dipole_field_at_point, aggregate_dipole_field_at_points
from .math import Vec3
from .models import MagnetSource


@dataclass(frozen=True)
class FieldEvaluationOptions:
    """Options shared across batched field evaluation."""

    soften_radius: float = 1.0e-6


@dataclass(frozen=True)
class FieldEvaluationRequest:
    """A backend-neutral batch request for magnetic field samples."""

    samples: tuple[Vec3, ...]
    sources: tuple[MagnetSource, ...]
    options: FieldEvaluationOptions = field(default_factory=FieldEvaluationOptions)


@dataclass(frozen=True)
class FieldEvaluationResult:
    """Batched field-evaluation output ordered to match the input samples."""

    vectors: tuple[Vec3, ...]


class FieldEvaluationBackend(Protocol):
    """Protocol implemented by any backend that can batch-evaluate the field."""

    def evaluate_field(self, request: FieldEvaluationRequest) -> FieldEvaluationResult:
        """Return one field vector for each requested sample point."""


class DirectDipoleFieldBackend:
    """Reference backend using the existing single-threaded dipole model."""

    def evaluate_field(self, request: FieldEvaluationRequest) -> FieldEvaluationResult:
        return FieldEvaluationResult(
            vectors=aggregate_dipole_field_at_points(
                request.samples,
                request.sources,
                soften_radius=request.options.soften_radius,
            )
        )


def evaluate_field(
    samples: tuple[Vec3, ...],
    sources: tuple[MagnetSource, ...],
    options: FieldEvaluationOptions | None = None,
    backend: FieldEvaluationBackend | None = None,
) -> tuple[Vec3, ...]:
    """Convenience wrapper for one-off batched field evaluation."""

    request = FieldEvaluationRequest(
        samples=samples,
        sources=sources,
        options=options or FieldEvaluationOptions(),
    )
    backend = backend or DirectDipoleFieldBackend()
    return backend.evaluate_field(request).vectors


def evaluate_field_at_point(
    sample: Vec3,
    sources: tuple[MagnetSource, ...],
    options: FieldEvaluationOptions | None = None,
    backend: FieldEvaluationBackend | None = None,
) -> Vec3:
    """Evaluate one point through the same backend seam used for batches."""

    vectors = evaluate_field(
        samples=(sample,),
        sources=sources,
        options=options,
        backend=backend,
    )
    return vectors[0] if vectors else aggregate_dipole_field_at_point(sample, sources)
