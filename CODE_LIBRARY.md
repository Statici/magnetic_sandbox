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
  - includes the rule to rerun the multicore trace benchmark report after performance-sensitive changes
  - notes that multicore benchmark claims should prefer unsandboxed runs when possible
- [PROGRESS.md](/c:/Users/htregill/Downloads/Blender_magsim/PROGRESS.md)
  - current status, recent decisions, and milestone tracking
- [TODO_SHORT_TERM.md](/c:/Users/htregill/Downloads/Blender_magsim/TODO_SHORT_TERM.md)
  - near-term engineering and design priorities
- [TODO_LONG_TERM.md](/c:/Users/htregill/Downloads/Blender_magsim/TODO_LONG_TERM.md)
  - longer-term goals and deferred ideas
- [docs/PLAN_ui_perf_instrumentation_milestone.md](/c:/Users/htregill/Downloads/Blender_magsim/docs/PLAN_ui_perf_instrumentation_milestone.md)
  - temporary four-phase plan for runtime metrics, panel restructuring,
    performance export, and analysis support
  - update this file during the active milestone and remove it once the four
    phases are complete and its durable content has been folded back into the
    permanent docs
- [docs/ADR_001_solver_acceleration_strategy.md](/c:/Users/htregill/Downloads/Blender_magsim/docs/ADR_001_solver_acceleration_strategy.md)
  - accepted architecture decision for solver acceleration
  - chooses native multicore acceleration first and optional GPU acceleration second
- [docs/DESIGN_rigid_body_simulation_bridge.md](/c:/Users/htregill/Downloads/Blender_magsim/docs/DESIGN_rigid_body_simulation_bridge.md)
  - design plan for the true rigid-body permanent-magnet simulation bridge
  - now reflects the add-on-owned native engine direction plus the first force/torque seam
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
  - `MagneticSandboxFieldLineRingStyle`: Blender collection item for one pole/ring color and optional ring-local seed cap
  - `MagneticSandboxSceneProperties`: scene-level preview settings
    - now keeps only the scene-global field-line controls live in normal UI/runtime use: step size, default max steps, optional global seed cap, and performance tuning
    - still retains the older scene-level seed/sink/ring properties as legacy migration sources for one compatibility cycle
    - now includes a `field_line_worker_count` control for complete trace jobs
    - now includes a `field_line_acceleration_mode` control so uncached trace work can stay on CPU, choose automatically, or prefer the optional GPU backend
    - now includes a `field_line_gpu_strategy` control so GPU work can auto-select or force the trace-parallel/tiled/epoch/hybrid/overlap path
    - now includes advanced dispatch, GPU Auto, GPU Epoch, Hybrid, and GPU Overlap tuning controls so the current backend thresholds no longer stay hardcoded in the UI layer
    - overlap controls now also include a per-checkpoint CPU handoff multiplier so long-tail routing cannot dump an entire survivor frontier onto CPU in one checkpoint
    - now includes CSV-backed benchmark sweep fields for both trace-workload variants (`Global Seed Caps`, `Max Steps`, `Step Size`, quality) and CPU/AUTO/GPU performance runs on the current scene layout
    - now includes magnetic simulation controls for fixed timestep, substeps, gravity, softening, force/torque scale, interaction cutoff, native backend preference, first fluid-drag defaults, bake frame count, and backend status
  - `MagneticSandboxMagnetFieldLineSettings`: per-magnet field-line budget, seed/sink placement, ring-style, and optional max-step-override settings
  - `MagneticSandboxMagnetProperties`: object-level magnet source settings plus a `field_line` pointer to the per-magnet preview controls
    - now includes per-magnet simulation enable, mass/moment/collision settings, linear/angular velocity, damping, fluid drag, and last force/torque/field debug readouts
  - `ensure_field_line_ring_styles()`: lazily creates default north/south ring-style entries for the UI
  - `field_line_ring_style()`: lookup helper for one pole/ring style entry
  - `ensure_scene_field_line_settings_migrated()`: one-time migration from the older scene-level seed-budget controls into the new scene-global seed-cap fields
  - `ensure_magnet_field_line_settings_initialized()`: lazily copies the legacy scene-level seed/sink/ring settings onto one source magnet's new per-magnet field-line settings
  - `register_properties()`: attaches property groups to `Scene` and `Object`
  - `unregister_properties()`: removes attached property groups
