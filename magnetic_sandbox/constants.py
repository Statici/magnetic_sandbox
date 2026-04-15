"""Shared constants for the Magnetic Sandbox add-on.

Only values that are used across multiple modules should live here. This file
is meant to stay boring and predictable so that package-wide settings have one
obvious home.
"""

from __future__ import annotations

ADDON_PACKAGE = "magnetic_sandbox"
VIEW3D_CATEGORY = "Magnetics"
DEFAULT_FIELD_LINE_COLOR = (0.15, 0.78, 1.0, 0.80)
DEFAULT_FIELD_LINE_COLOR_RGB = DEFAULT_FIELD_LINE_COLOR[:3]
DEFAULT_FIELD_LINE_WIDTH = 2.0

# When a magnet occupies less than this fraction of the viewport, we can safely
# consider a dipole preview mode later without a visible quality loss.
DEFAULT_DIPOLE_TRANSITION_SCREEN_FRACTION = 0.08
