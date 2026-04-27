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
- complete-trace backend jobs for field-line acceleration instead of Python-side incomplete trace batching
- all solver and acceleration work must remain compatible with a future rigid-body permanent-magnet simulation bridge

## Architecture Overview

The current add-on is split into three broad layers:

- Blender integration
  - registration, UI panels, operators, handlers, and Blender data properties
- Solver
  - Blender-independent math, source models, dipole field evaluation, and streamline tracing
- Visualization
  - conversion of solver output into viewport draw batches

The intent is to keep Blender-specific concerns out of the solver as much as possible. That makes the core logic easier to test outside Blender and leaves room to accelerate the expensive parts later without rewriting the UI layer. The same separation should also preserve a path to future force/torque queries for moving magnetic bodies rather than only viewport drawing.

## Code Map

The main package is [magnetic_sandbox](/c:/Users/htregill/Downloads/Blender_magsim/magnetic_sandbox).

Architecture decisions are tracked separately in [docs/ADR_001_solver_acceleration_strategy.md](/c:/Users/htregill/Downloads/Blender_magsim/docs/ADR_001_solver_acceleration_strategy.md) when they are important enough to shape multiple future milestones.

Longer-range system plans that current work must remain compatible with are tracked in [docs/DESIGN_rigid_body_simulation_bridge.md](/c:/Users/htregill/Downloads/Blender_magsim/docs/DESIGN_rigid_body_simulation_bridge.md).

The smallest current non-tracing sampled-field seam for upcoming acceleration work is tracked in [docs/DESIGN_minimal_batch_field_api.md](/c:/Users/htregill/Downloads/Blender_magsim/docs/DESIGN_minimal_batch_field_api.md).

The current temporary UI/performance-instrumentation milestone plan is tracked
in [docs/PLAN_ui_perf_instrumentation_milestone.md](/c:/Users/htregill/Downloads/Blender_magsim/docs/PLAN_ui_perf_instrumentation_milestone.md).
That file should be updated during the four active phases of this milestone and
removed once its work has been folded back into the normal project docs.

- [magnetic_sandbox/__init__.py](/c:/Users/htregill/Downloads/Blender_magsim/magnetic_sandbox/__init__.py)
  - Blender add-on entry point and `bl_info`
- [magnetic_sandbox/registration.py](/c:/Users/htregill/Downloads/Blender_magsim/magnetic_sandbox/registration.py)
  - central register/unregister orchestration
- [magnetic_sandbox/properties.py](/c:/Users/htregill/Downloads/Blender_magsim/magnetic_sandbox/properties.py)
  - scene-level and object-level Blender properties
  - includes optional acceleration-mode and GPU-strategy selection for field-line tracing, including `HYBRID` and the newer `OVERLAP_DYNAMIC` mixed CPU/GPU path
- [magnetic_sandbox/operators.py](/c:/Users/htregill/Downloads/Blender_magsim/magnetic_sandbox/operators.py)
  - user actions like tagging magnets, refreshing the field, and exporting performance history
- [magnetic_sandbox/benchmark_sweep.py](/c:/Users/htregill/Downloads/Blender_magsim/magnetic_sandbox/benchmark_sweep.py)
  - in-Blender benchmark sweep planning for repeated cold rebuilds on one scene layout
- [magnetic_sandbox/panels.py](/c:/Users/htregill/Downloads/Blender_magsim/magnetic_sandbox/panels.py)
  - the `Magnetics` sidebar UI in the 3D View
- [magnetic_sandbox/handlers.py](/c:/Users/htregill/Downloads/Blender_magsim/magnetic_sandbox/handlers.py)
  - depsgraph and load handlers that invalidate cached previews
- [magnetic_sandbox/runtime.py](/c:/Users/htregill/Downloads/Blender_magsim/magnetic_sandbox/runtime.py)
  - transient in-memory state for dirty flags and preview snapshots
