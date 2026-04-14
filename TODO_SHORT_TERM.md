# Short-Term TODO

## Immediate Goals

- Decide the first benchmark scene generation workflow
- Validate the field-line preview path inside Blender and tune defaults
- Validate that the current property model still feels right now that the first render path exists
- Decide what the first clutter-reduction controls should be
- Explore a cached or grid-backed preview mode for scenes with many magnets
- Tune sink placement so termination feels natural across different source sizes and separations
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
- field-line preview seeds now launch from both poles, with reverse south-pole traces terminating at north-pole sinks
- north and south seed rings now have separate angle controls, with south-side seeds automatically staggered off-angle
- the backend API split is now explicit in code: batched field evaluation for non-tracing samples and complete-trace APIs for field lines
- the first multicore complete-trace field-line backend is now integrated into the preview path
- the Blender UI now exposes a `Worker Threads` control for field-line tracing
- the first multicore trace performance report now exists in [magsim_multicore_perf_tests.md](/c:/Users/htregill/Downloads/Blender_magsim/magsim_multicore_perf_tests.md)
- the regenerated unsandboxed multicore trace report now includes a before/after comparison and confirms that large-scene worker scaling is still strong on the host machine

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
- Add a simple benchmark scene builder using the preset definitions
- Build a reference solver for one primitive
- Add recompute invalidation when a source magnet moves or changes
- Prototype a cached or grid-backed sampler and compare it against direct evaluation
- Keep any new cache, batching, or complete-trace work reusable for future rigid-body bridge queries
- Implement the first multicore backend for regular batched field-evaluation workloads

## Near-Term Testing Tasks

- Extend the current unit tests to cover source aggregation and seed tracing
- Add a test for object property creation and persistence
- Add a test for scene updates triggering recomputation
- Add more benchmark scene families beyond the current circular stress arrangement
- Add a Blender-side smoke test for field-line preview rebuild and draw registration

## Things To Avoid Right Now

- arbitrary mesh magnets
- current-carrying conductors
- deep Blender physics integration
- premature GPU-specific code
- overbuilding the UI before solver and rendering basics exist
