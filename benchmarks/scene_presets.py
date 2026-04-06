"""Static benchmark scene descriptions.

These presets are intentionally Blender-agnostic so they can be used by future
scene generators, tests, or benchmark harnesses without importing ``bpy``.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class BenchmarkMagnetSpec:
    """One magnet placement inside a benchmark scene preset."""

    name: str
    shape: str
    location: tuple[float, float, float]
    rotation_euler: tuple[float, float, float]
    scale: tuple[float, float, float]
    strength: float
    magnetization_axis: str


@dataclass(frozen=True)
class BenchmarkScenePreset:
    """A named collection of benchmark magnets and a short description."""

    name: str
    description: str
    magnets: tuple[BenchmarkMagnetSpec, ...]


SMALL_FIELD_LINES = BenchmarkScenePreset(
    name="small_field_lines",
    description="Two opposing bar magnets with a moderate field-line preview load.",
    magnets=(
        BenchmarkMagnetSpec(
            name="NorthLeft",
            shape="CUBOID",
            location=(-2.0, 0.0, 0.0),
            rotation_euler=(0.0, 0.0, 0.0),
            scale=(1.5, 0.5, 0.5),
            strength=1.0,
            magnetization_axis="POS_X",
        ),
        BenchmarkMagnetSpec(
            name="SouthRight",
            shape="CUBOID",
            location=(2.0, 0.0, 0.0),
            rotation_euler=(0.0, 0.0, 3.141592653589793),
            scale=(1.5, 0.5, 0.5),
            strength=1.0,
            magnetization_axis="POS_X",
        ),
    ),
)

MEDIUM_FIELD_LINES = BenchmarkScenePreset(
    name="medium_field_lines",
    description="Eight mixed magnets arranged around a central viewing volume.",
    magnets=(
        BenchmarkMagnetSpec("M1", "CUBOID", (-3.0, 0.0, 0.0), (0.0, 0.0, 0.0), (1.2, 0.5, 0.5), 1.0, "POS_X"),
        BenchmarkMagnetSpec("M2", "CUBOID", (3.0, 0.0, 0.0), (0.0, 0.0, 3.141592653589793), (1.2, 0.5, 0.5), 1.0, "POS_X"),
        BenchmarkMagnetSpec("M3", "CYLINDER", (0.0, -3.0, 0.0), (1.5707963267948966, 0.0, 0.0), (0.6, 0.6, 1.6), 0.9, "POS_Z"),
        BenchmarkMagnetSpec("M4", "CYLINDER", (0.0, 3.0, 0.0), (1.5707963267948966, 0.0, 3.141592653589793), (0.6, 0.6, 1.6), 0.9, "POS_Z"),
        BenchmarkMagnetSpec("M5", "CUBOID", (-2.0, -2.0, 2.0), (0.3, 0.2, 0.1), (0.8, 0.4, 0.4), 0.7, "POS_Z"),
        BenchmarkMagnetSpec("M6", "CUBOID", (2.0, 2.0, -2.0), (0.4, 0.1, 0.7), (0.8, 0.4, 0.4), 0.7, "NEG_Z"),
        BenchmarkMagnetSpec("M7", "CYLINDER", (-2.0, 2.0, -2.0), (0.0, 0.8, 0.4), (0.5, 0.5, 1.2), 0.8, "POS_Y"),
        BenchmarkMagnetSpec("M8", "CYLINDER", (2.0, -2.0, 2.0), (0.0, 0.6, 1.2), (0.5, 0.5, 1.2), 0.8, "NEG_Y"),
    ),
)

ALL_PRESETS = {
    SMALL_FIELD_LINES.name: SMALL_FIELD_LINES,
    MEDIUM_FIELD_LINES.name: MEDIUM_FIELD_LINES,
}
