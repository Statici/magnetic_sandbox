# Short-Term TODO

## Immediate Goals

- follow the active four-phase UI/performance-instrumentation milestone in
  [docs/PLAN_ui_perf_instrumentation_milestone.md](/c:/Users/htregill/Downloads/Blender_magsim/docs/PLAN_ui_perf_instrumentation_milestone.md)
  and keep that temporary plan updated until the milestone is complete
- begin phase 4: document and support the analysis workflow now that
  selected-build and full-history JSON export exist on top of the runtime
  metrics/history model
- use the new in-Blender benchmark sweep harness to gather paired CPU/AUTO/GPU
  histories from representative magnet layouts before changing more dispatch
  rules
- use the new overlap metrics and benchmark fields to compare
  `OVERLAP_DYNAMIC` against forced `TRACE_PARALLEL`, `TILED`, and `EPOCH`
  on representative cached scenes before broadening `AUTO`
- use the new provider-stage GPU timings to identify whether bridge-regime
  latency is currently dominated by CuPy import/context, source/sink packing,
  upload, allocation, sync waits, download, or Python host-record rebuilding
- Decide the first benchmark scene generation workflow
- Validate the field-line preview path inside Blender and tune defaults
- Validate the new split property model now that field-line budgeting and seed/sink/ring controls are per-magnet while step size, default max steps, global seed cap, and performance tuning remain scene-global
- Decide what the first clutter-reduction controls should be
- Tune sink placement so termination feels natural across different source sizes and separations
- Compare the new outside-sandbox GPU benchmark data against real Blender interaction patterns so the next GPU work targets the right bottleneck
- Use the corrected float32/raw-kernel GPU path plus the in-Blender benchmark sweep to decide where `AUTO`, `EPOCH`, and `HYBRID` should actually split in realistic cached scenes
- Use the new dynamic overlap backend plus overlap checkpoint metrics to decide
  where explicit mixed CPU/GPU execution actually helps and where epoch-only or
  tiled GPU paths are still the better choice
- Re-run the 120-magnet Blender benchmark after the new high-magnet `AUTO`
  retune and compare the updated auto choices against forced
  `TRACE_PARALLEL`, forced `EPOCH`, and `OVERLAP_DYNAMIC`
- Use the new last-build debug readout in Blender to confirm when interactive edits are really exercising GPU work versus just hitting the raw-trace cache
- Decide what the second GPU provider path should look like so the adaptive backend is not CUDA-only in long-term shape
- Extend the first Bullet-backed contact stepper from dynamic magnet-magnet collisions to mirrored static/kinematic Blender colliders and persistent native world handles
- Extend the first fluid drag provider from scene-level velocity to sampled fluid velocity adapters
- Use the retuned standalone dipole-only Levitron variant scene scripts as starting points for further trap-geometry searches, then recheck the best candidates once finite-magnet field evaluation is available
- Compare the strengthened 30,000-step native Levitron stability metrics against the actual Blender bake path and fix any remaining bridge divergence before trusting Blender-side long-run results
- Push the current best dipole-only Levitron traps past their remaining roughly 35,000 to 45,000-step metastability horizon, or document clearly if that turns out to be a hard limit of the present point-dipole model
- The live playback path is now lighter, but the bake path still rebuilds/keyframes frame-by-frame; revisit that separately if long Levitron bakes remain too slow

## Recently Completed