- [magnetic_sandbox/operators.py](/c:/Users/htregill/Downloads/Blender_magsim/magnetic_sandbox/operators.py)
  - `_request_preview_refresh()`: marks preview dirty and optionally rebuilds
  - `_benchmark_raw_values()`, `_benchmark_baseline_values()`: small helpers for the in-Blender benchmark sweep operator
  - `MAGNETIC_SANDBOX_OT_mark_active_as_magnet`: tags the active object as a source
  - `MAGNETIC_SANDBOX_OT_unmark_active_as_magnet`: removes source tagging
  - `MAGNETIC_SANDBOX_OT_refresh_field`: manual cold-rebuild operator that clears the preview trace cache before rebuilding
  - `MAGNETIC_SANDBOX_OT_sample_magnetic_forces`: evaluates force/torque debug output without stepping transforms
  - `MAGNETIC_SANDBOX_OT_step_magnetic_simulation`: advances MagSim-owned magnetic bodies by one configured step and invalidates the field-line preview
  - `MAGNETIC_SANDBOX_OT_bake_magnetic_simulation`: steps magnetic dynamics over a frame range and inserts transform keyframes
  - `MAGNETIC_SANDBOX_OT_metric_help`: tooltip-backed no-op operator used to attach hover explanations to performance metrics rows
    - now also documents the provider-stage GPU timing keys used to explain hidden CuPy-provider latency, including the newer direction-normalization rows after weak-field termination was removed
    - now also documents overlap warmup, checkpoint, bucket, migration, CPU-cap, CPU-overflow, and cooperative-kernel usage metrics
  - `MAGNETIC_SANDBOX_OT_select_previous_build` / `MAGNETIC_SANDBOX_OT_select_next_build`: navigate the in-memory performance-history selection without rebuilding the field
  - `MAGNETIC_SANDBOX_OT_run_benchmark_tests`: clears transient build history and runs a CSV-defined series of cold rebuilds on the current scene using temporary benchmark-only setting overrides instead of mutating the live UI properties
  - `MAGNETIC_SANDBOX_OT_export_selected_build` / `MAGNETIC_SANDBOX_OT_export_build_history`: Blender file-export operators for the selected build record or the full in-memory history
- [magnetic_sandbox/panels.py](/c:/Users/htregill/Downloads/Blender_magsim/magnetic_sandbox/panels.py)
  - `VIEW3D_PT_magnetic_sandbox`: top-level shell panel in the `Magnetics` sidebar
  - `VIEW3D_PT_magnetic_sandbox_visualization`: visualization controls parent section
  - `VIEW3D_PT_magnetic_sandbox_visualization_trace_settings`: trace settings subsection
  - `VIEW3D_PT_magnetic_sandbox_simulation`: scene-level magnetic dynamics controls and sample/step/bake buttons
  - `VIEW3D_PT_magnetic_sandbox_simulation_fluid`: first fluid-drag adapter controls
  - `VIEW3D_PT_magnetic_sandbox_simulation_status`: native core and Bullet availability readout
  - `_draw_magnetic_sandbox_physics_add()`: appends the Magnetic Source toggle into Blender's built-in `PHYSICS_PT_add` physics-button grid so the feature is added/removed the same way as the native physics systems
  - `VIEW3D_PT_magnetic_sandbox_active_object`: object-level magnet/source panel in `Properties > Physics`, shown only after the active object is marked as a magnetic source
    - owns the per-magnet seed budget, max-step override, seed/sink, ring, and ring-style child panels instead of leaving them in the `Magnetics` sidebar
  - `VIEW3D_PT_magnetic_sandbox_active_object_simulation`: per-magnet simulation body settings
  - `VIEW3D_PT_magnetic_sandbox_active_object_simulation_debug`: last sampled force/torque/field readout
  - `VIEW3D_PT_magnetic_sandbox_performance`: performance settings parent panel, with nested dispatch/GPU Auto/GPU Epoch/Hybrid/GPU Overlap subsections
  - `VIEW3D_PT_magnetic_sandbox_metrics`: performance metrics parent panel, with build-history navigation plus export buttons for the selected build or full history
  - `VIEW3D_PT_magnetic_sandbox_metrics_gpu_provider`: detailed GPU provider staging metrics for pack/upload/allocation/compute/download/host-marshaling analysis
    - now shows direction-normalization timings instead of the old weak-field mask timings
  - `VIEW3D_PT_magnetic_sandbox_metrics_overlap_stats`: overlap-focused metrics for checkpoint survivors, bucket assignments, device migrations, CPU worker reservation, and cooperative-kernel usage
  - `VIEW3D_PT_magnetic_sandbox_metrics_benchmark_sweep`: benchmark harness subpanel for CSV-defined cold rebuild sweeps on the current scene
