# Progress

## Current State

Status: phases 1, 2, and 3 of the UI/performance instrumentation milestone are complete; phase 4 analysis support is now in progress

The repository now contains:

- a Blender add-on package
- Blender property, operator, and panel registration
- a pure Python solver seam
- a minimal backend-neutral batch field-evaluation seam
- a separate backend-neutral complete-trace seam for field-line jobs
- a first magnetic dynamics force/torque seam with a Python reference backend
- an optional native C ABI MagSim core scaffold and ctypes loader for force/torque parity
- a packaged native MagSim DLL that now loads with Bullet availability enabled
- a first native Bullet-backed body stepper for dynamic magnetic bodies, including contact solving for magnet-magnet collisions
- per-magnet simulation locking so fixed magnets still contribute magnetic field and collision geometry without receiving forces or moving
- Blender-side magnetic simulation settings, per-magnet body settings, force/torque debug readouts, and sample/step/bake operators
- transient runtime velocities for stepped magnetic bodies, so the visible object velocity fields remain reusable initial conditions for new runs
- per-magnet force/torque/precession diagnostic overlays plus fast predicted center trajectories for one probe magnet against fixed sources
- a fast non-contact one-unlocked-body free-flight simulation path for Levitron-style scenes before falling back to native Bullet/Python reference stepping
- three fully standalone dipole-only Levitron Blender scene scripts for `axial_cap`, `side_cage`, and `hybrid_bowl` trap experiments
- retuned dipole-only Levitron variants that now use same-polarity bias-cap shaping and a wider side-cage geometry instead of the earlier leakier presets
- native Bullet-backed long-run validation coverage that now checks those three dipole-only variants over 30,000 steps with explicit early-vs-late window drift limits, not just "still trapped at the end"
- passive magnetic sources are now included as locked dynamics sources, so field-line/diagnostic sources and simulation force sources no longer diverge by default
- timer-driven live magnetic simulation playback with a scene `Live Speed` multiplier so users can run the simulation interactively without baking or repeatedly pressing Step
- live magnetic simulation playback now reuses a cached scene/backend session across timer ticks and skips per-step debug force recomputation while running, so one-top verification scenes do not pay the full Blender scene-rebuild cost on every live step
- diagnostic curved arrows now anchor to each magnet's current body axis instead of an arbitrary world-space phase, and the yellow axis-response overlay now combines torque-driven gyroscopic precession with the direct one-step tilt kick instead of showing only raw `torque / inertia`
- optional live field-line overlay refresh during playback of baked magnetic simulation motion, without per-frame generated curve objects
- a point-dipole helper for preview work
- a field-line preview builder that submits unified complete trace requests
- a reusable stable-id raw-trace and visibility cache for compatible preview rebuilds
- a bulk cold-build trace-order path that avoids per-seed logical-id generation overhead
- bidirectional pole seeding with reverse south-pole traces and opposite-pole sinks
- a configurable worker-count control for multicore field-line tracing
- a configurable GPU-strategy control plus a last-build debug readout in the Blender UI
- an adaptive complete-trace backend that can keep small or high-magnet uncached jobs on the CPU while routing larger trace-heavy uncached jobs to an optional GPU provider
- a first hybrid backend that runs a short GPU prefix and hands only the surviving traces to the CPU tail
- optional CUDA/CuPy trace providers behind that adaptive backend, including trace-parallel, tiled, and epoch-compacted GPU strategies
- an explicit `OVERLAP_DYNAMIC` backend that warms traces on the GPU, computes composite per-trace descriptors, rebuckets survivors, and overlaps GPU checkpoints with CPU long-tail completion
- a first cooperative warp-per-trace GPU field-summation provider for overlap-heavy and high-magnet scenes
- lower-level float32 CuPy raw-kernel hot paths for direct dipole summation and sink-hit testing, plus sync-light GPU tracing loops that no longer stop on weak-field checks
- a GPU polyline viewport drawing path for field lines
- a temporary four-phase milestone plan for UI restructuring, runtime metrics,
  and performance-data export in
  [docs/PLAN_ui_perf_instrumentation_milestone.md](/c:/Users/htregill/Downloads/Blender_magsim/docs/PLAN_ui_perf_instrumentation_milestone.md)