- v1 scope is fixed to permanent magnets and analytic primitives
- cuboid and cylinder are the first supported magnet shapes
- field lines are the first visualization mode to ship
- the initial add-on package structure has been created
- a minimal testing and benchmark scaffold is now in place
- the first preview path uses direct per-sample dipole evaluation
- the viewport now has a GPU-backed field-line drawing path
- sink-based line termination has been added to reduce long loops
- seed/sink offsets and sink radius are now adjustable from the UI
- seed ring radius start/end and max seeds per ring are now adjustable from the UI
- seed ring distribution mode now supports either max-seeds-per-ring or explicit ring count
- field-line preview seeds can now launch from the north poles, south poles, or both, with reverse south-pole traces terminating at north-pole sinks when enabled
- north and south seed rings now have separate angle controls, with south-side seeds automatically staggered off-angle
- the scene now has an optional global seed cap, while each magnet now owns its own raw-count/share-factor seed budget plus its own seed/sink/ring controls and optional max-step override
- explicit ring-count mode now exposes per-pole/per-ring trace colors plus optional per-ring seed caps
- rotating a magnet around its magnetization axis now rotates that magnet's seed rings, and compatible rebuilds retrace only the moved seeds
- the backend API split is now explicit in code: batched field evaluation for non-tracing samples and complete-trace APIs for field lines
- the first multicore complete-trace field-line backend is now integrated into the preview path
- the Blender UI now exposes a `Worker Threads` control for field-line tracing
- the Blender UI now exposes an `Acceleration` control so the adaptive backend can stay on CPU, choose automatically, or prefer the optional GPU path
- the first adaptive CPU/GPU complete-trace backend is now integrated, with CuPy/CUDA as the first optional provider and CPU fallback preserved behind the same trace API
- the CuPy path now has both trace-parallel and tiled field-summation providers behind the same adaptive backend seam
- the CuPy path now also has an epoch-compaction provider that keeps a dense active frontier between short batches of GPU steps
- the first hybrid GPU-prefix/CPU-tail backend now exists as a separate strategy for testing mixed CPU/GPU execution
- the first true overlap mixed backend now exists as an explicit `OVERLAP_DYNAMIC`
  strategy that warms traces on GPU, computes composite descriptors, and
  overlaps GPU checkpoints with CPU long-tail completion
- the first cooperative warp-per-trace GPU provider now exists for overlap-heavy
  and high-magnet scenes, with warp-lane magnet splitting and register-space
  vector reduction
- the first unrestricted CuPy smoke test now matches the CPU trace reference to floating-point noise on this machine
- the first multicore trace performance report now exists in [magsim_multicore_perf_tests.md](/c:/Users/htregill/Downloads/Blender_magsim/magsim_multicore_perf_tests.md)
- the regenerated outside-sandbox multicore trace report now shows the latest adaptive-backend build still scaling well, with 8 workers currently best at 1 magnet and 16 workers currently best at 4, 8, and effectively 32 magnets on this machine
- the stale 256-magnet AUTO GPU cutoff has been removed, and the Blender debug readout now reports the last GPU dispatch reason directly
- the epoch-compaction GPU report now shows the new provider beating the 20-worker CPU baseline earlier than the non-compacting GPU paths in the heaviest measured cases
- the first hybrid backend report now shows that sequential GPU-prefix/CPU-tail execution is not yet better than pure `GPU Epoch` in the heaviest measured scenes, so the next mixed-backend step likely needs true overlap or smarter splitting rather than just the handoff itself
- the first outside-sandbox GPU trace comparison report now exists in [magsim_gpu_trace_perf_tests.md](/c:/Users/htregill/Downloads/Blender_magsim/magsim_gpu_trace_perf_tests.md), comparing CPU multicore, GPU trace-parallel, and GPU tiled uncached trace requests
- the GPU providers now default to `float32`, use lower-level rsqrt-based raw kernels for field summation and sink-hit testing, and no longer spend per-step GPU time on weak-field masks or scalar sync reductions
- the corrected outside-sandbox GPU trace report now shows a more realistic crossover story: `GPU Epoch` first beats the 20-worker CPU baseline at 20 magnets and 20 seeds/magnet, `GPU Hybrid` first beats it at 20 magnets and 32 seeds/magnet, and `GPU trace-parallel` first beats it at 32 magnets and 20 seeds/magnet
- the raw-kernel scalar-packing regression that briefly produced impossible GPU trace paths is now covered by a direct CPU-vs-GPU trace-equivalence test when real CuPy execution is available
- the first phase-4 120-magnet Blender benchmark history showed `HYBRID`
  badly underperforming and `AUTO` over-preferring tiled/epoch GPU modes, so
  the auto selector is now retuned to prefer trace-parallel for high-magnet
  wide-frontier scenes and keep epoch compaction for deeper mid-band requests
- the refreshed uncached GPU comparison report now includes
  `GPU overlap dynamic`, which first beats CPU at 4 seeds/magnet for 4
  magnets, 1 seed/magnet for 8 magnets, 32 seeds/magnet for 20 magnets, and 1
  seed/magnet for 32 magnets, while still leaving tiled or epoch-only GPU
  paths as the best options in several heavier uncached cases