- [magnetic_sandbox/benchmark_sweep.py](/c:/Users/htregill/Downloads/Blender_magsim/magnetic_sandbox/benchmark_sweep.py)
  - `BenchmarkSweepConfig`: parsed benchmark CSV settings from the Blender UI
  - `BenchmarkSweepCase`: one labeled benchmark case with concrete scene-setting overrides
  - `parse_benchmark_sweep_config()`: validates and deduplicates comma-separated benchmark lists
  - `build_benchmark_sweep_cases()`: expands workload-side variants (`quality`, `Max Seeds`, `Max Steps`, `Step Size`) and then applies practical CPU/AUTO/GPU sweeps, including overlap-specific tuning lists, to each without a full unbounded Cartesian explosion
- [magnetic_sandbox/handlers.py](/c:/Users/htregill/Downloads/Blender_magsim/magnetic_sandbox/handlers.py)
  - `magnetic_sandbox_load_post()`: clears transient preview state on file load
  - `magnetic_sandbox_depsgraph_update_post()`: marks preview dirty only for relevant source-object transform and geometry changes
- [magnetic_sandbox/runtime.py](/c:/Users/htregill/Downloads/Blender_magsim/magnetic_sandbox/runtime.py)
  - `FieldLinePreviewBuildRecord`: structured runtime record for one preview rebuild, used as the foundation for later history navigation and export
    - now also includes `overlap_stats` for warmup, checkpoint, bucket, migration, CPU handoff cap, and cooperative-kernel metrics
  - `RuntimeState`: transient dirty flags, preview snapshot cache, trace-cache state, trace-backend instance cache, and recent field-line build history
  - `invalidate_field_line_preview_cache()`: clears the reusable preview snapshot/trace cache without dropping recorded build-history entries
  - `build_field_line_export_payload()` / `serialize_field_line_export_payload()`: reusable versioned JSON export helpers for build-history data
  - `RuntimeState.build_field_line_export_payload()`: selected-build or full-history export entry point used by the Blender export operators
  - `runtime_state()`: singleton accessor for runtime state
- [magnetic_sandbox/preview_invalidation.py](/c:/Users/htregill/Downloads/Blender_magsim/magnetic_sandbox/preview_invalidation.py)
  - `scene_source_names()`: ordered source-name helper used to detect add/delete/retag changes
  - `source_membership_changed()`: pure helper for source-set invalidation decisions
- [magnetic_sandbox/scene_bridge.py](/c:/Users/htregill/Downloads/Blender_magsim/magnetic_sandbox/scene_bridge.py)
  - `iter_scene_magnet_sources()`: collects tagged Blender objects as solver sources
  - `iter_scene_field_line_preview_sources()`: collects tagged Blender objects as solver sources paired with their per-magnet field-line preview settings
  - `magnet_source_from_object()`: converts one Blender object into a `MagnetSource`
    - now maps explicit simulation dipole moment back into effective magnetization strength so visualization and dynamics share the same source state
