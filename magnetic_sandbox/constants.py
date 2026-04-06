"""Shared constants for the Magnetic Sandbox add-on."""

from __future__ import annotations

ADDON_PACKAGE = "magnetic_sandbox"
VIEW3D_CATEGORY = "Magnetics"

# When a magnet occupies less than this fraction of the viewport, we can safely
# consider a dipole preview mode later without a visible quality loss.
DEFAULT_DIPOLE_TRANSITION_SCREEN_FRACTION = 0.08
