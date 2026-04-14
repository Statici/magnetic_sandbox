"""Helpers for preview invalidation decisions.

These helpers stay Blender-independent so the core source-membership logic can
be unit tested without importing ``bpy``.
"""

from __future__ import annotations

from collections.abc import Iterable


def scene_source_names(objects: Iterable[object]) -> tuple[str, ...]:
    """Return the ordered names of objects currently tagged as magnet sources."""
    source_names: list[str] = []

    for obj in objects:
        magnet = getattr(obj, "magnetic_sandbox", None)
        if magnet is None or not getattr(magnet, "is_source", False):
            continue

        object_name = getattr(obj, "name", None)
        if object_name is None:
            continue

        source_names.append(str(object_name))

    return tuple(source_names)


def source_membership_changed(
    cached_source_names: tuple[str, ...],
    current_source_names: tuple[str, ...],
) -> bool:
    """Return whether the scene's ordered source membership changed."""
    return tuple(cached_source_names) != tuple(current_source_names)
