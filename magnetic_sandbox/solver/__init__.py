"""Pure solver helpers that can be tested outside Blender.

This package re-exports the main solver building blocks so tests and higher-
level modules can import them from one place without depending on Blender.
"""

from .dipole import aggregate_dipole_field_at_point, dipole_field_at_point
from .field_lines import TraceSegmentTerminator, trace_bidirectional_field_line, trace_field_line
from .models import FieldLineSettings, IntegratorMode, MagnetShape, MagnetSource
from .preview_lines import (
    FieldLinePreviewGeometry,
    FieldLinePreviewParameters,
    FieldLineSink,
    build_field_line_preview_geometry,
    build_negative_pole_sinks,
    build_positive_pole_seeds,
    build_ring_fill_order,
    build_seed_ring_radii,
    build_sink_terminator,
    distribute_seeds_across_rings,
)

__all__ = [
    "FieldLineSettings",
    "FieldLinePreviewGeometry",
    "FieldLinePreviewParameters",
    "FieldLineSink",
    "IntegratorMode",
    "MagnetShape",
    "MagnetSource",
    "TraceSegmentTerminator",
    "aggregate_dipole_field_at_point",
    "build_field_line_preview_geometry",
    "build_negative_pole_sinks",
    "build_positive_pole_seeds",
    "build_ring_fill_order",
    "build_seed_ring_radii",
    "build_sink_terminator",
    "dipole_field_at_point",
    "distribute_seeds_across_rings",
    "trace_bidirectional_field_line",
    "trace_field_line",
]
