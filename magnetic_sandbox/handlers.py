"""Blender handlers for cache invalidation and preview refreshes.

Handlers are where the add-on reacts to Blender events that happen outside our
own operators, such as transforms, file loads, and animation-driven changes.
The handlers here do not rebuild heavy geometry directly unless requested by the
draw path; they mainly mark the preview dirty and trigger redraws.
"""

from __future__ import annotations

import bpy
from bpy.app.handlers import persistent

from .runtime import runtime_state
from .visualization import request_field_line_redraw


def _update_affects_preview(datablock) -> bool:
    """Return whether a depsgraph update should invalidate the preview."""
    if isinstance(datablock, bpy.types.Scene):
        return True

    if isinstance(datablock, bpy.types.Object):
        magnet = getattr(datablock, "magnetic_sandbox", None)
        return magnet is not None and magnet.is_source

    return False


@persistent
def magnetic_sandbox_load_post(_dummy) -> None:
    """Clear transient runtime state after loading a file."""
    runtime_state().clear_all()
    request_field_line_redraw()


@persistent
def magnetic_sandbox_depsgraph_update_post(scene, depsgraph) -> None:
    """Invalidate the field-line preview when sources or relevant settings change."""
    scene_settings = getattr(scene, "magnetic_sandbox", None)
    if scene_settings is None or not scene_settings.enable_visualization:
        return

    for update in depsgraph.updates:
        if not _update_affects_preview(update.id):
            continue

        # We only need to know that *something* relevant changed; the next draw
        # pass can decide whether to rebuild immediately.
        runtime_state().mark_dirty(f"depsgraph:{update.id.name}")
        request_field_line_redraw()
        break


def register_handlers() -> None:
    """Install persistent Blender handlers."""
    if magnetic_sandbox_load_post not in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.append(magnetic_sandbox_load_post)

    if magnetic_sandbox_depsgraph_update_post not in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.append(magnetic_sandbox_depsgraph_update_post)


def unregister_handlers() -> None:
    """Remove persistent Blender handlers."""
    if magnetic_sandbox_depsgraph_update_post in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.remove(magnetic_sandbox_depsgraph_update_post)

    if magnetic_sandbox_load_post in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(magnetic_sandbox_load_post)
