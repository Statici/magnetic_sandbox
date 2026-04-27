"""Blender handlers for cache invalidation and preview refreshes.

Handlers are where the add-on reacts to Blender events that happen outside our
own operators, such as transforms, file loads, and animation-driven changes.
The handlers here do not rebuild heavy geometry directly unless requested by the
draw path; they mainly mark the preview dirty and trigger redraws.
"""

from __future__ import annotations

import bpy
from bpy.app.handlers import persistent

from .preview_invalidation import scene_source_names, source_membership_changed
from .properties import ensure_all_scene_ring_styles
from .runtime import runtime_state
from .visualization import request_field_line_redraw


def _update_affects_preview(update, cached_source_names: tuple[str, ...]) -> bool:
    """Return whether a depsgraph update should invalidate the preview.

    Blender's depsgraph updates are intentionally broad, so the handler narrows
    them to transform or geometry changes on objects that currently are, or very
    recently were, active magnetic sources.
    """
    datablock = update.id
    if not isinstance(datablock, bpy.types.Object):
        return False

    if not (
        getattr(update, "is_updated_transform", False)
        or getattr(update, "is_updated_geometry", False)
    ):
        return False

    magnet = getattr(datablock, "magnetic_sandbox", None)
    return (magnet is not None and magnet.is_source) or datablock.name in cached_source_names


@persistent
def magnetic_sandbox_load_post(_dummy) -> None:
    """Clear transient runtime state after loading a file."""
    ensure_all_scene_ring_styles()
    runtime_state().clear_all()
    for scene in bpy.data.scenes:
        scene_settings = getattr(scene, "magnetic_sandbox", None)
        if scene_settings is not None:
            scene_settings.simulation_live_running = False
    request_field_line_redraw()


@persistent
def magnetic_sandbox_depsgraph_update_post(scene, depsgraph) -> None:
    """Invalidate the field-line preview when sources or relevant settings change."""
    scene_settings = getattr(scene, "magnetic_sandbox", None)
    if scene_settings is None or not scene_settings.enable_visualization:
        return

    state = runtime_state()
    snapshot = state.field_line_preview_snapshot or {}
    cached_source_names = tuple(snapshot.get("source_names", ()))
    current_source_names = scene_source_names(scene.objects)
    if source_membership_changed(cached_source_names, current_source_names):
        state.mark_dirty("depsgraph:source_membership")
        request_field_line_redraw()
        return

    for update in depsgraph.updates:
        if not _update_affects_preview(update, cached_source_names):
            continue

        # We only need to know that *something* relevant changed; the next draw
        # pass can decide whether to rebuild immediately.
        state.mark_dirty(f"depsgraph:{update.id.name}")
        request_field_line_redraw()
        break


@persistent
def magnetic_sandbox_frame_change_post(scene, _depsgraph=None) -> None:
    """Invalidate the live preview during playback of baked magnetic motion."""
    scene_settings = getattr(scene, "magnetic_sandbox", None)
    if scene_settings is None or not scene_settings.enable_visualization:
        return
    if not bool(getattr(scene_settings, "simulation_bake_field_lines", False)):
        return
    if not scene_source_names(scene.objects):
        return

    runtime_state().mark_dirty(f"frame_change:{int(scene.frame_current)}")
    request_field_line_redraw()


def register_handlers() -> None:
    """Install persistent Blender handlers."""
    if magnetic_sandbox_load_post not in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.append(magnetic_sandbox_load_post)

    if magnetic_sandbox_depsgraph_update_post not in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.append(magnetic_sandbox_depsgraph_update_post)

    if magnetic_sandbox_frame_change_post not in bpy.app.handlers.frame_change_post:
        bpy.app.handlers.frame_change_post.append(magnetic_sandbox_frame_change_post)


def unregister_handlers() -> None:
    """Remove persistent Blender handlers."""
    if magnetic_sandbox_depsgraph_update_post in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.remove(magnetic_sandbox_depsgraph_update_post)

    if magnetic_sandbox_frame_change_post in bpy.app.handlers.frame_change_post:
        bpy.app.handlers.frame_change_post.remove(magnetic_sandbox_frame_change_post)

    if magnetic_sandbox_load_post in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(magnetic_sandbox_load_post)