- [magnetic_sandbox/scene_bridge.py](/c:/Users/htregill/Downloads/Blender_magsim/magnetic_sandbox/scene_bridge.py)
  - conversion from Blender objects into solver-facing magnet sources
- [magnetic_sandbox/solver/](/c:/Users/htregill/Downloads/Blender_magsim/magnetic_sandbox/solver)
  - pure Python field math and field-line generation helpers
- [magnetic_sandbox/solver/backend.py](/c:/Users/htregill/Downloads/Blender_magsim/magnetic_sandbox/solver/backend.py)
  - minimal backend-neutral seam for batched field evaluation
  - intended for non-tracing workloads only
  - accelerated field-line tracing should use a separate backend API that accepts complete trace jobs and returns completed traces
- [magnetic_sandbox/solver/dynamics.py](/c:/Users/htregill/Downloads/Blender_magsim/magnetic_sandbox/solver/dynamics.py)
  - Blender-independent magnetic rigid-body force/torque API, including `MagneticBodyState`, `MagneticDynamicsOptions`, `ForceTorqueResult`, pairwise dipole force, torque from external field, and the Python reference backend
- [magnetic_sandbox/solver/native_dynamics.py](/c:/Users/htregill/Downloads/Blender_magsim/magnetic_sandbox/solver/native_dynamics.py)
  - optional ctypes loader for the native MagSim C ABI dynamics core
- [magnetic_sandbox/solver/trajectory.py](/c:/Users/htregill/Downloads/Blender_magsim/magnetic_sandbox/solver/trajectory.py)
  - fast non-contact probe dynamics and center-path prediction for one moving dipole against fixed sources
- [magnetic_sandbox/simulation_bridge.py](/c:/Users/htregill/Downloads/Blender_magsim/magnetic_sandbox/simulation_bridge.py)
  - Blender scene/object translation for magnetic dynamics, backend selection, debug readout updates, fast one-body free-flight stepping, and keyframe baking
- [magnetic_sandbox/simulation_playback.py](/c:/Users/htregill/Downloads/Blender_magsim/magnetic_sandbox/simulation_playback.py)
  - live simulation playback step scheduling from wall-clock time and speed multiplier
- [magnetic_sandbox/solver/trace_backend.py](/c:/Users/htregill/Downloads/Blender_magsim/magnetic_sandbox/solver/trace_backend.py)
  - backend-neutral complete-trace API for field-line jobs
  - includes the direct Python reference tracer, the worker-process parallel CPU backend, the adaptive CPU/GPU dispatch backend, the hybrid GPU-prefix/CPU-tail backend, the newer dynamic overlap backend, and the current optional CuPy/CUDA providers for trace-parallel, tiled, epoch-compacted, and cooperative warp-per-trace GPU tracing
- [magnetic_sandbox/visualization/field_lines.py](/c:/Users/htregill/Downloads/Blender_magsim/magnetic_sandbox/visualization/field_lines.py)
  - viewport drawing for the current field-line preview plus force/torque/precession diagnostic overlays
  - chooses the current trace backend and worker count from scene settings
- [native/magsim_core](/c:/Users/htregill/Downloads/Blender_magsim/native/magsim_core)
  - C++17 C ABI native core scaffold for ordered batched force/torque evaluation
  - detects Bullet at configure time and reports whether the built library is linked with Bullet support

## Current Data Flow

The field-line preview currently works like this:

1. A Blender object is tagged as a magnet source.
2. Scene and object properties are converted into `MagnetSource` records.
3. The preview builder creates seed points near the enabled poles of each source.
4. North-side seeds trace with the field toward south-side sinks, while south-side seeds trace in reverse toward north-side sinks.
5. The preview builder caches raw trace steps by stable logical trace ids when the sources and trace settings are compatible.
6. Seed-count growth only appends the newly introduced traces, while seed-count reduction hides a prefix of the existing trace order instead of rebuilding the whole seed layout.
7. Ring-cap changes or source-local seed-frame changes only retrace the traces whose seed positions actually moved.
8. Sink changes reclip those cached raw traces and only request more steps when a previously blocked line can continue.
9. The current visible polylines and flattened geometry are reused when the sink layout, seed layout, and max-step visibility state are still compatible.
10. The viewport module converts that snapshot into a GPU line batch and draws it in the 3D View.

