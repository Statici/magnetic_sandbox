"""Pure solver helpers that can be tested outside Blender.

This package re-exports the main solver building blocks so tests and higher-
level modules can import them from one place without depending on Blender.
"""

from .backend import (
    DirectDipoleFieldBackend,
    FieldEvaluationBackend,
    FieldEvaluationOptions,
    FieldEvaluationRequest,
    FieldEvaluationResult,
    evaluate_field,
    evaluate_field_at_point,
)
from .dipole import aggregate_dipole_field_at_point, aggregate_dipole_field_at_points, dipole_field_at_point
from .field_lines import TraceSegmentTerminator, trace_bidirectional_field_line, trace_field_line
from .models import FieldLineSettings, IntegratorMode, MagnetShape, MagnetSource
from .preview_lines import (
    FieldLinePreviewDrawGroup,
    FieldLinePreviewGeometry,
    FieldLinePreviewParameters,
    FieldLinePreviewRingStyle,
    FieldLineSink,
    build_negative_pole_seeds,
    build_all_positive_pole_seeds,
    build_field_line_preview_geometry,
    build_negative_pole_sinks,
    build_positive_pole_seeds,
    build_positive_pole_sinks,
    build_ring_fill_order,
    build_seed_ring_radii,
    distribute_seeds_across_rings,
    source_seed_plane_basis,
)
from .trace_backend import (
    DirectFieldLineTraceBackend,
    build_sink_terminator,
    FieldLineTraceBackend,
    FieldLineTraceRequest,
    FieldLineTraceResult,
    FieldLineTraceSeed,
    FieldLineTraceStats,
    ParallelFieldLineTraceBackend,
    trace_field_lines,
)

__all__ = [
    "DirectDipoleFieldBackend",
    "DirectFieldLineTraceBackend",
    "FieldEvaluationBackend",
    "FieldEvaluationOptions",
    "FieldEvaluationRequest",
    "FieldEvaluationResult",
    "FieldLineTraceBackend",
    "FieldLineTraceRequest",
    "FieldLineTraceResult",
    "FieldLineTraceSeed",
    "FieldLineTraceStats",
    "FieldLineSettings",
    "FieldLinePreviewDrawGroup",
    "FieldLinePreviewGeometry",
    "FieldLinePreviewParameters",
    "FieldLinePreviewRingStyle",
    "FieldLineSink",
    "IntegratorMode",
    "MagnetShape",
    "MagnetSource",
    "ParallelFieldLineTraceBackend",
    "TraceSegmentTerminator",
    "aggregate_dipole_field_at_point",
    "aggregate_dipole_field_at_points",
    "build_negative_pole_seeds",
    "build_all_positive_pole_seeds",
    "build_field_line_preview_geometry",
    "build_negative_pole_sinks",
    "build_positive_pole_seeds",
    "build_positive_pole_sinks",
    "build_ring_fill_order",
    "build_seed_ring_radii",
    "build_sink_terminator",
    "dipole_field_at_point",
    "distribute_seeds_across_rings",
    "evaluate_field",
    "evaluate_field_at_point",
    "source_seed_plane_basis",
    "trace_field_lines",
    "trace_bidirectional_field_line",
    "trace_field_line",
]