- a structured field-line build-record history in runtime state, with selected-build foundations for later panel navigation and export
- coarse preview-build timing buckets, active-trace raw-step summaries, and backend/provider timing diagnostics threaded through the current preview snapshot and debug box
- a split `Magnetics` UI with dedicated visualization, magnet, performance, and metrics panels, plus nested collapsible performance/metrics subsections and build-history navigation
- advanced dispatch, GPU Auto, GPU Epoch, Hybrid, and GPU Overlap tuning controls now exposed in Blender and wired through backend construction instead of staying at hardcoded defaults
- versioned JSON export for either the selected build or the full in-memory build history, directly from the metrics panel
- an in-Blender benchmark sweep section that can run repeated cold rebuilds across CSV-defined performance-setting lists on the current magnet layout
- a deeper GPU provider timing breakdown that splits hidden CuPy-provider latency into pack/upload/allocation/compute/download/host-marshaling stages, with those details now visible in both the metrics panel and exported build records
- overlap-specific metrics and export fields for checkpoint survivors, bucket assignments, device migrations, reserved CPU worker count, and cooperative-kernel usage
- unit-test and Blender-smoke-test scaffolding
- benchmark scene descriptions plus multicore, GPU trace, and incremental-cache benchmark reports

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
- The serious simulation path is a native add-on engine with a C ABI boundary, not a Blender force-field adapter
- The first native core should expose stable force/torque queries even before Bullet-backed contact solving is available everywhere
- The native core can now be built and packaged with Bullet available, and the Blender bridge prefers its Bullet-backed stepper for simulation steps when available
- Locked magnetic bodies are the first static-contact bridge: they act as field sources and fixed collision bodies, while unlocked bodies receive the magnetic force/torque and motion
- A one-unlocked-body Levitron/probe workflow should not pay Bullet contact-world overhead; the bridge now uses a tested point-dipole free-flight path for that non-contact case and reserves Bullet for contact or multi-body motion
- A trajectory overlay intended to compare with live/baked motion must use the same body collection and one-step integration function as the simulation path; separate "nearby source" collection is too easy to make visually plausible but physically wrong
- Live magnetic simulation playback should advance simulation time from a viewport timer and a speed multiplier rather than tying the solver to Blender timeline frame stepping
- The first fluid compatibility step is a drag-provider seam with scene-level velocity defaults, leaving sampled Mantaflow/FLIP adapters for later
- The first explicit field-line acceleration boundary should be a backend API for complete traces from seed to finished polyline
- The first visible preview path still uses dipole field evaluation, but field-line tracing now runs through complete trace requests
- The first multicore field-line backend uses a worker-process pool and keeps worker count config separate from quality configuration
- The first preview path now uses heuristic sink-based termination near negative poles
- The next GPU acceleration step should target direct trace work, not a dense world-space successor grid or other full-field representation
- GPU dispatch decisions should be driven by uncached incremental trace work plus magnet count, not by total visible trace count alone
- The first GPU trace backend should start with direct dipole sampling over incremental uncached work, then grow additional field-evaluation kernel shapes if higher magnet counts justify them
- The second GPU step can stay inside the same provider seam by adding alternative field-summation strategies before attempting more invasive survivor-management work
- Debug visibility matters for GPU tuning because cache hits and CPU fallbacks can otherwise look like "the GPU path is active" from the UI even when no uncached GPU work actually ran
- The next GPU step after direct and tiled sampling is now an epoch-based provider that shrinks the active frontier between short batches of steps instead of rescanning the full request width every step
- The first hybrid backend should use measured survivor state from a GPU prefix, not guessed ring behavior, before deciding what work the CPU needs to finish
- The first true CPU/GPU overlap pass should live in a separate explicit strategy rather than hiding inside `AUTO` or replacing the earlier hybrid path outright
- The overlap scheduler should treat curvature change as a rescheduling signal, not a physical stop condition, and should use a composite descriptor rather than curvature alone
- The first GPU implementation should stay optional and provider-backed so CUDA can be the first accelerator without hard-coding the architecture to NVIDIA-only paths
- Weak-field termination is no longer part of the trace behavior; traces now run until they hit a sink or exhaust their step budget, and the GPU path keeps field magnitudes only for future visualization-oriented use rather than as a stop condition
- The preview can now trace from north poles, south poles, or both, with north seeds following the field toward south sinks and south seeds tracing in reverse toward north sinks when enabled
- Seed offset, sink offset, and sink radius are now configurable in the Blender UI
- Seed ring behavior now supports configurable start/end radii and max seeds per ring
- Seed ring distribution now supports an explicit ring-count mode as an alternative to max-seeds-per-ring mode
- North and south seed rings now have separate angle controls, with south rings automatically phase-shifted to reduce overlap
- Step size and the default max-step budget remain scene-global, while field-line seed budgets, seed/sink placement, ring settings, ring styles, and an optional max-step override now live on each source magnet
- The scene can now optionally enforce one global seed cap, with per-magnet raw-count or share-factor budgeting underneath it
- Explicit ring-count mode now supports per-pole/per-ring trace colors and optional per-ring seed caps
- Rotating a source around its magnetization axis should rotate that source's seed-ring frame as well
- Compatible preview rebuilds should reuse cached raw trace steps instead of retracing whole lines when only max steps, seed counts, or sink placement change
- Compatible ring-cap edits and source-local seed-frame rotations should retrace only the affected seeds instead of invalidating unrelated sources
- Blender-side preview invalidation should come from explicit field-affecting property changes plus filtered depsgraph transform/geometry updates on source objects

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
- Stable per-ring seed ordering makes it possible to grow seed counts in the common explicit-ring mode without moving the earlier seeds
- Stable logical trace ids make seed-count changes an append/prefix problem instead of a float-position rematching problem
- A per-source local trace sequence plus scene-wide round-robin interleave is enough to keep cache-friendly trace ordering while still supporting pole filtering and per-magnet seed budgets
- Per-ring seed caps fit best in explicit ring-count mode, where ring identities stay stable enough to hang both color and capacity controls on them
- Seed rings need their own source-local orientation signature so rotations that move seeds can invalidate geometry without falsely invalidating the underlying field cache
- The biggest post-cache regression turned out to be a redundant full-scene sink reclip on cold builds, not the worker trace backend itself
- The refreshed incremental preview cache benchmark still shows the cache layer doing the intended work after the rotation-aware seed update: identical rebuilds take about 3.1 ms, max-step reductions about 4.9 ms, a one-seed increase in the 192-seed case about 6.1 ms, and growing from 144 to 192 seeds still traces only the 48 added seeds at about 137.2 ms
- The most recent outside-sandbox multicore trace rerun on the current code still shows a mixed CPU scaling story: 20 workers are best at 1 and 32 magnets, while 4 workers are best at 4 and 8 magnets on this machine
- For GPU planning, the real hot path is the uncached incremental trace work requested on a rebuild, not the full visible trace set already covered by the raw-trace cache
- The actual extra steps a trace will need cannot be known before tracing, so dispatch planning should use max-possible extension bounds plus ring/layout heuristics rather than pretending those true lengths are available up front
- A single GPU mapping is unlikely to fit every scene shape: high-trace / modest-magnet jobs suit trace-parallel kernels, while lower-trace / high-magnet jobs may need cooperative-per-trace or tiled trace-by-magnet kernels instead
- The first adaptive GPU backend can stay compatible with that future by treating CuPy/CUDA as one provider behind the trace backend rather than as the backend interface itself
- The first outside-sandbox uncached GPU benchmark report shows the current CuPy path is still conservative: trace-parallel first beat the 20-worker CPU baseline only at 32 magnets and 32 seeds per magnet in the measured matrix, while the new tiled provider produced mixed crossover results rather than a clean universal win
- The old 256-magnet AUTO GPU cutoff turned out to be stale once the tiled provider landed, so AUTO no longer rejects large magnet counts on that heuristic alone and the debug readout now records the actual dispatch reason instead
- The epoch-compaction GPU provider now moves the crossover earlier than the non-compacting GPU paths in the current benchmark matrix: it first beats the 20-worker CPU baseline at 32 magnets and 20 seeds per magnet, and it reaches about 1.72x at 32 magnets and 32 seeds per magnet
- The first hybrid GPU-prefix/CPU-tail backend is a useful architecture check, but in the current benchmark matrix it still loses to pure `GPU Epoch` in the heaviest measured cases even though it is much better than the pure GPU strategies in the lighter scenes
- The corrected float32/raw-kernel GPU report is more conservative than the broken intermediate run: in the current outside-sandbox matrix, `GPU Epoch` first beats the 20-worker CPU baseline at 20 magnets and 20 seeds/magnet, `GPU Hybrid` first beats it at 20 magnets and 32 seeds/magnet, and `GPU trace-parallel` first beats it at 32 magnets and 20 seeds/magnet
- Removing per-step weak-field checks and scalar `.item()` reductions eliminated the earlier sync-heavy bridge behavior; the next GPU decisions should be driven more by realistic cached Blender workloads and backend split policy than by low-level CuPy expression cleanup
- A raw-kernel scalar-argument packing bug briefly produced impossible GPU trace paths; the fix now has direct CPU-vs-GPU regression coverage on real CuPy execution so future kernel refactors are less likely to slip through benchmark-only validation
- The first large in-Blender 120-magnet benchmark history shows the current `HYBRID` path is not competitive, and it also shows that `AUTO` was over-preferring tiled/epoch GPU modes; the selector is now retuned to bias back toward trace-parallel in high-magnet wide-frontier scenes while reserving epoch compaction for deeper mid-band requests
- The refreshed uncached GPU benchmark matrix now includes `GPU overlap dynamic`: it first beats CPU at 4 seeds/magnet for 4 magnets, at 1 seed/magnet for 8 magnets, at 32 seeds/magnet for 20 magnets, and at 1 seed/magnet for 32 magnets, while still leaving tiled or epoch-only GPU paths as the best options in several heavier uncached scenarios
- Performance export is best built on the runtime history model itself so Blender save operators stay thin and the JSON schema can be unit-tested without depending on Blender imports
- A practical phase-4 tuning loop benefits from generating benchmark histories inside Blender itself so one fixed scene arrangement can be swept across CPU/GPU settings without hand-running every rebuild
- Pairwise point-dipole dynamics can be tested cleanly outside Blender: the first reference backend now verifies equal/opposite forces, end-to-end attraction/repulsion, torque alignment, zero-moment behavior, finite softening, and drag response
- The native dynamics loader must fail soft inside Blender because users may not have a built DLL yet; when unavailable, the bridge falls back to the Python reference backend and records a status string
- Magnetic simulation velocity UI fields should behave as authored initial values, not as the live integrator state; live velocities now stay in transient runtime memory and bakes clear that state before starting
- Per-frame curve-object field-line bakes are too memory-heavy for the default workflow; baked magnetic motion should normally drive the live viewport overlay from keyed transforms instead
- The initial slow Levitron bake path had two avoidable costs: the native stepper rebuilt a Bullet world every frame for a single non-contact top, and the bake loop keyed locked base magnets plus both rotation representations every frame
- The current dipole-only Levitron variants can be made meaningfully more forgiving with composite trap geometry, but in long native runs they still benefit from a finer fixed timestep than the original `1/240 s` scene preset
- A simple survival check at 10,000 steps was too weak for Levitron tuning: some traps that still looked acceptable there were already showing clear late-window wobble growth and only failed slightly later
- The retuned `axial_cap`, `side_cage`, and `hybrid_bowl` presets now clear a much stronger 30,000-step native validation with late-window radius/tilt/height growth checks, but they are still long-horizon metastable in the current dipole-only model and can eventually fall out after roughly 35,000 to 45,000 steps

