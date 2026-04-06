"""Blender add-on entry point for Magnetic Sandbox."""

from __future__ import annotations

bl_info = {
    "name": "Magnetic Sandbox",
    "author": "OpenAI Codex and collaborators",
    "version": (0, 1, 0),
    "blender": (4, 2, 0),
    "location": "View3D > Sidebar > Magnetics",
    "description": "Interactive sandbox for static magnetic field visualization",
    "category": "Object",
}


def register() -> None:
    """Register the add-on inside Blender."""
    try:
        from .registration import register_addon
    except ModuleNotFoundError as exc:
        raise RuntimeError("Magnetic Sandbox can only be registered inside Blender.") from exc

    register_addon()


def unregister() -> None:
    """Unregister the add-on inside Blender."""
    try:
        from .registration import unregister_addon
    except ModuleNotFoundError:
        return

    unregister_addon()