- [magnetic_sandbox/simulation_bridge.py](/c:/Users/htregill/Downloads/Blender_magsim/magnetic_sandbox/simulation_bridge.py)
  - `magnetic_dynamics_options_from_scene()`: translates scene simulation properties into solver options
  - `iter_scene_magnetic_bodies()`: collects tagged, simulation-enabled magnets as body records
  - `magnetic_body_state_from_object()`: builds one dynamics body from Blender object state
  - `evaluate_scene_force_torque()`: evaluates and records object debug force/torque values
  - `step_scene_magnetic_simulation()`: advances the current magnetic bodies and syncs transforms back to Blender
  - `bake_scene_magnetic_simulation()`: steps and keyframes magnetic simulation motion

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
- [magnetic_sandbox/solver/dynamics.py](/c:/Users/htregill/Downloads/Blender_magsim/magnetic_sandbox/solver/dynamics.py)
  - `MagneticBodyState`: simulation-facing state for one magnetic rigid body
  - `MagneticDynamicsOptions`: force/torque and stepping options
  - `ForceTorqueRequest` / `ForceTorqueResult` / `ForceTorqueBatchResult`: ordered dynamics query records
  - `DirectDipoleDynamicsBackend`: Python reference backend for pairwise dipole force, torque from external field, gravity, and drag
  - `pairwise_dipole_force()`: closed-form point-dipole force using equal/opposite pair convention
  - `evaluate_force_torque()`: one-shot ordered force/torque helper
  - `step_dynamics_reference()`: reference integrator used until the native Bullet-backed stepper is available
- [magnetic_sandbox/solver/native_dynamics.py](/c:/Users/htregill/Downloads/Blender_magsim/magnetic_sandbox/solver/native_dynamics.py)
  - `NativeMagSimCore`: ctypes loader and ABI validator for the native dynamics library
  - `NativeCoreStatus`: load/availability status used by UI and tests
  - `NativeMagneticDynamicsBackend`: dynamics backend backed by the native C ABI
- [magnetic_sandbox/solver/field_lines.py](/c:/Users/htregill/Downloads/Blender_magsim/magnetic_sandbox/solver/field_lines.py)
  - `FieldSampler`: callable type for field evaluation
  - `TraceSegmentTerminator`: optional callback type for early line termination
  - `FieldLineTraceStopReason`: stop classification for detailed trace reuse
  - `trace_field_line_detailed()`: returns raw step endpoints plus the currently visible sink-clipped polyline
  - `trace_field_line()`: traces one half-streamline from a seed
  - `trace_bidirectional_field_line()`: traces in both directions and stitches the result
- [magnetic_sandbox/solver/trace_backend.py](/c:/Users/htregill/Downloads/Blender_magsim/magnetic_sandbox/solver/trace_backend.py)
  - `FieldLineSink`: spherical sink primitive used by complete trace jobs
  - `FieldLineTraceSeed`: per-trace seed record with direction and sink selection
  - `FieldLineTraceRequest`: backend-facing complete field-line trace request
  - `FieldLineTraceRecord`: one trace with raw and visible points for cache reuse
  - `FieldLineTraceResult`: ordered complete-trace result with a `polylines` compatibility view
  - `FieldLineTraceStats`: lightweight trace-backend counters plus coarse CPU/GPU timing, hybrid survivor counts, and provider-side metrics
  - `DirectFieldLineTraceBackend`: in-process reference backend for complete trace jobs
  - `ParallelFieldLineTraceBackend`: worker-process backend for multicore complete-trace execution
  - `AdaptiveFieldLineTraceBackend`: cache-aware dispatch backend that keeps complete trace requests on CPU or routes them to an optional GPU provider based on acceleration mode and conservative request heuristics
  - `HybridPrefixFieldLineTraceBackend`: hybrid backend that runs a short GPU prefix, then continues only surviving traces on the CPU and stitches the results together
  - `DynamicOverlapFieldLineTraceBackend`: mixed CPU/GPU backend that warms traces on GPU, computes composite descriptors, rebuckets survivors, overlaps GPU checkpoints with CPU long-tail work, and records overlap metrics for UI/export
    - now also caps per-checkpoint CPU long-tail handoff volume and keeps overflow traces on the GPU side until later checkpoints
  - `TraceParallelCuPyFieldLineTraceProvider`: CuPy strategy that sums every magnet against every active trace directly
  - `TiledCuPyFieldLineTraceProvider`: CuPy strategy that accumulates magnet contributions in source tiles for higher-magnet-count requests
  - `EpochCompactionCuPyFieldLineTraceProvider`: CuPy strategy that traces in short epochs and compacts surviving traces between epochs while still choosing direct or tiled summation internally
  - `CooperativeEpochCompactionCuPyFieldLineTraceProvider`: epoch provider variant that uses a cooperative warp-per-trace field-summation kernel for overlap-heavy or high-magnet scenes
  - `CuPyFieldLineTraceProvider`: auto-selecting CuPy strategy wrapper used by the adaptive backend
    - now keeps provider-side timing/count/byte metrics for hidden GPU-call stages and reports metrics from the actual last-selected concrete provider instead of re-guessing by provider name
    - now defaults to `float32` and sits on top of lower-level rsqrt-based raw kernels for dipole field summation and sink-hit testing instead of the earlier expression-heavy CuPy path
    - its current AUTO selector now treats high-magnet scenes differently from earlier synthetic matrices, preferring trace-parallel for wide frontiers, reserving epoch compaction for deeper mid-band requests, and only auto-picking pure tiled mode when source count dominates trace count
  - `trace_field_lines()`: one-shot complete-trace helper
  - `build_sink_terminator()`: sink-intersection terminator builder shared by preview tracing