## Risks Identified

- Pure Python may be too slow for dense 3D sampling if naive implementations are used
- Streamline rendering can become visually cluttered without careful seeding and density controls
- Live scene updates may require careful caching and debouncing to remain responsive
- Overcommitting to Blender physics integration too early could slow core progress
- Optimizing only for visualization output could make later rigid-body bridge work significantly harder
- Sink heuristics may terminate lines in visually surprising ways until tuned against more scenes
- The first Bullet stepper only mirrors magnetic bodies into a per-step native world; locked magnets can act as fixed magnetic colliders, but non-magnetic static/kinematic Blender collider mirroring and persistent native world handles are still needed for richer scene collisions

## What Has Been Produced

- project overview in [README.md](/c:/Users/htregill/Downloads/Blender_magsim/README.md)
- agent guidance in [AGENTS.md](/c:/Users/htregill/Downloads/Blender_magsim/AGENTS.md)
- short-term development list in [TODO_SHORT_TERM.md](/c:/Users/htregill/Downloads/Blender_magsim/TODO_SHORT_TERM.md)
- long-term direction list in [TODO_LONG_TERM.md](/c:/Users/htregill/Downloads/Blender_magsim/TODO_LONG_TERM.md)
- Levitron research note in [LEVITRON_NOTES.md](/c:/Users/htregill/Downloads/Blender_magsim/LEVITRON_NOTES.md)
- add-on scaffold in [magnetic_sandbox/__init__.py](/c:/Users/htregill/Downloads/Blender_magsim/magnetic_sandbox/__init__.py)
- Blender integration scaffold in [magnetic_sandbox/properties.py](/c:/Users/htregill/Downloads/Blender_magsim/magnetic_sandbox/properties.py)
- solver scaffold in [magnetic_sandbox/solver/models.py](/c:/Users/htregill/Downloads/Blender_magsim/magnetic_sandbox/solver/models.py)
- minimal batch seam in [magnetic_sandbox/solver/backend.py](/c:/Users/htregill/Downloads/Blender_magsim/magnetic_sandbox/solver/backend.py)
- magnetic dynamics seam in [magnetic_sandbox/solver/dynamics.py](/c:/Users/htregill/Downloads/Blender_magsim/magnetic_sandbox/solver/dynamics.py)
- free-flight trajectory/probe solver in [magnetic_sandbox/solver/trajectory.py](/c:/Users/htregill/Downloads/Blender_magsim/magnetic_sandbox/solver/trajectory.py)
- optional native dynamics loader in [magnetic_sandbox/solver/native_dynamics.py](/c:/Users/htregill/Downloads/Blender_magsim/magnetic_sandbox/solver/native_dynamics.py)
- Blender simulation bridge in [magnetic_sandbox/simulation_bridge.py](/c:/Users/htregill/Downloads/Blender_magsim/magnetic_sandbox/simulation_bridge.py)
- live simulation playback scheduler in [magnetic_sandbox/simulation_playback.py](/c:/Users/htregill/Downloads/Blender_magsim/magnetic_sandbox/simulation_playback.py)
- native C ABI scaffold in [native/magsim_core](/c:/Users/htregill/Downloads/Blender_magsim/native/magsim_core)
- direct-evaluation preview builder in [magnetic_sandbox/solver/preview_lines.py](/c:/Users/htregill/Downloads/Blender_magsim/magnetic_sandbox/solver/preview_lines.py)
- complete-trace field-line backend in [magnetic_sandbox/solver/trace_backend.py](/c:/Users/htregill/Downloads/Blender_magsim/magnetic_sandbox/solver/trace_backend.py)
- viewport field-line drawing path in [magnetic_sandbox/visualization/field_lines.py](/c:/Users/htregill/Downloads/Blender_magsim/magnetic_sandbox/visualization/field_lines.py)
- preview geometry tests in [tests/unit/test_preview_lines.py](/c:/Users/htregill/Downloads/Blender_magsim/tests/unit/test_preview_lines.py)
- batch seam tests in [tests/unit/test_backend.py](/c:/Users/htregill/Downloads/Blender_magsim/tests/unit/test_backend.py)
- magnetic dynamics tests in [tests/unit/test_dynamics.py](/c:/Users/htregill/Downloads/Blender_magsim/tests/unit/test_dynamics.py)
- trajectory/probe diagnostic tests in [tests/unit/test_trajectory.py](/c:/Users/htregill/Downloads/Blender_magsim/tests/unit/test_trajectory.py)
- live simulation playback scheduler tests in [tests/unit/test_simulation_playback.py](/c:/Users/htregill/Downloads/Blender_magsim/tests/unit/test_simulation_playback.py)
- native dynamics status/parity tests in [tests/unit/test_native_dynamics.py](/c:/Users/htregill/Downloads/Blender_magsim/tests/unit/test_native_dynamics.py)
- trace backend tests in [tests/unit/test_trace_backend.py](/c:/Users/htregill/Downloads/Blender_magsim/tests/unit/test_trace_backend.py)
- incremental preview cache tests in [tests/unit/test_preview_cache.py](/c:/Users/htregill/Downloads/Blender_magsim/tests/unit/test_preview_cache.py)
- performance benchmark test in [tests/performance/test_multicore_trace_benchmarks.py](/c:/Users/htregill/Downloads/Blender_magsim/tests/performance/test_multicore_trace_benchmarks.py)
- generated benchmark report in [magsim_multicore_perf_tests.md](/c:/Users/htregill/Downloads/Blender_magsim/magsim_multicore_perf_tests.md)
- GPU trace benchmark helper in [benchmarks/gpu_trace.py](/c:/Users/htregill/Downloads/Blender_magsim/benchmarks/gpu_trace.py)
- GPU trace performance test in [tests/performance/test_gpu_trace_benchmarks.py](/c:/Users/htregill/Downloads/Blender_magsim/tests/performance/test_gpu_trace_benchmarks.py)
- generated GPU trace report in [magsim_gpu_trace_perf_tests.md](/c:/Users/htregill/Downloads/Blender_magsim/magsim_gpu_trace_perf_tests.md)
- incremental cache benchmark helper in [benchmarks/incremental_preview_cache.py](/c:/Users/htregill/Downloads/Blender_magsim/benchmarks/incremental_preview_cache.py)
- incremental cache performance test in [tests/performance/test_incremental_preview_cache_benchmarks.py](/c:/Users/htregill/Downloads/Blender_magsim/tests/performance/test_incremental_preview_cache_benchmarks.py)
- generated incremental cache report in [magsim_incremental_preview_perf_tests.md](/c:/Users/htregill/Downloads/Blender_magsim/magsim_incremental_preview_perf_tests.md)
- Blender variant scene scripts in [scripts/create_levitron_variant_axial_cap.py](/c:/Users/htregill/Downloads/Blender_magsim/scripts/create_levitron_variant_axial_cap.py), [scripts/create_levitron_variant_side_cage.py](/c:/Users/htregill/Downloads/Blender_magsim/scripts/create_levitron_variant_side_cage.py), and [scripts/create_levitron_variant_hybrid_bowl.py](/c:/Users/htregill/Downloads/Blender_magsim/scripts/create_levitron_variant_hybrid_bowl.py)
- long-run variant validation tests in [tests/unit/test_levitron_variants.py](/c:/Users/htregill/Downloads/Blender_magsim/tests/unit/test_levitron_variants.py)
- code index in [CODE_LIBRARY.md](/c:/Users/htregill/Downloads/Blender_magsim/CODE_LIBRARY.md)
- solver acceleration decision record in [docs/ADR_001_solver_acceleration_strategy.md](/c:/Users/htregill/Downloads/Blender_magsim/docs/ADR_001_solver_acceleration_strategy.md)
- rigid-body bridge design plan in [docs/DESIGN_rigid_body_simulation_bridge.md](/c:/Users/htregill/Downloads/Blender_magsim/docs/DESIGN_rigid_body_simulation_bridge.md)
- minimal batch field API design note in [docs/DESIGN_minimal_batch_field_api.md](/c:/Users/htregill/Downloads/Blender_magsim/docs/DESIGN_minimal_batch_field_api.md)

