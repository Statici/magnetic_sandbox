# Code Library

This file is a lightweight index of the repository's important modules, files,
and reusable symbols.

Its purpose is twofold:

- help humans find the right implementation entry points quickly
- give future agents a compact search map after context compaction

Update this file whenever meaningful reusable code is added, renamed, moved, or
retired.

## Project Files

- [README.md](/c:/Users/htregill/Downloads/Blender_magsim/README.md)
  - project overview, architecture, current behavior, and validation notes
- [AGENTS.md](/c:/Users/htregill/Downloads/Blender_magsim/AGENTS.md)
  - working rules and scope guardrails for future development
- [PROGRESS.md](/c:/Users/htregill/Downloads/Blender_magsim/PROGRESS.md)
  - current status, recent decisions, and milestone tracking
- [TODO_SHORT_TERM.md](/c:/Users/htregill/Downloads/Blender_magsim/TODO_SHORT_TERM.md)
  - near-term engineering and design priorities
- [TODO_LONG_TERM.md](/c:/Users/htregill/Downloads/Blender_magsim/TODO_LONG_TERM.md)
  - longer-term goals and deferred ideas
- [docs/ADR_001_solver_acceleration_strategy.md](/c:/Users/htregill/Downloads/Blender_magsim/docs/ADR_001_solver_acceleration_strategy.md)
  - accepted architecture decision for solver acceleration
  - chooses native multicore acceleration first and optional GPU acceleration second
- [docs/DESIGN_rigid_body_simulation_bridge.md](/c:/Users/htregill/Downloads/Blender_magsim/docs/DESIGN_rigid_body_simulation_bridge.md)
  - long-term design plan for a true rigid-body permanent-magnet simulation bridge
  - defines compatibility requirements that current solver work must preserve
- [docs/DESIGN_minimal_batch_field_api.md](/c:/Users/htregill/Downloads/Blender_magsim/docs/DESIGN_minimal_batch_field_api.md)
  - the intentionally small batched field-evaluation seam for upcoming acceleration work
  - defines the current request/result/backend interface that multicore work should start from

## Blender Integration

- [magnetic_sandbox/__init__.py](/c:/Users/htregill/Downloads/Blender_magsim/magnetic_sandbox/__init__.py)
  - `register()`: Blender add-on entry point
  - `unregister()`: Blender add-on teardown entry point
- [magnetic_sandbox/registration.py](/c:/Users/htregill/Downloads/Blender_magsim/magnetic_sandbox/registration.py)
  - `register_addon()`: registers classes, properties, visualization, and handlers
  - `unregister_addon()`: unregisters add-on components in reverse order
- [magnetic_sandbox/properties.py](/c:/Users/htregill/Downloads/Blender_magsim/magnetic_sandbox/properties.py)
  - `MagneticSandboxSceneProperties`: scene-level preview settings
    - includes field-line tracing controls plus seed/sink placement controls
    - seed controls now include offset, radius start/end, ring distribution mode, max seeds per ring, and explicit ring count
  - `MagneticSandboxMagnetProperties`: object-level magnet source settings
  - `register_properties()`: attaches property groups to `Scene` and `Object`
  - `unregister_properties()`: removes attached property groups
- [magnetic_sandbox/operators.py](/c:/Users/htregill/Downloads/Blender_magsim/magnetic_sandbox/operators.py)
  - `_request_preview_refresh()`: marks preview dirty and optionally rebuilds
  - `MAGNETIC_SANDBOX_OT_mark_active_as_magnet`: tags the active object as a source
  - `MAGNETIC_SANDBOX_OT_unmark_active_as_magnet`: removes source tagging
  - `MAGNETIC_SANDBOX_OT_refresh_field`: manual preview refresh operator
- [magnetic_sandbox/panels.py](/c:/Users/htregill/Downloads/Blender_magsim/magnetic_sandbox/panels.py)
  - `VIEW3D_PT_magnetic_sandbox`: scene-level UI in the `Magnetics` sidebar
  - `VIEW3D_PT_magnetic_sandbox_active_object`: active-object magnet controls
- [magnetic_sandbox/handlers.py](/c:/Users/htregill/Downloads/Blender_magsim/magnetic_sandbox/handlers.py)
  - `magnetic_sandbox_load_post()`: clears transient preview state on file load
  - `magnetic_sandbox_depsgraph_update_post()`: marks preview dirty when relevant scene data changes
- [magnetic_sandbox/runtime.py](/c:/Users/htregill/Downloads/Blender_magsim/magnetic_sandbox/runtime.py)
  - `RuntimeState`: transient dirty flags and preview snapshot cache
  - `runtime_state()`: singleton accessor for runtime state
- [magnetic_sandbox/scene_bridge.py](/c:/Users/htregill/Downloads/Blender_magsim/magnetic_sandbox/scene_bridge.py)
  - `iter_scene_magnet_sources()`: collects tagged Blender objects as solver sources
  - `magnet_source_from_object()`: converts one Blender object into a `MagnetSource`

