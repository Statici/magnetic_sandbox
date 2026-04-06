# Blender Magnetic Sandbox

This project aims to become a Blender add-on for fast, interactive exploration of static magnetic fields produced by permanent magnets.

## Project Summary

The intended experience is:

- place magnets in a Blender scene
- assign simple magnetic properties
- see the resulting field update as objects move or change
- visualize that field in multiple readable ways
- eventually reuse the field for downstream simulation and creative workflows

The emphasis is on performance, responsiveness, and clarity rather than engineering-grade physical accuracy.

## Current Scope

The current working scope is intentionally focused:

- permanent magnets only
- analytic primitive magnet shapes only
- visualization-first development
- Blender add-on architecture with room for future acceleration

Initial supported magnet types are expected to be:

- cuboid / bar magnet
- cylinder / disc magnet

Possible later additions:

- sphere
- ring magnet
- dipole helper object

## Why Analytic Primitives

Analytic primitives are simple shapes described by a small parameter set, such as:

- position
- rotation
- dimensions
- magnetization direction
- magnetization strength

Using analytic primitives has several advantages:

- faster field evaluation
- less ambiguity than arbitrary meshes
- more stable results
- cleaner near-field visualization than a point-dipole-only model
- easier path toward level-of-detail and acceleration

## Design Direction

The likely implementation shape is:

- Python for Blender integration, UI, properties, scene sync, and orchestration
- a solver layer that can begin in Python and later move to native code if profiling justifies it
- viewport rendering through draw handlers and GPU-backed drawing rather than scene clutter
- dynamic updates driven by dependency graph changes with debounced recomputation
- field lines as the first user-facing visualization mode
- direct per-sample dipole evaluation as the first working preview strategy

## Initial Repository Layout

The repository now contains an initial scaffold:

- `magnetic_sandbox/` for the Blender add-on package
- `magnetic_sandbox/solver/` for Blender-independent field math and tracing
- `magnetic_sandbox/visualization/` for viewport drawing
- `tests/unit/` for pure Python solver tests
- `tests/blender/` for Blender-facing smoke tests
- `benchmarks/` for repeatable scene presets and future performance harnesses

## Visualization Goals

The add-on should eventually support:

- field vectors
- streamlines / field lines
- scalar slice views
- isosurfaces or contour views of `|B|`
- density and readability controls
- logarithmic controls where useful

The visual output should stay understandable, not just dense. Readability features are part of the core product, not polish.

## Accuracy Philosophy

This is not meant to compete with a serious FEA package.

The target is:

- visually plausible magnetic behavior
- useful spatial intuition
- interactive performance
- stable behavior under editing

## Testing Philosophy

Testing should cover:

- solver correctness against known reference cases
- Blender operator and data-model behavior
- viewport update and cache invalidation behavior
- UI workflows
- benchmark scenes for performance regression tracking

## Repository Status

The repository is currently in project-definition mode. Core implementation has not started yet.