This is intentionally simple. It is a good first end-to-end path, but it is not yet the final architecture for performance-heavy scenes.

The intended accelerated direction is different from this prototype path:

- regular sample workloads should use batched field evaluation
- accelerated field-line tracing should submit complete trace requests to the backend
- the backend should trace each line start-to-finish and return completed polylines only
- Blender should only submit full trace requests and consume completed trace results once tracing moves behind the backend boundary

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

## Future Simulation Direction

The project is visualization-first today, but it is not visualization-only in
its long-term intent.

The first magnetic dynamics bridge seam now exists. Current solver and
acceleration work must remain compatible with a native add-on engine path that
can:

- compute forces and torques on moving magnets
- keep moving magnets synchronized as field sources
- cooperate with gravity, momentum, and collision-driven motion
- expose fluid-drag coupling hooks before deeper fluid-solver feedback exists

That future plan is described in [docs/DESIGN_rigid_body_simulation_bridge.md](/c:/Users/htregill/Downloads/Blender_magsim/docs/DESIGN_rigid_body_simulation_bridge.md).

## Current Preview Behavior

As of the current prototype:

- field lines can be seeded from north poles, south poles, or both
- the field itself is evaluated using a point-dipole approximation
- the preview builder now submits one complete trace request to a dedicated trace backend, with per-trace direction and sink selection
- field-line tracing can use multiple worker processes, with the worker count exposed in the Blender UI as `Worker Threads`
- the preview now has an `Acceleration` mode that can stay on CPU, choose automatically, or prefer the optional GPU provider for uncached trace work
- the current CUDA path can auto-select between trace-parallel, tiled, and epoch-compacted GPU providers without changing the higher-level trace backend seam, and the UI can now also force either the older hybrid GPU-prefix/CPU-tail backend or the newer dynamic overlap backend for mixed CPU/GPU experiments
- the current GPU providers now default to `float32`, use lower-level rsqrt-based CuPy raw kernels for dipole field summation and sink-hit testing, and no longer terminate traces just because the sampled field became weak
- the overlap strategy can now warm traces on GPU, compute composite per-trace descriptors, rebucket survivors, and run GPU checkpoints concurrently with CPU long-tail completion while preserving per-trace ownership
- the overlap path can optionally use a cooperative warp-per-trace GPU summation provider that splits magnet work across warp lanes and reduces one field vector per trace in registers
- north-side seeds trace toward south-side sinks, and south-side seeds trace in reverse toward north-side sinks when those poles are enabled
- north and south seed rings each have their own angle control, with south-side seeds automatically staggered off-angle from the north-side rings
- step size and the default max-step budget remain scene-global, while seed budgets, seed/sink placement, ring settings, ring styles, and an optional max-step override now live on each source magnet
- the scene can now optionally enforce one global seed cap, with per-magnet raw-count or share-factor budgeting underneath it
- rotating a magnet around its magnetization axis now rotates that magnet's attached seed rings as well
- raw trace steps are now cached by stable logical trace ids and reused across compatible max-step, seed-count, and sink changes instead of retracing whole lines
- the common explicit-ring seeding path now uses a stable per-ring angle order so increasing seed count can keep earlier seed positions fixed
- compatible ring-cap edits and source-local seed-frame rotations now retrace only the seeds that actually moved instead of forcing a whole-scene retrace
- identical rebuilds, max-step reductions, and small seed-count increases now reuse cached visibility and geometry instead of falling back to whole-scene Python post-processing
- cold rebuilds now stay on a bulk trace-construction path instead of generating logical trace ids one seed at a time, and brand-new traces are no longer redundantly sink-reclipped in Python
- Blender-side invalidation is now driven by explicit field-affecting properties plus filtered depsgraph transform/geometry updates on source objects instead of blanket scene invalidation
- the result is drawn directly in the viewport using Blender's GPU polyline shader, with separate draw groups for per-pole and per-ring trace colors
- the field-line panel now also shows a last-build debug readout so it is easier to tell whether a rebuild reused cache, traced on CPU, or actually dispatched uncached work to a GPU provider
- the metrics panel now also exposes provider-side GPU staging detail, including CuPy import/context time, source and sink packing/upload time, device allocation, field sampling, direction normalization, sink-hit testing, explicit sync wait, device download, and host record rebuilding
- the metrics panel now also exposes overlap-specific checkpoint, bucket, migration, and cooperative-kernel counters so mixed CPU/GPU behavior can be tuned from Blender instead of inferred from totals alone
- the `Magnetics` UI is now split into dedicated visualization, magnet, performance, and metrics sections, with nested performance and metrics subsections so the growing tuning surface does not collapse back into one long panel
- the first magnetic simulation controls now exist beside visualization: scene-level fixed timestep/substep/force/torque/drag settings, per-magnet dynamic body settings, debug force/torque readouts, and sample/step/bake operators
- a Python reference dynamics backend now computes pairwise dipole force, torque from external field, optional gravity, and the first fluid drag model; the optional native C ABI core has matching force/torque structs, a parity-test hook, and a first Bullet-backed dynamic-body stepper
- per-magnet simulation locking now keeps selected magnets fixed while they still contribute magnetic field and collision geometry to unlocked simulated magnets
- a per-magnet force/torque visualizer can draw net force, magnetic torque, gyroscopic precession rate, angular response, and a magenta free-flight center trajectory for one probe magnet against the current source layout
- one-unlocked-body simulation steps can use a fast non-contact point-dipole free-flight path before falling back to the native Bullet/Python reference paths
- magnetic sources now participate in dynamics as locked field sources even when their own `Simulate Body` control is off, so passive base magnets still influence moving simulated magnets
- magnetic simulation can now run live from a timer-driven Run/Stop button with a `Live Speed` multiplier, independent of baking and Blender timeline playback
- magnetic simulation object velocity fields now act as initial values; stepped live velocities stay in transient runtime state, and bakes reset from the authored defaults before running
- simulation bakes can optionally refresh the live field-line overlay during playback of keyed magnet motion without creating per-frame curve objects, and they now key only moving bodies on their active rotation channel
- seed offset, north/south seed angles, sink offset, and sink radius are now exposed as scene-level tuning controls
- seed rings now support configurable inner/outer radii and a max-seeds-per-ring control
- seed ring distribution can now be driven either by `Max Seeds/Ring` or by an explicit `Number of Rings`
- explicit ring-count mode now exposes per-pole/per-ring trace colors plus optional per-ring seed caps