## Solver

- [magnetic_sandbox/solver/math.py](/c:/Users/htregill/Downloads/Blender_magsim/magnetic_sandbox/solver/math.py)
  - `Vec3`: shared 3D tuple type alias
  - `add()`, `subtract()`, `scale()`, `cross()`, `dot()`, `length()`, `normalize()`: small vector helpers
- [magnetic_sandbox/solver/backend.py](/c:/Users/htregill/Downloads/Blender_magsim/magnetic_sandbox/solver/backend.py)
  - `FieldEvaluationOptions`: small option set for batched field evaluation
  - `FieldEvaluationRequest`: ordered batch request for sample points and sources
  - `FieldEvaluationResult`: ordered field-vector output
  - `FieldEvaluationBackend`: protocol for accelerated or reference backends
  - `DirectDipoleFieldBackend`: Python reference backend for the seam
  - `evaluate_field()`: one-shot batch helper
  - `evaluate_field_at_point()`: single-point adapter that still uses the batch seam
- [magnetic_sandbox/solver/models.py](/c:/Users/htregill/Downloads/Blender_magsim/magnetic_sandbox/solver/models.py)
  - `MagnetShape`: analytic primitive enum
  - `IntegratorMode`: field-line integration mode enum
  - `MagnetSource`: solver-facing source description
  - `FieldLineSettings`: tracing configuration shared by preview builders
  - `identity_matrix()`: helper for tests and default source construction
- [magnetic_sandbox/solver/dipole.py](/c:/Users/htregill/Downloads/Blender_magsim/magnetic_sandbox/solver/dipole.py)
  - `dipole_field_at_point()`: field of one source under the dipole approximation
  - `aggregate_dipole_field_at_point()`: sum of multiple dipole sources at one point
  - `aggregate_dipole_field_at_points()`: ordered batched reference implementation for many points
- [magnetic_sandbox/solver/field_lines.py](/c:/Users/htregill/Downloads/Blender_magsim/magnetic_sandbox/solver/field_lines.py)
  - `FieldSampler`: callable type for field evaluation
  - `TraceSegmentTerminator`: optional callback type for early line termination
  - `trace_field_line()`: traces one half-streamline from a seed
  - `trace_bidirectional_field_line()`: traces in both directions and stitches the result
- [magnetic_sandbox/solver/preview_lines.py](/c:/Users/htregill/Downloads/Blender_magsim/magnetic_sandbox/solver/preview_lines.py)
  - `FieldLinePreviewGeometry`: draw-ready coords and indices for Blender GPU batches
  - `FieldLinePreviewParameters`: heuristic controls for seed/sink placement
  - `FieldLineSink`: heuristic sink sphere used for early field-line termination
  - `build_field_line_preview_geometry()`: current direct-evaluation preview builder
  - `build_positive_pole_seeds()`: ring-based seeding around a source's positive pole
  - `build_seed_ring_radii()`: computes the concentric ring radii for the current seed count
  - `distribute_seeds_across_rings()`: distributes seeds across those rings in an outer-to-inner pattern
  - `build_ring_fill_order()`: helper that defines the stable ring fill priority
  - `build_negative_pole_sinks()`: sink placement near negative poles
  - `build_sink_terminator()`: segment-based sink termination callback for the tracer
  - `orthonormal_basis()`: local ring-plane helper for seed placement

## Visualization

- [magnetic_sandbox/visualization/field_lines.py](/c:/Users/htregill/Downloads/Blender_magsim/magnetic_sandbox/visualization/field_lines.py)
  - `register_visualization()`: installs viewport draw handlers
  - `unregister_visualization()`: removes draw handlers and clears transient state
  - `rebuild_field_line_preview()`: rebuilds the current preview snapshot
  - `build_field_line_settings()`: translates scene settings into solver settings
  - `build_field_line_preview_parameters()`: translates scene settings into seed/sink heuristics
  - `request_field_line_redraw()`: tags all 3D viewports for redraw

## Tests And Benchmarks

- [tests/unit/test_field_lines.py](/c:/Users/htregill/Downloads/Blender_magsim/tests/unit/test_field_lines.py)
  - unit tests for streamline tracing behavior
- [tests/unit/test_backend.py](/c:/Users/htregill/Downloads/Blender_magsim/tests/unit/test_backend.py)
  - unit tests for the minimal batch field-evaluation seam and its reference backend
- [tests/unit/test_preview_lines.py](/c:/Users/htregill/Downloads/Blender_magsim/tests/unit/test_preview_lines.py)
  - unit tests for seed placement and preview geometry generation
- [tests/blender/test_addon_smoke.py](/c:/Users/htregill/Downloads/Blender_magsim/tests/blender/test_addon_smoke.py)
  - minimal add-on import/entry-point smoke test for Blender environments
- [benchmarks/scene_presets.py](/c:/Users/htregill/Downloads/Blender_magsim/benchmarks/scene_presets.py)
  - reusable benchmark scene descriptions for future profiling
