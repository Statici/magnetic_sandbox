"""Add-on preferences.

This is currently light on functionality, but it is the right place for any
future developer toggles or user-level defaults that should apply across blend
files rather than living inside a specific scene.
"""

from __future__ import annotations

import bpy
from bpy.props import BoolProperty
from bpy.types import AddonPreferences

from .constants import ADDON_PACKAGE


class MAGNETIC_SANDBOX_Preferences(AddonPreferences):
    """Lightweight preferences scaffold for future development tooling."""

    bl_idname = ADDON_PACKAGE

    show_developer_tools: BoolProperty(
        name="Show Developer Tools",
        description="Expose development-only UI as the project grows",
        default=False,
    )

    def draw(self, _context: bpy.types.Context) -> None:
        layout = self.layout
        layout.label(text="Magnetic Sandbox is currently in scaffold mode.")
        layout.prop(self, "show_developer_tools")


CLASSES = (MAGNETIC_SANDBOX_Preferences,)