- [magnetic_sandbox/solver/preview_lines.py](/c:/Users/htregill/Downloads/Blender_magsim/magnetic_sandbox/solver/preview_lines.py)
  - `FieldLinePreviewGeometry`: draw-ready coords and indices for Blender GPU batches
  - `FieldLinePreviewRingStyle`: per-pole/per-ring display color and optional explicit-ring seed cap
  - `FieldLineScenePreviewSettings`: scene-global preview controls used during field-line allocation, currently the global seed cap and the default max-step budget
  - `FieldLineSourcePreviewSettings`: per-source preview controls for seed budgets, seed/sink placement, ring layout, ring styles, and optional max-step override
  - `FieldLinePreviewSource`: one `MagnetSource` paired with one `FieldLineSourcePreviewSettings`
  - `FieldLinePreviewDrawGroup`: one color-group slice of the flattened preview geometry
  - `FieldLinePreviewParameters`: heuristic controls for seed/sink placement, including seed-budget mode, pole selection, separate north/south seed angles, and ring styles
    - now serves mainly as a legacy compatibility wrapper for older call sites and tests
  - `FieldLinePreviewBuildStats`: build counters for cache reuse and incremental tracing
  - `FieldLinePreviewBuildTimings`: coarse preview-build timing buckets for phase-1 instrumentation
  - `FieldLinePreviewTraceStats`: active-trace raw-step and stop-reason summary for the current preview
  - `FieldLinePreviewTraceId`: stable logical trace id used to cache traces independently of floating-point seed keys
  - `FieldLinePreviewTraceCache`: stable-id raw trace, visible polyline, and flattened-geometry cache for compatible preview rebuilds
  - cached preview trace entries now preserve source/pole/ring metadata so later overlap scheduling can use the same logical trace identity for neighborhood-aware heuristics
  - `FieldLineSink`: heuristic sink sphere used for early field-line termination
  - `build_cached_field_line_preview()`: incremental preview builder that now accepts either the older scene-wide preview blob or explicit per-source preview records, groups backend requests by effective per-source max-step budgets, selectively retraces only moved seeds on compatible layout changes, and reuses compatible geometry prefixes
    - now treats zero-strength magnets as seed-only tracer sources for preview purposes, excluding them from field summation while still allowing them to launch traces
  - `build_field_line_preview_geometry()`: one-shot wrapper around the cached preview builder
  - `effective_max_steps_for_source()`: resolves one source magnet's actual active max-step budget from the scene default plus its optional override
  - `_build_pending_traces_for_total_seed_count()`: bulk cold-build helper that reconstructs the stable logical trace order while honoring per-source raw/share budgets, pole filters, explicit-ring caps, and per-source max-step overrides
  - `_allocate_source_seed_budgets()`: resolves the new global-seed-cap plus raw/share-factor rules into concrete per-source budgets
  - `_build_source_pending_traces()`: builds one source's deterministic local trace sequence before scene-wide interleave, including per-source ring colors and effective max-step metadata
  - `build_all_positive_pole_seeds()`: builds the whole-scene seed list for one trace request
  - `build_positive_pole_seeds()`: ring-based seeding around a source's positive pole
  - `build_negative_pole_sinks()` / `build_positive_pole_sinks()`: sink builders that now skip any source whose resolved sink radius is zero or lower
  - `build_positive_pole_seed_placements()`: positive-pole seed layout plus ring-index metadata for color/cap logic
  - `build_negative_pole_seeds()`: ring-based seeding around a source's negative pole with automatic opposite-side staggering
  - `build_negative_pole_seed_placements()`: negative-pole seed layout plus ring-index metadata for color/cap logic
  - `build_seed_ring_radii()`: computes the concentric ring radii for the current seed count
  - `_build_ring_seed_assignment_order()`: stable seed-addition order that keeps explicit ring-count growth aligned with cacheable logical trace ids and optional per-ring caps
  - `distribute_seeds_across_rings()`: distributes seeds across those rings in an outer-to-inner pattern, with optional explicit per-ring caps
  - `build_ring_fill_order()`: helper that defines the stable ring fill priority
  - `build_positive_pole_sinks()`: sink placement near positive poles for reverse traces
  - `build_negative_pole_sinks()`: sink placement near negative poles
  - `orthonormal_basis()`: local ring-plane helper for seed placement
  - `source_seed_plane_basis()`: source-oriented pole-ring basis that follows source rotation around the magnetization axis

