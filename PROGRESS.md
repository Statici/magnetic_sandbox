# Progress

## Current State

Status: complete-trace field-line backend integrated and benchmarked

The repository now contains:

- a Blender add-on package
- Blender property, operator, and panel registration
- a pure Python solver seam
- a minimal backend-neutral batch field-evaluation seam
- a separate backend-neutral complete-trace seam for field-line jobs
- a point-dipole helper for preview work
- a field-line preview builder that submits unified complete trace requests
- bidirectional pole seeding with reverse south-pole traces and opposite-pole sinks
- a configurable worker-count control for multicore field-line tracing
- a GPU polyline viewport drawing path for field lines
- unit-test and Blender-smoke-test scaffolding
- benchmark scene descriptions and a multicore trace benchmark report

## Decisions Made

- The project is a Blender add-on for static magnetic field sandboxing
- Performance and usability are higher priorities than engineering-grade accuracy
- Early development will focus on permanent magnets only
- Early development will use analytic finite primitives rather than arbitrary meshes
- The point-dipole model is useful as a possible preview or LOD mode, but not sufficient as the only physical model
- Field lines are the first visualization mode to target
- Dipole preview should eventually transition based on viewport occupancy
- Visualization should be viewport-driven and avoid excessive scene clutter
- Python is expected to manage Blender integration; heavier numeric work should remain separable for future acceleration
- Current solver and acceleration work must remain compatible with a future rigid-body permanent-magnet simulation bridge
- The first explicit field-line acceleration boundary should be a backend API for complete traces from seed to finished polyline
- The first visible preview path still uses dipole field evaluation, but field-line tracing now runs through complete trace requests
- The first multicore field-line backend uses a worker-process pool and keeps worker count config separate from quality configuration
- The first preview path now uses heuristic sink-based termination near negative poles
- The preview now traces from both poles: north seeds follow the field toward south sinks, and south seeds trace in reverse toward north sinks
- Seed offset, sink offset, and sink radius are now configurable in the Blender UI
- Seed ring behavior now supports configurable start/end radii and max seeds per ring
- Seed ring distribution now supports an explicit ring-count mode as an alternative to max-seeds-per-ring mode
- North and south seed rings now have separate angle controls, with south rings automatically phase-shifted to reduce overlap

## Key Insights Captured So Far

- Limiting scope to permanent magnets dramatically reduces complexity
- Analytic primitives preserve meaningful shape information that a point-dipole-only approach would lose
- A bar magnet and a cylindrical magnet should not collapse to the same visual field at close range
- Readability features are as important as raw field computation
- Blender integration for arbitrary custom force fields is likely harder than viewport visualization and should not block early milestones
- A future simulation bridge likely needs force/torque queries for moving source/receiver bodies rather than only a one-way field-effector model
- Early Blender validation showed the first preview path is usable but still limited by simple seed placement and tracer termination behavior
- Performance still scales with object count because the current trace backend still evaluates the dipole field directly at trace steps
- A minimal batch field seam is useful for regular non-tracing sample workloads and backend validation, but field-line acceleration should submit complete trace requests to the backend and receive only completed traces
- Early sink-based termination is a practical readability/performance improvement, but it is still heuristic rather than physically exact
- The first user-facing tuning controls now exist for seed/sink placement, which should make Blender-side iteration much faster
- Multi-ring seed distribution is now explicit and test-covered instead of being a single fixed-radius ring
- A half-step phase offset between opposite-pole seed rings helps reduce redundant overlap without changing the trace-backend seam
- The most recent unsandboxed multicore trace rerun still shows strong scaling on this machine after the unified mixed-direction request update: 8 workers are about 3.45x faster at 4 magnets, 16 workers are about 5.56x faster at 8 magnets, and 20 workers are about 7.56x faster at 32 magnets

## Risks Identified

- Pure Python may be too slow for dense 3D sampling if naive implementations are used
- Streamline rendering can become visually cluttered without careful seeding and density controls
- Live scene updates may require careful caching and debouncing to remain responsive
- Overcommitting to Blender physics integration too early could slow core progress
- Optimizing only for visualization output could make later rigid-body bridge work significantly harder
- Sink heuristics may terminate lines in visually surprising ways until tuned against more scenes

