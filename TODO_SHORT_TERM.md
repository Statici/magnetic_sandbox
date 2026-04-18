# Short-Term TODO

## Immediate Goals

- Decide the first benchmark scene generation workflow
- Validate the field-line preview path inside Blender and tune defaults
- Validate that the current property model still feels right now that the first render path exists
- Decide what the first clutter-reduction controls should be
- Tune sink placement so termination feels natural across different source sizes and separations
- Benchmark and tune the first cache-aware CPU/GPU trace dispatch thresholds around uncached incremental work instead of total visible trace count
- Decide what the second GPU provider path should look like so the adaptive backend is not CUDA-only in long-term shape
- Make sure the next solver API work is shaped for future force/torque queries, not just field-line rendering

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
- `Max Seeds` can now be interpreted either as one scene-wide budget or as a per-magnet budget
- explicit ring-count mode now exposes per-pole/per-ring trace colors plus optional per-ring seed caps
- rotating a magnet around its magnetization axis now rotates that magnet's seed rings, and compatible rebuilds retrace only the moved seeds
- the backend API split is now explicit in code: batched field evaluation for non-tracing samples and complete-trace APIs for field lines
- the first multicore complete-trace field-line backend is now integrated into the preview path
- the Blender UI now exposes a `Worker Threads` control for field-line tracing
- the Blender UI now exposes an `Acceleration` control so the adaptive backend can stay on CPU, choose automatically, or prefer the optional GPU path
- the first adaptive CPU/GPU complete-trace backend is now integrated, with CuPy/CUDA as the first optional provider and CPU fallback preserved behind the same trace API
- the first unrestricted CuPy smoke test now matches the CPU trace reference to floating-point noise on this machine
- the first multicore trace performance report now exists in [magsim_multicore_perf_tests.md](/c:/Users/htregill/Downloads/Blender_magsim/magsim_multicore_perf_tests.md)
- the regenerated outside-sandbox multicore trace report now shows the latest adaptive-backend build still scaling well, with 8 workers currently best at 4 magnets, 20 workers best at 8 magnets, and 20 workers best at 32 magnets on this machine
- compatible field-line previews now cache raw trace steps by stable logical trace id so max-step, seed-count, and sink changes can reuse or extend existing traces instead of retracing whole lines
- source-affecting scene properties now explicitly invalidate the preview, and the depsgraph handler is filtered down to source-object transform and geometry changes
- the incremental preview cache benchmark report now shows isolated rebuild timings, with cache hits around 3.1 ms, max-step reductions around 4.9 ms, and a one-seed increase in the 192-seed case around 6.1 ms

## Recommended V1 Scope

- permanent magnets only
- analytic primitive sources only
- one scene-level settings block
- one or two magnet primitive types
- one fast preview mode
- one higher-quality viewport mode

## Near-Term Design Tasks

- Specify magnet properties: dimensions, magnetization axis, strength, display controls
- Specify scene settings: resolution, quality, preview fidelity, update mode, cache behavior
- Decide which first regular non-tracing sampled-field hot path should be moved behind the batch field-evaluation seam
- Decide which cache-aware dispatch inputs matter most for GPU selection after the first implementation: trace count, max-step upper bounds, magnet count, ring-layout heuristics, or measured survivor prefixes
- Decide where the current trace-parallel CuPy provider should hand off to future cooperative-per-trace or tiled trace-by-magnet kernels
- Decide how provider selection should work once there is more than one GPU backend family available
- Decide how live updates should work during object transforms
- Decide what is baked geometry versus temporary viewport overlay
- Decide how field-line clutter reduction should work in v1
- Decide how to bias seeding toward lines that connect to other magnets without exploding cost
- Tune and validate the current sink heuristic against more magnet layouts
- Define the first body-state record and force/torque query seam that future acceleration backends should preserve

## Near-Term Engineering Tasks

- Decide whether v1 preview uses dipole-only field evaluation or a finite-shape approximation
- Tune field-line seeding around poles and add safeguards against redundant lines
- Add viewport controls for line appearance once the defaults are validated
- Build a reference solver for one primitive
- Keep any new cache, batching, or complete-trace work reusable for future rigid-body bridge queries
- Tune the first adaptive CPU/GPU dispatch thresholds against real unrestricted benchmark data
- Extend the current GPU source packing and trace-parallel field-evaluation path only if profiling shows the present structure-of-arrays design is not enough
- Implement a second GPU kernel family only if high magnet counts demand more than the current trace-parallel provider
- Preserve the existing raw-trace cache semantics so GPU work is requested only for truly new or extensible traces, not for already cached visible polylines

## Near-Term Testing Tasks

- Extend the current unit tests to cover source aggregation and seed tracing
- Add a test for object property creation and persistence
- Add more benchmark scene families beyond the current circular stress arrangement
- Add cache-aware GPU-vs-CPU benchmark cases that vary both uncached trace counts and magnet counts so dispatch thresholds are based on incremental work instead of total visible traces
- Add benchmark cases that isolate the high-trace / modest-magnet and low-trace / high-magnet regimes before locking in a single GPU kernel shape
- Add unrestricted GPU smoke/regression coverage that exercises the real CuPy provider instead of only mock dispatch tests
- Add a Blender-side smoke test for field-line preview rebuild and draw registration

## Things To Avoid Right Now

- arbitrary mesh magnets
- current-carrying conductors
- deep Blender physics integration
- premature dense-grid or successor-field dependence for the first GPU tracing milestone
- overbuilding the UI before solver and rendering basics exist