- compatible field-line previews now cache raw trace steps by stable logical trace id so max-step, seed-count, and sink changes can reuse or extend existing traces instead of retracing whole lines
- source-affecting scene properties now explicitly invalidate the preview, and the depsgraph handler is filtered down to source-object transform and geometry changes
- the incremental preview cache benchmark report now shows isolated rebuild timings, with cache hits around 3.1 ms, max-step reductions around 4.9 ms, and a one-seed increase in the 192-seed case around 6.1 ms
- the next short-term documentation and implementation sequence is now tracked
  in
  [docs/PLAN_ui_perf_instrumentation_milestone.md](/c:/Users/htregill/Downloads/Blender_magsim/docs/PLAN_ui_perf_instrumentation_milestone.md)
- phase 1 of that milestone is now complete: runtime build history, preview
  timing buckets, backend/provider timing diagnostics, and active-trace raw
  step summaries now flow through the current preview snapshot and debug box
- phase 2 of that milestone is now complete: the UI is split into visualization,
  magnet, performance, and metrics sections, and the advanced GPU tuning knobs
  are now exposed in Blender
- phase 3 of that milestone is now complete: the metrics panel can export the
  selected build or the full in-memory history as versioned JSON, and the
  runtime export schema now has focused unit coverage
- phase 4 is now in progress: the metrics panel also includes a benchmark
  sweep harness that runs repeated cold rebuilds from CSV-defined
  performance-setting lists on the current scene
- phase 4 now also includes overlap-focused tuning support: overlap settings are
  exposed in the UI, overlap build records export checkpoint and migration
  metrics, and the benchmark sweep can now vary overlap-specific knobs
- the first simulation-facing force/torque seam now exists in pure solver code,
  with pairwise dipole force, torque from external field, softening, drag, a
  Python reference backend, and tests
- the first native MagSim C ABI scaffold now exists with a ctypes loader and
  native parity test hook; the packaged DLL now reports Bullet availability and
  exposes a first native Bullet-backed stepper for dynamic magnetic bodies
- the Blender UI now exposes scene-level magnetic simulation controls,
  per-magnet dynamic body controls, force/torque debug readouts, and
  sample/step/bake operators
- per-magnet `Locked Body` simulation controls now keep selected magnets fixed
  while they still act as field sources and fixed collision bodies for unlocked
  simulated magnets
- magnetic simulation bakes now reset transient live velocities from the
  authored object defaults, and an optional playback refresh path keeps the
  live field-line overlay in sync with keyed magnet motion
- per-magnet force/torque/precession diagnostics now draw viewport arrows plus
  a magenta free-flight center trajectory for Levitron-style probe tuning
- one-unlocked-body magnetic simulation can now use a fast non-contact
  point-dipole free-flight path, and bakes now skip locked-body keyframes plus
  unused rotation channels
- live magnetic simulation playback now has a Run/Stop button and `Live Speed`
  multiplier so users can iterate without baking or repeated manual steps
- diagnostic trajectory prediction now uses the same passive-source collection
  and free-flight stepper as live/baked one-body simulation
- diagnostic curved arrows are now body-anchored instead of arbitrary-phase,
  and the yellow response arrow now shows a torque-driven one-step axis
  response rather than only raw `torque / inertia`

## Recommended V1 Scope

- permanent magnets only
- analytic primitive sources only
- scene-global tracing/performance settings plus per-magnet field-line placement settings
- one or two magnet primitive types
- one fast preview mode
- one higher-quality viewport mode

## Near-Term Design Tasks

- Specify magnet properties: dimensions, magnetization axis, strength, display controls
- Specify scene settings: resolution, quality, preview fidelity, update mode, cache behavior
- Decide which first regular non-tracing sampled-field hot path should be moved behind the batch field-evaluation seam
- Decide which cache-aware dispatch inputs matter most for GPU selection after the current benchmark pass: trace count, max-step upper bounds, magnet count, ring-layout heuristics, or measured survivor prefixes
- Decide whether the next GPU investment should be true concurrent CPU/GPU split execution, smarter survivor partitioning after the epoch pass, more aggressive sink culling, or some mix of them now that the lower-level field kernels are in place
- Decide how `OVERLAP_DYNAMIC` should evolve after the first milestone: better
  bucketing heuristics, broader cooperative-kernel use, or eventual `AUTO`
  integration once the crossover story is clearer