This means the current preview is useful for proving interaction, update flow, and general UX, but it still has known shortcomings:

- seed placement is still a heuristic ring-based distribution
- sink placement is heuristic and will still need tuning
- performance scales poorly with high object counts because every sample sums every source
- the current optional GPU path still traces direct dipole fields, but the refreshed outside-sandbox uncached benchmark report now shows a more nuanced strategy story: `GPU overlap dynamic` first beats CPU at 4 seeds/magnet for 4 magnets, at 1 seed/magnet for 8 magnets, at 32 seeds/magnet for 20 magnets, and at 1 seed/magnet for 32 magnets, while tiled and epoch-only GPU paths still win several heavier uncached cases
- the latest outside-sandbox multicore trace benchmark rerun now shows another mixed host-side scaling story on the current code: 20 workers are best at 1 and 32 magnets, while 4 workers are best at 4 and 8 magnets on this machine
- the field-line debug box now also reports the GPU dispatch reason, which makes it much easier to tell apart cache reuse, AUTO staying on CPU, and genuine GPU fallback after an error
- the uncached GPU comparison report now lives in [magsim_gpu_trace_perf_tests.md](/c:/Users/htregill/Downloads/Blender_magsim/magsim_gpu_trace_perf_tests.md)
- the latest incremental preview cache benchmark still reflects isolated rebuild cost rather than warmup cost: identical rebuilds are about 3.1 ms, max-step reductions are about 4.9 ms, a one-seed increase in the 192-seed benchmark is about 6.1 ms and traces only that one new seed, and growing from 144 to 192 seeds still traces only the 48 added seeds at about 137.2 ms
- the UI already exposes cuboid and cylinder source types, but the preview field still uses dipole evaluation rather than a finite-shape field model
- clutter reduction is still minimal

