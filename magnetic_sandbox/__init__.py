"""Blender add-on entry point for Magnetic Sandbox.

This file stays intentionally small. Blender imports this module first, reads
``bl_info``, and then calls :func:`register` / :func:`unregister` when the
add-on is enabled or disabled.

All real setup work is delegated to :mod:`magnetic_sandbox.registration` so the
entry point remains easy to reason about.
"""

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
    """Register the add-on inside Blender.

    Importing ``bpy``-dependent modules here avoids import errors when the
    package is loaded by a normal Python test runner instead of Blender.
    """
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