## Next Milestone

UI/performance instrumentation and tuning workflow:

- follow the active four-phase milestone plan in
  [docs/PLAN_ui_perf_instrumentation_milestone.md](/c:/Users/htregill/Downloads/Blender_magsim/docs/PLAN_ui_perf_instrumentation_milestone.md)
  before pushing deeper into true concurrent CPU/GPU split execution
- phases 1, 2, and 3 are now complete: structured runtime build metrics/history
  are in place, the Blender UI has been split around that data model, and the
  metrics panel can now export either the selected build or the full in-memory
  history as versioned JSON with environment metadata
- phase 4 is now in progress: the metrics panel also includes a benchmark
  sweep harness so CSV-defined performance-setting lists can generate clean
  benchmark histories for export and later analysis
- phase 4 now also includes overlap-focused tuning support: the Blender UI
  exposes explicit overlap controls, exported build records carry overlap
  checkpoint and migration metrics, and the benchmark sweep can vary those
  overlap-specific knobs directly
- the exported provider metrics and metrics panel now also break GPU-provider
  time down into CuPy import/context, source/sink packing and upload, device
  allocation, field sampling, sink-hit testing, explicit device sync waits,
  device download, and host record construction so CPU-vs-GPU bridge latency
  can be analyzed directly instead of only through one opaque GPU-time bucket
- next: use those exported benchmark histories to choose whether the next mixed
  CPU/GPU investment should tune explicit overlap behavior, broaden the
  cooperative kernel beyond overlap, or only later fold any of that policy
  into `AUTO`
- use the collected metrics to decide whether the next backend step after this
  milestone should be true overlap, smarter up-front partitioning, lower-level
  field summation, or some mix of them

Later GPU trace refinement:

- use the new float32/raw-kernel GPU baseline to decide whether the next backend step should be true concurrent CPU/GPU split execution, smarter survivor partitioning, or more aggressive sink-culling work
- keep unrestricted GPU smoke and regression coverage in place so provider changes are validated on real hardware rather than only in sandbox-skipped tests
- decide whether the next GPU gain should come from better magnet reuse inside one field-summation kernel, true concurrent CPU/GPU split execution, or both
- keep the provider seam ready for future non-CUDA GPU backends without forcing the current CUDA path to be the last word in the architecture