## What Has Been Produced

- project overview in [README.md](/c:/Users/htregill/Downloads/Blender_magsim/README.md)
- agent guidance in [AGENTS.md](/c:/Users/htregill/Downloads/Blender_magsim/AGENTS.md)
- short-term development list in [TODO_SHORT_TERM.md](/c:/Users/htregill/Downloads/Blender_magsim/TODO_SHORT_TERM.md)
- long-term direction list in [TODO_LONG_TERM.md](/c:/Users/htregill/Downloads/Blender_magsim/TODO_LONG_TERM.md)
- add-on scaffold in [magnetic_sandbox/__init__.py](/c:/Users/htregill/Downloads/Blender_magsim/magnetic_sandbox/__init__.py)
- Blender integration scaffold in [magnetic_sandbox/properties.py](/c:/Users/htregill/Downloads/Blender_magsim/magnetic_sandbox/properties.py)
- solver scaffold in [magnetic_sandbox/solver/models.py](/c:/Users/htregill/Downloads/Blender_magsim/magnetic_sandbox/solver/models.py)
- minimal batch seam in [magnetic_sandbox/solver/backend.py](/c:/Users/htregill/Downloads/Blender_magsim/magnetic_sandbox/solver/backend.py)
- direct-evaluation preview builder in [magnetic_sandbox/solver/preview_lines.py](/c:/Users/htregill/Downloads/Blender_magsim/magnetic_sandbox/solver/preview_lines.py)
- complete-trace field-line backend in [magnetic_sandbox/solver/trace_backend.py](/c:/Users/htregill/Downloads/Blender_magsim/magnetic_sandbox/solver/trace_backend.py)
- viewport field-line drawing path in [magnetic_sandbox/visualization/field_lines.py](/c:/Users/htregill/Downloads/Blender_magsim/magnetic_sandbox/visualization/field_lines.py)
- preview geometry tests in [tests/unit/test_preview_lines.py](/c:/Users/htregill/Downloads/Blender_magsim/tests/unit/test_preview_lines.py)
- batch seam tests in [tests/unit/test_backend.py](/c:/Users/htregill/Downloads/Blender_magsim/tests/unit/test_backend.py)
- trace backend tests in [tests/unit/test_trace_backend.py](/c:/Users/htregill/Downloads/Blender_magsim/tests/unit/test_trace_backend.py)
- performance benchmark test in [tests/performance/test_multicore_trace_benchmarks.py](/c:/Users/htregill/Downloads/Blender_magsim/tests/performance/test_multicore_trace_benchmarks.py)
- generated benchmark report in [magsim_multicore_perf_tests.md](/c:/Users/htregill/Downloads/Blender_magsim/magsim_multicore_perf_tests.md)
- code index in [CODE_LIBRARY.md](/c:/Users/htregill/Downloads/Blender_magsim/CODE_LIBRARY.md)
- solver acceleration decision record in [docs/ADR_001_solver_acceleration_strategy.md](/c:/Users/htregill/Downloads/Blender_magsim/docs/ADR_001_solver_acceleration_strategy.md)
- rigid-body bridge design plan in [docs/DESIGN_rigid_body_simulation_bridge.md](/c:/Users/htregill/Downloads/Blender_magsim/docs/DESIGN_rigid_body_simulation_bridge.md)
- minimal batch field API design note in [docs/DESIGN_minimal_batch_field_api.md](/c:/Users/htregill/Downloads/Blender_magsim/docs/DESIGN_minimal_batch_field_api.md)

## Next Milestone

Tune and validate the new complete-trace path:

- validate the worker-count control and backend behavior inside Blender
- tune seed placement, clutter control, and quality defaults
- tune worker-count defaults and chunk sizing against more benchmark scenes
- decide when to introduce caching or a more advanced backing representation
- ensure new backend and acceleration work preserves a clean path to future force/torque queries
- move the first regular non-tracing sampled-field workload behind the batch field-evaluation seam