- Decide how provider selection should work once there is more than one GPU backend family available
- Decide whether benchmark-run metadata should later become a first-class
  exported field beyond the current `benchmark:*` dirty-reason labels
- Decide how live updates should work during object transforms
- Keep per-frame field-line curve/object baking as a later export-style option
  only; the normal animation workflow should use the live viewport overlay
- Decide how field-line clutter reduction should work in v1
- Decide how to bias seeding toward lines that connect to other magnets without exploding cost
- Tune and validate the current sink heuristic against more magnet layouts
- Specify the next native body-state fields needed by Bullet contact solving and static/kinematic Blender collider mirroring

## Near-Term Engineering Tasks

- Decide whether v1 preview uses dipole-only field evaluation or a finite-shape approximation
- Tune field-line seeding around poles and add safeguards against redundant lines
- Add viewport controls for line appearance once the defaults are validated
- Build a reference solver for one primitive
- Expand the native Bullet-backed stepper beyond dynamic magnet-magnet collisions: persistent world handles, static/kinematic collider mirroring, and richer contact/material settings
- Add non-magnetic static environment colliders by mirroring passive Blender
  rigid-body/collision objects into the native Bullet world
- Add a native dynamics benchmark matrix for 2, 10, 100, and 500 magnetic bodies
- Add Blender-side timing coverage for one-unlocked-body free-flight bakes so
  trajectory math, frame changes, and key insertion costs are visible separately
- Add Blender-side smoke coverage for live magnetic simulation playback start,
  timer stepping, speed multiplier behavior, and stop/reset interactions when
  `bpy` is available
- Keep any new cache, batching, or complete-trace work reusable for future rigid-body bridge queries
- Keep the adaptive CPU/GPU dispatch thresholds conservative until cached incremental benchmarks show a strong reason to move them
- Compare `AUTO`, forced `EPOCH`, and forced `HYBRID` in representative cached Blender scenes before changing dispatch defaults again
- Compare `OVERLAP_DYNAMIC` against forced `TRACE_PARALLEL`, forced `TILED`,
  and forced `EPOCH` in representative cached Blender scenes before deciding
  whether any part of the overlap policy belongs in `AUTO`
- Decide whether the current tiled provider should stay as-is, gain shared-memory reuse later, or eventually be folded into a more explicit high-magnet kernel family
- Decide whether the cooperative warp-per-trace provider should remain overlap-only
  for now or also become a first-class standalone GPU strategy once its
  crossover story is better measured
- Preserve the existing raw-trace cache semantics so GPU work is requested only for truly new or extensible traces, not for already cached visible polylines

## Near-Term Testing Tasks

- Extend the runtime/export tests if the phase-4 analysis workflow adds new
  exported fields or derived summaries
- add follow-up tests if provider-stage GPU metrics later expand into separate
  per-epoch timing arrays or other derived summaries
- Add Blender-side smoke coverage for the new multi-panel layout if that proves
  practical without brittle UI coupling
- Extend the current unit tests to cover source aggregation and seed tracing
- Add Blender-side smoke tests for magnetic simulation properties, one-step transform sync, locked magnet behavior, bake key insertion, transient velocity reset, and optional baked-motion field-line overlay refresh when `bpy` is available
- Add native C ABI parity and Bullet-step coverage to CI or local scripts once CMake, vcpkg, and the native library are available
- Add a test for object property creation and persistence
- Add more benchmark scene families beyond the current circular stress arrangement
- Add cache-aware GPU-vs-CPU benchmark cases that vary both uncached trace counts and magnet counts so dispatch thresholds are based on incremental work instead of total visible traces
- Extend the GPU benchmark matrix with larger scenes once the next kernel iteration lands so trace-parallel vs tiled vs future kernels can be compared on the same report
- Add follow-up overlap scheduler tests for descriptor updates, checkpoint
  migrations, and cooperative-kernel correctness on real CuPy execution if the
  overlap policy grows more dynamic
- Add unrestricted GPU smoke/regression coverage that exercises the real CuPy provider instead of only mock dispatch tests
- Add a Blender-side smoke test for field-line preview rebuild and draw registration

## Things To Avoid Right Now

- arbitrary mesh magnets
- current-carrying conductors
- deep Blender physics integration
- premature dense-grid or successor-field dependence for the first GPU tracing milestone
- overbuilding the UI before solver and rendering basics exist