## Visualization

- [magnetic_sandbox/visualization/field_lines.py](/c:/Users/htregill/Downloads/Blender_magsim/magnetic_sandbox/visualization/field_lines.py)
  - `register_visualization()`: installs viewport draw handlers
  - `unregister_visualization()`: removes draw handlers and clears transient state
  - `rebuild_field_line_preview()`: rebuilds the current preview snapshot from `FieldLinePreviewSource` records, records a structured build-history entry, and preserves grouped GPU batches when both the cached geometry object and draw groups are unchanged
  - `build_field_line_settings()`: translates scene settings into solver settings
  - `build_field_line_scene_preview_settings()`: translates scene-global Blender settings into scene-global preview allocation settings
  - `build_field_line_preview_parameters()`: translates scene settings into seed/sink heuristics, including pole selection, seed-budget mode, and ring-style entries
    - now retained mainly as a legacy compatibility adapter
  - `build_field_line_trace_backend()`: caches and configures the current complete-trace backend from scene settings, now including the advanced dispatch/GPU Auto/GPU Epoch/Hybrid/GPU Overlap tuning controls
  - `request_field_line_redraw()`: tags all 3D viewports for redraw

## Tests And Benchmarks

- [tests/unit/test_dynamics.py](/c:/Users/htregill/Downloads/Blender_magsim/tests/unit/test_dynamics.py)
  - unit tests for pairwise dipole force symmetry, attraction/repulsion, torque alignment, zero-moment behavior, softening, drag, and backend order
- [tests/unit/test_native_dynamics.py](/c:/Users/htregill/Downloads/Blender_magsim/tests/unit/test_native_dynamics.py)
  - native loader status test plus optional native-vs-Python force/torque parity when the C ABI library is built
- [tests/unit/test_field_lines.py](/c:/Users/htregill/Downloads/Blender_magsim/tests/unit/test_field_lines.py)
  - unit tests for streamline tracing behavior
- [tests/unit/test_backend.py](/c:/Users/htregill/Downloads/Blender_magsim/tests/unit/test_backend.py)
  - unit tests for the minimal batch field-evaluation seam and its reference backend
- [tests/unit/test_preview_lines.py](/c:/Users/htregill/Downloads/Blender_magsim/tests/unit/test_preview_lines.py)
  - unit tests for seed placement, pole selection, rotation-aware seed frames, ring caps, preview geometry generation, color-group output, and phase-1 preview trace/timing summaries
- [tests/unit/test_trace_backend.py](/c:/Users/htregill/Downloads/Blender_magsim/tests/unit/test_trace_backend.py)
  - unit tests for the complete-trace backend seam, preview integration, and phase-1 backend timing/provider metrics
  - now also includes a real CuPy-vs-direct-backend regression check that compares actual GPU-traced raw points against the CPU reference when GPU execution is available
  - now also includes overlap descriptor, bucket-assignment, and overlap CPU worker-reservation coverage