## Likely Next Technical Steps

Based on current testing, the most likely next improvements are:

- complete the temporary four-phase UI/performance-instrumentation milestone in
  [docs/PLAN_ui_perf_instrumentation_milestone.md](/c:/Users/htregill/Downloads/Blender_magsim/docs/PLAN_ui_perf_instrumentation_milestone.md)
  before pushing deeper into true concurrent CPU/GPU split execution
- use the new selected-build and full-history performance export to drive the
  phase-4 analysis workflow before deeper CPU/GPU split changes
- use the new in-Blender benchmark sweep harness to gather comparable CPU/AUTO/GPU histories from representative scene layouts before tightening automatic dispatch rules
- use the new overlap metrics and benchmark fields to compare `OVERLAP_DYNAMIC` against forced `TRACE_PARALLEL`, `TILED`, and `EPOCH` on representative cached scenes before broadening `AUTO`
- improve seeding so lines are more likely to connect between distant magnets
- add clutter-reduction rules before simply increasing seed count
- use the new batched field-evaluation seam for regular non-tracing sampled-field workloads
- tune the unified all-traces request path so it recovers more of the old small-scene performance while preserving the restored large-scene multicore scaling seen in the unsandboxed rerun
- compare the uncached GPU benchmark report against real cached incremental Blender workloads before moving the auto-dispatch thresholds much
- if more GPU work is justified after the new overlap/cooperative pass, move next toward better overlap bucketing, broader cooperative-kernel use, smarter survivor partitioning, or more aggressive sink culling rather than more minor threshold tuning
- eventually replace dipole-only preview evaluation with a better finite-shape approximation
- expand the first Bullet-backed contact path from dynamic magnet-magnet collisions to persistent native world handles and static/kinematic Blender collider mirroring
- broaden the locked-body/static-collider path so non-magnetic terrain and passive Blender collision objects can be mirrored into the native world
- add Blender smoke coverage for the new transient velocity reset and optional baked-motion field-line overlay refresh path
- extend the first fluid drag provider from scene-level velocity to sampled fluid velocity adapters
- keep all new solver backends reusable for future force/torque queries, not just viewport drawing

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

The current test layout is:

- [tests/unit](/c:/Users/htregill/Downloads/Blender_magsim/tests/unit)
  - pure Python tests for solver behavior
- [tests/blender](/c:/Users/htregill/Downloads/Blender_magsim/tests/blender)
  - Blender-specific smoke tests that are expected to run inside Blender or with `bpy`
- [tests/performance](/c:/Users/htregill/Downloads/Blender_magsim/tests/performance)
  - performance-oriented benchmark tests that generate markdown reports for multicore tracing, uncached GPU trace comparisons, and incremental preview-cache rebuilds
  - rerun these when performance-sensitive code changes so [magsim_multicore_perf_tests.md](/c:/Users/htregill/Downloads/Blender_magsim/magsim_multicore_perf_tests.md) stays current
  - the current uncached GPU report lives in [magsim_gpu_trace_perf_tests.md](/c:/Users/htregill/Downloads/Blender_magsim/magsim_gpu_trace_perf_tests.md)
  - the incremental cache report lives in [magsim_incremental_preview_perf_tests.md](/c:/Users/htregill/Downloads/Blender_magsim/magsim_incremental_preview_perf_tests.md)

## Repository Status

The repository is now in early prototype mode. The add-on loads, magnet sources can be tagged, and the first field-line viewport preview path is implemented.
