"""Central add-on registration helpers.

Blender add-ons tend to accumulate registration logic in many places. This file
keeps that work centralized so the enable/disable flow is easy to inspect:

1. register Blender classes
2. attach Blender properties
3. install draw hooks
4. install depsgraph/load handlers

Unregistration happens in the reverse order.
"""

from __future__ import annotations

import bpy

from .handlers import register_handlers, unregister_handlers
from .operators import CLASSES as OPERATOR_CLASSES
from .panels import CLASSES as PANEL_CLASSES, register_panel_hooks, unregister_panel_hooks
from .preferences import CLASSES as PREFERENCE_CLASSES
from .properties import CLASSES as PROPERTY_CLASSES, register_properties, unregister_properties
from .visualization import register_visualization, unregister_visualization

CLASSES = (
    *PREFERENCE_CLASSES,
    *PROPERTY_CLASSES,
    *OPERATOR_CLASSES,
    *PANEL_CLASSES,
)


def register_addon() -> None:
    """Register every class, property group, handler, and draw hook."""
    for cls in CLASSES:
        bpy.utils.register_class(cls)

    # These steps are split out because Blender properties, handlers, and draw
    # callbacks are not plain classes and need custom setup/teardown.
    register_panel_hooks()
    register_properties()
    register_visualization()
    register_handlers()


def unregister_addon() -> None:
    """Unregister the add-on in the reverse order."""
    unregister_handlers()
    unregister_visualization()
    unregister_properties()
    unregister_panel_hooks()

    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