- [tests/unit/test_runtime.py](/c:/Users/htregill/Downloads/Blender_magsim/tests/unit/test_runtime.py)
  - unit tests for the phase-1 runtime build-history foundation plus the phase-3 JSON export schema and serialization helpers
- [tests/unit/test_benchmark_sweep.py](/c:/Users/htregill/Downloads/Blender_magsim/tests/unit/test_benchmark_sweep.py)
  - unit tests for benchmark CSV parsing, case generation, and duplicate-case folding
- [tests/unit/test_preview_cache.py](/c:/Users/htregill/Downloads/Blender_magsim/tests/unit/test_preview_cache.py)
  - unit tests for incremental max-step, seed-count, sink-change, ring-cap, and source-rotation trace reuse
- [tests/unit/test_preview_invalidation.py](/c:/Users/htregill/Downloads/Blender_magsim/tests/unit/test_preview_invalidation.py)
  - unit tests for source-membership invalidation, including source deletion
- [tests/performance/test_multicore_trace_benchmarks.py](/c:/Users/htregill/Downloads/Blender_magsim/tests/performance/test_multicore_trace_benchmarks.py)
  - performance test that runs the multicore trace benchmark matrix and writes a markdown report
  - should be rerun when trace scheduling or other performance-sensitive paths change
- [tests/performance/test_gpu_trace_benchmarks.py](/c:/Users/htregill/Downloads/Blender_magsim/tests/performance/test_gpu_trace_benchmarks.py)
  - performance test that runs the uncached CPU-vs-GPU trace benchmark matrix and writes a markdown report when real CuPy execution is available
- [tests/performance/test_incremental_preview_cache_benchmarks.py](/c:/Users/htregill/Downloads/Blender_magsim/tests/performance/test_incremental_preview_cache_benchmarks.py)
  - performance test that measures cache-hit, max-step-reduction, max-step-growth, single-seed-growth, and seed-growth preview rebuild scenarios
- [tests/blender/test_addon_smoke.py](/c:/Users/htregill/Downloads/Blender_magsim/tests/blender/test_addon_smoke.py)
  - minimal add-on import/entry-point smoke test for Blender environments
- [benchmarks/scene_presets.py](/c:/Users/htregill/Downloads/Blender_magsim/benchmarks/scene_presets.py)
  - reusable benchmark scene descriptions for future profiling
- [benchmarks/multicore_trace.py](/c:/Users/htregill/Downloads/Blender_magsim/benchmarks/multicore_trace.py)
  - reusable helpers for the circular-magnet multicore trace benchmark matrix
  - writes the current report to [magsim_multicore_perf_tests.md](/c:/Users/htregill/Downloads/Blender_magsim/magsim_multicore_perf_tests.md)
- [benchmarks/gpu_trace.py](/c:/Users/htregill/Downloads/Blender_magsim/benchmarks/gpu_trace.py)
  - reusable helpers for uncached CPU-vs-GPU trace benchmarks built from real preview-style trace requests
  - now benchmarks `GPU overlap dynamic` alongside trace-parallel, tiled, epoch, hybrid, and CPU baselines
  - writes the current report to [magsim_gpu_trace_perf_tests.md](/c:/Users/htregill/Downloads/Blender_magsim/magsim_gpu_trace_perf_tests.md)
- [benchmarks/incremental_preview_cache.py](/c:/Users/htregill/Downloads/Blender_magsim/benchmarks/incremental_preview_cache.py)
  - reusable helpers for benchmarking cache-hit and incremental preview rebuild cases
  - measures isolated rebuild cost after a primed cache instead of folding warmup time into the reported incremental timings
  - writes the current report to [magsim_incremental_preview_perf_tests.md](/c:/Users/htregill/Downloads/Blender_magsim/magsim_incremental_preview_perf_tests.md)

## Native Core

- [native/magsim_core](/c:/Users/htregill/Downloads/Blender_magsim/native/magsim_core)
  - C++17 C ABI scaffold for native magnetic force/torque evaluation
  - `include/magsim_core.h`: ABI structs and exported functions
  - `src/magsim_core.cpp`: native implementation matching the Python point-dipole reference
  - `CMakeLists.txt`: builds `magsim_core` and detects Bullet; configure with `MAGSIM_REQUIRE_BULLET=ON` for full Bullet validation
