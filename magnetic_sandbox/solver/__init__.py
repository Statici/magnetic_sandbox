"""Pure solver helpers that can be tested outside Blender.

This package re-exports the main solver building blocks so tests and higher-
level modules can import them from one place without depending on Blender.
"""

from .dipole import aggregate_dipole_field_at_point, dipole_field_at_point
from .field_lines import trace_bidirectional_field_line, trace_field_line
from .models import FieldLineSettings, IntegratorMode, MagnetShape, MagnetSource
from .preview_lines import FieldLinePreviewGeometry, build_field_line_preview_geometry, build_positive_pole_seeds

__all__ = [
    "FieldLineSettings",
    "FieldLinePreviewGeometry",
    "IntegratorMode",
    "MagnetShape",
    "MagnetSource",
    "aggregate_dipole_field_at_point",
    "build_field_line_preview_geometry",
    "build_positive_pole_seeds",
    "dipole_field_at_point",
    "trace_bidirectional_field_line",
    "trace_field_line",
]
